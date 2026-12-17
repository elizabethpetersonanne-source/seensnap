/** Explain real access. Purchases are not offered until billing is available. */
import { router } from "expo-router";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { colors, fonts } from "@/constants/theme";
import { useAuth } from "@/lib/auth";
import { useEntitlement } from "@/lib/entitlement";

export function PremiumPaywallSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const { sessionToken } = useAuth();
  const membership = useEntitlement(sessionToken);
  return <Modal visible={visible} animationType="slide" presentationStyle="pageSheet" onRequestClose={onClose}>
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.background }}>
      <ScrollView contentContainerStyle={{ padding: 24, gap: 20, maxWidth: 640, width: "100%", alignSelf: "center" }}>
        <Text style={{ color: colors.accent, fontFamily: fonts.serifBold, fontSize: 28 }}>SeenSnap Premium</Text>
        <Text style={{ color: colors.ink, fontFamily: fonts.sans, fontSize: 16, lineHeight: 24 }}>
          {membership?.is_lifetime ? "Your account includes Lifetime Premium. No purchase or cancellation is needed." : membership?.is_beta ? "Your complimentary beta Premium access is active. No purchase is needed." : membership?.verified && membership.tier === "premium" ? "Your Premium membership is active." : "Free includes three successful Concierge searches each month. Failed searches and empty results don't count."}
        </Text>
        <Text style={{ color: colors.muted, fontSize: 16, lineHeight: 24 }}>Premium includes unlimited personal-use SeenSnap Concierge searches and follow-up refinements. Personalized Swipe, For You, SceneDNA, lists, ratings, Social and Watch Teams stay included on Free.</Text>
        <Pressable accessibilityRole="button" onPress={() => { onClose(); router.push("/settings/premium"); }} style={{ minHeight: 48, backgroundColor: colors.accent, borderRadius: 12, padding: 16 }}>
          <Text style={{ color: colors.background, fontFamily: fonts.sansSemiBold }}>View membership and benefits</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={onClose} style={{ minHeight: 48, justifyContent: "center", alignItems: "center" }}><Text style={{ color: colors.ink, fontSize: 16 }}>Close</Text></Pressable>
      </ScrollView>
    </SafeAreaView>
  </Modal>;
}
