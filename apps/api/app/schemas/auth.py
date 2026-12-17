from uuid import UUID
from typing import Literal

from pydantic import BaseModel, Field, StrictBool


class DeleteAccountRequest(BaseModel):
    apple_authorization_code: str | None = Field(default=None, max_length=4096)


class GoogleAuthRequest(BaseModel):
    id_token: str


class AppleAuthRequest(BaseModel):
    identity_token: str
    display_name: str | None = None


class DevAuthRequest(BaseModel):
    email: str = "dev@seensnap.local"
    display_name: str = "Local Dev"


class AgeEligibilityRequest(BaseModel):
    over_18: StrictBool
    policy_version: str = Field(min_length=1, max_length=32)


class SessionUserResponse(BaseModel):
    user_id: UUID
    email: str
    display_name: str
    avatar_url: str | None = None
    account_status: str = "active"
    age_eligibility: Literal["required", "eligible", "restricted"] = "required"
    age_policy_version: str = "2026-12-16"


class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: SessionUserResponse
