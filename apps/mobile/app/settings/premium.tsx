import { useCallback, useRef, useState } from "react";
import { useFocusEffect } from "expo-router";
import { ActivityIndicator, AppState, Linking, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { AppHeader } from "@/components/headers/app-header";
import { colors, fonts } from "@/constants/theme";
import { useAuth } from "@/lib/auth";
import { apiRequest } from "@/lib/api";
import { fetchEntitlement, type EntitlementResponse } from "@/lib/entitlement";
import { membershipChanged } from "@/lib/membership-events";
import { nativePurchasesAvailable, storePackages, buyPackage, restoreStorePurchases, hasPendingPurchase, pendingPurchaseReason, clearPendingPurchase, type StorePackage } from "@/lib/purchases";

type BillingConfig = { available: boolean; purchases_enabled: boolean; purchase_allowed: boolean; product_ids: string[]; sandbox_tester: boolean };
export default function PremiumSettings() {
  const { sessionToken, user } = useAuth();
  const [membership, setMembership] = useState<EntitlementResponse | null>(null);
  const [billing, setBilling] = useState<BillingConfig | null>(null);
  const [packages, setPackages] = useState<StorePackage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [verificationPending, setVerificationPending] = useState(false);
  const operation = useRef(false);
  const reads = useRef(0);
  const currentAccount = useRef(sessionToken);
  currentAccount.current = sessionToken;
  useFocusEffect(useCallback(() => {
    let active = true;
    setMembership(null); setBilling(null); setPackages([]); setError(null); setNotice(null); setBusy(operation.current); setVerificationPending(false);
    async function load() {
      const generation = ++reads.current;
      const valid = () => active && currentAccount.current === sessionToken && reads.current === generation;
      if (!sessionToken || !user) return;
      try {
        const ent = await fetchEntitlement(sessionToken);
        if (!valid()) return;
        setMembership(ent);
        // Old web deployments still work before the billing API is deployed.
        if (!nativePurchasesAvailable) return;
        const pending = await hasPendingPurchase(user.user_id);
        if (!valid()) return;
        setVerificationPending(pending);
        const config = await apiRequest<BillingConfig>("/billing/config", { token: sessionToken });
        if (!valid()) return;
        setBilling(config);
        if (config.available && (ent.sources.includes("purchase") || pending)) {
          const fresh = await apiRequest<EntitlementResponse>("/billing/sync", { method: "POST", token: sessionToken, timeoutMs: 20000 });
          if (!valid()) return;
          setMembership(fresh); membershipChanged();
          if (fresh.sources.includes("purchase")) {
            await clearPendingPurchase(user.user_id);
            if (!valid()) return;
            setVerificationPending(false);
          } else if (pending) {
            setNotice("Verification is still pending. Use Restore purchases to check again; don't purchase again.");
          }
          config.purchase_allowed = config.purchases_enabled && fresh.tier === "free";
          setBilling({ ...config });
        }
        if (config.purchase_allowed) {
          const options = await storePackages(user.user_id, config.product_ids);
          if (valid()) setPackages(options);
        }
      } catch { if (valid()) setError("Couldn't refresh membership or purchase options. Please retry."); }
    }
    void load();
    const subscription = AppState.addEventListener("change", state => { if (state === "active" && !operation.current) void load(); });
    return () => { active = false; subscription.remove(); };
  }, [sessionToken, user?.user_id, reload]));

  async function transact(pack?: StorePackage) {
    if (!sessionToken || !user || operation.current || !billing?.available) return;
    if (pack && (!billing.purchases_enabled || !billing.purchase_allowed || verificationPending || membership?.tier !== "free")) return;
    reads.current++;
    operation.current = true; setBusy(true); setError(null); setNotice(null);
    const token = sessionToken;
    const valid = () => currentAccount.current === token;
    try {
      let restored: { hasActiveSubscriptions: boolean } | undefined;
      if (pack) {
        await buyPackage(user.user_id, pack);
        if (valid()) setVerificationPending(true);
      }
      else restored = await restoreStorePurchases(user.user_id);
      if (!valid()) return;
      const verified = await apiRequest<EntitlementResponse>("/billing/sync", { method: "POST", token, timeoutMs: 20000 });
      if (!valid()) return;
      setMembership(verified); membershipChanged();
      if (verified.sources.includes("purchase")) {
        await clearPendingPurchase(user.user_id);
        if (!valid()) return;
        setVerificationPending(false);
      } else if (!pack && restored?.hasActiveSubscriptions === false && verified.verified && verified.tier === "free"
        && await pendingPurchaseReason(user.user_id) !== "approval") {
        // An explicit restore confirmed no active store subscription and the
        // backend independently confirmed Free. A pre-payment network failure
        // must not permanently prevent retry. Deferred approval stays pending.
        if (!valid()) return;
        await clearPendingPurchase(user.user_id);
        if (!valid()) return;
        setVerificationPending(false);
      }
      setBilling(value => value ? { ...value, purchase_allowed: value.purchases_enabled && verified.tier === "free" } : value);
      const pendingReason = await pendingPurchaseReason(user.user_id);
      if (!valid()) return;
      setNotice(verified.sources.includes("purchase") ? "Your App Store subscription is verified." : pack
        ? "Apple has finished the purchase step. Verification is still pending. Use Restore purchases to check again; don't purchase again."
        : pendingReason === "approval" ? "Your purchase is still awaiting approval. Follow Apple's payment instructions, then restore again."
        : restored?.hasActiveSubscriptions ? "Apple reports an active subscription, but it could not be verified for this SeenSnap account. Sign in to the SeenSnap account used for the purchase or contact support."
        : "No active App Store subscription was found for this account.");
    } catch (err) {
      if (!valid()) return;
      const purchaseError = err as { userCancelled?: boolean; code?: string };
      let pending = verificationPending;
      if (pack) {
        pending = await hasPendingPurchase(user.user_id).catch(() => true);
        if (!valid()) return;
        setVerificationPending(pending);
      }
      const cancelled = purchaseError.userCancelled || String(purchaseError.code) === "1";
      if (!cancelled) setError(purchaseError.code === "20"
        ? "Your purchase is awaiting approval. Premium will update after Apple confirms it."
        : pack && !pending ? "Apple couldn't complete this purchase. Please check your App Store account and try again."
        : "We couldn't verify the purchase or restore. If Apple confirmed payment, use Restore purchases to check again before trying another purchase.");
    } finally {
      operation.current = false;
      setBusy(false);
    }
  }
  const purchased = membership?.sources.includes("purchase");
  const text = { color: colors.ink, fontFamily: fonts.sans, fontSize: 16, lineHeight: 24 };
  const link = (label: string, url: string) => <Pressable key={label} accessibilityRole="link" style={{ minHeight: 48, justifyContent: "center" }} onPress={() => void Linking.openURL(url).catch(() => setError("Couldn't open that page. Please try again."))}><Text style={{ ...text, color: colors.accent }}>{label}</Text></Pressable>;
  return <SafeAreaView style={{ flex: 1, backgroundColor: colors.background }}>
    <AppHeader variant="detail" leftKind="back" title="SeenSnap Premium" ownsSafeArea={false} />
    <ScrollView contentContainerStyle={{ width: "100%", maxWidth: 640, alignSelf: "center", padding: 24, gap: 20, paddingBottom: 48 }}>
      {!membership && !error ? <ActivityIndicator color={colors.accent} /> : null}
      {error ? <View><Text accessibilityRole="alert" style={text}>{error}</Text><Pressable accessibilityRole="button" disabled={busy} onPress={() => setReload(n => n + 1)} style={{ minHeight: 48, justifyContent: "center" }}><Text style={{ ...text, color: colors.accent }}>Retry membership</Text></Pressable></View> : null}
      {notice ? <Text accessibilityRole="alert" style={text}>{notice}</Text> : null}
      {membership ? <>
        <Text style={{ ...text, fontFamily: fonts.serifBold, fontSize: 28, lineHeight: 34 }}>{membership.is_lifetime ? "Lifetime Premium" : membership.tier === "premium" ? "Premium is active" : "Your membership"}</Text>
        <Text style={text}>{membership.is_lifetime ? "Lifetime Premium is included for your existing-member account. Thank you for helping shape SeenSnap. No payment, renewal or cancellation is required." : membership.is_beta ? "Your complimentary beta Premium access is active. This does not create a paid subscription." : membership.tier === "premium" ? "Your Premium access is confirmed." : "Free includes three successful Concierge searches each calendar month. Failed searches and searches with no results don't use your allowance."}</Text>
        <Text style={{ ...text, color: colors.accent }}>With SeenSnap Premium</Text>
        <Text style={text}>Unlimited personal-use SeenSnap Concierge searches and follow-up refinements. Find something for your mood, explore an idea, and keep refining.</Text>
        <Text style={text}>Personalized Swipe and For You, SceneDNA matching, ratings and rankings, lists, Social and Watch Teams are included on Free too. Your recommendations are just as personalized on either plan.</Text>
        {billing?.purchases_enabled && billing.purchase_allowed && membership.tier === "free" ? <View style={{ gap: 16 }}>
          {packages.length === 0 ? <Text style={text}>Subscription options are temporarily unavailable. Please retry.</Text> : packages.map(pack => <Pressable key={pack.identifier} accessibilityRole="button" disabled={busy || verificationPending} onPress={() => void transact(pack)} style={{ minHeight: 64, padding: 16, borderRadius: 12, backgroundColor: colors.accent, opacity: busy || verificationPending ? 0.6 : 1 }}>
            <Text style={{ ...text, color: colors.background, fontFamily: fonts.sansSemiBold }}>{pack.product.subscriptionPeriod === "P1Y" ? "Annual" : "Monthly"} Premium</Text>
            {pack.product.subscriptionPeriod === "P1Y" ? <Text style={{ ...text, color: colors.background }}>Recommended</Text> : null}
            <Text style={{ ...text, color: colors.background }}>{pack.product.priceString} billed {pack.product.subscriptionPeriod === "P1Y" ? "annually" : "monthly"}</Text>
          </Pressable>)}
          <Text style={text}>Both plans include the same Premium benefits. The annual price is charged upfront for a full year. Payment is charged to your Apple Account when you confirm; there is no automatic free-trial conversion. Subscriptions renew automatically unless canceled at least 24 hours before the current period ends. Manage or cancel in Apple Settings. After cancellation, access continues through the paid period.</Text>
          {billing.sandbox_tester ? <Text style={text}>This account is configured for billing tests. TestFlight purchases use Apple's sandbox.</Text> : null}
        </View> : null}
        {nativePurchasesAvailable && billing?.available ? <Pressable accessibilityRole="button" disabled={busy} onPress={() => void transact()} style={{ minHeight: 48, justifyContent: "center" }}><Text style={{ ...text, color: colors.accent }}>{busy ? "Checking with Apple…" : "Restore purchases"}</Text></Pressable> : null}
        <Text style={{ ...text, fontFamily: fonts.sansSemiBold }}>Membership management</Text>
        <Text style={text}>{membership.expires_at ? `Access through ${new Date(membership.expires_at).toLocaleDateString()}.` : membership.tier === "premium" ? "No scheduled expiry." : "No active Premium subscription."}</Text>
        {membership.is_lifetime ? <Text style={text}>Your lifetime benefit is attached to this SeenSnap account. A separate App Store subscription, if any, must be managed with Apple.</Text> : null}
        {link("Manage App Store subscription", "https://apps.apple.com/account/subscriptions")}
        {!purchased && !membership.is_lifetime && !membership.is_beta && !billing?.available ? <Text style={text}>Paid upgrades are not available in this build.</Text> : null}
        {link("Subscription Terms", process.env.EXPO_PUBLIC_SUBSCRIPTION_TERMS_URL || "https://seensnap.app/subscription-terms/")}
        {link("Terms of Service", process.env.EXPO_PUBLIC_TERMS_URL || "https://seensnap.app/terms")}
        {link("Privacy Policy", process.env.EXPO_PUBLIC_PRIVACY_URL || "https://seensnap.app/privacy")}
        {link("Contact support", "mailto:support@seensnap.com")}
        {process.env.EXPO_PUBLIC_API_BASE_URL === "https://billing-sandbox---seensnap-api-staging-7znwtd6zta-uc.a.run.app/api/v1"
          && membership.tier === "free" && billing?.available && !billing.sandbox_tester && !billing.purchases_enabled && user?.user_id
          ? <View style={{ gap: 4 }}>
            <Text style={text}>Billing test account ID</Text>
            <Text selectable style={text}>{user.user_id}</Text>
          </View> : null}
      </> : null}
    </ScrollView>
  </SafeAreaView>;
}
