const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const {act} = React;
function button(screen, label) {
  return screen.root.findAllByType('Pressable').find(p => p.findAllByType('Text').some(t => t.props.children === label));
}
function setup() {
  const state = new Map(), calls = [], searches = [];
  let failWrite = false, failRead = false;
  const native = Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','View','Modal'].map(n => [n,n]));
  native.StyleSheet = {create: x => x}; native.Linking = {openURL: async () => {}};
  const exports = {};
  const mocks = {
    react: React, 'react/jsx-runtime': require('react/jsx-runtime'), 'react-native': native,
    'react-native-safe-area-context': {SafeAreaView:'SafeAreaView'},
    '@/constants/theme': {colors:{},fonts:{},radii:{},spacing:{}},
    '@/lib/api': {apiRequest: async (url, options) => {
      assert.equal(url, '/me/concierge/consent');
      calls.push({url, ...options});
      if (options.method === 'PUT') {
        if (failWrite) throw new Error('offline');
        const choice = JSON.parse(options.body);
        assert.equal(choice.policy_version, '2026-12-16');
        state.set(options.token, choice.granted);
      } else if (failRead) throw new Error('offline');
      return {granted:state.get(options.token) ?? false, policy_version:'2026-12-16',provider_name:'Google Vertex AI (Gemini)',disclosure:'Your request and a bounded taste summary are shared. This is optional.',available:true};
    }},
  };
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/components/concierge-consent.tsx'),'utf8'), {
    compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX},
  }).outputText, {exports,require:name=>{assert.ok(name in mocks,name);return mocks[name];}});
  function Search({token}) {
    const {requestPermission,dialog}=exports.useConciergeConsent(token);
    const [error,setError]=React.useState(null);
    return React.createElement('View',null,
      React.createElement('Pressable',{onPress:async()=>{try {if(await requestPermission()) searches.push(token);} catch {setError('Privacy information unavailable');}}},React.createElement('Text',null,'Search')),
      error && React.createElement('Text',null,error),dialog);
  }
  return {...exports,Search,state,calls,searches,setFailWrite:v=>{failWrite=v;},setFailRead:v=>{failRead=v;}};
}
async function start(screen) {
  let pending;
  await act(async()=>{pending=button(screen,'Search').props.onPress(); await Promise.resolve();});
  return {pending};
}
test('opening Concierge does not grant or send a search; declining keeps core use available', async()=>{
  const h=setup();let screen;
  await act(async()=>{screen=renderer.create(React.createElement(h.Search,{token:'one'}));});
  try {
    assert.equal(h.calls.length,0,'permission is requested only when Concierge is used');
    const {pending}=await start(screen);
    assert.deepEqual(h.searches,[]);
    assert.equal(h.calls.filter(c=>c.method==='PUT').length,0);
    assert.ok(JSON.stringify(screen.toJSON()).includes('Google Vertex AI (Gemini)'));
    await act(async()=>button(screen,"Don't allow").props.onPress());
    await pending;
    assert.equal(h.state.get('one'),false);
    assert.deepEqual(h.searches,[]);
    assert.ok(button(screen,'Search'),'declining does not remove the surrounding app');
  } finally {await act(async()=>screen.unmount());}
});
test('a failed consent write cannot start a search; explicit successful retry can',async()=>{
  const h=setup();let screen;
  await act(async()=>{screen=renderer.create(React.createElement(h.Search,{token:'one'}));});
  try {
    const {pending}=await start(screen); h.setFailWrite(true);
    await act(async()=>button(screen,'Allow and continue').props.onPress());
    assert.deepEqual(h.searches,[]);
    assert.ok(JSON.stringify(screen.toJSON()).includes("Your choice couldn't be saved"));
    h.setFailWrite(false);
    await act(async()=>button(screen,'Allow and continue').props.onPress()); await pending;
    assert.deepEqual(h.searches,['one']);
    assert.equal(h.state.get('one'),true);
  }finally{await act(async()=>screen.unmount());}
});
test('withdrawing permission is persisted and the next action asks again',async()=>{
  const h=setup();h.state.set('one',true);let screen;
  await act(async()=>{screen=renderer.create(React.createElement(h.ConciergePrivacyPanel,{token:'one'}));});
  try {
    assert.ok(button(screen,'Withdraw permission'));
    await act(async()=>button(screen,'Withdraw permission').props.onPress());
    assert.equal(h.state.get('one'),false);
    assert.ok(JSON.stringify(screen.toJSON()).includes('Not allowed'));
    await act(async()=>screen.update(React.createElement(h.Search,{token:'one'})));
    const {pending}=await start(screen);
    assert.deepEqual(h.searches,[]);
    assert.ok(button(screen,'Allow and continue'));
    await act(async()=>button(screen,'Close').props.onPress()); await pending;
    assert.deepEqual(h.searches,[]);
  }finally{await act(async()=>screen.unmount());}
});
test('account switching cancels an unfinished permission decision without inheritance',async()=>{
  const h=setup();let screen;
  await act(async()=>{screen=renderer.create(React.createElement(h.Search,{token:'one'}));});
  try {
    const first=await start(screen);
    await act(async()=>screen.update(React.createElement(h.Search,{token:'two'})));await first.pending;
    assert.deepEqual(h.searches,[]);
    const second=await start(screen);
    await act(async()=>button(screen,'Allow and continue').props.onPress());await second.pending;
    assert.deepEqual(h.searches,['two']);
    assert.equal(h.state.has('one'),false);
    assert.equal(h.state.get('two'),true);
  }finally{await act(async()=>screen.unmount());}
});
test('server permission is rechecked and unavailable privacy data fails closed',async()=>{
  const h=setup();h.state.set('one',true);let screen;
  await act(async()=>{screen=renderer.create(React.createElement(h.Search,{token:'one'}));});
  try {
    await act(async()=>button(screen,'Search').props.onPress());
    assert.deepEqual(h.searches,['one']);
    h.state.set('one',false);h.setFailRead(true);
    await act(async()=>button(screen,'Search').props.onPress());
    assert.deepEqual(h.searches,['one']);
    assert.ok(JSON.stringify(screen.toJSON()).includes('Privacy information unavailable'));
  }finally{await act(async()=>screen.unmount());}
});
