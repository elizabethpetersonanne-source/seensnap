/**
 * Social tab — Social brief §5-§6 + §69.
 *
 * The Following feed is the default. Empty state is REAL (no seeded users
 * or fake activity per §4 + §100) with actionable paths to find people:
 *   - Search SeenSnap users
 *   - Follow members of an existing Watch Team
 *   - (Future: contacts import)
 *
 * Feed items render three post types today:
 *   - title_share    — someone recommends a title
 *   - rating_share   — someone rated a title
 *   - list_share     — someone shared a list
 *
 * Every card exposes: open title, save-to-my-picks, like, comment count.
 * Attribution (§37) captured via analytics events on every interaction.
 */
import { Ionicons } from "@expo/vector-icons";
import { useFocusEffect } from "@react-navigation/native";
import { router, useLocalSearchParams } from "expo-router";
import { useCallback, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Image,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Avatar } from "@/components/avatar";
import { SaveToListSheet } from "@/components/save-to-list-sheet";
import { SendToUserSheet } from "@/components/send-to-user-sheet";
import { AppHeader } from "@/components/headers/app-header";
import { StoriesStrip } from "@/components/stories-strip";
import { TasteMatchesCarousel } from "@/components/taste-matches-carousel";
import { relativeTime } from "@/lib/format";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useCyclingBackdrop, useFallbackBackdrop } from "@/lib/backdrop-pool";
import { trackEvent } from "@/lib/analytics";
import { colors, fonts, radii, rules, spacing } from "@/constants/theme";

// ─── Types matching backend /social/feed response ────────────────────────────

type PostAuthor = {
  user_id: string;
  display_name: string | null;
  username: string | null;
  avatar_url: string | null;
};

type PostTitle = {
  id: string;
  title: string;
  content_type: string;
  poster_url: string | null;
  backdrop_url: string | null;
};

type PostRating = { id: string; score: number | null };

type PostList = {
  id: string;
  name: string;
  description: string | null;
  item_count: number;
  preview: { title_id: string; title_name: string; poster_url: string | null }[];
  share_token: string | null;
};

type RankChangePayload = {
  previous_rank: number | null;
  new_rank: number | null;
  label: string | null;
  direction: "new" | "up" | "down" | "same" | null;
  accessibility_label: string | null;
};

type SocialPost = {
  id: string;
  post_type: "title_share" | "rating_share" | "review_share" | "list_share" | "list_publish" | "wall_post" | "rank_change";
  visibility: "public" | "followers" | "private";
  caption: string | null;
  created_at: string;
  author: PostAuthor;
  title: PostTitle | null;
  rating: PostRating | null;
  list: PostList | null;
  engagement: { like_count: number; comment_count: number };
  viewer_state: { liked: boolean; following_author: boolean; is_author: boolean };
  // Oct-27 SOC-01: snapshotted directional label for rank-change posts.
  // Server computes this from previous_rank + new_rank at publish time;
  // never recomputed from the author's current ranking.
  rank_change?: RankChangePayload | null;
  // Which bucket surfaced this post into the viewer's feed.
  // "followed" | "match_90" | "match_80" | "unknown".
  source_label?: "followed" | "match_90" | "match_80" | "unknown";
};

type FeedResponse = {
  items: SocialPost[];
  next_cursor: string | null;
  has_more: boolean;
};

type UserSearchResult = {
  user_id: string;
  display_name: string | null;
  username: string | null;
  avatar_url: string | null;
  bio: string | null;
};

