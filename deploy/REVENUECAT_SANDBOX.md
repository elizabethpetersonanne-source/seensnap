# SeenSnap iOS billing handoff — December 21, 2026

RevenueCat project `7077ca37`, App Store app `app8109ca8e23`, bundle
`com.seensnap.app`. Both auto-renewable products are attached to `premium`.
The default offering has standard annual and monthly packages, in that order.
Purchases stay with the original App User ID in both environments. The Apple
In-App Purchase key showed valid. Both App Store Connect notification URLs
were saved with the RevenueCat destination. EAS preview has the public Apple
SDK key; installed builds do not inherit it. None of this proves a purchase.

## Completed once in Cloud Shell — do not repeat for the tester upgrade

The December 21 operator receipt confirms both secret versions are 1 and
runtime access was granted. Revision `seensnap-api-staging-billing-sandbox-k1-w1`
passed a synthetic TEST, with sales off and 100% of default traffic still on
`seensnap-api-staging-beta-076568566f-1796004182`. The following commands
document that bootstrap, not a way to redeploy the tester build.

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
2. Build the reviewed internal `billing-device` profile for the existing
   billing tag. Do not submit an ad-hoc build to Apple. With sales still off,
   sign in with a dedicated new Free account, not a founder, beta or paid
   account. Under SeenSnap Premium, check there are no purchase actions, use
   Restore purchases to verify signed-in server sync with the provider, and
   copy the selectable Billing test account ID at the bottom. Only this
   internal endpoint shows the ID. Do not share access tokens or key values.
3. From the reviewed repository root with SEENSNAP_RELEASE set to the full
   tester upgrade SHA, run the first command to check the original k1-w1
   deployment. After successful provider and account checks, run the second
   and paste only dedicated test account UUIDs at the hidden prompt:

   ```sh
   python3 deploy/revenuecat_testers.py --expected-commit "$SEENSNAP_RELEASE"
   python3 deploy/revenuecat_testers.py --expected-commit "$SEENSNAP_RELEASE" --apply
   ```

   This one-time step builds the committed API, moves only the sandbox tag,
   and keeps BILLING_ENABLED false. BILLING_SANDBOX_SALES_ENABLED exposes
   offers to signed-in allowlisted Free accounts only. It does not change
   Apple's purchase environment. Confirm the device is using Apple sandbox
   before testing. Stop if prompted for a real charge. After deployment,
   confirm the stable traffic allocation, repeat the RevenueCat test and
   reopen Premium. Check an unlisted account before and after restore too.
4. Exercise annual and monthly pricing, ownership, cancellation, renewal,
   expiry, refund, billing retry, restore, account switching and reinstall.
   Verify the signed-in server snapshot and delivery of actual events. Keep
   public sales off, remove the tester settings before public release, and
   never carry the sandbox-only flag or tester IDs into the live rollout.
5. The billing candidate intentionally differs from the serving template.
   The generic rollout guard should reject that difference. Do not bypass
   it or route users to this tag. Production requires a separate reviewed
   rollout preserving the verified secret references, compatible clients,
   signed-in acceptance and a tested stable webhook for production events.
   Apple-to-RevenueCat notifications and RevenueCat-to-API webhooks are
   different connections.
