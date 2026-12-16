import { Ionicons } from "@expo/vector-icons";
import { useRef, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { colors } from "@/constants/theme";
import { apiRequest } from "@/lib/api";

export function ProfileSafetyMenu({ userId, token, onBlocked }: {
  userId: string; token: string; onBlocked: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [confirmBlock, setConfirmBlock] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const lock = useRef(false);
  const scope = `${token}|${userId}`;
  const scopeRef = useRef(scope);
  scopeRef.current = scope;
  async function act(reason?: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setMessage(null);
    try {
      if (reason) {
        await apiRequest("/social/reports", { method: "POST", token,
          body: JSON.stringify({ reported_user_id: userId, reason }) });
        if (scopeRef.current === scope) setMessage("Report received. Our team will review it. For urgent concerns, contact support@seensnap.com.");
      } else {
        await apiRequest(`/social/users/${userId}/block`, { method: "PUT", token });
        if (scopeRef.current === scope) { setOpen(false); onBlocked(); }
      }
    } catch {
      if (scopeRef.current === scope) setMessage("Couldn't confirm this action. Please try again or contact support@seensnap.com.");
    } finally { lock.current = false; setBusy(false); }
  }
  const button = { minHeight: 44, justifyContent: "center" as const, paddingVertical: 8 };
  return <>
    <Pressable accessibilityRole="button" accessibilityLabel="Report or block this profile"
      style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}
      onPress={() => { setMessage(null); setConfirmBlock(false); setOpen(true); }}>
      <Ionicons name="ellipsis-horizontal" size={22} color={colors.ink} />
    </Pressable>
    <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
      <View style={{ flex: 1, justifyContent: "center", padding: 24, backgroundColor: "rgba(0,0,0,0.8)" }}>
        <View accessibilityViewIsModal style={{ backgroundColor: colors.surface, borderRadius: 16, padding: 24, maxHeight: "85%", width: "100%", maxWidth: 480, alignSelf: "center" }}>
          <ScrollView>
            <Text style={{ color: colors.ink, fontSize: 21, marginBottom: 12 }}>Profile safety</Text>
            <Text style={{ color: colors.muted, fontSize: 16 }}>Choose a reason to report this profile:</Text>
            {[["inappropriate", "Sexual or violent content"], ["hate", "Hateful content"], ["harassment", "Harassment"], ["impersonation", "Impersonation"], ["spam", "Spam"]].map(([reason, label]) =>
              <Pressable key={reason} accessibilityRole="button" disabled={busy} style={button} onPress={() => void act(reason)}><Text style={{ color: colors.ink, fontSize: 16 }}>Report: {label}</Text></Pressable>)}
            {confirmBlock ? <>
              <Text style={{ color: colors.muted, fontSize: 16 }}>Blocking hides their profile and posts and prevents direct messages. They will not be notified.</Text>
              <Pressable accessibilityRole="button" disabled={busy} style={button} onPress={() => void act()}><Text style={{ color: colors.accent, fontSize: 16 }}>Confirm block</Text></Pressable>
            </> : <Pressable accessibilityRole="button" disabled={busy} style={button} onPress={() => setConfirmBlock(true)}><Text style={{ color: colors.accent, fontSize: 16 }}>Block this person</Text></Pressable>}
            {message ? <Text accessibilityRole="alert" style={{ color: colors.ink, fontSize: 16 }}>{message}</Text> : null}
            <Pressable accessibilityRole="button" style={button} onPress={() => setOpen(false)}><Text style={{ color: colors.muted, fontSize: 16 }}>Close</Text></Pressable>
          </ScrollView>
        </View>
      </View>
    </Modal>
  </>;
}
