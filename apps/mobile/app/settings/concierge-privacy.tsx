import { SafeAreaView } from "react-native-safe-area-context";
import { AppHeader } from "@/components/headers/app-header";
import { ConciergePrivacyPanel } from "@/components/concierge-consent";
import { useAuth } from "@/lib/auth";
import { colors } from "@/constants/theme";
export default function ConciergePrivacyScreen() {
  const { sessionToken } = useAuth();
  return <SafeAreaView style={{ flex: 1, backgroundColor: colors.background }}>
    <AppHeader variant="detail" leftKind="back" title="Concierge Privacy" ownsSafeArea={false} />
    <ConciergePrivacyPanel token={sessionToken} />
  </SafeAreaView>;
}
