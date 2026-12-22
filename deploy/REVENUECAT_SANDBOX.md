# SeenSnap iOS billing handoff — December 21, 2026

RevenueCat project `7077ca37`, App Store app `app8109ca8e23`, bundle
`com.seensnap.app`. Both auto-renewable products are attached to `premium`.
The default offering has standard annual and monthly packages, in that order.
Purchases stay with the original App User ID in both environments. The Apple
In-App Purchase key showed valid. Both App Store Connect notification URLs
were saved with the RevenueCat destination. EAS preview has the public Apple
SDK key; installed builds do not inherit it. None of this proves a purchase.

## Operator steps in Cloud Shell

Use the reviewed checkout, with SEENSNAP_RELEASE set to its full Git SHA.
The first command verifies project and service identity without accessing values.
For the second, use the **V1** secret API key from SeenSnap's RevenueCat
project. At `Paste V1 key once:`, copy the full key, paste once and press
Enter. The prompt hides the key. A failed input check does not require a new
key. The format check cannot establish whether RevenueCat accepts it.
Never put it in shell history, chat, a client build, or a webhook.

```sh
python3 deploy/revenuecat_secrets.py
python3 deploy/revenuecat_secrets.py --apply --grant-api-access
python3 deploy/revenuecat_candidate.py --api-key-version 1 --webhook-token-version 1 --expected-commit "$SEENSNAP_RELEASE" --apply
```

The provisioner creates two Secret Manager entries (including a separate
random webhook token) and grants only the API runtime identity access to
those two secrets. It does not rotate existing keys. An interrupted run
can reuse a verified managed version 1. Stop on an unexpected resource.

The candidate pins both secret versions and the already migrated December 17
image. Confirm the printed traffic allocation still points to the original
stable revision. The tagged endpoint is publicly routable, not a separate
database. New sales are off, no tester accounts are added and no live tag
or production allocation should change. The helper checks health, a database
read, a rejected unauthenticated webhook and an authenticated synthetic TEST.
These do not validate the provider key or customer entitlements.

## After the synthetic TEST passes

1. In RevenueCat > Integrations > Webhooks use the returned billing-sandbox
   webhook URL, SeenSnap (App Store) only, sandbox only. Set Authorization to
   `Bearer ` followed by the exact raw value from version 1 of
   `seensnap-revenuecat-webhook-token`, copied privately from Secret Manager.
   Do not use the API key. Send a dashboard test. Confirm HTTP 200 and the
   matching app ID; do not weaken authentication or app-ID checks on failure.
2. Use the internal `billing-device` profile for the new tag only after it
   passes checks. The older `candidate-device` and store profile URLs are
   intentionally unchanged. Never submit an ad-hoc build to Apple.
3. Before a controlled purchase run, restrict buying to dedicated sandbox
   users on the candidate and allowlist their SeenSnap UUIDs. The current
   tester list affects grants, not who can see the purchase action. Leave
   sales disabled until that restriction is validated. Exercise annual and
   monthly prices and ownership, cancellation, renewal, expiry, refund,
   restore, account switching and reinstall; verify the signed-in server
   snapshot as well as delivery of actual events. Protect lifetime accounts.
4. The billing candidate intentionally differs from the serving template.
   The generic rollout guard should reject that difference. Do not bypass
   it or route users to this tag. Production requires a separate reviewed
   rollout preserving the verified secret references, compatible clients,
   signed-in acceptance and a tested stable webhook for production events.
   Apple-to-RevenueCat notifications and RevenueCat-to-API webhooks are
   different connections.
