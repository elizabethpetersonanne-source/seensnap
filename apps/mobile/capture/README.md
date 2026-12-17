# Genuine native capture retries

This directory drives the actual Debug iOS app against an isolated, synthetic
loopback API. It never supplies replacement UI or production sessions.

If intentionally created for a manual workflow dispatch, `replay-request.json` is a temporary explicit request to reuse a preserved
Simulator `.app` from this repository's workflow. The runner verifies its exact
source commit, archive SHA-256, Debug/Simulator/loopback metadata, and a digest of
all native input tree entries before extraction. Native signature/entitlements
are checked again. Current JavaScript still comes from the current checkout;
the capture manifest records both source commits and the original archive hash.

Remove `replay-request.json` after a successful retry. Without it, a manual dispatch or real flow/helper/fixture change requests a fresh native build. A changed native
input or expired artifact fails closed; it never silently substitutes an older
binary. Original app artifacts expire after three days.

Routine product/auth/doc commits intentionally do not trigger this expensive
workflow. UI changes, workflow-only edits and archive replay requests require an explicit capture dispatch. Inspect actual
screens and content loading before using rendered App Store artwork.
