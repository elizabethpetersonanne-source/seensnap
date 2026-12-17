const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),ts=require('typescript');
const React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
const {act}=React,root=path.join(__dirname,'..');

test('web uses privacy-enhanced iframe with origin identity while preserving autoplay, sound and recovery',async()=>{
  const calls=[],players=[],container={children:[],appendChild(node){this.children.push(node);},replaceChildren(){this.children=[];}};
  const window={location:{origin:'https://seensnapalpha.netlify.app'},YT:{Player:function(node,options){
    const player={playVideo:()=>calls.push('play'),pauseVideo:()=>calls.push('pause'),mute:()=>calls.push('mute'),unMute:()=>calls.push('unmute'),getCurrentTime:()=>13,getPlayerState:()=>1,seekTo:(n)=>calls.push(['seek',n]),setSize:(...size)=>calls.push(size),destroy:()=>calls.push('destroy')};
    players.push({node,options,player});return player;
  }}};
  const document={createElement:tag=>({tag,style:{}})};
  const cache={};
  function load(file){
    if(cache[file])return cache[file];const exports={};cache[file]=exports;
    vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(root,file),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX}}).outputText,{
      exports,window,document,setTimeout,clearTimeout,setInterval,clearInterval,
      require:n=>{
        if(n==='react'||n==='react/jsx-runtime')return require(n);
        if(n==='react-native')return {View:'View',Text:'Text',Pressable:'Pressable'};
        if(n==='@/lib/trailer-diagnostics')return {trailerDiagnostic(){}};
        if(n.startsWith('@/'))return load('src/'+n.slice(2)+'.ts');
        throw new Error(n);
      },
    });return exports;
  }
  const Player=load('src/components/youtube-player.tsx').default;
  let props={videoKey:'trailer-key',isActive:true,muted:true,width:390,height:220},screen;
  const update=async changes=>{props={...props,...changes};await act(async()=>screen.update(React.createElement(Player,props)));};
  try{
    await act(async()=>{screen=renderer.create(React.createElement(Player,props),{createNodeMock:element=>element.type==='div'?container:null});});
    const first=players[0],url=new URL(first.node.src);
    assert.equal(first.node.tag,'iframe');assert.equal(url.origin,'https://www.youtube-nocookie.com');
    assert.equal(url.searchParams.get('origin'),window.location.origin);assert.equal(url.searchParams.get('enablejsapi'),'1');
    assert.equal(first.node.referrerPolicy,'strict-origin-when-cross-origin');assert.match(first.node.allow,/autoplay/);
    await act(async()=>first.options.events.onReady({target:first.player}));
    assert.deepEqual(calls.slice(-2),['mute','play']);
    await update({muted:false,width:430});
    assert.equal(players.length,1,'resizing/sound changes preserve iframe');
    assert.ok(calls.includes('unmute'));
    await act(async()=>first.options.events.onAutoplayBlocked());
    assert.deepEqual(calls.slice(-2),['mute','play']);
    await act(async()=>first.options.events.onError({data:153}));
    assert.match(screen.root.findAllByType('Text')[0].props.children,/unavailable/);
    await act(async()=>screen.root.findByType('Pressable').props.onPress());
    assert.equal(players.length,2);assert.ok(calls.includes('destroy'));
    assert.equal(new URL(players[1].node.src).origin,'https://www.youtube-nocookie.com');
    await act(async()=>players[1].options.events.onReady({target:players[1].player}));
    await update({isActive:false});assert.equal(calls.at(-1),'pause');
  }finally{if(screen)await act(async()=>screen.unmount());}
});
