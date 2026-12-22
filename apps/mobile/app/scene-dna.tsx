import { AppHeader } from "@/components/headers/app-header";
/**
 * Core SceneDNA is included on every plan. Show the actual identity,
 * signals and recent activity returned by GET /me/scene-dna. Future
 * advanced Premium insights are not advertised or represented as locks.
 */
import { Ionicons } from "@expo/vector-icons";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { colors, fonts, radii, spacing } from "@/constants/theme";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";


type SceneDnaIdentity = {
  archetype: string;
  one_line: string;
  confidence_tier: string;
  based_on_summary: string;
  hero_backdrops: string[];
};
type SceneDnaSignal = {
  label: string;
  confidence_tier: string;
  evidence_count: number;
  contributing_titles: Array<{ title_id: string; title_name: string; poster_url?: string | null }>;
};
type SceneDnaMovement = {
  direction: string;
  label: string;
  sample_size: number;
  detail: string;
};
type SceneDnaColdStart = {
  saves_current: number;
  saves_target: number;
  ratings_current: number;
  ratings_target: number;
  swipes_current: number;
  swipes_target: number;
  next_action_hint: string;
};
type SceneDnaResponse = {
  identity: SceneDnaIdentity | null;
  signals: SceneDnaSignal[];
  movement: SceneDnaMovement[];
  has_signal: boolean;
  cold_start: SceneDnaColdStart | null;
};


type TabKey = "overview" | "signals" | "recent_changes";

const TABS: { key: TabKey; label: string }[] = [
  { key: "overview", label: "OVERVIEW" },
  { key: "signals", label: "SIGNALS" },
  { key: "recent_changes", label: "RECENT CHANGES" },
];