export default function SocialScreen() {
  const { sessionToken } = useAuth();
  const { post_id: postId } = useLocalSearchParams<{ post_id?: string }>();
  const feedRequest = useRef(0);
  const paging = useRef(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  // Cycling backdrop from the shared trending pool so the header matches the
  // visual weight of Discover / SceneDNA / Teams. Offset 9 is unique to
  // Social so different tabs pull different backdrops from the same pool.
  const socialFallbackBackdrop = useFallbackBackdrop(9);
  const socialCyclingBackdrop = useCyclingBackdrop([socialFallbackBackdrop]);
  const [feed, setFeed] = useState<FeedResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showFindPeople, setShowFindPeople] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<UserSearchResult[]>([]);
  const [searchLoading, setSearchLoading] = useState(false);
  // Composer state — powers the "+ Post" button in the header. Text
  // post, text-with-title, or text-with-list. Only one attachment at a
  // time; attaching one replaces the other.
  const [showComposer, setShowComposer] = useState(false);
  const [composerText, setComposerText] = useState("");
  const [isPosting, setIsPosting] = useState(false);
  const [composerError, setComposerError] = useState<string | null>(null);
  // EDIT01-04: owner Edit sheet state.
  const [editTarget, setEditTarget] = useState<SocialPost | null>(null);
  const [editCaption, setEditCaption] = useState("");
  const [editVisibility, setEditVisibility] = useState<"public" | "followers" | "private">("public");
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  type AttachedTitle = {
    id: string;
    title: string;
    poster_url: string | null;
    media_type: string | null;
  };
  type AttachedList = { id: string; name: string; item_count?: number };
  const [attachedTitle, setAttachedTitle] = useState<AttachedTitle | null>(null);
  const [attachedList, setAttachedList] = useState<AttachedList | null>(null);
  const [attachMode, setAttachMode] = useState<null | "title" | "list">(null);
  const [attachTitleQuery, setAttachTitleQuery] = useState("");
  const [attachTitleResults, setAttachTitleResults] = useState<AttachedTitle[]>([]);
  const [attachTitleSearching, setAttachTitleSearching] = useState(false);
  const [myLists, setMyLists] = useState<AttachedList[]>([]);

  const resetComposer = useCallback(() => {
    setComposerText("");
    setAttachedTitle(null);
    setAttachedList(null);
    setAttachMode(null);
    setAttachTitleQuery("");
    setAttachTitleResults([]);
    setComposerError(null);
  }, []);

  const loadMyLists = useCallback(async () => {
    if (!sessionToken || myLists.length > 0) return;
    try {
      // Same endpoint the Save-to-List sheet uses; returns the user's
      // watchlists including system defaults (My Picks, Favorites…).
      const data = await apiRequest<{ id: string; name: string; item_count?: number }[]>(
        "/me/watchlist/lists",
        { token: sessionToken },
      );
      setMyLists(data.map((l) => ({ id: l.id, name: l.name, item_count: l.item_count })));
    } catch {
      // non-blocking — the picker just shows empty if we can't load
    }
  }, [sessionToken, myLists.length]);

  const runTitleSearch = useCallback(
    async (q: string) => {
      if (!sessionToken || q.trim().length < 2) {
        setAttachTitleResults([]);
        return;
      }
      setAttachTitleSearching(true);
      try {
        const data = await apiRequest<AttachedTitle[]>(
          `/titles/search?q=${encodeURIComponent(q.trim())}`,
          { token: sessionToken },
        );
        setAttachTitleResults(data.slice(0, 10));
      } catch {
        setAttachTitleResults([]);
      } finally {
        setAttachTitleSearching(false);
      }
    },
    [sessionToken],
  );

  async function submitPost() {
    if (!sessionToken || isPosting) return;
    const caption = composerText.trim();
    // Allow either non-empty text OR an attachment (an attached title/list
    // by itself is a valid share, no caption required — matches how the
    // Feed composer behaves).
    if (!caption && !attachedTitle && !attachedList) {
      setComposerError("Write something or attach a title or list.");
      return;
    }
    setIsPosting(true);
    setComposerError(null);
    try {
      if (attachedList) {
        // List posts go through /social/posts (structured post model)
        // with post_type=list_share so the resulting card renders the
        // list preview correctly in the feed.
        await apiRequest("/social/posts", {
          method: "POST",
          token: sessionToken,
          body: JSON.stringify({
            post_type: "list_share",
            list_id: attachedList.id,
            caption: caption || null,
            visibility: "followers",
          }),
        });
        trackEvent("social_post_created", {
          source: "social_tab",
          attachment_type: "list",
        });
      } else {
        // Text and text-with-title use /feed/wall-posts (accepts a null
        // content_title_id for pure-text posts).
        await apiRequest("/feed/wall-posts", {
          method: "POST",
          token: sessionToken,
          body: JSON.stringify({
            content_title_id: attachedTitle?.id ?? null,
            caption: caption || null,
            rating: null,
            share_to_team_id: null,
          }),
        });
        trackEvent("social_post_created", {
          source: "social_tab",
          attachment_type: attachedTitle ? "title" : "text",
        });
      }
      resetComposer();
      setShowComposer(false);
      void loadFeed();
    } catch (e) {
      setComposerError(e instanceof Error ? e.message : "Couldn't post.");
    } finally {
      setIsPosting(false);
    }
  }

  const loadFeed = useCallback(async () => {
    if (!sessionToken) return;
    const request = ++feedRequest.current;
    paging.current = false; setLoadingMore(false); setMoreError(null);
    try {
      setError(null);
      const data: FeedResponse = postId
        ? { items: [await apiRequest<SocialPost>(`/social/posts/${encodeURIComponent(postId)}`, { token: sessionToken })], next_cursor: null, has_more: false }
        : await apiRequest<FeedResponse>("/social/feed?limit=20", { token: sessionToken });
      if (request !== feedRequest.current) return;
      setFeed(data);
    } catch (e) {
      if (request !== feedRequest.current) return;
      setFeed(null);
      setError(e instanceof Error ? e.message : "Couldn't load your feed.");
    } finally {
      if (request === feedRequest.current) { setLoading(false); setRefreshing(false); }
    }
  }, [sessionToken, postId]);

  useFocusEffect(
    useCallback(() => {
      trackEvent("social_feed_viewed", {});
      setLoading(true);
      void loadFeed();
      return () => { feedRequest.current++; };
    }, [loadFeed]),
  );

  async function loadMoreFeed() {
    if (!sessionToken || postId || loading || paging.current || !feed?.has_more || !feed.next_cursor) return;
    const request = feedRequest.current;
    paging.current = true; setLoadingMore(true); setMoreError(null);
    try {
      const page = await apiRequest<FeedResponse>(`/social/feed?limit=20&before=${encodeURIComponent(feed.next_cursor)}`, { token: sessionToken });
      if (request !== feedRequest.current) return;
      setFeed(previous => previous ? { ...page, items: [...new Map([...previous.items, ...page.items].map(item => [item.id, item])).values()] } : page);
    } catch { if (request === feedRequest.current) setMoreError("Couldn't load more posts. Tap to retry."); }
    finally { if (request === feedRequest.current) { paging.current = false; setLoadingMore(false); } }
  }

  async function runSearch(q: string) {
    if (!sessionToken || q.trim().length < 2) {
      setSearchResults([]);
      return;
    }
    setSearchLoading(true);
    try {
      trackEvent("user_search_started", { q_length: q.length });
      const rows = await apiRequest<UserSearchResult[]>(
        `/social/users/search?q=${encodeURIComponent(q.trim())}`,
        { token: sessionToken },
      );
      setSearchResults(rows);
    } catch {
      setSearchResults([]);
    } finally {
      setSearchLoading(false);
    }
  }

  async function toggleFollow(userId: string) {
    if (!sessionToken) return;
    try {
      // Optimistic: profile follow endpoint returns 204 no-content.
      await apiRequest(`/profiles/${userId}/follow`, {
        method: "POST",
        token: sessionToken,
      });
      trackEvent("user_followed", { user_id: userId, entry_point: "find_people" });
      void loadFeed();
    } catch {
      // silent — search UI stays put
    }
  }

  function reportPost(postId: string) {
    if (!sessionToken) return;
    Alert.alert(
      "Report this post?",
      "Our team will review it. This does not remove the post automatically.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Report",
          style: "destructive",
          onPress: async () => {
            try {
              await apiRequest("/social/reports", {
                method: "POST",
                token: sessionToken,
                body: JSON.stringify({
                  feed_event_id: postId,
                  reason: "inappropriate",
                }),
              });
              trackEvent("social_post_reported", { post_id: postId });
              Alert.alert("Thanks — we'll take a look.");
            } catch (e) {
              Alert.alert("Couldn't report", e instanceof Error ? e.message : "Try again shortly.");
            }
          },
        },
      ],
    );
  }

  function blockUser(userId: string, displayName: string) {
    if (!sessionToken) return;
    Alert.alert(
      `Block ${displayName}?`,
      "You won't see their posts or comments. They won't be notified.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Block",
          style: "destructive",
          onPress: async () => {
            try {
              await apiRequest(`/social/users/${userId}/block`, {
                method: "PUT",
                token: sessionToken,
              });
              trackEvent("user_blocked", { user_id: userId });
              // Refresh so their posts drop out of the feed immediately.
              void loadFeed();
            } catch (e) {
              Alert.alert("Couldn't block", e instanceof Error ? e.message : "Try again shortly.");
            }
          },
        },
      ],
    );
  }

  async function saveEdit() {
    if (!sessionToken || !editTarget || editSaving) return;
    setEditSaving(true);
    setEditError(null);
    const nextCaption = editCaption.trim();
    const nextVisibility = editVisibility;
    try {
      const updated = await apiRequest<SocialPost>(`/social/posts/${editTarget.id}`, {
        method: "PATCH",
        token: sessionToken,
        body: JSON.stringify({
          caption: nextCaption,
          visibility: nextVisibility,
        }),
      });
      // Replace in place — preserves ID, title, created_at, reactions,
      // comments per spec. Server marks payload.edited=true on real
      // content change; we rely on the server response to carry that.
      setFeed((prev) => prev ? {
        ...prev,
        items: prev.items.map((p) => (p.id === editTarget.id ? { ...p, ...updated } : p)),
      } : prev);
      setEditTarget(null);
    } catch (e) {
      setEditError(e instanceof Error ? e.message : "Couldn't save changes.");
    } finally {
      setEditSaving(false);
    }
  }

  async function deletePost(target: SocialPost) {
    if (!sessionToken) return;
    Alert.alert(
      "Delete this post?",
      "This can't be undone. The post will be removed from your profile and your followers' feeds.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete",
          style: "destructive",
          onPress: async () => {
            try {
              await apiRequest(`/social/posts/${target.id}`, {
                method: "DELETE",
                token: sessionToken,
              });
              setFeed((prev) => prev ? {
                ...prev,
                items: prev.items.filter((p) => p.id !== target.id),
              } : prev);
            } catch {
              Alert.alert("Couldn't delete", "Try again in a moment.");
            }
          },
        },
      ],
    );
  }

  async function toggleLike(postId: string) {
    if (!sessionToken) return;
    // Optimistic UI update
    setFeed((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map((p) =>
          p.id === postId
            ? {
                ...p,
                viewer_state: { ...p.viewer_state, liked: !p.viewer_state.liked },
                engagement: {
                  ...p.engagement,
                  like_count:
                    p.engagement.like_count + (p.viewer_state.liked ? -1 : 1),
                },
              }
            : p,
        ),
      };
    });
    try {
      await apiRequest(`/social/posts/${postId}/likes`, {
        method: "POST",
        token: sessionToken,
      });
      trackEvent("social_post_liked", { post_id: postId });
    } catch {
      // roll back
      void loadFeed();
    }
  }

  const feedHeader = (<>
      {/* Oct-27 follow-up S01–S04: Your taste matches carousel sits
          immediately below the header and above Stories, per brief. */}
      <TasteMatchesCarousel />

      {/* Oct-19 Stories strip — 72-hour title stories per actor.
          Tapping Your Story opens the Add-to-Story flow (title picker). */}
      <StoriesStrip
        onAddPress={() => {
          router.push({ pathname: "/add-to-story" });
        }}
      />

      {/* Feed | People sub-nav + inline actions. Find people + Create
          post live here (not the global header) per the standardization
          brief. */}
      <View style={styles.socialSubRow}>
        <View style={styles.subNav}>
          <View style={[styles.subNavPill, styles.subNavPillActive]}>
            <Text style={styles.subNavPillTextActive}>Feed</Text>
          </View>
          <Pressable
            style={styles.subNavPill}
            onPress={() => router.push("/social/people")}
            accessibilityRole="button"
          >
            <Text style={styles.subNavPillText}>People</Text>
          </Pressable>
        </View>
        <View style={styles.socialSubActions}>
          <Pressable
            onPress={() => setShowFindPeople((prev) => !prev)}
            hitSlop={10}
            style={styles.socialSubBtn}
            accessibilityRole="button"
            accessibilityLabel="Find people to follow"
          >
            <Ionicons name="person-add-outline" size={18} color={colors.ink} />
          </Pressable>
          <Pressable
            onPress={() => {
              setComposerError(null);
              setShowComposer(true);
            }}
            hitSlop={10}
            style={styles.socialSubBtn}
            accessibilityRole="button"
            accessibilityLabel="Create a post"
          >
            <Ionicons name="create-outline" size={18} color={colors.ink} />
          </Pressable>
        </View>
      </View>

      {showFindPeople ? (
        <View style={styles.findPeoplePanel}>
          <View style={styles.searchRow}>
            <Ionicons name="search" size={16} color={colors.muted} />
            <TextInput
              style={styles.searchInput}
              value={searchQuery}
              onChangeText={(v) => {
                setSearchQuery(v);
                void runSearch(v);
              }}
              placeholder="Find people on SeenSnap"
              placeholderTextColor={colors.muted}
              autoCapitalize="none"
              autoCorrect={false}
              returnKeyType="search"
            />
            {searchQuery ? (
              <Pressable onPress={() => { setSearchQuery(""); setSearchResults([]); }}>
                <Ionicons name="close-circle" size={18} color={colors.muted} />
              </Pressable>
            ) : null}
          </View>
          {searchLoading ? (
            <ActivityIndicator color={colors.accent} style={{ marginTop: 12 }} />
          ) : (
            <ScrollView keyboardShouldPersistTaps="handled" style={{ maxHeight: 320 }}>
              {searchResults.length === 0 && searchQuery.length >= 2 ? (
                <Text style={styles.emptyBody}>
                  No matches. Try a display name or @handle.
                </Text>
              ) : null}
              {searchResults.map((u) => (
                <View key={u.user_id} style={styles.searchResultRow}>
                  <Pressable
                    style={styles.searchResultLeft}
                    onPress={() => router.push(`/profile/${u.user_id}`)}
                  >
                    <Avatar uri={u.avatar_url} label={u.display_name ?? u.username ?? "?"} size={40} />
                    <View style={{ flex: 1 }}>
                      <Text style={styles.searchResultName} numberOfLines={1}>
                        {u.display_name ?? "SeenSnap user"}
                      </Text>
                      {u.username ? (
                        <Text style={styles.searchResultHandle} numberOfLines={1}>
                          @{u.username}
                        </Text>
                      ) : null}
                    </View>
                  </Pressable>
                  <Pressable
                    style={styles.followBtn}
                    onPress={() => void toggleFollow(u.user_id)}
                  >
                    <Text style={styles.followBtnText}>Follow</Text>
                  </Pressable>
                </View>
              ))}
            </ScrollView>
          )}
        </View>
      ) : null}

  </>);

  return (
    <SafeAreaView style={styles.safeArea} edges={[]}>
      {/* Oct-19 Header Standardization — compact shared app bar. Find
          People + Create Post relocated into the Social content below
          per the brief's "preserve Find People and Create Post in the
          Social content's actions/menu, not a crowded global header." */}
      <AppHeader variant="primary" title="Social" />
      {postId ? <Pressable
        onPress={() => router.replace({ pathname: "/(tabs)/social", params: { post_id: "" } })}
        style={{ minHeight: 44, justifyContent: "center", paddingHorizontal: spacing.lg }}
        accessibilityRole="button"
      ><Text style={{ color: colors.accent }}>Back to Social feed</Text></Pressable> : null}

      {loading ? (
        <View style={styles.centerState}>
          <ActivityIndicator color={colors.accent} />
        </View>
      ) : error ? (
        <View style={styles.centerState}>
          <Text style={styles.errorTitle}>{postId ? "This post is unavailable" : "Couldn't load your feed"}</Text>
          <Text style={styles.errorBody}>{error}</Text>
          <Pressable onPress={() => void loadFeed()} style={styles.retryBtn}>
            <Text style={styles.retryBtnText}>Try again</Text>
          </Pressable>
        </View>
      ) : feed && feed.items.length > 0 ? (
        <FlatList
          ListHeaderComponent={postId ? null : feedHeader}
          data={feed.items}
          onEndReached={() => { if (!moreError) void loadMoreFeed(); }}
          onEndReachedThreshold={0.5}
          ListFooterComponent={loadingMore ? <ActivityIndicator color={colors.accent} /> : moreError ? <Pressable accessibilityRole="button" onPress={() => void loadMoreFeed()} style={styles.retryBtn}><Text style={styles.retryBtnText}>{moreError}</Text></Pressable> : null}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.content}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => {
                setRefreshing(true);
                void loadFeed();
              }}
              tintColor={colors.accent}
            />
          }
          renderItem={({ item }) => (
            <FeedCard
              post={item}
              token={sessionToken}
              onLike={() => void toggleLike(item.id)}
              onReport={reportPost}
              onBlock={blockUser}
              onEdit={(p) => {
                setEditTarget(p);
                setEditCaption(p.caption ?? "");
                setEditVisibility(p.visibility);
              }}
              onDelete={(p) => void deletePost(p)}
            />
          )}
        />
      ) : (
        // Real empty state per §69 — no seeded activity, functional paths to
        // find people the user actually cares about.
        <ScrollView contentContainerStyle={styles.emptyRoot}>
          {feedHeader}
          <View style={styles.emptyIcon}>
            <Ionicons name="people-outline" size={40} color={colors.accent} />
          </View>
          <Text style={styles.emptyTitle}>Your feed starts with people you follow.</Text>
          <Text style={styles.emptyBody}>
            Search SeenSnap users, follow your Watch Team members, or invite a friend to see their ratings, reviews, and shared lists here.
          </Text>
          <View style={styles.emptyActions}>
            <Pressable
              style={[styles.actionBtn, styles.actionBtnPrimary]}
              onPress={() => router.push("/social/people")}
            >
              <Ionicons name="search" size={16} color={colors.background} />
              <Text style={styles.actionBtnPrimaryText}>Find people</Text>
            </Pressable>
            <Pressable
              style={[styles.actionBtn, styles.actionBtnSecondary]}
              onPress={() => router.push("/(tabs)/teams")}
            >
              <Ionicons name="people-outline" size={16} color={colors.ink} />
              <Text style={styles.actionBtnSecondaryText}>From your teams</Text>
            </Pressable>
          </View>
        </ScrollView>
      )}

      {/* Composer — plain-text post entry point requested by product.
          Opens from the header's create-outline icon. Posts to
          /feed/wall-posts (same endpoint used by the Social Feed's
          composer) so the resulting post shows up in the same feed
          this tab reads back from. Supports a plain-text post, or the
          user can attach ONE title or ONE list — attach a list and
          the submit routes via /social/posts (post_type=list_share),
          otherwise via /feed/wall-posts. Only one attachment at a
          time to keep the composer surface compact; attaching the
          second replaces the first. */}
      {/* EDIT01-04: owner post editor. Preserves the post id, title,
          historical rank/score, reactions and comments by writing
          only caption + visibility through the existing PATCH. */}
      <Modal
        visible={editTarget !== null}
        animationType="slide"
        transparent
        onRequestClose={() => setEditTarget(null)}
      >
        <Pressable style={styles.editBackdrop} onPress={() => setEditTarget(null)}>
          <Pressable style={styles.editSheet} onPress={(e) => e.stopPropagation()}>
            <View style={styles.editHandle} />
            <View style={styles.editHeaderRow}>
              <Text style={styles.editTitle}>Edit post</Text>
              <Pressable onPress={() => setEditTarget(null)} hitSlop={10}>
                <Ionicons name="close" size={22} color={colors.ink} />
              </Pressable>
            </View>
            <Text style={styles.editLabel}>CAPTION</Text>
            <TextInput
              value={editCaption}
              onChangeText={(t) => setEditCaption(t.slice(0, 500))}
              multiline
              style={styles.editInput}
              placeholder="Add a caption…"
              placeholderTextColor={colors.muted2}
              textAlignVertical="top"
            />
            <Text style={styles.editLabel}>AUDIENCE</Text>
            <View style={styles.editAudRow}>
              {(["public", "followers", "private"] as const).map((v) => {
                const active = editVisibility === v;
                return (
                  <Pressable
                    key={v}
                    onPress={() => setEditVisibility(v)}
                    style={[styles.editAudChip, active && styles.editAudChipActive]}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: active }}
                  >
                    <Text style={[styles.editAudChipLabel, active && styles.editAudChipLabelActive]}>
                      {v === "public" ? "Public" : v === "followers" ? "Followers" : "Private"}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
            {editError ? <Text style={styles.editError}>{editError}</Text> : null}
            <View style={styles.editBtnRow}>
              <Pressable
                onPress={() => setEditTarget(null)}
                style={[styles.editBtn, styles.editBtnGhost]}
                accessibilityRole="button"
                accessibilityLabel="Cancel edit"
              >
                <Text style={styles.editBtnGhostLabel}>Cancel</Text>
              </Pressable>
              <Pressable
                onPress={saveEdit}
                disabled={editSaving}
                style={[styles.editBtn, styles.editBtnPrimary, editSaving && { opacity: 0.6 }]}
                accessibilityRole="button"
                accessibilityLabel="Save edits"
              >
                <Text style={styles.editBtnPrimaryLabel}>{editSaving ? "Saving…" : "Save changes"}</Text>
              </Pressable>
            </View>
          </Pressable>
        </Pressable>
      </Modal>

      <Modal
        visible={showComposer}
        animationType="slide"
        transparent
        onRequestClose={() => {
          resetComposer();
          setShowComposer(false);
        }}
      >
        <KeyboardAvoidingView
          style={styles.composerBackdrop}
          behavior={Platform.OS === "ios" ? "padding" : undefined}
        >
          <Pressable
            style={styles.composerBackdropTap}
            onPress={() => {
              resetComposer();
              setShowComposer(false);
            }}
          />
          <View style={styles.composerSheet}>
            <View style={styles.composerHeader}>
              <Text style={styles.composerHeading}>New post</Text>
              <Pressable
                onPress={() => {
                  resetComposer();
                  setShowComposer(false);
                }}
                accessibilityRole="button"
                accessibilityLabel="Close composer"
                hitSlop={10}
              >
                <Ionicons name="close" size={22} color={colors.muted} />
              </Pressable>
            </View>

            {/* Attached-chip: shows the selected title or list above
                 the input. Tap the × to detach. */}
            {attachedTitle ? (
              <View style={styles.attachedChip}>
                {attachedTitle.poster_url ? (
                  <Image source={{ uri: attachedTitle.poster_url }} style={styles.attachedChipPoster} />
                ) : (
                  <View style={[styles.attachedChipPoster, styles.attachedChipPosterEmpty]}>
                    <Ionicons name="film-outline" size={16} color={colors.muted} />
                  </View>
                )}
                <View style={{ flex: 1 }}>
                  <Text style={styles.attachedChipKind}>TITLE</Text>
                  <Text style={styles.attachedChipName} numberOfLines={1}>{attachedTitle.title}</Text>
                </View>
                <Pressable
                  onPress={() => setAttachedTitle(null)}
                  hitSlop={10}
                  accessibilityLabel="Remove attached title"
                >
                  <Ionicons name="close-circle" size={20} color={colors.muted} />
                </Pressable>
              </View>
            ) : null}
            {attachedList ? (
              <View style={styles.attachedChip}>
                <View style={[styles.attachedChipPoster, styles.attachedChipPosterEmpty]}>
                  <Ionicons name="albums-outline" size={16} color={colors.muted} />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.attachedChipKind}>LIST</Text>
                  <Text style={styles.attachedChipName} numberOfLines={1}>{attachedList.name}</Text>
                </View>
                <Pressable
                  onPress={() => setAttachedList(null)}
                  hitSlop={10}
                  accessibilityLabel="Remove attached list"
                >
                  <Ionicons name="close-circle" size={20} color={colors.muted} />
                </Pressable>
              </View>
            ) : null}

            <TextInput
              style={styles.composerInput}
              placeholder="What's worth watching?"
              placeholderTextColor={colors.muted}
              value={composerText}
              onChangeText={(v) => {
                setComposerText(v);
                if (composerError) setComposerError(null);
              }}
              multiline
              maxLength={500}
              autoFocus
            />

            {/* Attach mode picker — small row of chips. Tapping opens
                 the corresponding search/list panel below. */}
            <View style={styles.attachRow}>
              <Pressable
                style={[styles.attachChip, attachMode === "title" && styles.attachChipActive]}
                onPress={() => {
                  setAttachMode(attachMode === "title" ? null : "title");
                  setAttachedList(null);
                }}
                accessibilityRole="button"
                accessibilityLabel="Attach a title"
              >
                <Ionicons
                  name="film-outline"
                  size={14}
                  color={attachMode === "title" ? colors.background : colors.ink}
                />
                <Text style={[styles.attachChipText, attachMode === "title" && styles.attachChipTextActive]}>
                  Attach title
                </Text>
              </Pressable>
              <Pressable
                style={[styles.attachChip, attachMode === "list" && styles.attachChipActive]}
                onPress={() => {
                  const next = attachMode === "list" ? null : "list";
                  setAttachMode(next);
                  setAttachedTitle(null);
                  if (next === "list") void loadMyLists();
                }}
                accessibilityRole="button"
                accessibilityLabel="Attach a list"
              >
                <Ionicons
                  name="albums-outline"
                  size={14}
                  color={attachMode === "list" ? colors.background : colors.ink}
                />
                <Text style={[styles.attachChipText, attachMode === "list" && styles.attachChipTextActive]}>
                  Attach list
                </Text>
              </Pressable>
            </View>

            {attachMode === "title" ? (
              <View style={styles.attachPanel}>
                <TextInput
                  style={styles.attachSearchInput}
                  placeholder="Search titles"
                  placeholderTextColor={colors.muted}
                  value={attachTitleQuery}
                  onChangeText={(v) => {
                    setAttachTitleQuery(v);
                    void runTitleSearch(v);
                  }}
                  autoCapitalize="none"
                  autoCorrect={false}
                />
                <ScrollView
                  style={{ maxHeight: 220 }}
                  keyboardShouldPersistTaps="handled"
                >
                  {attachTitleSearching ? (
                    <ActivityIndicator style={{ marginVertical: 8 }} color={colors.accent} />
                  ) : null}
                  {!attachTitleSearching && attachTitleResults.length === 0 && attachTitleQuery.length >= 2 ? (
                    <Text style={styles.attachEmpty}>No titles match "{attachTitleQuery.trim()}"</Text>
                  ) : null}
                  {attachTitleResults.map((t) => (
                    <Pressable
                      key={t.id}
                      style={styles.attachResultRow}
                      onPress={() => {
                        setAttachedTitle(t);
                        setAttachMode(null);
                        setAttachTitleQuery("");
                        setAttachTitleResults([]);
                      }}
                    >
                      {t.poster_url ? (
                        <Image source={{ uri: t.poster_url }} style={styles.attachResultPoster} />
                      ) : (
                        <View style={[styles.attachResultPoster, styles.attachedChipPosterEmpty]}>
                          <Ionicons name="film-outline" size={16} color={colors.muted} />
                        </View>
                      )}
                      <Text style={styles.attachResultText} numberOfLines={2}>{t.title}</Text>
                    </Pressable>
                  ))}
                </ScrollView>
              </View>
            ) : null}

            {attachMode === "list" ? (
              <View style={styles.attachPanel}>
                <ScrollView style={{ maxHeight: 220 }} keyboardShouldPersistTaps="handled">
                  {myLists.length === 0 ? (
                    <Text style={styles.attachEmpty}>Loading your lists…</Text>
                  ) : (
                    myLists.map((l) => (
                      <Pressable
                        key={l.id}
                        style={styles.attachResultRow}
                        onPress={() => {
                          setAttachedList(l);
                          setAttachMode(null);
                        }}
                      >
                        <View style={[styles.attachResultPoster, styles.attachedChipPosterEmpty]}>
                          <Ionicons name="albums-outline" size={18} color={colors.muted} />
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.attachResultText} numberOfLines={1}>{l.name}</Text>
                          {typeof l.item_count === "number" ? (
                            <Text style={styles.attachResultSub}>{l.item_count} titles</Text>
                          ) : null}
                        </View>
                      </Pressable>
                    ))
                  )}
                </ScrollView>
              </View>
            ) : null}

            <View style={styles.composerFooter}>
              <Text style={styles.composerCount}>{composerText.length}/500</Text>
              <Pressable
                onPress={() => void submitPost()}
                disabled={
                  isPosting || (!composerText.trim() && !attachedTitle && !attachedList)
                }
                style={({ pressed }) => [
                  styles.composerPostBtn,
                  (isPosting || (!composerText.trim() && !attachedTitle && !attachedList)) &&
                    styles.composerPostBtnDisabled,
                  pressed && { opacity: 0.8 },
                ]}
                accessibilityRole="button"
                accessibilityLabel="Post"
              >
                <Text style={styles.composerPostText}>{isPosting ? "Posting…" : "Post"}</Text>
              </Pressable>
            </View>
            {composerError ? (
              <Text style={styles.composerErrorText}>{composerError}</Text>
            ) : null}
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </SafeAreaView>
  );
}

