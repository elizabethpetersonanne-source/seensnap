const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const { act } = React;
const root = path.join(__dirname, '..');

// Exercise the real local iframe bridge and outer player wrapper together.
function loadPlayer() {
  const posts = [], diagnostics = [], external = [];
  const WebView = React.forwardRef(function MockWebView(props, ref) {
    React.useImperativeHandle(ref, () => ({
      postMessage: value => {
        const message=JSON.parse(value); posts.push(message);
        if (message.type === 'time') queueMicrotask(() => props.onMessage({ nativeEvent: { data: JSON.stringify({ eventType: 'time', data: 37, requestId: message.requestId }) } }));
      },
    }), [props.onMessage]);
    return React.createElement('WebView', props);
  });
  const native = Object.fromEntries(['ActivityIndicator','Modal','Pressable','Text','View'].map(x => [x, x]));
  Object.assign(native, {
    Platform: { OS: 'ios', select: values => values.ios },
    Linking: { openURL: async url => external.push(url) }, StyleSheet: { create: x => x },
    useWindowDimensions: () => ({ width: 390, height: 844 }),
  });
  const mocks = {
    react: React, 'react/jsx-runtime': require('react/jsx-runtime'), 'react-native': native,
    'react-native-webview': { WebView },
    'react-native-safe-area-context': { useSafeAreaInsets: () => ({ top: 47, bottom: 34, left: 0, right: 0 }) },
    '@/lib/trailer-diagnostics': { trailerDiagnostic: (...args) => diagnostics.push(args) },
    '@/constants/theme': { colors: { accent: 'gold' } },
  };
  const cache = new Map();
  function compile(filename) {
    if (cache.has(filename)) return cache.get(filename);
    const exports = {};
    cache.set(filename, exports);
    const source = fs.readFileSync(filename, 'utf8');
    const output = ts.transpileModule(source, {
      fileName: filename.endsWith('.js') ? filename + 'x' : filename,
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    vm.runInNewContext(output, {
      exports, console, setTimeout, clearTimeout, setInterval, clearInterval,
      require: name => {
        if (name in mocks) return mocks[name];
        if (name.startsWith('@/')) { const base=path.join(root, 'src', name.slice(2)); return compile(fs.existsSync(base+'.tsx') ? base+'.tsx' : base+'.ts'); }
        if (name.startsWith('.')) return compile(path.resolve(path.dirname(filename), name + '.js'));
        throw new Error('Unexpected dependency: ' + name);
      },
    }, { filename });
    return exports;
  }
  return { Player: compile(path.join(root, 'src/components/youtube-player.native.tsx')).default, posts, diagnostics, external };
}

async function mount() {
  const h = loadPlayer();
  const ref = React.createRef();
  let props = { key: 'account-a', videoKey: 'test-video-a', isActive: true, muted: true, width: 390, height: 220, ref };
  await act(async () => { h.screen = renderer.create(React.createElement(h.Player, props)); });
  h.web = () => h.screen.root.findByType('WebView');
  h.update = async change => { props = { ...props, ...change }; await act(async () => h.screen.update(React.createElement(h.Player, props))); };
  h.ready = async () => { await act(async () => h.web().props.onMessage({ nativeEvent: { data: JSON.stringify({ eventType: 'ready' }) } })); };
  h.close = async () => { await act(async () => h.screen.unmount()); };
  return h;
}

test('native source is bundled HTML with registered app identity and no maintainer-host request', async () => {
  const h = await mount();
  try {
    const { source, onShouldStartLoadWithRequest } = h.web().props;
    assert.equal(source.uri, undefined);
    assert.equal(source.baseUrl, 'https://com.seensnap.app');
    assert.match(source.html, /https:\/\/www\.youtube\.com\/iframe_api/);
    assert.ok(source.html.includes('test-video-a'));
    assert.ok(!source.html.includes('lonelycpp.github.io'));
    const nativeProject = fs.readFileSync(path.join(root, 'ios/SeenSnap.xcodeproj/project.pbxproj'), 'utf8');
    assert.match(nativeProject, /PRODUCT_BUNDLE_IDENTIFIER = "com\.seensnap\.app"/);
    assert.equal(onShouldStartLoadWithRequest({ url: 'about:blank' }), true);
    assert.equal(onShouldStartLoadWithRequest({ url: source.baseUrl + '/', isTopFrame: true }), true);
    assert.equal(onShouldStartLoadWithRequest({ url: 'https://www.youtube-nocookie.com/embed/test-video-a', isTopFrame: false }), true);
    assert.equal(onShouldStartLoadWithRequest({ url: 'https://ad-provider.example/media', isTopFrame: false }), true, 'provider video/ad subframes are not blocked');
    assert.equal(onShouldStartLoadWithRequest({ url: 'https://unrelated.example/', isTopFrame: true }), false);
    assert.deepEqual(h.external, ['https://unrelated.example/']);
    assert.equal(onShouldStartLoadWithRequest({url:'https://www.youtube.com/watch?v=another',isTopFrame:false,navigationType:'click'}),false);
    assert.equal(h.external.at(-1),'https://www.youtube.com/watch?v=another');
    h.web().props.onOpenWindow({nativeEvent:{targetUrl:'https://advertiser.example/'}});
    assert.equal(h.external.at(-1),'https://advertiser.example/');
    assert.equal(h.web().props.incognito,true);
    assert.equal(h.web().props.sharedCookiesEnabled,false);
    const iframe=source.html.match(/<iframe[^>]+src="([^"]+)"/)[1].replace(/&amp;/g,'&');
    assert.equal(new URL(iframe).origin,'https://www.youtube-nocookie.com');
    assert.equal(new URL(iframe).searchParams.get('origin'),source.baseUrl);
    assert.match(source.html,/referrerpolicy="strict-origin-when-cross-origin"/);
    await h.ready();
    assert.ok(h.posts.some(message => message.type === 'play'));
    assert.ok(h.posts.some(message => message.type === 'mute'));
    await h.update({ muted: false });
    assert.deepEqual(h.posts.slice(-2).map(message=>message.type), ['unmute','play']);
    assert.equal(h.web().props.source, source, 'sound change must not reload the player');
  } finally { await h.close(); }
});

test('fullscreen resume, inactive teardown, and account remount retain safe local source', async () => {
  const h = await mount();
  try {
    await h.ready();
    await act(async () => {
      h.screen.root.findAllByType('Pressable').find(node => node.props.accessibilityLabel === 'Expand trailer').props.onPress();
      await new Promise(resolve => setImmediate(resolve));
    });
    assert.equal(h.screen.root.findAllByType('Modal').length, 1);
    await h.ready();
    assert.ok(h.posts.some(message => message.type==='seek' && message.seconds===37 && message.ahead===true));
    assert.equal(h.web().props.source.uri, undefined);
    await h.update({ isActive: false });
    assert.equal(h.screen.root.findAllByType('WebView').length, 0, 'inactive trailers must make no provider requests');
    await h.update({ isActive: true });
    await h.ready();
    assert.equal(h.web().props.source.baseUrl, 'https://com.seensnap.app');
    const previousPosts = h.posts.length;
    await h.update({ key: 'account-b', videoKey: 'test-video-b' });
    await h.ready();
    assert.ok(h.web().props.source.html.includes('test-video-b'));
    assert.ok(!h.web().props.source.html.includes('test-video-a'));
    assert.ok(!h.posts.slice(previousPosts).some(message => message.type==='seek' && message.seconds===37));
  } finally { await h.close(); }
});

test('numeric error 153 is recoverable and audible autoplay falls back without changing sound preference', async () => {
  const h=await mount();
  const send=async(eventType,data)=>act(async()=>h.web().props.onMessage({nativeEvent:{data:JSON.stringify({eventType,data})}}));
  try {
    await h.ready();
    await h.update({muted:false});
    const source=h.web().props.source;
    await send('autoplayBlocked');
    assert.deepEqual(h.posts.slice(-2).map(x=>x.type),['mute','play']);
    assert.equal(h.web().props.source,source,'autoplay recovery must not remount');
    await send('error',153);
    assert.ok(h.screen.root.findByProps({accessibilityLabel:'Retry trailer'}));
    await act(async()=>h.screen.root.findByProps({accessibilityLabel:'Retry trailer'}).props.onPress());
    await h.ready();
    assert.equal(h.web().props.source.baseUrl,'https://com.seensnap.app');
    await h.update({videoKey:'another-title'});
    await h.ready();
    assert.deepEqual(h.posts.slice(-2).map(x=>x.type),['unmute','play'],'next title keeps user sound choice');
  } finally {await h.close();}
});

test('emitted native HTML executes the documented existing-iframe API and bounded command bridge', async () => {
  const h=await mount();
  try {
    const html=h.web().props.source.html, callbacks={}, commands=[], events=[], scripts=[];
    const player={playVideo:()=>commands.push('play'),pauseVideo:()=>commands.push('pause'),mute:()=>commands.push('mute'),unMute:()=>commands.push('unmute'),seekTo:(...args)=>commands.push(args),getCurrentTime:()=>19};
    let options;
    const window={ReactNativeWebView:{postMessage:raw=>events.push(JSON.parse(raw))},addEventListener:(name,fn)=>callbacks[name]=fn};
    const document={addEventListener(){},createElement:()=>({}),head:{appendChild:x=>scripts.push(x)}};
    const context={window,document,JSON,isFinite,YT:{Player:function(id,config){assert.equal(id,'player');options=config;return player;}}};
    vm.createContext(context);
    vm.runInContext(html.match(/<script>([\s\S]+)<\/script>/)[1],context);
    assert.equal(scripts[0].src,'https://www.youtube.com/iframe_api');
    context.onYouTubeIframeAPIReady();
    options.events.onReady(); options.events.onError({data:153}); options.events.onAutoplayBlocked();
    assert.deepEqual(events.map(x=>x.eventType),['ready','error','autoplayBlocked']);
    assert.equal(events[1].data,153);
    for(const type of ['mute','play','pause','unmute']) callbacks.message({data:JSON.stringify({type})});
    assert.deepEqual(commands,['mute','play','pause','unmute']);
    callbacks.message({data:JSON.stringify({type:'time',requestId:7})});
    assert.deepEqual(events.at(-1),{eventType:'time',data:19,requestId:7});
    callbacks.message({data:JSON.stringify({type:'seek',seconds:22,ahead:true})});
    assert.deepEqual(commands.at(-1),[22,true]);
    const count=commands.length;
    callbacks.message({source:{},data:JSON.stringify({type:'play'})});
    callbacks.message({data:JSON.stringify({type:'evaluate',code:'anything'})});
    callbacks.message({data:'not-json'});
    assert.equal(commands.length,count,'foreign/unsupported messages never execute player commands');
  } finally {await h.close();}
});
