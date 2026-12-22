"""Bounded pre-publication safety checks; reports and human review remain essential.

Text checks run locally, including private messages. Only a photo explicitly
approved for safety review is sent to Cloud Vision, after metadata stripping.
Never log user text, image bytes, access tokens, or provider response bodies.
"""
from __future__ import annotations

import base64
import re
import unicodedata

import httpx
from fastapi import HTTPException

from app.core.config import settings


# These targeted rules deliberately do not block ordinary film discussion,
# profanity, identity labels, or titles such as Kill Bill. They are a first
# layer, not a claim of complete semantic or multilingual abuse detection.
_PROTECTED = r"(?:jews|jewish people|muslims|black people|gay people|trans people|immigrants)"
_RULES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\b(?:i(?:'m| am)? (?:going to |will |gonna )?|i'll )?(?:kill|rape|murder) (?:you|your family)\b",
    rf"\b(?:kill|exterminate|gas|lynch) (?:all |the )?{_PROTECTED}\b",
    r"\b(?:n[i1]gg[e3]rs?|f[a@]gg[o0]ts?)\b",
    r"\b(?:child|underage|preteen|pre[- ]?pubescent) (?:porn|pornography|nudes|sex videos?)\b",
    r"\b(?:send|sell|buy|trade|share)\b.{0,40}\b(?:minor|child|kid|underage)\b.{0,25}\b(?:nudes|porn|sex videos?)\b",
    r"\b(?:k[i1]ll|hang) yourself\b",
))


def check_text(*values: str | None) -> None:
    """Reject clear abuse/spam before any write; no external service calls."""
    for value in values:
        if not value:
            continue
        text = unicodedata.normalize("NFKC", value)
        text = "".join(c for c in text if unicodedata.category(c) != "Cf")
        text = re.sub(r"\s+", " ", text).casefold()
        if any(pattern.search(text) for pattern in _RULES):
            raise HTTPException(422, detail="Please remove threats, hateful abuse or sexual exploitation from this text before sharing it. If this was flagged incorrectly, contact support@seensnap.com.")
        if len(re.findall(r"https?://", text)) > 5 or re.search(r"(.)\1{39,}", text):
            raise HTTPException(422, detail="Please shorten repeated text or links before sharing.")


def _vision_response(image: bytes) -> dict:
    import google.auth
    import requests
    from google.auth.transport.requests import Request

    # ADC reuses the Cloud Run identity; no downloadable key is required.
    with requests.Session() as session:
        transport = Request(session=session)
        def bounded_request(*args, **kwargs):
            kwargs["timeout"] = 8
            return transport(*args, **kwargs)
        credentials, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"], request=bounded_request)
        credentials.refresh(bounded_request)
    headers = {"Authorization": f"Bearer {credentials.token}"}
    quota_project = settings.moderation_image_project or settings.gcp_project_id or project
    if quota_project:
        headers["x-goog-user-project"] = quota_project
    response = httpx.post(
        "https://vision.googleapis.com/v1/images:annotate",
        headers=headers,
        json={"requests": [{"image": {"content": base64.b64encode(image).decode("ascii")},
                             "features": [{"type": "SAFE_SEARCH_DETECTION"}]}]},
        timeout=httpx.Timeout(10.0, connect=3.0),
    )
    response.raise_for_status()
    return response.json()


def check_image(image: bytes, *, consent: bool) -> None:
    """Fail closed on missing consent/configuration, unknown verdict, or outage."""
    if not consent:
        raise HTTPException(422, detail="Please allow the photo safety check before uploading. Your selected photo is sent to Google Cloud Vision to check for unsafe content.")
    if settings.moderation_image_provider != "vision":
        raise HTTPException(503, detail="Photo safety checks are temporarily unavailable. Your current photo has not changed. Please try again later.")
    try:
        result = _vision_response(image)
        response = result["responses"][0]
        if response.get("error"):
            raise ValueError("provider failure")
        verdict = response["safeSearchAnnotation"]
        levels = {"VERY_UNLIKELY": 1, "UNLIKELY": 2, "POSSIBLE": 3, "LIKELY": 4, "VERY_LIKELY": 5}
        scores = {key: levels[verdict[key]] for key in ("adult", "violence", "racy")}
    except Exception:
        # All provider/credential/parse errors have one safe, retryable outcome.
        raise HTTPException(503, detail="We couldn't complete the photo safety check. Your current photo has not changed. Please try again later.") from None
    if scores["adult"] >= 4 or scores["violence"] >= 4 or scores["racy"] >= 5:
        raise HTTPException(422, detail="Please choose a photo without nudity, sexual content or graphic violence. If this was flagged incorrectly, contact support@seensnap.com.")