// ─── Feed card ───────────────────────────────────────────────────────────────

function FeedCard({
  post,
  token,
  onLike,
  onReport,
  onBlock,
  onEdit,
  onDelete,
}: {
  post: SocialPost;
  token: string | null;
  onLike: () => void;
  onReport: (postId: string) => void;
  onBlock: (userId: string, displayName: string) => void;
  // Owner-only actions (brief EDIT01-04). Non-owners ignore these.
  onEdit: (post: SocialPost) => void;
  onDelete: (post: SocialPost) => void;
}) {
  const author = post.author;
  const authorName = author.display_name ?? author.username ?? "SeenSnap user";
  const handle = author.username ? `@${author.username}` : null;
  const [showComments, setShowComments] = useState(false);
  const [comments, setComments] = useState<
    { id: string; body: string; created_at: string; author: PostAuthor }[]
  >([]);
  const [commentDraft, setCommentDraft] = useState("");
  const [commentPosting, setCommentPosting] = useState(false);
  const [showOverflow, setShowOverflow] = useState(false);
  const [saveSheetOpen, setSaveSheetOpen] = useState(false);
  const [sendSheetOpen, setSendSheetOpen] = useState(false);
  const [saveToast, setSaveToast] = useState<string | null>(null);

  async function loadComments() {
    if (!token) return;
    try {
      const resp = await apiRequest<{
        items: { id: string; body: string; created_at: string; author: PostAuthor }[];
      }>(`/social/posts/${post.id}/comments`, { token });
      setComments(resp.items);
    } catch {
      // ignore — the "no comments yet" copy stays put
    }
  }

  async function postComment() {
    if (!token || !commentDraft.trim()) return;
    setCommentPosting(true);
    try {
      await apiRequest(`/social/posts/${post.id}/comments`, {
        method: "POST",
        token,
        body: JSON.stringify({ body: commentDraft.trim() }),
      });
      trackEvent("social_post_commented", { post_id: post.id });
      setCommentDraft("");
      await loadComments();
    } finally {
      setCommentPosting(false);
    }
  }

  return (
    <View style={styles.card}>
      <Pressable
        style={styles.cardAuthorRow}
        onPress={() => router.push(`/profile/${author.user_id}`)}
      >
        <Avatar uri={author.avatar_url} label={authorName} size={36} />
        <View style={{ flex: 1 }}>
          <View style={styles.cardAuthorNameRow}>
            <Text style={styles.cardAuthorName} numberOfLines={1}>{authorName}</Text>
            {post.source_label === "match_90" ? (
              <View style={styles.sourceChip}>
                <Text style={styles.sourceChipText}>90%+ MATCH</Text>
              </View>
            ) : post.source_label === "match_80" ? (
              <View style={[styles.sourceChip, styles.sourceChipLow]}>
                <Text style={styles.sourceChipText}>80%+ MATCH</Text>
              </View>
            ) : null}
          </View>
          <Text style={styles.cardAuthorMeta} numberOfLines={1}>
            {handle ? `${handle}  ·  ` : ""}
            {formatPostType(post)}  ·  {relativeTime(post.created_at)}
          </Text>
        </View>
      </Pressable>

      {/* Artwork hero first — brief §9 "artwork/video as the dominant
          area." Caption sits below so the composition reads title →
          Take, not Take → title. */}
      {post.title ? (
        <Pressable
          style={styles.cardTitleBlock}
          onPress={() => {
            trackEvent("social_post_opened", { post_id: post.id, entry: "title_open", post_type: post.post_type });
            router.push(`/titles/${post.title!.content_type === "movie" ? "movie" : "tv"}/${post.title!.id}`);
          }}
        >
          {post.title.backdrop_url ? (
            <Image source={{ uri: post.title.backdrop_url }} style={StyleSheet.absoluteFillObject} resizeMode="cover" />
          ) : null}
          <View style={styles.cardTitleShade} />
          <View style={styles.cardTitleBody}>
            {post.rank_change?.label ? (
              <View
                style={styles.rankChangePill}
                accessibilityLabel={post.rank_change.accessibility_label ?? post.rank_change.label}
              >
                <Text style={styles.rankChangePillText}>{post.rank_change.label}</Text>
              </View>
            ) : null}
            <Text style={styles.cardTitleName} numberOfLines={2}>{post.title.title}</Text>
            {post.rating?.score !== undefined && post.rating?.score !== null ? (
              <View style={styles.ratingBadge}>
                <Text style={styles.ratingBadgeText}>{post.rating.score.toFixed(1)}</Text>
              </View>
            ) : null}
          </View>
        </Pressable>
      ) : null}

      {post.caption ? (
        <Text style={styles.cardCaption}>{post.caption}</Text>
      ) : null}

      {post.list ? (
        <Pressable
          style={styles.cardListBlock}
          onPress={() => {
            if (!post.list?.id) return;
            trackEvent("social_post_opened", {
              post_id: post.id,
              entry: "list_open",
              post_type: post.post_type,
            });
            router.push(`/list/${post.list.id}`);
          }}
          disabled={!post.list.id}
        >
          <Text style={styles.cardListName}>{post.list.name}</Text>
          <Text style={styles.cardListMeta}>
            {post.list.item_count} {post.list.item_count === 1 ? "title" : "titles"}
          </Text>
          <View style={styles.cardListPreviewRow}>
            {post.list.preview.slice(0, 5).map((t) => (
              <View key={t.title_id} style={styles.cardListPreviewPoster}>
                {t.poster_url ? (
                  <Image source={{ uri: t.poster_url }} style={StyleSheet.absoluteFillObject} resizeMode="cover" />
                ) : null}
              </View>
            ))}
          </View>
        </Pressable>
      ) : null}

      <View style={styles.cardActions}>
        <Pressable style={styles.cardAction} onPress={onLike}>
          <Ionicons
            name={post.viewer_state.liked ? "heart" : "heart-outline"}
            size={18}
            color={post.viewer_state.liked ? colors.accent : colors.muted}
          />
          <Text style={styles.cardActionText}>{post.engagement.like_count}</Text>
        </Pressable>
        <Pressable
          style={styles.cardAction}
          onPress={() => {
            const opening = !showComments;
            setShowComments(opening);
            if (opening && comments.length === 0) void loadComments();
          }}
        >
          <Ionicons name="chatbubble-outline" size={16} color={colors.muted} />
          <Text style={styles.cardActionText}>{post.engagement.comment_count}</Text>
        </Pressable>
        {post.title ? (
          <Pressable
            style={styles.cardAction}
            onPress={() => {
              trackEvent("social_post_save_started", {
                post_id: post.id,
                title_id: post.title!.id,
                post_type: post.post_type,
              });
              setSaveSheetOpen(true);
            }}
          >
            <Ionicons name="bookmark-outline" size={16} color={colors.muted} />
            <Text style={styles.cardActionText}>Save</Text>
          </Pressable>
        ) : null}
        {/* Send — 1:1 DM the underlying SeenSnap object (Messaging §58). */}
        {post.title || post.list ? (
          <Pressable
            style={styles.cardAction}
            onPress={() => setSendSheetOpen(true)}
          >
            <Ionicons name="paper-plane-outline" size={16} color={colors.muted} />
            <Text style={styles.cardActionText}>Send</Text>
          </Pressable>
        ) : null}
        <View style={{ flex: 1 }} />
        {post.visibility !== "public" ? (
          <Text style={styles.cardVisibility}>
            {post.visibility === "followers" ? "FOLLOWERS" : "PRIVATE"}
          </Text>
        ) : null}
        <Pressable
          onPress={() => setShowOverflow((v) => !v)}
          hitSlop={10}
          style={styles.overflowBtn}
          accessibilityLabel="Post actions"
        >
          <Ionicons name="ellipsis-horizontal" size={16} color={colors.muted} />
        </Pressable>
      </View>

      {showOverflow ? (
        <View style={styles.overflowMenu}>
          {post.viewer_state.is_author ? (
            <>
              <Pressable
                style={styles.overflowItem}
                onPress={() => {
                  setShowOverflow(false);
                  onEdit(post);
                }}
                accessibilityRole="button"
                accessibilityLabel="Edit post"
              >
                <Ionicons name="create-outline" size={14} color={colors.muted} />
                <Text style={styles.overflowItemText}>Edit post</Text>
              </Pressable>
              <Pressable
                style={styles.overflowItem}
                onPress={() => {
                  setShowOverflow(false);
                  onDelete(post);
                }}
                accessibilityRole="button"
                accessibilityLabel="Delete post"
              >
                <Ionicons name="trash-outline" size={14} color={colors.danger} />
                <Text style={[styles.overflowItemText, { color: colors.danger }]}>Delete post</Text>
              </Pressable>
            </>
          ) : (
            <>
              <Pressable
                style={styles.overflowItem}
                onPress={() => {
                  setShowOverflow(false);
                  onReport(post.id);
                }}
              >
                <Ionicons name="flag-outline" size={14} color={colors.muted} />
                <Text style={styles.overflowItemText}>Report post</Text>
              </Pressable>
              <Pressable
                style={styles.overflowItem}
                onPress={() => {
                  setShowOverflow(false);
                  onBlock(post.author.user_id, authorName);
                }}
              >
                <Ionicons name="ban-outline" size={14} color={colors.muted} />
                <Text style={styles.overflowItemText}>Block {authorName}</Text>
              </Pressable>
            </>
          )}
        </View>
      ) : null}

      {showComments ? (
        <View style={styles.commentsBlock}>
          {comments.length === 0 ? (
            <Text style={styles.commentsEmpty}>No comments yet — be the first.</Text>
          ) : (
            comments.map((c) => (
              <View key={c.id} style={styles.commentRow}>
                <Avatar uri={c.author.avatar_url} label={c.author.display_name ?? "?"} size={26} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.commentAuthor}>
                    {c.author.display_name ?? c.author.username ?? "SeenSnap user"}
                    <Text style={styles.commentMeta}>  {relativeTime(c.created_at)}</Text>
                  </Text>
                  <Text style={styles.commentBody}>{c.body}</Text>
                  <Pressable accessibilityRole="button" accessibilityLabel="Report or block this commenter"
                    style={{ minHeight: 44, justifyContent: "center" }}
                    onPress={() => Alert.alert("Comment safety", "Choose an action for this comment.", [
                      { text: "Cancel", style: "cancel" },
                      { text: "Block commenter", style: "destructive", onPress: () => onBlock(c.author.user_id, c.author.display_name ?? "this person") },
                      { text: "Report comment", onPress: async () => {
                        try {
                          await apiRequest("/social/reports", { method: "POST", token,
                            body: JSON.stringify({ comment_id: c.id, reason: "inappropriate" }) });
                          Alert.alert("Report received", "Our team will review it. For urgent concerns contact support@seensnap.com.");
                        } catch { Alert.alert("Couldn't send report", "Please try again or contact support@seensnap.com."); }
                      } },
                    ])}>
                    <Text style={styles.commentMeta}>Report or block</Text>
                  </Pressable>
                </View>
              </View>
            ))
          )}
          <View style={styles.commentComposer}>
            <TextInput
              value={commentDraft}
              onChangeText={setCommentDraft}
              placeholder="Add a comment…"
              placeholderTextColor={colors.muted}
              style={styles.commentInput}
              multiline
              maxLength={500}
            />
            <Pressable
              onPress={() => void postComment()}
              disabled={commentPosting || !commentDraft.trim()}
              style={[
                styles.commentSendBtn,
                (commentPosting || !commentDraft.trim()) && styles.commentSendBtnDisabled,
              ]}
            >
              <Ionicons name="send" size={16} color={colors.background} />
            </Pressable>
          </View>
        </View>
      ) : null}

      {saveToast ? (
        <View style={styles.saveToast}>
          <Ionicons name="checkmark-circle" size={14} color={colors.accent} />
          <Text style={styles.saveToastText}>{saveToast}</Text>
        </View>
      ) : null}

      {/* Attribution — Social brief §37. `source="social_feed"` becomes
          `added_via` on the WatchlistItem so we can measure how well the
          social surface drives real saves. */}
      <SaveToListSheet
        visible={saveSheetOpen}
        token={token}
        titleId={post.title?.id ?? null}
        source="social_feed"
        onClose={() => setSaveSheetOpen(false)}
        // L04: sheet returns the complete summary message.
        onSaved={(summary, alreadySaved) => {
          setSaveSheetOpen(false);
          trackEvent("social_post_saved", {
            post_id: post.id,
            title_id: post.title?.id ?? null,
            summary,
            already_saved: alreadySaved ?? false,
          });
          setSaveToast(alreadySaved ? "No changes" : summary);
          setTimeout(() => setSaveToast(null), 2400);
        }}
        onError={(msg) => {
          setSaveSheetOpen(false);
          setSaveToast(msg);
          setTimeout(() => setSaveToast(null), 2800);
        }}
      />

      {/* Send — 1:1 DM the underlying object (Messaging §58). Sends the
          canonical SeenSnap entity, not a screenshot of the post. */}
      <SendToUserSheet
        visible={sendSheetOpen}
        token={token}
        contentType={post.title ? "title" : post.list ? "list" : undefined}
        contentId={post.title?.id ?? post.list?.id}
        sourceSurface="social_feed"
        preview={
          post.title
            ? {
                headline: post.title.title,
                subline: post.title.content_type === "movie" ? "FILM" : "SERIES",
                thumbnailUrl: post.title.poster_url,
              }
            : post.list
            ? {
                headline: post.list.name,
                subline: `${post.list.item_count} ${post.list.item_count === 1 ? "title" : "titles"}`,
                thumbnailUrl: post.list.preview[0]?.poster_url ?? null,
              }
            : undefined
        }
        onClose={() => setSendSheetOpen(false)}
        onSent={(_msg, recipient) => {
          setSaveToast(`Sent to ${recipient.display_name ?? "them"}`);
          setTimeout(() => setSaveToast(null), 2400);
        }}
        onError={(m) => {
          setSaveToast(m);
          setTimeout(() => setSaveToast(null), 2800);
        }}
      />
    </View>
  );
}

