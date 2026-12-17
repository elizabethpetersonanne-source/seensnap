import * as AppleAuthentication from "expo-apple-authentication";
import { PropsWithChildren, useState } from "react";
import { ActivityIndicator, Linking, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { colors, fonts } from "@/constants/theme";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { isAgeEligible } from "@/lib/age-eligibility";

/** Before providers mount, so gated accounts do not load feeds or register push. */
export function AgeEligibilityBoundary({ children }: PropsWithChildren) {
  const { sessionToken, user } = useAuth();
  if (sessionToken && (!isAgeEligible(user) || (user?.account_status && user.account_status !== "active"))) return <AgeEligibilityGate key={user?.user_id ?? "pending"} />;
  return <>{children}</>;
}

export function AgeEligibilityGate() {
  const { sessionToken, user, confirmAge, signOut } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<"underage" | "delete" | null>(null);
  const restricted = user?.age_eligibility === "restricted";
  const accountRestricted = Boolean(user?.account_status && user.account_status !== "active");

  function showError(err: unknown) {
    const detail = err instanceof ApiError ? err.detail as {message?: string} | null : null;
    setError(detail?.message ?? "We couldn't finish that. Please check your connection and try again.");
  }
  async function attest(over18: boolean) {
    if (busy) return;
    setBusy(true); setError(null);
    try { await confirmAge(over18); setConfirmation(null); }
    catch (err) { showError(err); }
    finally { setBusy(false); }
  }
  async function leave() {
    if (busy) return;
    setBusy(true); setError(null);
    try { await signOut(); }
    catch (err) { showError(err); }
    finally { setBusy(false); }
  }
  async function deleteAccount() {
    if (busy || !sessionToken) return;
    setBusy(true); setError(null);
    try {
      const requirements = await apiRequest<{apple_reauthorization_required: boolean}>("/auth/deletion-requirements", { token: sessionToken });
      let appleCode: string | undefined;
      if (requirements.apple_reauthorization_required) {
        if (Platform.OS !== "ios") {
          setError("Please delete your Apple-linked account in SeenSnap on your iPhone or iPad, or contact support@seensnap.com for help.");
          return;
        }
        const credential = await AppleAuthentication.signInAsync({ requestedScopes: [] });
        if (!credential.authorizationCode) throw new Error("Apple confirmation did not finish.");
        appleCode = credential.authorizationCode;
      }
      await apiRequest("/auth/me", { method: "DELETE", token: sessionToken,
        body: JSON.stringify({ apple_authorization_code: appleCode }), timeoutMs: 45000 });
      await signOut();
    } catch (err) {
      if ((err as {code?: string})?.code !== "ERR_REQUEST_CANCELED") showError(err);
    } finally { setBusy(false); setConfirmation(null); }
  }
  function open(url: string) {
    void Linking.openURL(url).catch(() => setError("Couldn't open this link. Please contact support@seensnap.com."));
  }

  return <SafeAreaView style={styles.root}>
    <ScrollView contentContainerStyle={styles.scroll}>
      <View style={styles.panel}>
        <Text style={styles.brand}>SEENSNAP</Text>
        <Text accessibilityRole="header" style={styles.title}>{accountRestricted ? "Account unavailable" : restricted ? "SeenSnap is for adults" : "Before you continue"}</Text>
        <Text style={styles.body}>{accountRestricted ? "Your account is unavailable. Contact support@seensnap.com for help. You can still sign out or delete your account." : restricted
          ? "You told us you're under 18. You can't use SeenSnap yet. You can delete your account below. If you made a mistake, contact our support team."
          : "SeenSnap is available to people aged 18 and over. Please confirm your age to continue. We save your confirmation, not your date of birth."}</Text>
        {!restricted && !accountRestricted && <>
          <Pressable accessibilityRole="button" disabled={busy} onPress={() => void attest(true)} style={[styles.button, styles.primary]}>
            <Text style={styles.primaryText}>I am 18 or older</Text>
          </Pressable>
          <Pressable accessibilityRole="button" disabled={busy} onPress={() => setConfirmation("underage")} style={styles.button}>
            <Text style={styles.body}>I am under 18</Text>
          </Pressable>
        </>}
        {busy && <ActivityIndicator accessibilityLabel="Saving" color={colors.accent} />}
        {error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
        <Pressable accessibilityRole="button" disabled={busy} onPress={() => void leave()} style={styles.button}><Text style={styles.body}>Sign out</Text></Pressable>
        <Pressable accessibilityRole="button" disabled={busy} onPress={() => setConfirmation("delete")} style={styles.button}><Text style={styles.body}>Delete my account</Text></Pressable>
        <View style={styles.links}>
          <Pressable accessibilityRole="link" style={styles.link} onPress={() => open(process.env.EXPO_PUBLIC_TERMS_URL || "https://seensnap.app/terms")}><Text style={styles.linkText}>Terms</Text></Pressable>
          <Pressable accessibilityRole="link" style={styles.link} onPress={() => open(process.env.EXPO_PUBLIC_PRIVACY_URL || "https://seensnap.app/privacy")}><Text style={styles.linkText}>Privacy</Text></Pressable>
          <Pressable accessibilityRole="link" style={styles.link} onPress={() => open("mailto:support@seensnap.com")}><Text style={styles.linkText}>Contact support</Text></Pressable>
        </View>
      </View>
    </ScrollView>
    <ConfirmDialog visible={confirmation !== null} busy={busy} onCancel={() => setConfirmation(null)}
      title={confirmation === "delete" ? "Delete your account?" : "Confirm you're under 18?"}
      message={confirmation === "delete" ? "This permanently deletes your SeenSnap account and its ratings, rankings and lists. Any Apple subscription must also be cancelled in your Apple account settings." : "You won't be able to use SeenSnap. You can still contact support, sign out or delete your account."}
      confirmLabel={confirmation === "delete" ? "Delete account permanently" : "Confirm I am under 18"}
      onConfirm={() => void (confirmation === "delete" ? deleteAccount() : attest(false))} />
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  scroll: { flexGrow: 1, justifyContent: "center", alignItems: "center", padding: 24 },
  panel: { width: "100%", maxWidth: 520, gap: 16 },
  brand: { color: colors.accent, fontFamily: fonts.sansBold, fontSize: 18, letterSpacing: 3 },
  title: { color: colors.ink, fontFamily: fonts.sansBold, fontSize: 30 },
  body: { color: colors.ink, fontFamily: fonts.sans, fontSize: 17, lineHeight: 25 },
  button: { minHeight: 48, padding: 12, justifyContent: "center", alignItems: "center", borderRadius: 8, borderWidth: 1, borderColor: colors.border },
  primary: { backgroundColor: colors.accent },
  primaryText: { color: colors.background, fontFamily: fonts.sansBold, fontSize: 17 },
  error: { color: colors.danger, fontFamily: fonts.sans, fontSize: 16 },
  links: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 8 },
  link: { minHeight: 44, paddingHorizontal: 8, justifyContent: "center" },
  linkText: { color: colors.muted, textDecorationLine: "underline", fontSize: 15 },
});
