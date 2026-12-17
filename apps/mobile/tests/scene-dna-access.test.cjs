const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), React = require('react'), renderer = require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT = true;
const {act} = React;

async function renderSceneDna(data) {
  const calls=[];
  let token='free-member';
  const native=Object.fromEntries(['ActivityIndicator','Image','Pressable','ScrollView','Text','View'].map(x=>[x,x]));
  native.StyleSheet={create:x=>x,absoluteFillObject:{},hairlineWidth:1};
  const mocks={
    react:React,'react/jsx-runtime':require('react/jsx-runtime'),'react-native':native,
    '@expo/vector-icons':{Ionicons:'Icon'},
    'expo-router':{useFocusEffect:callback=>React.useEffect(callback,[callback])},
    'react-native-safe-area-context':{SafeAreaView:'SafeAreaView'},
    '@/components/headers/app-header':{AppHeader:'AppHeader'},
    '@/constants/theme':{colors:{},fonts:{},radii:{},spacing:{}},
    '@/lib/auth':{useAuth:()=>({sessionToken:token})},
    '@/lib/api':{apiRequest:async(route,options)=>{calls.push(route);return typeof data==='function'?data(options.token):data;}},
  };
  const exports={};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname,'../app/scene-dna.tsx'),'utf8'),{
    compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX},
  }).outputText,{exports,require:name=>{assert.ok(name in mocks,`Core SceneDNA must not depend on membership/paywall: ${name}`);return mocks[name];}});
  let screen;
  await act(async()=>{screen=renderer.create(React.createElement(exports.default));});
  return {screen,calls,text:()=>JSON.stringify(screen.toJSON()),
    async select(label){await act(async()=>screen.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel===label).props.onPress());},
    async switchAccount(next){token=next;await act(async()=>screen.update(React.createElement(exports.default,{account:next})));},
    async close(){await act(async()=>screen.unmount());}};
}

test('Free members can view all existing SceneDNA data without a membership lookup or paywall',async()=>{
  const signals=['Character driven','Dry humor','Slow burn','Fourth valid signal'].map(label=>({label,confidence_tier:'strong',evidence_count:8,contributing_titles:[]}));
  const view=await renderSceneDna({has_signal:true,cold_start:null,
    identity:{one_line:'Your character-driven picks stand out.',confidence_tier:'strong',based_on_summary:'Based on your ratings and saves.'},
    signals,movement:[{direction:'rising',label:'Comedy',detail:'More of your recent saves were comedy.',sample_size:8}]});
  try{
    assert.ok(view.text().includes('Your character-driven picks stand out.'));
    await view.select('SIGNALS');
    assert.ok(view.text().includes('Fourth valid signal')); // beyond Overview preview
    await view.select('RECENT CHANGES');
    assert.ok(view.text().includes('More of your recent saves were comedy.'));
    assert.deepEqual(view.calls,['/me/scene-dna']);
    assert.ok(!/Premium|Unlock|locked/.test(view.text()));
  }finally{await view.close();}
});

test('a new Free member sees the real learning state rather than a paid unlock',async()=>{
  const view=await renderSceneDna({has_signal:false,identity:null,signals:[],movement:[],cold_start:{
    saves_current:0,saves_target:3,ratings_current:0,ratings_target:3,swipes_current:0,swipes_target:3,
    next_action_hint:'Rate a title you know to help shape your recommendations.',
  }});
  try{
    assert.ok(view.text().includes('SceneDNA is still forming.'));
    assert.ok(view.text().includes('Rate a title you know'));
    assert.ok(!/Premium|Unlock|locked/.test(view.text()));
  }finally{await view.close();}
});

test('SceneDNA hides previous-account data immediately and ignores late responses after switching or logout',async()=>{
  const dataFor=label=>({has_signal:true,cold_start:null,signals:[],movement:[],identity:{
    one_line:label,confidence_tier:'strong',based_on_summary:'Based on your own activity.',
  }});
  const pending={};
  const view=await renderSceneDna(token=>token==='free-member'?dataFor('Original account private taste'):
    new Promise(resolve=>{pending[token]=resolve;}));
  try{
    assert.ok(view.text().includes('Original account private taste'));
    await view.switchAccount('account-b');
    assert.ok(!view.text().includes('Original account private taste'));
    await view.switchAccount('account-c');
    await act(async()=>pending['account-b'](dataFor('Old late response private taste')));
    assert.ok(!view.text().includes('Old late response private taste'));
    await act(async()=>pending['account-c'](dataFor('Current account private taste')));
    assert.ok(view.text().includes('Current account private taste'));
    await view.switchAccount(null);
    assert.ok(!view.text().includes('Current account private taste'));
    await view.switchAccount('account-d');
    await view.switchAccount(null);
    await act(async()=>pending['account-d'](dataFor('Response after logout private taste')));
    assert.ok(!view.text().includes('Response after logout private taste'));
    assert.equal(view.calls.length,4); // signing out does not request personal data
  }finally{await view.close();}
});