function formatPostType(post: SocialPost): string {
  switch (post.post_type) {
    case "title_share": return "recommended";
    case "rating_share": return post.rating?.score ? `rated ${post.rating.score.toFixed(1)}` : "rated";
    case "review_share": return "reviewed";
    case "list_share": return "shared a list";
    case "list_publish": return "published a list";
    case "wall_post": return "posted";
    case "rank_change": {
      const dir = post.rank_change?.direction;
      if (dir === "new") return "ranked a new favorite";
      if (dir === "up") return "moved up a favorite";
      if (dir === "down") return "moved down a favorite";
      return "updated a ranking";
    }
    default: return post.post_type;
  }
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  socialSubRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: spacing.md,
    paddingTop: 4,
    paddingBottom: spacing.sm,
    gap: 10,
  },
  socialSubActions: {
    flexDirection: "row",
    gap: 10,
    marginLeft: "auto",
  },
  socialSubBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(255,255,255,0.14)",
    alignItems: "center",
    justifyContent: "center",
  },
  subNav: {
    flexDirection: "row",
    gap: 8,
  },
  subNavPill: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: radii.pill,
    borderWidth: 1,
    borderColor: rules.default,
  },
  subNavPillActive: {
    backgroundColor: "rgba(255,230,0,0.14)",
    borderColor: rules.gold,
  },
  subNavPillText: {
    fontFamily: fonts.monoSemiBold,
    fontSize: 11,
    letterSpacing: 1.0,
    color: colors.muted,
    textTransform: "uppercase",
  },
  subNavPillTextActive: {
    fontFamily: fonts.monoSemiBold,
    fontSize: 11,
    letterSpacing: 1.0,
    color: colors.accent,
    textTransform: "uppercase",
  },
  contextualBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(255,255,255,0.10)",
    borderWidth: 1,
    borderColor: rules.default,
  },
  // maxWidth caps the feed to a comfortable reading column on desktop
  // (mobile web ignores it because it's narrower than 640 anyway).
  // alignSelf: center keeps the column centered in wide viewports.
  content: {
    padding: spacing.lg,
    gap: spacing.md,
    paddingBottom: spacing.xxl,
    width: "100%",
    maxWidth: 640,
    alignSelf: "center",
  },
  centerState: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: spacing.xl,
    gap: spacing.md,
  },
  emptyRoot: {
    flexGrow: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: spacing.xl,
    gap: spacing.md,
  },
  emptyIcon: {
    width: 76,
    height: 76,
    borderRadius: 38,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(255,230,0,0.10)",
    borderWidth: 1,
    borderColor: "rgba(255,230,0,0.30)",
    marginBottom: spacing.sm,
  },
  emptyTitle: {
    color: colors.ink,
    fontFamily: fonts.serifBold,
    fontSize: 22,
    lineHeight: 26,
    textAlign: "center",
    letterSpacing: -0.3,
  },
  emptyBody: {
    color: colors.muted,
    fontFamily: fonts.sans,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center",
    maxWidth: 320,
    paddingHorizontal: spacing.md,
  },
  emptyActions: {
    flexDirection: "row",
    gap: 10,
    marginTop: spacing.md,
    flexWrap: "wrap",
    justifyContent: "center",
  },
  actionBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: radii.pill,
  },
  actionBtnPrimary: { backgroundColor: colors.accent },
  actionBtnPrimaryText: { color: colors.background, fontFamily: fonts.monoSemiBold, fontSize: 12, letterSpacing: 0.4 },
  actionBtnSecondary: { borderWidth: 1, borderColor: rules.default },
  actionBtnSecondaryText: { color: colors.ink, fontFamily: fonts.sansSemiBold, fontSize: 12 },
  errorTitle: { color: colors.ink, fontFamily: fonts.serifBold, fontSize: 20 },
  errorBody: { color: colors.muted, fontFamily: fonts.sans, fontSize: 13, textAlign: "center" },
  retryBtn: {
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: radii.pill,
    backgroundColor: colors.accent,
  },
  retryBtnText: { color: colors.background, fontFamily: fonts.monoSemiBold, fontSize: 12 },
  // Find-people panel (appears when contextual "+person" tapped)
  findPeoplePanel: {
    marginHorizontal: spacing.md,
    marginTop: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: rules.default,
    gap: spacing.sm,
  },
  searchRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    borderRadius: radii.pill,
    borderWidth: 1,
    borderColor: rules.default,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: colors.background,
  },
  searchInput: {
    flex: 1,
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 14,
    padding: 0,
  },
  searchResultRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 10,
    gap: 12,
    borderBottomWidth: 1,
    borderBottomColor: rules.default,
  },
  searchResultLeft: { flexDirection: "row", alignItems: "center", gap: 10, flex: 1 },
  searchResultName: { color: colors.ink, fontFamily: fonts.sansSemiBold, fontSize: 14 },
  searchResultHandle: { color: colors.muted, fontFamily: fonts.mono, fontSize: 11, marginTop: 2 },
  followBtn: {
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: radii.pill,
    backgroundColor: colors.accent,
  },
  followBtnText: { color: colors.background, fontFamily: fonts.monoSemiBold, fontSize: 11, letterSpacing: 0.4 },
  // Feed card — Visual Design brief §9: cinematic, artwork-dominant.
  // No border, no backplate card — the title artwork IS the card. The
  // author row floats above and the caption/Take sits below, close to
  // the artwork so the composition reads as one unit.
  card: {
    marginBottom: spacing.lg,
    overflow: "visible",
  },
  cardAuthorRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  cardAuthorName: { color: colors.ink, fontFamily: fonts.sansSemiBold, fontSize: 14 },
  cardAuthorNameRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  sourceChip: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 999,
    backgroundColor: colors.accent,
  },
  sourceChipLow: {
    backgroundColor: "rgba(255,230,0,0.5)",
  },
  sourceChipText: {
    fontFamily: fonts.monoSemiBold,
    color: colors.background,
    fontSize: 9,
    letterSpacing: 0.8,
  },
  cardAuthorMeta: { color: colors.muted, fontFamily: fonts.mono, fontSize: 11, marginTop: 2 },
  cardCaption: {
    color: colors.ink,
    fontFamily: fonts.serif,
    fontStyle: "italic",
    fontSize: 15,
    lineHeight: 21,
    paddingHorizontal: spacing.md,
    paddingTop: spacing.sm,
  },
  cardTitleBlock: {
    // Taller hero so artwork dominates per brief §9. 16:9 is close to
    // most TMDB backdrop aspect ratios; the overlay places title +
    // rating inside the lower-left region so faces aren't obscured.
    aspectRatio: 16 / 9,
    marginHorizontal: spacing.md,
    borderRadius: radii.lg,
    overflow: "hidden",
    backgroundColor: colors.background,
  },
  cardTitleShade: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: "rgba(4,8,14,0.42)",
  },
  cardTitleBody: {
    position: "absolute",
    left: spacing.md,
    right: spacing.md,
    bottom: spacing.md,
    flexDirection: "row",
    alignItems: "flex-end",
    justifyContent: "space-between",
    gap: 10,
  },
  cardTitleName: {
    color: colors.ink,
    fontFamily: fonts.sansBold,
    fontSize: 24,
    lineHeight: 28,
    letterSpacing: -0.3,
    flex: 1,
  },
  editBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.65)", justifyContent: "flex-end" },
  editSheet: {
    backgroundColor: colors.background,
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
    paddingBottom: spacing.xl,
    gap: 10,
  },
  editHandle: {
    alignSelf: "center",
    width: 36,
    height: 4,
    borderRadius: 2,
    backgroundColor: "rgba(255,255,255,0.2)",
    marginBottom: 4,
  },
  editHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 4,
  },
  editTitle: { fontFamily: fonts.sansSemiBold, color: colors.ink, fontSize: 18 },
  editLabel: {
    fontFamily: fonts.monoSemiBold,
    color: colors.muted,
    fontSize: 10,
    letterSpacing: 1.2,
    marginTop: 4,
  },
  editInput: {
    minHeight: 100,
    padding: 12,
    borderRadius: 10,
    backgroundColor: colors.surface,
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 14,
    lineHeight: 20,
  },
  editAudRow: { flexDirection: "row", gap: 6 },
  editAudChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
    backgroundColor: "rgba(255,255,255,0.06)",
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(255,255,255,0.14)",
  },
  editAudChipActive: { backgroundColor: colors.accent, borderColor: colors.accent },
  editAudChipLabel: { fontFamily: fonts.sansSemiBold, color: colors.ink, fontSize: 12 },
  editAudChipLabelActive: { color: colors.background },
  editError: { fontFamily: fonts.sans, color: colors.danger, fontSize: 12 },
  editBtnRow: { flexDirection: "row", gap: 10, marginTop: 6 },
  editBtn: {
    flex: 1,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 10,
    paddingVertical: 10,
  },
  editBtnGhost: {
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(255,255,255,0.14)",
  },
  editBtnGhostLabel: { fontFamily: fonts.sansSemiBold, color: colors.ink, fontSize: 13 },
  editBtnPrimary: { backgroundColor: colors.accent },
  editBtnPrimaryLabel: { fontFamily: fonts.sansSemiBold, color: colors.background, fontSize: 13 },
  rankChangePill: {
    alignSelf: "flex-start",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    backgroundColor: colors.accent,
    marginBottom: 6,
  },
  rankChangePillText: {
    color: colors.background,
    fontSize: 11,
    letterSpacing: 1,
    fontFamily: fonts.monoSemiBold,
  },
  ratingBadge: {
    minWidth: 44,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: radii.pill,
    backgroundColor: colors.accent,
    alignItems: "center",
  },
  ratingBadgeText: { color: colors.background, fontFamily: fonts.monoSemiBold, fontSize: 13 },
  cardListBlock: {
    marginHorizontal: spacing.md,
    padding: spacing.md,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: rules.default,
    backgroundColor: colors.background,
    gap: 6,
  },
  cardListName: { color: colors.ink, fontFamily: fonts.serifBold, fontSize: 17, letterSpacing: -0.2 },
  cardListMeta: { color: colors.muted, fontFamily: fonts.mono, fontSize: 11, letterSpacing: 0.5 },
  cardListPreviewRow: { flexDirection: "row", gap: 6, marginTop: 8 },
  cardListPreviewPoster: {
    // Fixed size — previously flex:1 which meant on desktop web each
    // poster ballooned to ~400px wide (viewport / 5) with a 2:3 aspect
    // ratio, filling half the screen. Fixed dimensions keep the row a
    // proper mini-strip on every viewport.
    width: 60,
    height: 90,
    borderRadius: 4,
    overflow: "hidden",
    backgroundColor: colors.surface,
  },
  cardActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 18,
    padding: spacing.md,
    paddingTop: spacing.sm,
  },
  cardAction: { flexDirection: "row", alignItems: "center", gap: 5 },
  cardActionText: { color: colors.muted, fontFamily: fonts.mono, fontSize: 12 },
  cardVisibility: {
    color: colors.muted,
    fontFamily: fonts.monoSemiBold,
    fontSize: 9,
    letterSpacing: 1.2,
  },
  overflowBtn: {
    padding: 4,
    marginLeft: 6,
  },
  overflowMenu: {
    marginHorizontal: spacing.md,
    marginBottom: spacing.sm,
    backgroundColor: colors.surfaceSoft,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: rules.default,
    overflow: "hidden",
  },
  overflowItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 10,
    paddingHorizontal: spacing.md,
  },
  overflowItemText: {
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 13,
  },
  commentsBlock: {
    borderTopWidth: 1,
    borderTopColor: rules.default,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    gap: spacing.sm,
  },
  commentsEmpty: {
    color: colors.muted,
    fontFamily: fonts.sans,
    fontSize: 12,
    fontStyle: "italic",
  },
  commentRow: {
    flexDirection: "row",
    gap: spacing.sm,
    alignItems: "flex-start",
  },
  commentAuthor: {
    color: colors.ink,
    fontFamily: fonts.sansSemiBold,
    fontSize: 12,
    marginBottom: 2,
  },
  commentMeta: {
    color: colors.muted,
    fontFamily: fonts.mono,
    fontSize: 10,
    fontWeight: "400",
  },
  commentBody: {
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 13,
    lineHeight: 18,
  },
  commentComposer: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: spacing.sm,
    marginTop: spacing.xs,
  },
  commentInput: {
    flex: 1,
    minHeight: 36,
    maxHeight: 100,
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 13,
    backgroundColor: colors.surfaceSoft,
    borderRadius: radii.sm,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: rules.default,
  },
  commentSendBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.accent,
    alignItems: "center",
    justifyContent: "center",
  },
  commentSendBtnDisabled: {
    opacity: 0.4,
  },
  saveToast: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginHorizontal: spacing.md,
    marginBottom: spacing.sm,
    paddingHorizontal: spacing.sm,
    paddingVertical: 8,
    backgroundColor: colors.surfaceSoft,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: rules.gold,
  },
  saveToastText: {
    color: colors.ink,
    fontFamily: fonts.sans,
    fontSize: 12,
  },
  composerBackdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.55)",
    justifyContent: "flex-end",
  },
  composerBackdropTap: {
    flex: 1,
  },
  composerSheet: {
    backgroundColor: colors.background,
    borderTopLeftRadius: radii.md,
    borderTopRightRadius: radii.md,
    borderTopWidth: 1,
    borderColor: rules.default,
    padding: spacing.lg,
    gap: spacing.md,
    paddingBottom: spacing.xl,
  },
  composerHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  composerHeading: {
    fontFamily: fonts.serifBold,
    fontSize: 22,
    color: colors.ink,
  },
  composerInput: {
    fontFamily: fonts.sans,
    fontSize: 16,
    color: colors.ink,
    minHeight: 120,
    borderWidth: 1,
    borderColor: rules.default,
    borderRadius: radii.sm,
    padding: spacing.md,
    textAlignVertical: "top",
  },
  composerFooter: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  composerCount: {
    fontFamily: fonts.mono,
    fontSize: 11,
    color: colors.muted,
    letterSpacing: 0.5,
  },
  composerPostBtn: {
    backgroundColor: colors.accent,
    paddingHorizontal: spacing.lg,
    paddingVertical: 10,
    borderRadius: radii.pill,
  },
  composerPostBtnDisabled: {
    opacity: 0.4,
  },
  composerPostText: {
    fontFamily: fonts.sansBold,
    color: colors.background,
    fontSize: 14,
    letterSpacing: 0.4,
  },
  composerErrorText: {
    fontFamily: fonts.sans,
    color: colors.danger ?? "#E74C3C",
    fontSize: 12,
  },
  attachedChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    padding: 8,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: rules.gold,
    backgroundColor: "rgba(255,230,0,0.06)",
  },
  attachedChipPoster: {
    width: 36,
    height: 52,
    borderRadius: 4,
    backgroundColor: colors.surface,
  },
  attachedChipPosterEmpty: {
    justifyContent: "center",
    alignItems: "center",
    borderWidth: 1,
    borderColor: rules.default,
  },
  attachedChipKind: {
    fontFamily: fonts.mono,
    fontSize: 9,
    letterSpacing: 1,
    color: colors.accent,
  },
  attachedChipName: {
    fontFamily: fonts.sansBold,
    fontSize: 14,
    color: colors.ink,
  },
  attachRow: {
    flexDirection: "row",
    gap: spacing.sm,
  },
  attachChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    borderRadius: radii.pill,
    borderWidth: 1,
    borderColor: rules.default,
    backgroundColor: colors.background,
  },
  attachChipActive: {
    backgroundColor: colors.ink,
    borderColor: colors.ink,
  },
  attachChipText: {
    fontFamily: fonts.sansMedium,
    fontSize: 12,
    color: colors.ink,
  },
  attachChipTextActive: {
    color: colors.background,
    fontFamily: fonts.sansBold,
  },
  attachPanel: {
    borderWidth: 1,
    borderColor: rules.default,
    borderRadius: radii.sm,
    padding: spacing.sm,
    gap: spacing.sm,
  },
  attachSearchInput: {
    borderWidth: 1,
    borderColor: rules.default,
    borderRadius: radii.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    fontFamily: fonts.sans,
    color: colors.ink,
    fontSize: 14,
  },
  attachResultRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingVertical: 8,
    paddingHorizontal: 4,
    borderBottomWidth: 1,
    borderBottomColor: rules.default,
  },
  attachResultPoster: {
    width: 32,
    height: 46,
    borderRadius: 4,
    backgroundColor: colors.surface,
  },
  attachResultText: {
    flex: 1,
    fontFamily: fonts.sans,
    fontSize: 13,
    color: colors.ink,
  },
  attachResultSub: {
    fontFamily: fonts.mono,
    fontSize: 10,
    color: colors.muted,
    letterSpacing: 0.5,
    marginTop: 2,
  },
  attachEmpty: {
    fontFamily: fonts.sans,
    fontSize: 12,
    color: colors.muted,
    textAlign: "center",
    paddingVertical: 12,
  },
});
