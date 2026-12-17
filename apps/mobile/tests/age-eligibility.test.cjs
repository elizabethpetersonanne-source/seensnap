const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const {act} = React;
function load(file, mocks) {
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX}}).outputText, {exports, console, process: {env: {}}, require: name => {
    if (name === 'react' || name === 'react/jsx-runtime') return require(name);
    assert.ok(name in mocks, name); return mocks[name];
  }});
  return exports;
}
const eligibility = load('src/lib/age-eligibility.ts', {});
const adult = {user_id: 'one', age_eligibility: 'eligible', age_policy_version: eligibility.AGE_POLICY_VERSION, account_status: 'active'};
class ApiError extends Error { constructor(message, detail) { super(message); this.detail = detail; } }
function setup(state) {
  const calls = [], links = [];
  const native = Object.fromEntries(['ActivityIndicator', 'Pressable', 'ScrollView', 'Text', 'View'].map(n => [n, n]));
  native.StyleSheet = {create: x => x}; native.Platform = {OS: 'ios'};
  native.Linking = {openURL: async url => { links.push(url); }};
  const mocks = {
    'expo-apple-authentication': {signInAsync: async () => ({authorizationCode: 'apple-once'})},
    'react-native': native, 'react-native-safe-area-context': {SafeAreaView: 'SafeAreaView'},
    '@/components/confirm-dialog': {ConfirmDialog: 'ConfirmDialog'}, '@/constants/theme': {colors: {}, fonts: {}},
    '@/lib/age-eligibility': eligibility, '@/lib/auth': {useAuth: () => state},
    '@/lib/api': {ApiError, apiRequest: async (path, options) => {calls.push({path, options}); return {apple_reauthorization_required: true};}},
  };
  return {...load('src/components/age-eligibility-gate.tsx', mocks), calls, links};
}
function button(screen, title) {
  return screen.root.findAllByType('Pressable').find(p => p.findAllByType('Text').some(t => t.props.children === title));
}
test('missing, old-policy and restricted accounts cannot mount authenticated feature providers', async () => {
  const state = {sessionToken: 'token', user: null, confirmAge: async () => {}, signOut: async () => {}};
  const {AgeEligibilityBoundary} = setup(state);
  let mounts = 0, screen;
  function Features() { React.useEffect(() => {mounts++;}, []); return React.createElement('Features'); }
  const tree = () => React.createElement(AgeEligibilityBoundary, null, React.createElement(Features));
  await act(async () => { screen = renderer.create(tree()); });
  try {
    for (const user of [{user_id:'legacy'}, {...adult, age_policy_version:'older'}, {...adult, age_eligibility:'restricted'}, {...adult, account_status:'suspended'}]) {
      state.user = user; await act(async () => screen.update(tree()));
      assert.equal(screen.root.findAllByType('Features').length, 0);
    }
    assert.equal(mounts, 0);
    state.user = adult; await act(async () => screen.update(tree()));
    assert.equal(mounts, 1);
    state.user = {user_id: 'next-account'}; await act(async () => screen.update(tree()));
    assert.equal(screen.root.findAllByType('Features').length, 0, 'another account does not inherit adult eligibility');
  } finally { await act(async () => screen.unmount()); }
});
test('failed attestation stays gated and can retry; under-age requires explicit confirmation', async () => {
  const attempts = [];
  const state = {sessionToken:'token', user:{user_id:'one'}, signOut:async()=>{}, confirmAge:async value=>{attempts.push(value); if (attempts.length === 1) throw new ApiError('failed', {message:'Please update SeenSnap.'});}};
  const {AgeEligibilityGate} = setup(state); let screen;
  await act(async()=>{screen=renderer.create(React.createElement(AgeEligibilityGate));});
  try {
    await act(async()=>button(screen, 'I am 18 or older').props.onPress());
    assert.equal(screen.root.findByProps({accessibilityRole:'alert'}).props.children, 'Please update SeenSnap.');
    await act(async()=>button(screen, 'I am under 18').props.onPress());
    assert.deepEqual(attempts, [true], 'opening a confirmation must not mark user underage');
    await act(async()=>screen.root.findByType('ConfirmDialog').props.onConfirm());
    assert.deepEqual(attempts, [true, false]);
  } finally {await act(async()=>screen.unmount());}
});
test('restricted users retain legal/support links and Apple-verified self deletion without feature APIs', async () => {
  let signedOut=0;
  const state={sessionToken:'token',user:{...adult,age_eligibility:'restricted'},confirmAge:async()=>{throw Error('must not attest');},signOut:async()=>{signedOut++;}};
  const {AgeEligibilityGate,calls,links}=setup(state);let screen;
  await act(async()=>{screen=renderer.create(React.createElement(AgeEligibilityGate));});
  try {
    assert.equal(button(screen,'I am 18 or older'),undefined);
    await act(async()=>button(screen,'Privacy').props.onPress());
    await act(async()=>button(screen,'Contact support').props.onPress());
    assert.deepEqual(links,['https://seensnap.app/privacy','mailto:support@seensnap.com']);
    await act(async()=>button(screen,'Delete my account').props.onPress());
    await act(async()=>screen.root.findByType('ConfirmDialog').props.onConfirm());
    assert.deepEqual(calls.map(c=>c.path),['/auth/deletion-requirements','/auth/me']);
    assert.equal(JSON.parse(calls[1].options.body).apple_authorization_code,'apple-once');
    assert.equal(signedOut,1);
  }finally{await act(async()=>screen.unmount());}
});
