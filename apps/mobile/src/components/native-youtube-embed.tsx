import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { Linking } from "react-native";
import { WebView, type WebViewMessageEvent } from "react-native-webview";
import { nativeYoutubeHtml, NATIVE_YOUTUBE_ORIGIN } from "@/lib/youtube-embed";

export type NativeYoutubeHandle = {
  getCurrentTime(): Promise<number>;
  seekTo(seconds: number, allowSeekAhead?: boolean): void;
};
type Props = {
  videoId: string; play: boolean; mute: boolean; width: number; height: number; showControls: boolean;
  onReady(): void; onChangeState(state: string): void; onError(code: string | number): void;
  onAutoplayBlocked(): void;
};
const states: Record<number, string> = { [-1]: "unstarted", 0: "ended", 1: "playing", 2: "paused", 3: "buffering", 5: "video_cued" };

/** OS WebView + documented iframe API, with nonpersistent storage and cookie sharing disabled. */
export default forwardRef<NativeYoutubeHandle, Props>(function NativeYoutubeEmbed(props, ref) {
  const web = useRef<WebView>(null);
  const [ready, setReady] = useState(false);
  const nextRequest = useRef(0);
  const pending = useRef(new Map<number, { resolve(value: number): void; reject(error: Error): void; timer: ReturnType<typeof setTimeout> }>());
  const source = useMemo(() => ({ html: nativeYoutubeHtml(props.videoId, props.showControls), baseUrl: NATIVE_YOUTUBE_ORIGIN }), [props.videoId, props.showControls]);
  const send = (command: Record<string, unknown>) => web.current?.postMessage(JSON.stringify(command));
  useEffect(() => {
    if (!ready) return;
    send({ type: props.mute ? "mute" : "unmute" });
    send({ type: props.play ? "play" : "pause" });
  }, [ready, props.play, props.mute]);
  useEffect(() => {
    setReady(false);
    return () => {
      for (const request of pending.current.values()) { clearTimeout(request.timer); request.reject(new Error("Trailer closed")); }
      pending.current.clear();
    };
  }, [source]);
  useImperativeHandle(ref, () => ({
    getCurrentTime() {
      if (!ready) return Promise.reject(new Error("Trailer is not ready"));
      return new Promise<number>((resolve, reject) => {
        const requestId = ++nextRequest.current;
        const timer = setTimeout(() => { pending.current.delete(requestId); reject(new Error("Trailer position timed out")); }, 1000);
        pending.current.set(requestId, { resolve, reject, timer });
        send({ type: "time", requestId });
      });
    },
    seekTo(seconds, ahead = true) { if (Number.isFinite(seconds)) send({ type: "seek", seconds: Math.max(0, seconds), ahead }); },
  }), [ready]);
  function onMessage(event: WebViewMessageEvent) {
    let message: { eventType?: string; data?: unknown; requestId?: number };
    try { message = JSON.parse(event.nativeEvent.data); } catch { return; }
    if (!message || typeof message !== "object") return;
    switch (message.eventType) {
      case "ready": setReady(true); props.onReady(); break;
      case "state": if (typeof message.data === "number") props.onChangeState(states[message.data] ?? "unknown"); break;
      case "error": props.onError(typeof message.data === "number" ? message.data : "load"); break;
      case "autoplayBlocked": props.onAutoplayBlocked(); break;
      case "time": {
        const request = pending.current.get(message.requestId ?? -1);
        if (!request) break;
        clearTimeout(request.timer); pending.current.delete(message.requestId!);
        if (typeof message.data === "number" && Number.isFinite(message.data)) request.resolve(Math.max(0, message.data));
        else request.reject(new Error("Invalid trailer position"));
      }
    }
  }
  function openExternal(url: string) {
    if (/^https?:\/\//i.test(url)) void Linking.openURL(url).catch(() => {});
  }
  return <WebView ref={web} source={source} onMessage={onMessage}
    style={{ width: props.width, height: props.height, backgroundColor: "#000" }}
    originWhitelist={["*"]} allowsFullscreenVideo allowsInlineMediaPlayback mediaPlaybackRequiresUserAction={false}
    sharedCookiesEnabled={false} incognito
    onError={() => props.onError("load")} onHttpError={() => props.onError("load")}
    onOpenWindow={event => openExternal(event.nativeEvent.targetUrl)}
    onShouldStartLoadWithRequest={request => {
      // Subframe navigations must remain available for YouTube playback and ads.
      if (request.isTopFrame === false && request.navigationType !== "click") return true;
      const url = request.url;
      if (url === "about:blank" || url === NATIVE_YOUTUBE_ORIGIN || url.startsWith(`${NATIVE_YOUTUBE_ORIGIN}/`)) return true;
      // External video/advertiser links leave the player in the system browser.
      // Do not block ads, strip parameters or offer arbitrary browsing inside the app.
      openExternal(url);
      return false;
    }} />;
});
