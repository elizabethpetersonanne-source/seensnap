# Backend safety rollout and client handoff

This prepares the approved age, privacy and moderation work. It does **not** configure RevenueCat, enable billing, submit an app, or certify public launch. The latest live health check still identified `076568566f93c4f4d33e3332abbd951ac4f40fab`; the commands below re-read the actual serving configuration before proceeding.

The replacement product source is **`1ded3828134f01b0e5d4a769f77df2917b85d375`** on `codex/app-store-launch-readiness`. It includes the reviewed fix that preserves sign-in credentials during transient server failures, superseding Build 6. Full CI run `49969752120` passed (395 API, 138 mobile and 44 deployment tests, migrations, typecheck and exports). EAS archive `dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0` succeeded as version **1.0.0 (7)** from this exact source, with automatic submission off. It has not been uploaded or distributed. This is not a claim of device acceptance or deployment. The commands below now pin deployment-helper correction `d38fff39cfdc588817c8cb6da7b18c5e6703aaa2`, whose application source is unchanged from Build 7. Do not substitute an older release or an arbitrary latest commit.

## December 17 preflight correction

The operator's rollout stopped during read-only preflight, before build, backup, migration or deployment. A follow-up comparison identified only `spec.containers.0.name`: present on the serving Revision, absent from the Service template. Both the serving and latest-ready revision were `seensnap-api-staging-beta-076568566f-1796004182`.

Google documents container names as optional and automatically generated when omitted: https://docs.cloud.google.com/run/docs/reference/yaml/v1. The helper now normalizes this one-sided omission only for a single container and a valid nonempty DNS-label name, in comparison copies. Different explicit names, invalid values, multiple containers, runtime settings, secrets, billing, Cloud SQL and networking still fail their existing checks. **All 49 deployment safety tests passed locally**, including five new regression tests; independent review found no blocking issue. This fixes the observed false stop, not a claim of successful cloud rollout. No application or native asset changed, so this helper correction alone does not require rebuilding Build 7.

## Quick start: prepare the candidate only

After full CI for the pinned source passes, open an authenticated Google Cloud Shell for `seensnap-staging` and paste this block once. It checks the existing configuration and whether Cloud Vision is already enabled; a failed check stops the operation without enabling services or changing IAM. Apple/RevenueCat credentials are not requested and remain local. Cloud Console/Cloud Shell access from this chat is currently blocked with HTTP 403, so this remains an operator handoff, not a completed rollout.

**This backs up and migrates the shared database, including the approved founder cohort. It does not switch user traffic.** Use this quick start **or** the detailed steps below; do not start a second deployment while the first is running.

```bash
(
set -e
SEENSNAP_RELEASE=d38fff39cfdc588817c8cb6da7b18c5e6703aaa2
cd ~/seensnap-release
git diff --quiet
git diff --cached --quiet
git fetch origin codex/app-store-launch-readiness
git merge-base --is-ancestor "$SEENSNAP_RELEASE" origin/codex/app-store-launch-readiness
git checkout --detach "$SEENSNAP_RELEASE"
test "$(git rev-parse HEAD)" = "$SEENSNAP_RELEASE"
python3 deploy/launch_status.py
python3 -u deploy/rollout_existing.py \
  --age-eligibility-enforced true \
  --moderation-image-provider vision \
  --moderation-image-project seensnap-staging

SEENSNAP_LOG=$(mktemp "$HOME/seensnap-candidate-XXXXXX.log")
nohup python3 -u deploy/rollout_existing.py \
  --apply --candidate-only \
  --expected-commit "$SEENSNAP_RELEASE" \
  --age-eligibility-enforced true \
  --moderation-image-provider vision \
  --moderation-image-project seensnap-staging \
  > "$SEENSNAP_LOG" 2>&1 < /dev/null &
SEENSNAP_PID=$!
tail --pid="$SEENSNAP_PID" -f "$SEENSNAP_LOG"
wait "$SEENSNAP_PID"
)
```

Leave it running until the final JSON receipt. Success must say **`promotion: not performed`** and supply the tagged `candidate_api_base_url`. Keep that receipt and the printed rollback command. If it reports `STOPPED`, share that message; do not remove the checks or rerun concurrently. Missing Vision access is handled in step 2. Compatible-client availability, real photo/Concierge acceptance, and the separate promotion gate in steps 4–5 remain required. No RevenueCat or billing setting is changed.

## 1. Authenticate and pin the release

Open Google Cloud Shell for `seensnap-staging`. Existing release checkout and gcloud authentication are prerequisites. No Apple key or RevenueCat secret needs to be pasted for this operation.

