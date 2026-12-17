/** Privacy-enhanced video embeds still contact YouTube; they are not a no-data guarantee. */
export const YOUTUBE_EMBED_ORIGIN = "https://www.youtube-nocookie.com";
export const NATIVE_YOUTUBE_ORIGIN = "https://com.seensnap.app";
export const YOUTUBE_REFERRER_POLICY = "strict-origin-when-cross-origin";

export function youtubeEmbedUrl(videoId: string, origin: string, controls: boolean, nativeFullscreen = true): string {
  const params = { enablejsapi: "1", playsinline: "1", rel: "0", controls: controls ? "1" : "0", fs: nativeFullscreen ? "1" : "0", origin };
  return `${YOUTUBE_EMBED_ORIGIN}/embed/${encodeURIComponent(videoId)}?${Object.entries(params)
    .map(([key, value]) => `${key}=${encodeURIComponent(value)}`).join("&")}`;
}

/** Owned local wrapper: no account ID, taste profile, or third-party wrapper host. */
export function nativeYoutubeHtml(videoId: string, controls: boolean): string {
  const source = youtubeEmbedUrl(videoId, NATIVE_YOUTUBE_ORIGIN, controls, false).replace(/&/g, "&amp;");
  return `<!doctype html><html><head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="${YOUTUBE_REFERRER_POLICY}">
<style>html,body{margin:0;width:100%;height:100%;background:#000}iframe{display:block;width:100%;height:100%;border:0}</style>
</head><body><iframe id="player" title="YouTube trailer" src="${source}"
allow="autoplay; encrypted-media; fullscreen; picture-in-picture" allowfullscreen
referrerpolicy="${YOUTUBE_REFERRER_POLICY}"></iframe><script>
var player;
function emit(eventType, data, requestId) {
  window.ReactNativeWebView.postMessage(JSON.stringify({eventType:eventType,data:data,requestId:requestId}));
}
function onYouTubeIframeAPIReady() {
  player = new YT.Player('player', {events:{
    onReady:function(){emit('ready');},
    onStateChange:function(event){emit('state',event.data);},
    onError:function(event){emit('error',event.data);},
    onAutoplayBlocked:function(){emit('autoplayBlocked');}
  }});
}
function receive(event) {
  if (event.source && event.source !== window) return;
  try {
    var command = JSON.parse(event.data);
    if (!player) return;
    switch(command.type) {
      case 'play': player.playVideo(); break;
      case 'pause': player.pauseVideo(); break;
      case 'mute': player.mute(); break;
      case 'unmute': player.unMute(); break;
      case 'seek': if (typeof command.seconds === 'number' && isFinite(command.seconds)) player.seekTo(Math.max(0,command.seconds),command.ahead !== false); break;
      case 'time': emit('time',player.getCurrentTime(),command.requestId); break;
    }
  } catch (_) { /* Ignore non-bridge messages from the embedded player. */ }
}
window.addEventListener('message',receive);
document.addEventListener('message',receive);
var script = document.createElement('script');
script.src = 'https://www.youtube.com/iframe_api';
script.onerror = function(){emit('error','load');};
document.head.appendChild(script);
</script></body></html>`;
}
