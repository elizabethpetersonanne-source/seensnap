import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { apiRequest } from "@/lib/api";
import { colors, fonts, radii, spacing } from "@/constants/theme";

type Consent = {
  granted: boolean; policy_version: string; provider_name: string; disclosure: string; available: boolean;
};
const ENDPOINT = "/me/concierge/consent";

export function ConciergePrivacyPanel({ token, onDone }: { token: string | null; onDone?: (allowed: boolean) => void }) {
  const [state, setState] = useState<Consent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  const load = useCallback(async () => {
    const version = ++generation.current;
    setState(null); setError(null); setBusy(true);
    try {
      if (!token) return;
      const next = await apiRequest<Consent>(ENDPOINT, { token });
      if (generation.current === version) setState(next);
    } catch {
      if (generation.current === version) setError("We couldn't load Concierge privacy information. Retry before allowing access.");
    } finally { if (generation.current === version) setBusy(false); }
  }, [token]);
  useEffect(() => { void load(); return () => { generation.current++; }; }, [load]);
  async function choose(granted: boolean) {
    if (!state || !token || busy) return;
    const version = generation.current;
    setBusy(true); setError(null);
    try {
      const next = await apiRequest<Consent>(ENDPOINT, { token, method: "PUT", body: JSON.stringify({ granted, policy_version: state.policy_version }) });
      if (generation.current !== version) return;
      setState(next); onDone?.(granted);
    } catch {
      if (generation.current === version) setError("Your choice couldn't be saved. Your last confirmed setting still applies. Please retry.");
    } finally { if (generation.current === version) setBusy(false); }
  }
  return <ScrollView contentContainerStyle={styles.body}>
    <Text accessibilityRole="header" style={styles.title}>Your choice, your taste</Text>
    <Text style={styles.bodyText}>SeenSnap Concierge uses an external AI service to understand your request.</Text>
    {busy ? <ActivityIndicator accessibilityLabel="Loading privacy settings" color={colors.accent} /> : null}
    {state ? <>
      <Text style={styles.label}>{state.provider_name}</Text>
      <Text style={styles.bodyText}>{state.disclosure}</Text>
      <Text style={styles.bodyText}>Current setting: {state.granted ? "Allowed" : "Not allowed"}</Text>
      {!state.available ? <Text style={styles.bodyText}>Concierge is temporarily unavailable while its privacy information is updated.</Text> : null}
      <Pressable accessibilityRole="button" disabled={busy || !state.available} onPress={() => void choose(true)} style={[styles.button, styles.allow]}>
        <Text style={styles.allowText}>{state.granted ? "Keep allowing Concierge" : "Allow and continue"}</Text>
      </Pressable>
      <Pressable accessibilityRole="button" disabled={busy} onPress={() => void choose(false)} style={styles.button}>
        <Text style={styles.buttonText}>{state.granted ? "Withdraw permission" : "Don't allow"}</Text>
      </Pressable>
    </> : !busy ? <Pressable accessibilityRole="button" style={styles.button} onPress={() => void load()}><Text style={styles.buttonText}>Retry</Text></Pressable> : null}
    {error ? <Text accessibilityRole="alert" style={styles.bodyText}>{error}</Text> : null}
    <Pressable accessibilityRole="link" style={styles.button} onPress={() => void Linking.openURL("https://seensnap.app/privacy/").catch(() => setError("Couldn't open the Privacy Policy. Please try again."))}>
      <Text style={styles.buttonText}>Read our Privacy Policy</Text>
    </Pressable>
  </ScrollView>;
}

/** Checks server permission for each new action, including stored-request resume. */
export function useConciergeConsent(token: string | null) {
  const [visible, setVisible] = useState(false);
  const waiting = useRef<((allowed: boolean) => void) | null>(null);
  const tokenRef = useRef(token); tokenRef.current = token;
  useEffect(() => {
    waiting.current?.(false); waiting.current = null; setVisible(false);
    return () => { waiting.current?.(false); waiting.current = null; };
  }, [token]);
  const requestPermission = useCallback(async () => {
    if (!token) return false;
    if (waiting.current) return false;
    const state = await apiRequest<Consent>(ENDPOINT, { token });
    if (tokenRef.current !== token) return false;
    if (state.granted && state.available) return true;
    return new Promise<boolean>((resolve) => { waiting.current = resolve; setVisible(true); });
  }, [token]);
  function finish(allowed: boolean) {
    waiting.current?.(allowed); waiting.current = null; setVisible(false);
  }
  return { requestPermission, dialog: <Modal visible={visible} animationType="slide" onRequestClose={() => finish(false)} presentationStyle="pageSheet">
    <SafeAreaView style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="Close Concierge privacy" style={styles.button} onPress={() => finish(false)}><Text style={styles.buttonText}>Close</Text></Pressable>
      {visible ? <ConciergePrivacyPanel token={token} onDone={finish} /> : null}
    </SafeAreaView>
  </Modal> };
}
const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  body: { padding: spacing.lg, gap: spacing.md, width: "100%", maxWidth: 680, alignSelf: "center" },
  title: { color: colors.ink, fontFamily: fonts.sansSemiBold, fontSize: 26 },
  label: { color: colors.accent, fontFamily: fonts.sansSemiBold, fontSize: 17 },
  bodyText: { color: colors.ink, fontFamily: fonts.sans, fontSize: 16, lineHeight: 24 },
  button: { minHeight: 48, padding: spacing.md, justifyContent: "center", alignItems: "center", borderRadius: radii.md },
  allow: { backgroundColor: colors.accent },
  allowText: { color: colors.background, fontFamily: fonts.sansSemiBold, fontSize: 16 },
  buttonText: { color: colors.accent, fontFamily: fonts.sansSemiBold, fontSize: 16 },
});