export default function SceneDnaScreen() {
  const { sessionToken } = useAuth();

  const [snapshot, setSnapshot] = useState<{ token: string; data: SceneDnaResponse } | null>(null);
  // A different account must never render the previous account's snapshot,
  // including the render before the focus effect has cleaned up its request.
  const data = snapshot?.token === sessionToken ? snapshot.data : null;
  const [loading, setLoading] = useState(true);
  const [error,setError]=useState<string|null>(null);
  const [retry,setRetry]=useState(0);
  const [tab, setTab] = useState<TabKey>("overview");

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      if (!sessionToken) {
        setSnapshot(null); setLoading(false); setError(null);
        return;
      }
      setSnapshot(previous => previous?.token === sessionToken ? previous : null);
      setLoading(true); setError(null);
      apiRequest<SceneDnaResponse>("/me/scene-dna", { token: sessionToken })
        .then((res) => { if (!cancelled) setSnapshot({ token: sessionToken, data: res }); })
        .catch(() => { if (!cancelled) setError("Couldn’t load your SceneDNA. Your taste history is still saved."); })
        .finally(() => { if (!cancelled) setLoading(false); });
      return () => { cancelled = true; };
    }, [sessionToken,retry]),
  );

  return (
    <SafeAreaView style={styles.root}>
      <AppHeader variant="detail" leftKind="back" title="SceneDNA" ownsSafeArea={false} />

      <View style={styles.tabsRow}>
        {TABS.map((t) => {
          const active = tab === t.key;
          return (
            <Pressable
              key={t.key}
              accessibilityRole="tab" accessibilityLabel={t.label} accessibilityState={{selected:active}}
              onPress={() => setTab(t.key)}
              style={styles.tabBtn}
            >
              <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>
                {t.label}
              </Text>
              {active ? <View style={styles.tabUnderline} /> : null}
            </Pressable>
          );
        })}
      </View>

      {error ? <View style={styles.center}><Text style={styles.empty}>{error}</Text><Pressable accessibilityRole="button" onPress={()=>setRetry(n=>n+1)} style={{minHeight:44,padding:12}}><Text style={{color:colors.accent}}>Retry SceneDNA</Text></Pressable></View> : loading && !data ? (
        <View style={styles.center}>
          <ActivityIndicator color={colors.accent} />
        </View>
      ) : !data || !data.has_signal ? (
        <ColdStartView coldStart={data?.cold_start ?? null} />
      ) : (
        <ScrollView contentContainerStyle={styles.body}>
          {tab === "overview" ? (
            <OverviewTab data={data} />
          ) : tab === "signals" ? (
            <SignalsTab data={data} />
          ) : (
            <RecentChangesTab data={data} />
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}


function OverviewTab({ data }: { data: SceneDnaResponse }) {
  return (
    <>
      {data.identity ? (
        <View style={styles.identityHero}>
          <Text style={styles.strongSignalPill}>● {data.identity.confidence_tier.toUpperCase()} SIGNAL</Text>
          <Text style={styles.identityHeadline}>Your taste, decoded.</Text>
          <Text style={styles.identityBody}>{data.identity.one_line}</Text>
          <Text style={styles.identitySub}>{data.identity.based_on_summary}</Text>
        </View>
      ) : null}

      {data.signals.length > 0 ? (
        <>
          <Text style={styles.sectionLabel}>YOUR PERSONALITY SIGNALS</Text>
          <View style={styles.signalGrid}>
            {data.signals.slice(0, 3).map((signal, idx) => {
              const matchPercent = signalEvidenceLabel(signal);
              const image = signal.contributing_titles[0]?.poster_url ?? null;
              return (
                <View key={`${signal.label}-${idx}`} style={styles.signalCard}>
                  {image ? (
                    <Image source={{ uri: image }} style={StyleSheet.absoluteFillObject} resizeMode="cover" />
                  ) : null}
                  <View style={styles.signalCardShade} />
                  <View style={styles.signalCardBody}>
                    <Text style={styles.signalCardLabel}>{signal.label}</Text>
                    <Text style={styles.signalCardMatch}>{matchPercent}</Text>
                  </View>
                </View>
              );
            })}
          </View>
        </>
      ) : null}

      {data.signals.length > 0 ? (
        <View style={styles.tagsWrap}>
          {data.signals.slice(0, 5).map((s) => (
            <View key={s.label} style={styles.tag}>
              <Text style={styles.tagText}>{s.label}</Text>
            </View>
          ))}
        </View>
      ) : null}

    </>
  );
}


function SignalsTab({ data }: { data: SceneDnaResponse }) {
  return (
    <>
      <Text style={styles.sectionLabel}>YOUR SIGNALS</Text>
      {data.signals.map((signal, idx) => {
        const match = signalEvidenceLabel(signal);
        return (
          <View key={`${signal.label}-${idx}`} style={styles.deepRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.deepLabel}>{signal.label}</Text>
              <Text style={styles.deepMeta}>Shows up across {signal.evidence_count} recent signals</Text>
            </View>
            <Text style={styles.deepMatch}>{match}</Text>
          </View>
        );
      })}
    </>
  );
}


function RecentChangesTab({ data }: { data: SceneDnaResponse }) {
  if (data.movement.length === 0) {
    return <Text style={styles.empty}>No recent changes to show yet.</Text>;
  }
  return (
    <>
      <Text style={styles.sectionLabel}>CHANGES IN YOUR RECENT ACTIVITY</Text>
      {data.movement.map((m, idx) => (
        <View key={idx} style={styles.movementRow}>
          <Ionicons
            name={m.direction === "fading" ? "trending-down" : "trending-up"}
            size={20}
            color={m.direction === "fading" ? colors.muted : colors.accent}
          />
          <View style={{ flex: 1 }}>
            <Text style={styles.movementLabel}>{m.label}</Text>
            <Text style={styles.movementDetail}>{m.detail}</Text>
          </View>
        </View>
      ))}
    </>
  );
}


function ColdStartView({ coldStart }: { coldStart: SceneDnaColdStart | null }) {
  if (!coldStart) {
    return (
      <View style={styles.center}>
        <Text style={styles.empty}>SceneDNA is still forming.</Text>
      </View>
    );
  }
  const total = coldStart.saves_target + coldStart.ratings_target + coldStart.swipes_target;
  const current = coldStart.saves_current + coldStart.ratings_current + coldStart.swipes_current;
  const pct = Math.min(100, Math.round((current / Math.max(total, 1)) * 100));
  return (
    <View style={styles.coldStart}>
      <Text style={styles.coldStartTitle}>SceneDNA is still forming.</Text>
      <View style={styles.coldStartBar}>
        <View style={[styles.coldStartFill, { width: `${pct}%` }]} />
      </View>
      <Text style={styles.coldStartHint}>{coldStart.next_action_hint}</Text>
    </View>
  );
}


function signalEvidenceLabel(signal: SceneDnaSignal): string {
  if (signal.evidence_count === 0) return "Learning your taste";
  return signal.confidence_tier === "strong" ? "Established pattern" : "Emerging pattern";
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.background,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  backBtn: {
    width: 36,
    height: 36,
    alignItems: "center",
    justifyContent: "center",
  },
  headerTitle: {
    flex: 1,
    textAlign: "center",
    fontFamily: fonts.sansSemiBold,
    color: colors.ink,
    fontSize: 15,
  },
  tabsRow: {
    flexDirection: "row",
    justifyContent: "space-around",
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "rgba(255,255,255,0.08)",
  },
  tabBtn: {
    minHeight: 48,
    justifyContent: "center",
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    alignItems: "center",
  },
  tabLabel: {
    fontFamily: fonts.monoSemiBold,
    color: colors.muted,
    fontSize: 11,
    letterSpacing: 1,
  },
  tabLabelActive: {
    color: colors.ink,
  },
  tabUnderline: {
    marginTop: 6,
    width: 24,
    height: 2,
    backgroundColor: colors.accent,
  },
  body: {
    padding: spacing.lg,
    paddingBottom: spacing.xl,
  },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  empty: {
    fontFamily: fonts.sans,
    color: colors.muted,
    fontSize: 14,
    textAlign: "center",
    padding: spacing.lg,
  },
  identityHero: {
    marginBottom: spacing.xl,
  },
  strongSignalPill: {
    alignSelf: "flex-start",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.accent,
    fontFamily: fonts.monoSemiBold,
    color: colors.accent,
    fontSize: 10,
    letterSpacing: 1,
  },
  identityHeadline: {
    marginTop: 12,
    fontFamily: fonts.serifBold,
    color: colors.ink,
    fontSize: 30,
    lineHeight: 34,
    letterSpacing: -0.3,
  },
  identityBody: {
    marginTop: 8,
    fontFamily: fonts.sans,
    color: colors.muted,
    fontSize: 15,
    lineHeight: 20,
  },
  identitySub: {
    marginTop: 12,
    fontFamily: fonts.monoMedium,
    color: colors.muted2,
    fontSize: 11,
    letterSpacing: 0.5,
  },
  sectionLabel: {
    marginTop: spacing.sm,
    marginBottom: spacing.sm,
    fontFamily: fonts.monoSemiBold,
    color: colors.muted,
    fontSize: 11,
    letterSpacing: 1.2,
  },
  signalGrid: {
    flexDirection: "row",
    gap: 8,
    marginBottom: spacing.md,
  },
  signalCard: {
    flex: 1,
    aspectRatio: 3 / 4,
    borderRadius: radii.md,
    overflow: "hidden",
    backgroundColor: colors.surfaceMuted,
    position: "relative",
  },
  signalCardShade: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: "rgba(0,0,0,0.55)",
  },
  signalCardBody: {
    position: "absolute",
    left: 10,
    right: 10,
    bottom: 10,
  },
  signalCardLabel: {
    fontFamily: fonts.sansSemiBold,
    color: colors.ink,
    fontSize: 13,
    lineHeight: 16,
  },
  signalCardMatch: {
    marginTop: 2,
    fontFamily: fonts.monoMedium,
    color: colors.accent,
    fontSize: 11,
    letterSpacing: 0.4,
  },
  tagsWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginBottom: spacing.lg,
  },
  tag: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(255,255,255,0.18)",
    backgroundColor: colors.surface,
  },
  tagText: {
    fontFamily: fonts.sansMedium,
    color: colors.ink,
    fontSize: 11,
    letterSpacing: 0.3,
  },
  deepRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 10,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "rgba(255,255,255,0.08)",
  },
  deepLabel: {
    fontFamily: fonts.sansSemiBold,
    color: colors.ink,
    fontSize: 14,
  },
  deepMeta: {
    marginTop: 2,
    fontFamily: fonts.sans,
    color: colors.muted,
    fontSize: 11,
  },
  deepMatch: {
    fontFamily: fonts.monoSemiBold,
    color: colors.accent,
    fontSize: 14,
  },
  movementRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingVertical: 12,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "rgba(255,255,255,0.08)",
  },
  movementLabel: {
    fontFamily: fonts.sansSemiBold,
    color: colors.ink,
    fontSize: 14,
  },
  movementDetail: {
    marginTop: 2,
    fontFamily: fonts.sans,
    color: colors.muted,
    fontSize: 12,
    lineHeight: 16,
  },
  coldStart: {
    padding: spacing.lg,
    gap: 10,
  },
  coldStartTitle: {
    fontFamily: fonts.serifBold,
    color: colors.ink,
    fontSize: 18,
  },
  coldStartBar: {
    height: 6,
    borderRadius: 3,
    backgroundColor: "rgba(255,255,255,0.08)",
    overflow: "hidden",
  },
  coldStartFill: {
    height: "100%",
    backgroundColor: colors.accent,
  },
  coldStartHint: {
    fontFamily: fonts.sans,
    color: colors.muted,
    fontSize: 13,
  },
});
