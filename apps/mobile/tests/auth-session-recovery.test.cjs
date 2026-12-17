const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const {act} = React;
class ApiError extends Error { constructor(status) { super(`HTTP ${status}`); this.status = status; } }
function load(file, mocks) {
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: {module:ts.ModuleKind.CommonJS, target:ts.ScriptTarget.ES2022, jsx:ts.JsxEmit.ReactJSX},
  }).outputText, {exports, console, __DEV__:false, process:{env:{EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID:'ios.apps.googleusercontent.com'}}, require: name => {
    if (name === 'react' || name === 'react/jsx-runtime') return require(name);
    assert.ok(name in mocks, name); return mocks[name];
  }});
  return exports;
}
function deferred() { let resolve, reject; const promise = new Promise((yes, no) => {resolve=yes; reject=no;}); return {promise, resolve, reject}; }
const adult = {user_id:'account-a', email:'a@example.invalid', display_name:'A', account_status:'active', age_eligibility:'eligible', age_policy_version:'2026-12-16'};
const second = {...adult, user_id:'account-b', email:'b@example.invalid'};
async function harness(options={}) {
  let auth, screen, mounts=0, verify=options.verify || (async()=>adult), storageFailure=options.storageFailure;
  const store = new Map(options.store || [['session_token','token-a'], ['session_user',JSON.stringify(adult)]]);
  const calls=[], writes=[], deletes=[], authRequests=[];
  const storage = {
    getItem: async key => {if (storageFailure) storageFailure('get',key); return store.get(key) ?? null;},
    setItem: async (key,value) => {if (storageFailure) storageFailure('set',key); writes.push(key); store.set(key,value);},
    deleteItem: async key => {if (storageFailure) storageFailure('delete',key); deletes.push(key); store.delete(key);},
  };
  const native = Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','View'].map(key=>[key,key]));
  native.StyleSheet={create:x=>x}; native.Platform={OS:'ios'}; native.Linking={openURL:async()=>{}};
  const mocks = {
    'expo-apple-authentication':{}, 'expo-constants':{default:{appOwnership:'standalone'}},
    'expo-web-browser':{maybeCompleteAuthSession(){}},
    'expo-auth-session':{ResponseType:{Code:'code',IdToken:'id_token'}, exchangeCodeAsync:async()=>({idToken:'google-identity'})},
    'expo-auth-session/providers/google':{useAuthRequest:()=>[{redirectUri:'callback',codeVerifier:'verifier'},null,async()=>({type:'success',params:{code:'code'}})],discovery:{}},
    'react-native':native, 'react-native-safe-area-context':{SafeAreaView:'SafeAreaView'},
    '@/constants/theme':{colors:{},fonts:{}}, '@/components/confirm-dialog':{ConfirmDialog:'ConfirmDialog'},
    '@/lib/notifications':{deactivatePushToken:async()=>{}}, '@/lib/onboarding':{ONBOARDING_COMPLETED_KEY:'onboarding'},
    '@/lib/analytics':{setAnalyticsToken(){}}, '@/lib/taste-events':{publishTasteChange(){}},
    '@/lib/title-state':{clearTitleStateCache(){}}, '@/lib/recent-searches':{clearRecentSearches:async()=>{}},
    '@/lib/discovery-filter':{clearDiscoveryFilter(){}}, '@/lib/session-storage':storage,
    '@/lib/api':{ApiError, apiRequest:async (url,opts)=>{
      calls.push([url,opts?.token]);
      if(url === '/auth/me') return verify(opts?.token);
      authRequests.push(url); return {access_token:'token-b',token_type:'bearer',user:second};
    }},
  };
  mocks['@/lib/age-eligibility'] = load('src/lib/age-eligibility.ts',{});
  const module = load('src/lib/auth.tsx',mocks);
  mocks['@/lib/auth'] = module;
  const {SessionRecoveryBoundary}=load('src/components/session-recovery-boundary.tsx',mocks);
  const {AgeEligibilityBoundary}=load('src/components/age-eligibility-gate.tsx',mocks);
  function Probe(){auth=module.useAuth();return null;}
  function Protected(){React.useEffect(()=>{mounts++;},[]);return React.createElement('Protected');}
  function SignedIn(){const state=module.useAuth();return state.sessionToken?React.createElement(Protected):React.createElement('SignIn');}
  await act(async()=>{screen=renderer.create(React.createElement(module.AuthProvider,null,
    React.createElement(Probe), React.createElement(SessionRecoveryBoundary,null,
      React.createElement(AgeEligibilityBoundary,null,React.createElement(SignedIn)))));});
  return {get auth(){return auth;},screen,store,calls,writes,deletes,authRequests,get mounts(){return mounts;},
    verifyWith(fn){verify=fn;},failStorage(fn){storageFailure=fn;},
    button(label){return screen.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').some(text=>text.props.children===label));},
    async close(){await act(async()=>screen.unmount());}};
}

for(const [name,error] of [['offline',new TypeError('Network request failed')],['timeout',new Error('Request timed out')],['503',new ApiError(503)],['429',new ApiError(429)],['403',new ApiError(403)]]) {
  test(`cold-start ${name} preserves credentials and retries without trusting cached eligibility`,async()=>{
    const h=await harness({verify:async()=>{throw error;}});
    try {
      assert.equal(h.auth.sessionRecovery,'retry'); assert.equal(h.auth.sessionToken,null); assert.equal(h.auth.user,null);
      assert.equal(h.store.get('session_token'),'token-a'); assert.equal(h.deletes.length,0); assert.equal(h.mounts,0);
      h.verifyWith(async()=>adult);
      await act(async()=>h.button('Retry connection').props.onPress());
      assert.equal(h.auth.sessionRecovery,null);assert.equal(h.auth.sessionToken,'token-a');assert.equal(h.mounts,1);
      assert.equal(h.authRequests.length,0,'recovery uses the existing session, not another provider login');
    }finally{await h.close();}
  });
}

test('verified 401 removes invalid credentials and requires a fresh sign-in',async()=>{
  const h=await harness({verify:async()=>{throw new ApiError(401);}});
  try {
    assert.equal(h.auth.sessionToken,null);assert.equal(h.auth.user,null);assert.equal(h.auth.sessionRecovery,null);
    assert.equal(h.store.has('session_token'),false);assert.equal(h.store.has('session_user'),false);assert.equal(h.mounts,0);
    assert.equal(h.screen.root.findAllByType('SignIn').length,1);
  }finally{await h.close();}
});

test('storage read failure preserves the saved session and has a working retry',async()=>{
  const h=await harness({storageFailure:(op,key)=>{if(op==='get'&&key==='session_token')throw Error('Keychain unavailable');}});
  try {
    assert.equal(h.auth.sessionRecovery,'retry');assert.equal(h.store.get('session_token'),'token-a');assert.equal(h.deletes.length,0);
    h.failStorage(null);await act(async()=>h.auth.retrySession());
    assert.equal(h.auth.sessionToken,'token-a');assert.equal(h.mounts,1);
  }finally{await h.close();}
});

test('401 with failed Keychain cleanup stays recoverable instead of spinning forever',async()=>{
  const h=await harness({verify:async()=>{throw new ApiError(401);},storageFailure:(op)=>{if(op==='delete')throw Error('Keychain unavailable');}});
  try {
    assert.equal(h.auth.sessionRecovery,'retry');assert.equal(h.auth.isLoading,false);assert.equal(h.mounts,0);
    h.failStorage(null);await act(async()=>h.auth.retrySession());
    assert.equal(h.auth.sessionRecovery,null);assert.equal(h.store.has('session_token'),false);
  }finally{await h.close();}
});

test('a profile-cache write failure does not invalidate a verified login',async()=>{
  const h=await harness({storageFailure:(op,key)=>{if(op==='set'&&key==='session_user')throw Error('Storage busy');}});
  try {assert.equal(h.auth.sessionToken,'token-a');assert.equal(h.auth.sessionRecovery,null);assert.equal(h.mounts,1);assert.equal(h.deletes.length,0);}
  finally{await h.close();}
});

test('profile refresh 503 preserves credentials and gates features until server verification',async()=>{
  const h=await harness();
  try {
    assert.equal(h.mounts,1); h.verifyWith(async()=>{throw new ApiError(503);});
    await act(async()=>h.auth.refreshSessionUser());
    assert.equal(h.auth.sessionRecovery,'retry');assert.equal(h.store.get('session_token'),'token-a');assert.equal(h.deletes.length,0);
    assert.equal(h.screen.root.findAllByType('Protected').length,0);
    h.verifyWith(async()=>({...adult,age_eligibility:'restricted'}));await act(async()=>h.auth.retrySession());
    assert.equal(h.auth.user.age_eligibility,'restricted');assert.equal(h.auth.sessionRecovery,null);assert.equal(h.mounts,1,'new restriction remains behind actual age gate');
  }finally{await h.close();}
});

test('sign-out while bootstrap verification is pending cannot resurrect its session',async()=>{
  const pending=deferred(),h=await harness({verify:()=>pending.promise});
  try {
    assert.equal(h.auth.sessionRecovery,'checking');assert.equal(h.mounts,0);
    await act(async()=>h.auth.signOut());
    await act(async()=>pending.resolve(adult));
    assert.equal(h.auth.sessionToken,null);assert.equal(h.auth.sessionRecovery,null);assert.equal(h.store.has('session_token'),false);
    assert.equal(h.store.get('auth_signed_out'),'1');assert.equal(h.mounts,0);
  }finally{await h.close();}
});

for(const lateResult of ['success','401']) {
  test(`late account-A refresh ${lateResult} cannot alter account B or its stored identity`,async()=>{
    const h=await harness(),pending=deferred();let refreshing;
    try {
      h.verifyWith(()=>pending.promise);
      await act(async()=>{refreshing=h.auth.refreshSessionUser();});
      await act(async()=>h.auth.signOut());
      await act(async()=>h.auth.signInWithGoogle());
      await act(async()=>{lateResult==='success'?pending.resolve(adult):pending.reject(new ApiError(401));await refreshing;});
      assert.equal(h.auth.sessionToken,'token-b');assert.equal(h.auth.user.user_id,'account-b');assert.equal(h.auth.sessionRecovery,null);
      assert.equal(h.store.get('session_token'),'token-b');assert.equal(JSON.parse(h.store.get('session_user')).user_id,'account-b');
      assert.equal(h.store.has('auth_signed_out'),false);
    }finally{await h.close();}
  });
}

test('failed explicit sign-out reports recovery and Retry completes sign-out, never restores credentials',async()=>{
  const h=await harness();
  try {
    h.failStorage((op,key)=>{if(op==='set'&&key==='auth_signed_out')throw Error('Keychain unavailable');});
    await act(async()=>{await assert.rejects(h.auth.signOut(),/Keychain unavailable/);});
    assert.equal(h.auth.sessionToken,null);assert.equal(h.auth.sessionRecovery,'retry');assert.equal(h.store.get('session_token'),'token-a');
    const verifies=h.calls.length;h.failStorage(null);await act(async()=>h.auth.retrySession());
    assert.equal(h.auth.sessionRecovery,null);assert.equal(h.store.has('session_token'),false);assert.equal(h.store.get('auth_signed_out'),'1');
    assert.equal(h.calls.length,verifies,'retry does not sign back into a session the user chose to end');
  }finally{await h.close();}
});

test('persisted explicit sign-out is honored even if an old token remains in storage',async()=>{
  const h=await harness({store:[['session_token','token-a'],['auth_signed_out','1']]});
  try {assert.equal(h.auth.sessionToken,null);assert.equal(h.auth.sessionRecovery,null);assert.equal(h.calls.length,0);assert.equal(h.mounts,0);}
  finally{await h.close();}
});

test('stale profile, refresh and sign-out callbacks cannot update or log out the next account',async()=>{
  const h=await harness();
  try {
    const old=h.auth;
    await act(async()=>h.auth.signOut());await act(async()=>h.auth.signInWithGoogle());
    const calls=h.calls.length;
    await act(async()=>{await old.updateSessionUser({display_name:'Account A saved later',avatar_url:'old-photo'});await old.refreshSessionUser();await old.signOut();});
    assert.equal(h.auth.user.user_id,'account-b');assert.equal(h.auth.user.display_name,second.display_name);assert.equal(h.auth.sessionToken,'token-b');
    assert.equal(JSON.parse(h.store.get('session_user')).user_id,'account-b');assert.equal(h.calls.length,calls);
    await act(async()=>h.auth.updateSessionUser({display_name:'B updated',account_status:'suspended',age_eligibility:'restricted',user_id:'forged'}));
    assert.equal(h.auth.user.display_name,'B updated');assert.equal(h.auth.user.user_id,'account-b');
    assert.equal(h.auth.user.account_status,'active');assert.equal(h.auth.user.age_eligibility,'eligible');
  }finally{await h.close();}
});

test('recovery Sign out button works after an active-session refresh fails with 503',async()=>{
  const h=await harness();
  try {
    h.verifyWith(async()=>{throw new ApiError(503);});
    await act(async()=>h.auth.refreshSessionUser());
    assert.equal(h.auth.sessionRecovery,'retry');assert.equal(h.auth.sessionToken,null);
    await act(async()=>h.button('Sign out').props.onPress());
    assert.equal(h.auth.sessionRecovery,null);assert.equal(h.auth.sessionToken,null);
    assert.equal(h.store.has('session_token'),false);assert.equal(h.store.has('session_user'),false);
    assert.equal(h.store.get('auth_signed_out'),'1');assert.equal(h.screen.root.findAllByType('SignIn').length,1);
  }finally{await h.close();}
});
