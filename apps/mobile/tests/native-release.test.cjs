const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const {act} = React;
function load(file, mocks, globals = {}) {
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  }).outputText, { exports, require: name => { assert.ok(name in mocks, name); return mocks[name]; }, ...globals });
  return exports;
}

test('release preflight refuses missing identity, development auth, and insecure APIs', () => {
  const { checkRelease } = require('../scripts/check-native-release.cjs');
  assert.ok(checkRelease({}).length >= 3);
  const env = { EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID: 'ios.apps.googleusercontent.com', SEENSNAP_EXPO_OWNER: 'confirmed-org', SEENSNAP_EAS_PROJECT_ID: '11111111-1111-4111-8111-111111111111', EXPO_PUBLIC_API_BASE_URL: 'https://api.example.invalid/api/v1' };
  assert.equal(checkRelease(env).length, 0);
  assert.ok(checkRelease({...env, EXPO_PUBLIC_ENABLE_DEV_AUTH: 'true'}).length);
  assert.ok(checkRelease({...env, EXPO_PUBLIC_API_BASE_URL: 'http://localhost:8000/api/v1'}).length);
});

test('billing builds fail closed on missing, Test Store or server keys without leaking the value', () => {
  const { checkRelease } = require('../scripts/check-native-release.cjs');
  const { testflight, 'billing-device': device } = require('../eas.json').build;
  assert.equal(device.distribution, 'internal');
  assert.equal(device.extends, 'testflight');
  assert.equal(testflight.environment, 'preview');
  assert.notEqual(device.env.EXPO_PUBLIC_API_BASE_URL, testflight.env.EXPO_PUBLIC_API_BASE_URL);
  for (const profile of [device.env, {EAS_BUILD_PROFILE:'testflight'}]) {
    const env = {...testflight.env, ...profile, EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID:'ios.apps.googleusercontent.com'};
    for (const key of ['', 'sk_' + 's'.repeat(28), 'test_' + 't'.repeat(28)]) {
      const errors = checkRelease({...env, EXPO_PUBLIC_REVENUECAT_APPLE_KEY:key});
      assert.ok(errors.some(message => message.includes('REVENUECAT')));
      if (key) assert.ok(!errors.join('').includes(key));
    }
    assert.deepEqual(checkRelease({...env, EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_' + 'a'.repeat(27)}), []);
  }
});

test('a rejected startup font load still opens the app instead of spinning forever', async () => {
  let fontResult = [false, null];
  const mocks = Object.fromEntries([
    'expo-router', 'expo-notifications', '@/lib/session-storage',
    '@expo-google-fonts/bodoni-moda', '@expo-google-fonts/ibm-plex-mono',
    '@/lib/return-path', '@/components/detail-navigation', '@/components/did-you-watch-prompt',
    '@/lib/api', '@/lib/backdrop-pool', '@/lib/onboarding', '@/lib/unread-notifications',
    '@/lib/unread-messages', '@/lib/notifications', '@/components/age-eligibility-gate', '@/components/session-recovery-boundary',
  ].map(name => [name, {}]));
  const mod = load('app/_layout.tsx', {
    ...mocks, react: React, 'react/jsx-runtime': require('react/jsx-runtime'),
    '@expo-google-fonts/instrument-sans': { useFonts: () => fontResult },
    'react-native': { StyleSheet: {create: x => x}, View: 'View', ActivityIndicator: 'ActivityIndicator' },
    '@/constants/theme': {colors: {}},
    '@/lib/auth': {AuthProvider: () => React.createElement('Application')},
  });
  let screen;
  try {
    await act(async () => { screen = renderer.create(React.createElement(mod.default)); });
    assert.equal(screen.root.findAllByType('ActivityIndicator').length, 1);
    fontResult = [false, new Error('Font failed to load')];
    await act(async () => screen.update(React.createElement(mod.default)));
    assert.equal(screen.root.findAllByType('ActivityIndicator').length, 0);
    assert.equal(screen.root.findAllByType('Application').length, 1);
  } finally { if (screen) await act(async () => screen.unmount()); }
});

test('native purchase identity stays bound throughout a purchase and account switch', async () => {
  const first = '11111111-1111-4111-8111-111111111111', second = '22222222-2222-4222-8222-222222222222';
  let uid, releasePurchase; const events = [];
  const sdk = { configure: x => { uid=x.appUserID; events.push(['configure',uid]); }, getAppUserID: async()=>uid,
    logIn: async id => { uid=id; events.push(['login',id]); },
    purchasePackage: async()=> { events.push(['purchase-start',uid]); await new Promise(resolve=>releasePurchase=resolve); events.push(['purchase-end',uid]); },
    restorePurchases: async()=> { events.push(['restore',uid]); },
  };
  const lib = load('src/lib/purchases.native.ts', {'./session-storage':{getItem:async()=>null,setItem:async()=>{},deleteItem:async()=>{}},'expo-constants': {default:{appOwnership:'standalone'}}, 'react-native':{Platform:{OS:'ios'}}, 'react-native-purchases':{default:sdk}},
    {process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
  const buying=lib.buyPackage(first, {}); await new Promise(resolve=>setImmediate(resolve));
  const restoring=lib.restoreStorePurchases(second); await new Promise(resolve=>setImmediate(resolve));
  assert.equal(uid,first); releasePurchase(); await Promise.all([buying,restoring]);
  assert.deepEqual(JSON.parse(JSON.stringify(events)), [['configure',first],['purchase-start',first],['purchase-end',first],['login',second],['restore',second]]);
});

test('missing Apple SDK key cannot invoke purchase or restore', async () => {
  const lib = load('src/lib/purchases.native.ts', {'./session-storage':{},'expo-constants':{default:{appOwnership:'standalone'}},'react-native':{Platform:{OS:'ios'}}}, {process:{env:{}}});
  assert.equal(lib.nativePurchasesAvailable,false);
  await assert.rejects(lib.restoreStorePurchases('11111111-1111-4111-8111-111111111111'), /not available/);
});

async function authHarness({ configured=true, result={type:'cancel'}, exchangeFails=false }={}) {
  let auth, screen; const requests=[];
  const hooks={};
  const authModule=load('src/lib/auth.tsx', {
    react:React, 'react/jsx-runtime': require('react/jsx-runtime'),
    'expo-apple-authentication':{}, 'expo-constants':{default:{appOwnership:'standalone'}},
    'expo-web-browser':{maybeCompleteAuthSession(){}},
    'expo-auth-session':{ResponseType:{IdToken:'id_token',Code:'code'}, exchangeCodeAsync:async()=>{if(exchangeFails)throw new Error('exchange failed');return {idToken:'verified-google-token'};}},
    'expo-auth-session/providers/google':{useAuthRequest:()=>[{redirectUri:'callback',codeVerifier:'verifier'}, null, async()=>result],discovery:{}},
    'react-native':{Platform:{OS:'ios'}},
    '@/lib/age-eligibility':{AGE_POLICY_VERSION:'2026-12-16'},
    '@/lib/notifications':{deactivatePushToken:async()=>{}}, '@/lib/onboarding':{ONBOARDING_COMPLETED_KEY:'onboarding'},
    '@/lib/analytics':{setAnalyticsToken(){}}, '@/lib/taste-events':{publishTasteChange(){}}, '@/lib/title-state':{clearTitleStateCache(){}},
    '@/lib/recent-searches':{clearRecentSearches:async()=>{}}, '@/lib/session-storage':{getItem:async()=>null,setItem:async()=>{},deleteItem:async()=>{}},
    '@/lib/api':{apiRequest:async(p,o)=>{requests.push(p);return {access_token:'seen-token',user:{user_id:'user',email:'user@example.invalid'}};}},
  }, { __DEV__:false, process:{env: configured?{EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID:'ios.apps.googleusercontent.com'}:{} } });
  function Child(){auth=authModule.useAuth();return null;}
  await act(async()=>{screen=renderer.create(React.createElement(authModule.AuthProvider,null,React.createElement(Child)));});
  return { get auth(){return auth;}, requests, async close(){await act(async()=>screen.unmount());} };
}

test('release auth cannot fall back to dev or demo accounts',async()=>{
  const h=await authHarness({configured:false});
  try {
    await assert.rejects(h.auth.signInWithGoogle(),/not available/);
    await assert.rejects(h.auth.signInWithDevEmail('test@example.invalid'),/local development/);
    await act(async()=>{await assert.rejects(h.auth.signInDemo(),/local development/);});
    assert.equal(h.requests.length,0);
  } finally {await h.close();}
});

test('native Google code exchange errors reach the caller and clear loading',async()=>{
  const h=await authHarness({result:{type:'success',params:{code:'one-use-code'}},exchangeFails:true});
  try {
    await act(async()=>{await assert.rejects(h.auth.signInWithGoogle(),/exchange failed/);});
    assert.equal(h.auth.isLoading,false); assert.equal(h.auth.sessionToken,null);assert.equal(h.requests.length,0);
  } finally {await h.close();}
});

test('Google cancellation is quiet; successful code exchange uses the real endpoint',async()=>{
  let h=await authHarness();
  try {await act(async()=>h.auth.signInWithGoogle());assert.equal(h.requests.length,0);assert.equal(h.auth.isLoading,false);}finally{await h.close();}
  h=await authHarness({result:{type:'success',params:{code:'one-use-code'}}});
  try {await act(async()=>h.auth.signInWithGoogle());assert.deepEqual(h.requests,['/auth/google']);assert.equal(h.auth.sessionToken,'seen-token');}finally{await h.close();}
});

async function premiumHarness(options={}) {
  let screen, token='account-a', answer={tier:'free',sources:[],is_beta:false,verified:true,expires_at:null}, sync=async()=>answer;
  const pendingStates=new Map(options.pendingState?[['account-a',options.pendingState]]:[]);
  const config={available:true,purchases_enabled:true,purchase_allowed:true,product_ids:['monthly'],sandbox_tester:true};
  Object.assign(config,options.config);
  const packageValue={identifier:'monthly',packageType:'MONTHLY',product:{identifier:'monthly',priceString:'$4.99',subscriptionPeriod:'P1M'}};
  const native=Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','View'].map(x=>[x,x]));
  native.AppState={addEventListener:()=>({remove(){}})};native.Linking={openURL:async()=>{}};
  const mod=load('app/settings/premium.tsx',{
    react:React,'react/jsx-runtime':require('react/jsx-runtime'),'react-native':native,
    'expo-router':{useFocusEffect:callback=>React.useEffect(callback,[callback])},
    'react-native-safe-area-context':{SafeAreaView:'SafeAreaView'},'@/components/headers/app-header':{AppHeader:'AppHeader'},
    '@/constants/theme':{colors:{},fonts:{}},'@/lib/auth':{useAuth:()=>({sessionToken:token,user:{user_id:token}})},
    '@/lib/api':{apiRequest:async(url)=>url==='/billing/config'?{...config}:sync()},
    '@/lib/entitlement':{fetchEntitlement:async()=>options.membership||({tier:'free',sources:[],is_beta:false,verified:true,expires_at:null})},
    '@/lib/membership-events':{membershipChanged(){}},
    '@/lib/purchases':{nativePurchasesAvailable:true,storePackages:async()=>options.packages||[packageValue],buyPackage:async id=>{pendingStates.set(id,'verification');},restoreStorePurchases:async()=>({hasActiveSubscriptions:!!options.storeHasActive}),hasPendingPurchase:async id=>pendingStates.has(id),pendingPurchaseReason:async id=>pendingStates.get(id)||null,clearPendingPurchase:async id=>{pendingStates.delete(id);}},
  },{process:{env:options.env??{}}});
  await act(async()=>{screen=renderer.create(React.createElement(mod.default));});
  const text=()=>JSON.stringify(screen.toJSON());
  const button=label=>screen.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').flatMap(x=>x.props.children).flat(Infinity).join('').includes(label));
  return {screen,text,button,setSync(fn){sync=fn;},async switchAccount(){token='account-b';await act(async()=>screen.update(React.createElement(mod.default,{update:1})));},async close(){await act(async()=>screen.unmount());}};
}

test('only the internal billing build identifies an unlisted Free account; restore cannot unlock buying',async()=>{
  const config={sandbox_tester:false,purchases_enabled:false,purchase_allowed:false};
  const env={EXPO_PUBLIC_API_BASE_URL:'https://billing-sandbox---seensnap-api-staging-7znwtd6zta-uc.a.run.app/api/v1'};
  const h=await premiumHarness({config,env});
  try {
    assert.ok(h.text().includes('Billing test account ID'));
    assert.ok(h.text().includes('account-a'));
    await h.switchAccount();
    assert.ok(!h.text().includes('account-a') && h.text().includes('account-b'));
    await act(async()=>h.button('Restore purchases').props.onPress());
    assert.equal(h.button('Monthly Premium'),undefined);
  } finally {await h.close();}
  for(const options of [{config},{env}]) {
    const other=await premiumHarness(options);
    try {assert.ok(!other.text().includes('Billing test account ID'));} finally {await other.close();}
  }
});

test('Apple success cannot claim Premium until server verification; pending purchase keeps restore available',async()=>{
  const h=await premiumHarness();
  try {
    await act(async()=>h.button('Monthly Premium').props.onPress());
    assert.ok(h.text().includes('Verification is still pending'));
    assert.ok(!h.text().includes('Premium is active'));
    assert.equal(h.button('Monthly Premium').props.disabled,true);
    assert.equal(h.button('Restore purchases').props.disabled,false);
    h.setSync(async()=>({tier:'premium',sources:['purchase'],verified:true,is_beta:false,expires_at:'2026-12-15'}));
    await act(async()=>h.button('Restore purchases').props.onPress());
    assert.ok(h.text().includes('Premium is active'));
  } finally {await h.close();}
});

test('late purchase confirmation cannot update the next account or leave its controls stuck',async()=>{
  const h=await premiumHarness();let resolveSync;
  try {
    h.setSync(()=>new Promise(resolve=>resolveSync=resolve));
    await act(async()=>h.button('Monthly Premium').props.onPress());
    await h.switchAccount();
    await act(async()=>resolveSync({tier:'premium',sources:['purchase'],verified:true,is_beta:false,expires_at:null}));
    assert.ok(!h.text().includes('Premium is active'));
    assert.equal(h.button('Monthly Premium').props.disabled,false);
  } finally {await h.close();}
});

test('pending purchase survives SDK reload and prevents a second purchase until verified', async()=>{
  const storage=new Map();let attempts=0,fail=true;
  const uid='11111111-1111-4111-8111-111111111111';
  const mocks={'./session-storage':{getItem:async key=>storage.get(key)||null,setItem:async(key,value)=>storage.set(key,value),deleteItem:async key=>storage.delete(key)},
    'expo-constants':{default:{appOwnership:'standalone'}},'react-native':{Platform:{OS:'ios'}},
    'react-native-purchases':{default:{configure(){},getAppUserID:async()=>uid,purchasePackage:async()=>{attempts++;if(fail)throw {code:'20'};}}}};
  let lib=load('src/lib/purchases.native.ts',mocks,{process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
  await assert.rejects(lib.buyPackage(uid,{}));
  assert.equal(await lib.hasPendingPurchase(uid),true);
  lib=load('src/lib/purchases.native.ts',mocks,{process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
  await assert.rejects(lib.buyPackage(uid,{}),/Restore your pending purchase/);
  assert.equal(attempts,1);
  await lib.clearPendingPurchase(uid);fail=false;
  await lib.buyPackage(uid,{});
  assert.equal(attempts,2);
  assert.equal(await lib.hasPendingPurchase(uid),true); // still requires server verification
});

test('Apple cancellation clears pending marker without granting access',async()=>{
  const storage=new Map(),uid='11111111-1111-4111-8111-111111111111';
  const lib=load('src/lib/purchases.native.ts',{
    './session-storage':{getItem:async key=>storage.get(key)||null,setItem:async(key,value)=>storage.set(key,value),deleteItem:async key=>storage.delete(key)},
    'expo-constants':{default:{appOwnership:'standalone'}},'react-native':{Platform:{OS:'ios'}},
    'react-native-purchases':{default:{configure(){},purchasePackage:async()=>{throw {userCancelled:true};}}}},
    {process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
  await assert.rejects(lib.buyPackage(uid,{}));
  assert.equal(await lib.hasPendingPurchase(uid),false);
});

test('definitive pre-payment rejections permit retry while receipt/network failures stay pending',async()=>{
  for(const code of ['3','4','5','14','18','19','23','24','26','28','34','10','20']){
    const storage=new Map(),uid='11111111-1111-4111-8111-111111111111';let failure=code,attempts=0;
    const lib=load('src/lib/purchases.native.ts',{
      './session-storage':{getItem:async key=>storage.get(key)||null,setItem:async(key,value)=>storage.set(key,value),deleteItem:async key=>storage.delete(key)},
      'expo-constants':{default:{appOwnership:'standalone'}},'react-native':{Platform:{OS:'ios'}},
      'react-native-purchases':{default:{configure(){},getAppUserID:async()=>uid,purchasePackage:async()=>{attempts++;if(failure)throw {code:failure};}}}},
      {process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
    await assert.rejects(lib.buyPackage(uid,{}));
    const pending=['10','20'].includes(code);
    assert.equal(await lib.hasPendingPurchase(uid),pending,code);
    failure=null;
    if(pending){await assert.rejects(lib.buyPackage(uid,{}),/Restore your pending purchase/);assert.equal(attempts,1);}
    else{await lib.buyPackage(uid,{});assert.equal(attempts,2);}
  }
});

test('explicit empty restore recovers a pre-payment network failure but not deferred approval',async()=>{
  for(const pendingState of ['verification','approval']){
    const h=await premiumHarness({pendingState});
    try{
      assert.equal(h.button('Monthly Premium').props.disabled,true);
      await act(async()=>h.button('Restore purchases').props.onPress());
      assert.equal(h.button('Monthly Premium').props.disabled,pendingState==='approval');
      if(pendingState==='approval')assert.ok(h.text().includes('still awaiting approval'));
    }finally{await h.close();}
  }
});

test('active Apple subscription cannot clear verification merely because another SeenSnap account is Free',async()=>{
  const h=await premiumHarness({pendingState:'verification',storeHasActive:true});
  try{
    await act(async()=>h.button('Restore purchases').props.onPress());
    assert.equal(h.button('Monthly Premium').props.disabled,true);
    assert.ok(h.text().includes('could not be verified for this SeenSnap account'));
  }finally{await h.close();}
});

test('current offering filters exact approved products and puts annual first',async()=>{
  const pack=(identifier,subscriptionPeriod)=>({identifier,product:{identifier,subscriptionPeriod}});
  const lib=load('src/lib/purchases.native.ts',{
    './session-storage':{},'expo-constants':{default:{appOwnership:'standalone'}},'react-native':{Platform:{OS:'ios'}},
    'react-native-purchases':{default:{configure(){},getOfferings:async()=>({current:{availablePackages:[pack('monthly','P1M'),pack('unknown','P1Y'),pack('annual','P1Y')]}})}}},
    {process:{env:{EXPO_PUBLIC_REVENUECAT_APPLE_KEY:'appl_test_public'}}});
  const packages=await lib.storePackages('11111111-1111-4111-8111-111111111111',['monthly','annual']);
  assert.deepEqual(Array.from(packages,x=>x.identifier),['annual','monthly']);
});

test('lifetime membership is clear and does not offer another paid purchase',async()=>{
  const h=await premiumHarness({membership:{tier:'premium',is_lifetime:true,is_beta:false,sources:['founder_lifetime'],verified:true,expires_at:null},config:{purchase_allowed:false}});
  try{
    assert.ok(h.text().includes('Lifetime Premium'));
    assert.ok(!h.text().includes('during beta'));
    assert.equal(h.button('Monthly Premium'),undefined);
    assert.ok(h.button('Subscription Terms'));
    assert.ok(h.button('Contact support'));
  }finally{await h.close();}
});

test('annual plan uses actual StoreKit price with clear full-year billing and equal Free recommendation quality',async()=>{
  const h=await premiumHarness({packages:[{identifier:'annual',product:{identifier:'annual',subscriptionPeriod:'P1Y',priceString:'€42,99'}}]});
  try{
    assert.ok(h.text().includes('€42,99'));
    assert.ok(h.text().includes('Recommended'));
    assert.ok(h.text().includes('charged upfront for a full year'));
    assert.ok(h.text().includes('just as personalized on either plan'));
    assert.ok(h.text().includes("don't use your allowance"));
    assert.ok(!h.text().includes('$39.99'));
  }finally{await h.close();}
});
