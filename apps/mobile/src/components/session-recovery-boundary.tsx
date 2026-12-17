import { PropsWithChildren, useState } from "react";
import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { colors, fonts } from "@/constants/theme";
import { useAuth } from "@/lib/auth";

/** Do not mount age/feature providers using an unverified cached identity. */
export function SessionRecoveryBoundary({ children }: PropsWithChildren) {
  const { sessionRecovery, retrySession, signOut } = useAuth();
  const [error, setError] = useState<string | null>(null);
  if (!sessionRecovery) return <>{children}</>;
  if (sessionRecovery === "checking") {
    return <View style={styles.root}><ActivityIndicator accessibilityLabel="Restoring your session" color={colors.accent} /></View>;
  }
  const retry = async () => {
    setError(null);
    try { await retrySession(); }
    catch { setError("We couldn't reconnect. Please try again."); }
  };
  const leave = async () => {
    setError(null);
    try { await signOut(); }
    catch { setError("We couldn't finish signing out. Please try again."); }
  };
  return <SafeAreaView style={styles.root}>
    <View style={styles.panel}>
      <Text accessibilityRole="header" style={styles.title}>Let's reconnect</Text>
      <Text accessibilityRole="alert" style={styles.body}>We couldn't verify your saved session. Check your connection and try again.</Text>
      <Pressable accessibilityRole="button" onPress={() => void retry()} style={[styles.button, styles.primary]}>
        <Text style={styles.primaryText}>Retry connection</Text>
      </Pressable>
      <Pressable accessibilityRole="button" onPress={() => void leave()} style={styles.button}>
        <Text style={styles.body}>Sign out</Text>
      </Pressable>
      <Pressable accessibilityRole="link" onPress={() => void Linking.openURL("mailto:support@seensnap.com").catch(() => setError("Contact support@seensnap.com for help."))} style={styles.button}>
        <Text style={styles.body}>Contact support</Text>
      </Pressable>
      {error && <Text accessibilityRole="alert" style={styles.body}>{error}</Text>}
    </View>
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background, alignItems: "center", justifyContent: "center", padding: 24 },
  panel: { width: "100%", maxWidth: 520, gap: 18 },
  title: { color: colors.ink, fontFamily: fonts.sansBold, fontSize: 28, textAlign: "center" },
  body: { color: colors.ink, fontFamily: fonts.sans, fontSize: 17, lineHeight: 25, textAlign: "center" },
  button: { minHeight: 48, padding: 12, justifyContent: "center", alignItems: "center", borderRadius: 8 },
  primary: { backgroundColor: colors.accent },
  primaryText: { color: colors.background, fontFamily: fonts.sansBold, fontSize: 17 },
});
