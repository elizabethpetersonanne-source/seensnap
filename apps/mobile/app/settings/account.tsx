import * as AppleAuthentication from "expo-apple-authentication";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { AppHeader } from "@/components/headers/app-header";
/**
 * Oct-18 UI/UX rebuild: Account sub-screen.
 * Spec image 4 (step 8). Signed-in-with, subscription, legal, delete.
 */
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { PremiumPaywallSheet } from "@/components/premium-paywall-sheet";
import { colors, fonts, radii, spacing } from "@/constants/theme";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useEntitlement } from "@/lib/entitlement";


type Me = {
  user_id: string;
  email: string | null;
  display_name: string;
  username: string;
};


export default function AccountSettingsScreen() {
  const { sessionToken, signOut } = useAuth();
  const entitlement = useEntitlement(sessionToken);
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [showPaywall, setShowPaywall] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string|null>(null);

  useEffect(() => {
    if (!sessionToken) return;
    let cancelled = false;
    apiRequest<Me>("/me", { token: sessionToken })
      .then((res) => { if (!cancelled) setMe(res); })
      .catch(() => {})
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [sessionToken]);

  async function handleDeleteAccount() {
    if (!sessionToken || deleting) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      const requirements = await apiRequest<{apple_reauthorization_required: boolean}>("/auth/deletion-requirements", { token: sessionToken });
      let appleCode: string | undefined;
      if (requirements.apple_reauthorization_required) {
        if (Platform.OS !== "ios") throw new Error("Please delete your Apple-linked account from SeenSnap on your iPhone or iPad, where you can confirm your Apple sign-in.");
        const credential = await AppleAuthentication.signInAsync({ requestedScopes: [] });
        if (!credential.authorizationCode) throw new Error("Apple confirmation did not finish. Please try again.");
        appleCode = credential.authorizationCode;
      }
      await apiRequest("/auth/me", { method: "DELETE", token: sessionToken,
        body: JSON.stringify({ apple_authorization_code: appleCode }), timeoutMs: 45000 });
      await signOut();
      router.replace("/sign-in");
    } catch (err) {
      if ((err as {code?: string}).code === "ERR_REQUEST_CANCELED") return;
      setDeleteError(err instanceof Error ? err.message : "Your account could not be deleted. Please try again.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <SafeAreaView style={styles.root}>
      <AppHeader variant="detail" leftKind="back" title="Account" ownsSafeArea={false} />

      {loading ? (
        <View style={styles.center}><ActivityIndicator color={colors.accent} /></View>
      ) : (
        <ScrollView contentContainerStyle={styles.body}>
          <Text style={styles.groupTitle}>Signed in</Text>
          <View style={styles.row}>
            <Ionicons name="mail-outline" size={18} color={colors.ink} />
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>{me?.display_name ?? ""}</Text>
              <Text style={styles.rowSub}>{me?.email ?? "—"}</Text>
            </View>
          </View>

          <Text style={styles.groupTitle}>Subscription</Text>
          <View style={styles.row}>
            <Ionicons name="trophy-outline" size={18} color={colors.accent} />
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>{!entitlement?.verified ? "Checking membership" : entitlement.is_lifetime ? "Lifetime Premium" : entitlement.tier === "premium" ? "SeenSnap Premium" : "Free Plan"}</Text>
              <Text style={styles.rowSub}>
                {!entitlement?.verified
                  ? "Open membership to check your current access."
                  : entitlement.is_lifetime
                  ? "Included for your existing-member account. No renewal or payment required."
                  : entitlement.is_beta
                  ? "Complimentary beta access. No paid subscription created."
                  : entitlement?.tier === "premium"
                  ? "Thanks for supporting SeenSnap."
                  : "Three successful Concierge searches each month. SceneDNA and personalized recommendations stay included."}
              </Text>
            </View>
            <Pressable accessibilityRole="button" style={[styles.upgradeBtn, { minHeight: 44, justifyContent: "center" }]} onPress={() => router.push("/settings/premium")}>
              <Text style={styles.upgradeLabel}>View membership</Text>
            </Pressable>
          </View>

          <Text style={styles.groupTitle}>Legal</Text>
          <Pressable style={styles.rowBtn} onPress={() => Linking.openURL(process.env.EXPO_PUBLIC_TERMS_URL || "https://seensnap.app/terms").catch(() => Alert.alert("Couldn’t open this page", "Please check your connection and try again."))}>
            <Ionicons name="document-text-outline" size={18} color={colors.ink} />
            <Text style={styles.rowBtnLabel}>Terms of Service</Text>
            <Ionicons name="open-outline" size={14} color={colors.muted2} />
          </Pressable>
          <Pressable style={styles.rowBtn} onPress={() => Linking.openURL(process.env.EXPO_PUBLIC_PRIVACY_URL || "https://seensnap.app/privacy").catch(() => Alert.alert("Couldn’t open this page", "Please check your connection and try again."))}>
            <Ionicons name="shield-outline" size={18} color={colors.ink} />
            <Text style={styles.rowBtnLabel}>Privacy Policy</Text>
            <Ionicons name="open-outline" size={14} color={colors.muted2} />
          </Pressable>

          <Pressable
            style={[styles.deleteBtn, deleting && { opacity: 0.5 }]}
            onPress={() => { setDeleteError(null); setConfirmDelete(true); }}
            disabled={deleting}
          >
            <Ionicons name="trash-outline" size={18} color={colors.danger} />
            <Text style={styles.deleteLabel}>{deleting ? "Deleting…" : "Delete Account"}</Text>
          </Pressable>
        </ScrollView>
      )}

      <ConfirmDialog visible={confirmDelete} title="Delete account?"
        message={`This permanently removes your profile, lists, ratings and activity. This cannot be undone. Deleting your account does not cancel an App Store subscription; manage any subscription in Apple Settings.${deleteError ? "\n\n"+deleteError : ""}`}
        confirmLabel="Delete my account" busy={deleting} onCancel={()=>setConfirmDelete(false)} onConfirm={()=>void handleDeleteAccount()} />
      <PremiumPaywallSheet
        visible={showPaywall}
        onClose={() => setShowPaywall(false)}
      />
    </SafeAreaView>
  );
}


const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "rgba(255,255,255,0.08)",
  },
  closeBtn: { width: 36, height: 36, alignItems: "center", justifyContent: "center" },
  headerTitle: { flex: 1, textAlign: "center", fontFamily: fonts.sansSemiBold, color: colors.ink, fontSize: 15 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  body: { padding: spacing.lg, gap: 8 },
  groupTitle: {
    fontFamily: fonts.monoSemiBold,
    color: colors.muted,
    fontSize: 11,
    letterSpacing: 1.1,
    marginTop: 12,
    marginBottom: 4,
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
  },
  rowBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
  },
  rowTitle: { fontFamily: fonts.sansSemiBold, color: colors.ink, fontSize: 14 },
  rowSub: { marginTop: 2, fontFamily: fonts.sans, color: colors.muted, fontSize: 12 },
  rowBtnLabel: { flex: 1, fontFamily: fonts.sans, color: colors.ink, fontSize: 14 },
  upgradeBtn: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: colors.accent,
  },
  upgradeLabel: { fontFamily: fonts.sansSemiBold, color: "#0b0f17", fontSize: 11, letterSpacing: 0.3 },
  deleteBtn: {
    marginTop: spacing.xl,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingVertical: 14,
    borderRadius: radii.md,
    backgroundColor: "rgba(224,112,112,0.1)",
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(224,112,112,0.4)",
  },
  deleteLabel: { fontFamily: fonts.sansSemiBold, color: colors.danger, fontSize: 14 },
});