```bash
export SEENSNAP_RELEASE=d38fff39cfdc588817c8cb6da7b18c5e6703aaa2
(
set -e
cd ~/seensnap-release
[[ "$SEENSNAP_RELEASE" =~ ^[0-9a-f]{40}$ ]] || { echo "Use the full reviewed SHA."; exit 1; }
git diff --quiet
git diff --cached --quiet
git fetch origin codex/app-store-launch-readiness
git merge-base --is-ancestor "$SEENSNAP_RELEASE" origin/codex/app-store-launch-readiness
git checkout --detach "$SEENSNAP_RELEASE"
python3 deploy/launch_status.py
)
```

The helper separately verifies the existing Google Cloud project number `451179869201`, service, migration command and matching Cloud SQL attachment. A dirty checkout or unexpected project is a stop condition. Never publish Cloud Run's complete environment or Secret Manager payloads.

## 2. Establish photo-service access from real configuration

These two checks are read-only:

```bash
gcloud services list --enabled \
  --project=seensnap-staging \
  --filter='config.name=vision.googleapis.com' \
  --format='value(config.name)'

(
set -e
cd ~/seensnap-release
python3 - <<'PY'
import sys
sys.path.insert(0, "deploy")
import launch_status
service, _ = launch_status.serving_service()
identity = service["spec"]["template"]["spec"].get("serviceAccountName")
if not identity:
    raise SystemExit("No explicit runtime identity found. Inspect the service before changing permissions.")
print("Serving runtime service account:", identity)
PY
)
```

Expected service output is `vision.googleapis.com`. If the first check is empty, an authorized Google Cloud operator must enable **Cloud Vision API** in this same project. The minimal service-enable command is `gcloud services enable vision.googleapis.com --project=seensnap-staging`; run it only after the read check establishes it is missing. The rollout helper does not run this command.

Verify the **observed runtime identity**, not the logged-in human or a guessed service account, can consume Cloud Vision and charge quota in this project (`serviceusage.services.use`, commonly through the project-scoped Service Usage Consumer role). Existing suitable access may already supply it. Inspect existing access before any IAM change; do not grant Owner/Editor or download a service-account key to make this work. The implementation uses the attached Cloud Run identity through Application Default Credentials.

Provider activation and permission presence do not prove a successful photo check. Record a real, benign selected-photo upload from a release device later. Unsafe/unknown/provider-outage decisions are covered by controlled automated fixtures; do not circulate exploitative images for testing.

## 3. Prepare a tagged candidate without switching live traffic

First run a read-only preflight:

```bash
(
set -e
cd ~/seensnap-release
python3 -u deploy/rollout_existing.py \
  --age-eligibility-enforced true \
  --moderation-image-provider vision \
  --moderation-image-project seensnap-staging
)
```

Once the final SHA and existing configuration have been reviewed:

```bash
(
set -e
cd ~/seensnap-release
test "$(git rev-parse HEAD)" = "$SEENSNAP_RELEASE"
SEENSNAP_LOG=$(mktemp "$HOME/seensnap-candidate-XXXXXX.log")
nohup python3 -u deploy/rollout_existing.py \
  --apply --candidate-only \
  --expected-commit "$SEENSNAP_RELEASE" \
  --age-eligibility-enforced true \
  --moderation-image-provider vision \
  --moderation-image-project seensnap-staging \
  > "$SEENSNAP_LOG" 2>&1 < /dev/null &
SEENSNAP_PID=$!
tail --pid="$SEENSNAP_PID" -f "$SEENSNAP_LOG"
wait "$SEENSNAP_PID"
)
```

This backs up Cloud SQL, applies the reviewed migrations, deploys an immutable image with `--no-traffic` and a revision-specific tag, and checks the candidate's real database read and required routes. It returns `candidate_api_base_url`, the exact revision/image/build identifiers, and `promotion: not performed`. **The database is shared:** candidate-only leaves traffic unchanged but still applies the reviewed migrations, including the approved founder-cohort migration. It is not a disposable database clone.

The preflight reads the immutable revision actually serving users and compares it with the desired service template. An unrelated, unpromoted template cannot silently supply different secrets, billing settings, identity, concurrency, database attachment or image repository. Only the explicitly requested configuration names and source marker may differ. This permits resuming our own known candidate with the same explicit safety flags, while stopping unknown changes and split traffic.

After deployment, the helper again verifies all unrelated environment entries and secret references remain exactly unchanged, including every RevenueCat/billing setting. It also verifies concurrency, service identity, resources, Cloud SQL/network annotations and ingress/access configuration. A mismatch stops before promotion. It never enables an API or changes IAM. Existing concurrency 4 is retained if that is still the actual serving configuration; this work does not restore the earlier concurrency 80.

Keep the receipt and printed rollback traffic command. A `STOPPED`, interrupted process, or successful build alone is not a successful rollout. Do not rerun a second deployment while the detached process is still working.

