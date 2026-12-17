/** Web trailer player. The player survives resizing and mute changes. */
import { useEffect, useRef, useState } from "react";
import { View, Text, Pressable } from "react-native";
import { trailerDiagnostic } from "@/lib/trailer-diagnostics";
import { TrailerPlayback, TrailerProgress } from "@/lib/trailer-playback";
import { youtubeEmbedUrl, YOUTUBE_REFERRER_POLICY } from "@/lib/youtube-embed";

export type YoutubePlayerProps = {
  videoKey: string; isActive: boolean; muted: boolean; width: number; height: number;
  showControls?: boolean; onFullScreenChange?: (isFull: boolean) => void;
  onMutedFallback?: () => void; onMuteChange?: (muted: boolean) => void;
};
export type YoutubePlayerHandle = {
  getCurrentTime: () => Promise<number>; seekTo: (seconds: number, allowSeekAhead?: boolean) => void;
};
type Player = {
  playVideo(): void; pauseVideo(): void; mute(): void; unMute(): void;
  getCurrentTime(): number; getPlayerState(): number; seekTo(seconds: number, allowSeekAhead: boolean): void;
  setSize(width: number, height: number): void; destroy(): void;
};
type PlayerAPI = { Player: new (element: HTMLElement, options: {
  events: { onReady(event: { target: Player }): void; onAutoplayBlocked(): void;
    onStateChange(event: { data: number }): void; onError(): void };
}) => Player };
type PlayerWindow = Window & { YT?: PlayerAPI; onYouTubeIframeAPIReady?: () => void };
let apiPromise: Promise<PlayerAPI> | null = null;
function loadPlayer(): Promise<PlayerAPI> {
  const browser = window as PlayerWindow;
  if (browser.YT?.Player) return Promise.resolve(browser.YT);
  if (apiPromise) return apiPromise;
  apiPromise = new Promise((resolve, reject) => {
    const timeout = setTimeout(() => { apiPromise = null; reject(new Error("Player timed out")); }, 15000);
    const previous = browser.onYouTubeIframeAPIReady;
    browser.onYouTubeIframeAPIReady = () => { previous?.(); if (browser.YT) { clearTimeout(timeout); resolve(browser.YT); } };
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.onerror = () => { clearTimeout(timeout); apiPromise = null; script.remove(); reject(new Error("Player unavailable")); };
    document.head.appendChild(script);
  });
  return apiPromise;
}

export default function YouTubePlayerComponent(props: YoutubePlayerProps) {
  const { videoKey, isActive, muted, width, height, showControls = true } = props;
  const container = useRef<HTMLDivElement>(null);
  const player = useRef<Player | null>(null);
  const latest = useRef(props); latest.current = props;
  const [activated, setActivated] = useState(isActive);
  const [notice, setNotice] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const resume = useRef({ key: videoKey, time: 0 });
  const playback = useRef<TrailerPlayback | null>(null);
  useEffect(() => { if (isActive) setActivated(true); }, [isActive]);
  useEffect(() => {
    if (!activated || typeof window === "undefined") return;
    let cancelled = false;
    let monitor: ReturnType<typeof setInterval> | undefined;
    const progress = new TrailerProgress();
    const reported = new Set<string>();
    const report = (state: Parameters<typeof trailerDiagnostic>[0]) => { if (!reported.has(state)) { reported.add(state); trailerDiagnostic(state, attempt); } };
    if (resume.current.key !== videoKey) resume.current = { key: videoKey, time: 0 };
    setNotice(null);
    const controller = new TrailerPlayback(
      () => latest.current.onMutedFallback?.(),
      () => { if (!cancelled) { report("autoplay_blocked"); setNotice("Autoplay is blocked on this device. Tap Play in the video."); } },
    );
    playback.current = controller;
    controller.update(latest.current.isActive, latest.current.muted);
    const timeout = setTimeout(() => { if (!cancelled) { report("load_timeout"); setNotice("The trailer is taking too long to load. Retry or swipe to the next title."); } }, 20000);
    const host = container.current;
    loadPlayer().then((api) => {
      if (cancelled || !host) return;
      const mount = document.createElement("iframe");
      mount.src = youtubeEmbedUrl(videoKey, window.location.origin, showControls);
      mount.title = "YouTube trailer";
      mount.width = String(latest.current.width); mount.height = String(latest.current.height);
      mount.allow = "autoplay; encrypted-media; fullscreen; picture-in-picture";
      mount.allowFullscreen = true; mount.referrerPolicy = YOUTUBE_REFERRER_POLICY;
      mount.style.border = "0";
      host.appendChild(mount);
      player.current = new api.Player(mount, {
        events: {
          onReady: ({ target }) => {
            if (cancelled) return;
            clearTimeout(timeout);
            controller.update(latest.current.isActive, latest.current.muted);
            controller.ready(target);
            if (resume.current.time > 0) target.seekTo(resume.current.time, true);
            monitor = setInterval(() => {
              if (cancelled) return;
              const time = target.getCurrentTime();
              if (Number.isFinite(time) && time > 0) resume.current.time = time;
              const action = progress.sample(latest.current.isActive, target.getPlayerState(), time, Date.now());
              if (action === "retry") {
                // A muted play request is permitted by more mobile browsers.
                target.mute(); latest.current.onMutedFallback?.(); target.playVideo();
              } else if (action === "stalled") {
                report("stalled");
                setNotice("The video isn't loading. Retry this trailer or swipe to the next title.");
              } else if (time > 0 && target.getPlayerState() === 1) setNotice(null);
            }, 1000);
          },
          onAutoplayBlocked: () => { if (!cancelled) controller.blocked(); },
          onStateChange: ({ data }) => { if (!cancelled && data === 1) { report("started"); setNotice(null); } },
          onError: () => { report("player_error"); clearTimeout(timeout); if (!cancelled) setNotice("This trailer is unavailable. Retry or swipe to the next title."); },
        },
      });
    }).catch(() => { clearTimeout(timeout); if (!cancelled) setNotice("Couldn't load the trailer. Retry or swipe to the next title."); });
    return () => { cancelled = true; clearTimeout(timeout); clearInterval(monitor); playback.current = null; player.current?.destroy(); player.current = null; host?.replaceChildren(); };
  }, [videoKey, activated, attempt]);
  useEffect(() => {
    playback.current?.update(isActive, muted);
  }, [muted, isActive]);
  useEffect(() => { player.current?.setSize?.(width, height); }, [width, height]);
  return <View style={{ width, height, backgroundColor: "#000" }}>
    <div ref={container} style={{ width, height }} />
    {notice && isActive ? <View style={{ position: "absolute", bottom: 0, left: 0, right: 0, backgroundColor: "rgba(0,0,0,0.85)", padding: 8 }}>
      <Text accessibilityLiveRegion="polite" style={{ color: "white", fontSize: 12 }}>{notice}</Text>
      <Pressable accessibilityRole="button" onPress={() => { trailerDiagnostic("retry", attempt); setAttempt(n => n + 1); }} style={{ minHeight: 44, justifyContent: "center" }}>
        <Text style={{ color: "white", fontWeight: "600" }}>Retry trailer</Text>
      </Pressable>
    </View> : null}
  </View>;
}
