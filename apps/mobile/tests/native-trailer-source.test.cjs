const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const { act } = React;
const root = path.join(__dirname, '..');

// Exercise the installed iframe library as well as our wrapper: a prop-only
// mock would miss a future dependency change that returns a remote source.
function loadPlayer() {
  const posts = [], injections = [], diagnostics = [];
  const WebView = React.forwardRef(function MockWebView(props, ref) {
    React.useImperativeHandle(ref, () => ({
      postMessage: value => posts.push(JSON.parse(value)),
      injectJavaScript: script => {
        injections.push(script);
        if (script.includes('eventType: \'getCurrentTime\'')) {
          queueMicrotask(() => props.onMessage({ nativeEvent: { data: JSON.stringify({ eventType: 'getCurrentTime', data: 37 }) } }));
        }
      },
    }), [props.onMessage]);
    return React.createElement('WebView', props);
  });
  const native = Object.fromEntries(['ActivityIndicator','Modal','Pressable','Text','View'].map(x => [x, x]));
  Object.assign(native, {
    Platform: { OS: 'ios', select: values => values.ios },
    Linking: { openURL: async () => {} }, StyleSheet: { create: x => x },
    useWindowDimensions: () => ({ width: 390, height: 844 }),
  });
  const mocks = {
    react: React, 'react/jsx-runtime': require('react/jsx-runtime'), 'react-native': native,
    events: require('node:events'),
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
        if (name === './WebView') return { WebView };
        if (name === 'react-native-youtube-iframe') return compile(path.join(root, 'node_modules/react-native-youtube-iframe/src/YoutubeIframe.js'));
        if (name.startsWith('.')) return compile(path.resolve(path.dirname(filename), name + '.js'));
        throw new Error('Unexpected dependency: ' + name);
      },
    }, { filename });
    return exports;
  }
  return { Player: compile(path.join(root, 'src/components/youtube-player.native.tsx')).default, posts, injections, diagnostics };
}

async function mount() {
  const h = loadPlayer();
  const ref = React.createRef();
  let props = { key: 'account-a', videoKey: 'test-video-a', isActive: true, muted: true, width: 390, height: 220, ref };
  await act(async () => { h.screen = renderer.create(React.createElement(h.Player, props)); });
  h.web = () => h.screen.root.findByType('WebView');
  h.update = async change => { props = { ...props, ...change }; await act(async () => h.screen.update(React.createElement(h.Player, props))); };
  h.ready = async () => { await act(async () => h.web().props.onMessage({ nativeEvent: { data: JSON.stringify({ eventType: 'playerReady' }) } })); };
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
    assert.equal(onShouldStartLoadWithRequest({ mainDocumentURL: source.baseUrl + '/' }), true);
    assert.equal(onShouldStartLoadWithRequest({ url: 'https://unrelated.example/' }), false);
    await h.ready();
    assert.ok(h.posts.some(message => message.eventName === 'playVideo'));
    assert.ok(h.posts.some(message => message.eventName === 'muteVideo'));
    await h.update({ muted: false });
    assert.equal(h.posts.at(-1).eventName, 'unMuteVideo');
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
    assert.ok(h.injections.some(script => script.includes('player.seekTo(37, true)')));
    assert.equal(h.web().props.source.uri, undefined);
    await h.update({ isActive: false });
    assert.equal(h.screen.root.findAllByType('WebView').length, 0, 'inactive trailers must make no provider requests');
    await h.update({ isActive: true });
    await h.ready();
    assert.equal(h.web().props.source.baseUrl, 'https://com.seensnap.app');
    const previousInjections = h.injections.length;
    await h.update({ key: 'account-b', videoKey: 'test-video-b' });
    await h.ready();
    assert.ok(h.web().props.source.html.includes('test-video-b'));
    assert.ok(!h.web().props.source.html.includes('test-video-a'));
    assert.ok(!h.injections.slice(previousInjections).some(script => script.includes('player.seekTo(37')));
  } finally { await h.close(); }
});