## 4. Coordinate the new clients before strict enforcement

| Installed client path | Effect of the new backend | Required handling |
| --- | --- | --- |
| Discover, Swipe, My Picks and other signed-in features | With `AGE_ELIGIBILITY_ENFORCED=true`, accounts without the current adult confirmation receive an age-policy error | Publish/install the compatible native/web client that can show the age screen before routing users to strict enforcement. Do not mark historical accounts adult automatically. |
| Concierge search and refinements | Missing current permission returns `ai_consent_required` before allowance reservation or personal provider calls | User reviews the explicit Google/limited-taste disclosure in the new client. Do not exempt old API versions, infer consent from Terms, or silently fall back to personal model calls. |
| Profile/team photo upload | Missing per-upload `safety_review_consent` is rejected. Provider failures leave the existing photo intact | New client asks permission for the selected image. Older clients need the update; no server-side default consent is allowed. |
| Social/message reports | Older `target_type`/`target_id` requests are translated and validated | Existing report buttons work against the new API. Reports written by older API revisions remain `legacy`; operators inspect surviving context and choose an explicit reviewed target rather than automatically removing a profile or parent post. |
| Auth/account recovery | Auth identity, sign-out and deletion routes remain available to gated/restricted accounts | Test fresh sign-in, existing session refresh, under-age restriction and deletion. A restriction must not strand account-removal access. |

An old binary cannot be taught a new age or consent dialog through a backend response. Version-specific exceptions would weaken the policy and are not implemented. Additive route fields and report compatibility help supported operations, but they do not remove the requirement to distribute the new client.

For acceptance before switching users, a controlled candidate client may point to the exact `candidate_api_base_url` in the receipt. The EAS `testflight` profile currently embeds the stable API URL; changing only an EAS environment variable may not override that profile value. Use a separate reviewed candidate profile if building against the tagged URL, and keep that diagnostic build out of public submission. The final public archive must target `https://seensnap-api-staging-7znwtd6zta-uc.a.run.app/api/v1`.

If a phased beta transition is necessary, the helper accepts the explicit `--age-eligibility-enforced false` setting while distributing the compatible client. This only preserves the prelaunch grace period for accounts that have not yet answered; known under-age restrictions still apply. It never disables Concierge/photo consent. It is **not** an App Store launch setting and must be followed by verified strict activation before public submission/release.

Record a compatible TestFlight build available to users, the updated web client if applicable, and an upgrade communication plan. `--compatible-clients-ready` is an operator assertion of that evidence, not a substitute for it. Test the exact candidate with signed-in accounts: age confirmation, declined/revoked AI consent, real Concierge results, benign photo upload, failed-upload preservation, report/block, deletion, and Discover/Swipe/My Picks response times on iPhone and iPad.

## 5. Promote only after the client and acceptance gate

The simple verified promotion path reruns the guarded rollout against the **same reviewed SHA** without `--candidate-only`, and adds `--compatible-clients-ready`. This rechecks current configuration, backup/migrations and the candidate before switching traffic. A known successful build may be reused only through the existing exact `--reuse-build` and `--build-commit` checks; never substitute “latest.”

```bash
(
set -e
cd ~/seensnap-release
test "$(git rev-parse HEAD)" = "$SEENSNAP_RELEASE"
python3 -u deploy/rollout_existing.py \
  --apply --expected-commit "$SEENSNAP_RELEASE" \
  --age-eligibility-enforced true \
  --moderation-image-provider vision \
  --moderation-image-project seensnap-staging \
  --compatible-clients-ready
python3 deploy/launch_status.py
)
```

Do not execute that block until the previous gate is met. Repeat the device smoke test against the stable API after promotion. If acceptance fails, use the **exact old-traffic rollback command from this rollout's receipt**; do not reuse a historical revision name. Traffic rollback does not undo migrations or restore revoked permission. Do not run automatic schema downgrades against live user data.

`python3 deploy/public_launch_check.py --expected-commit "$SEENSNAP_RELEASE"` remains a useful final read-only check, but billing/Apple configuration can still make it fail. This nonbilling rollout deliberately leaves those settings untouched. It cannot turn an unfinished commercial setup or missing App Review evidence into a public launch approval.

## Source references

- [Cloud Run deploy flags](https://docs.cloud.google.com/sdk/gcloud/reference/run/deploy): revision tags, no-traffic deployment and update-only environment changes.
- [Cloud Vision setup](https://docs.cloud.google.com/vision/docs/setup) and [authentication](https://docs.cloud.google.com/vision/docs/authentication): enabled API, attached identity and service-usage permissions.
- [SafeSearch](https://docs.cloud.google.com/vision/docs/detecting-safe-search): the selected-image safety categories; these checks do not certify all content or replace human moderation.
