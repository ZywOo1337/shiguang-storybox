// Dependency-free checks for asynchronous UI state. Browser layout is checked separately.
// Run: node tests/frontend_checks.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {test} from 'node:test';

const appSource=fs.readFileSync(new URL('../web/app.js',import.meta.url),'utf8');
const marker='  // Bootstrap is kept separate so the state-transition checks can run without a browser.';
assert.ok(appSource.includes(marker),'App bootstrap marker must remain explicit.');
const testSource=appSource.slice(0,appSource.indexOf(marker))+`
  globalThis.ui={state,api,route,reader,loadBooks,navigatePage,playNarration,stopNarration,editPage,regenerate,watchJob,retryJob,exportBook,imageLabel,audioLabel,closeModal,capabilityState,renderCapabilities};
})();`;
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
const response=(data,status=200)=>({ok:status>=200&&status<300,status,json:async()=>data,headers:{get:()=>null}});
const flush=async()=>{for(let i=0;i<5;i++)await new Promise(resolve=>setImmediate(resolve));};

function harness(fetcher=async()=>response({})) {
  const elements=new Map(),timers=new Map(),storage=new Map(),calls=[],audio=[];
  let timerId=0;
  class Element {
    constructor(){this.innerHTML='';this.textContent='';this.dataset={};this.style={};this.attributes={};this.listeners={};this.isConnected=true;this.disabled=false;this.values={};this.children=[];const classes=new Set();this.classList={add:(...v)=>v.forEach(c=>classes.add(c)),remove:(...v)=>v.forEach(c=>classes.delete(c)),contains:c=>classes.has(c),toggle:(c,force)=>{const enabled=force??!classes.has(c);if(enabled)classes.add(c);else classes.delete(c);return enabled;}};}
    querySelector(selector){return elements.get(selector)||null;}
    querySelectorAll(selector){return elements.get(`all:${selector}`)||[];}
    setAttribute(name,value){this.attributes[name]=value;}
    replaceChildren(...children){this.children=children;this.innerHTML='';}
    append(...children){this.children.push(...children);}
    remove(){}
    focus(){document.activeElement=this;}
    addEventListener(name,fn){this.listeners[name]=fn;}
    reportValidity(){return true;}
    after(){}
  }
  const document={querySelector:s=>elements.get(s)||null,querySelectorAll:s=>elements.get(`all:${s}`)||[],createElement:()=>new Element(),createTextNode:value=>value,addEventListener(){},body:new Element(),activeElement:new Element(),title:''};
  for(const key of ['#app','#main','#modal-root','#job-banner','#toast-region','#breadcrumb-current'])elements.set(key,new Element());
  const location={origin:'http://localhost:8765',hash:'#home'};
  const window={addEventListener(){},scrollTo(){}};
  class Audio {
    constructor(url){this.url=url;this.pauses=0;this.pending=deferred();audio.push(this);}
    play(){return this.pending.promise;}
    pause(){this.pauses++;}
  }
  class FormData {constructor(form){this.data=form.values;}get(name){return this.data[name]??null;}}
  const context=vm.createContext({document,window,location,Audio,FormData,URL,AbortController,Intl,console,requestAnimationFrame:fn=>fn(),setTimeout:(fn,ms)=>{const id=++timerId;timers.set(id,{fn,ms});return id;},clearTimeout:id=>timers.delete(id),sessionStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},fetch:async(...args)=>{calls.push(args);return fetcher(...args);}});
  vm.runInContext(testSource,context,{filename:'web/app.js'});
  return {ui:context.ui,elements,Element,document,window,location,calls,audio,timers,storage};
}

const book=(id='book-1')=>({id,title:'森林里的勇气',mode:'demo',settings:{name:'小芽',theme:'森林冒险'},revision:1,pages:[{id:1,title:'出发',text:'小芽走进了森林。',audio_url:'/media/story.mp3'}]});

function readingHarness() {
  const env=harness();
  for(const selector of ['.book-spread','.reader-controls','#continuous-audio','#audio-toggle'])env.elements.set(selector,new env.Element());
  env.ui.state.route='read';env.ui.state.currentBook=book();
  env.ui.state.currentBook.pages.push({id:2,title:'找到朋友',text:'小芽找到了新的朋友。'});
  return env;
}

test('a broken motion layer cannot block page changes or leaving the reader',()=>{
  const {ui,window,elements,location}=readingHarness();
  window.StoryMotion=new Proxy({}, {get:()=>()=>{throw new Error('animation unavailable');}});
  ui.navigatePage(1);
  assert.equal(ui.state.page,1);assert.ok(elements.get('#main').innerHTML.includes('小芽找到了新的朋友。'));
  location.hash='#home';ui.route();assert.equal(ui.state.route,'home');assert.equal(ui.state.currentBook,null);
});

test('rapid page changes update content immediately even with a pending visual effect',()=>{
  const {ui,window,elements,calls}=readingHarness();const pending=deferred();
  window.StoryMotion={captureTurn:()=>({direction:1}),turn:()=>pending.promise};
  for(const page of [1,0,1,0]) {ui.navigatePage(page);assert.equal(ui.state.page,page);}
  assert.ok(elements.get('#main').innerHTML.includes('小芽走进了森林。'));
  assert.equal(calls.length,0);pending.resolve();
});

test('mixed-mode media labels use each page source, including legacy reference images',()=>{
  const {ui}=harness();
  assert.equal(ui.imageLabel({mode:'live'},{image_source:'reference'}),'预置主题插画');
  assert.equal(ui.imageLabel({mode:'live'},{image_source:'preset-ai-illustration'}),'预置主题插画');
  assert.equal(ui.imageLabel({mode:'demo'},{image_source:'live'}),'模型生成插画');
  assert.equal(ui.audioLabel({audio_url:'/media/a.mp3',audio_source:'local-windows'}),'本地语音');
  assert.equal(ui.audioLabel({audio_url:null,audio_source:'local-windows'}),'设备朗读');
});

test('route change closes dialogs, clears stale reading state, and stops narration',()=>{
  const {ui,elements,location}=harness();ui.state.currentBook=book();ui.state.route='read';ui.state.modalKind='edit';ui.state.audioPlaying=true;
  elements.get('#app').inert=true;location.hash='#home';ui.route();
  assert.equal(ui.state.route,'home');assert.equal(ui.state.currentBook,null);assert.equal(ui.state.audioPlaying,false);assert.equal(ui.state.modalKind,'');assert.equal(elements.get('#app').inert,false);
});

test('a late book response cannot replace the current route',async()=>{
  const pending=deferred();const {ui,elements}=harness(()=>pending.promise);
  ui.state.renderToken=1;const request=ui.reader('book-1',1);ui.state.renderToken=2;elements.get('#main').innerHTML='新页面';pending.resolve(response(book()));await request;
  assert.equal(ui.state.currentBook,null);assert.equal(elements.get('#main').innerHTML,'新页面');
});

test('an older shelf response cannot overwrite a newer refresh',async()=>{
  const first=deferred(),second=deferred();let count=0;const {ui}=harness(()=>++count===1?first.promise:second.promise);
  const older=ui.loadBooks(),newer=ui.loadBooks();second.resolve(response({books:[book('new')]}));await newer;first.resolve(response({books:[book('old')]}));await older;
  assert.equal(ui.state.books[0].id,'new');
});

test('late audio play resolution after navigation never reactivates playback',async()=>{
  const {ui,audio}=harness();ui.state.route='read';ui.state.currentBook=book();
  const play=ui.playNarration();assert.equal(ui.state.audioLoading,true);ui.stopNarration();ui.state.route='home';audio[0].pending.resolve();await play;
  assert.equal(ui.state.audioPlaying,false);assert.equal(ui.state.audioLoading,false);assert.ok(audio[0].pauses>=2);
});

test('unfinished text edits prevent a regeneration request and focus Save',async()=>{
  const {ui,elements,Element,calls,document}=harness();ui.state.currentBook=book();ui.state.route='read';
  const form=new Element();form.values={title:'出发',text:'我还没有保存的新文字。'};elements.set('#edit-form',form);elements.set('#edit-unsaved',new Element());const save=new Element();elements.set('#edit-form button[type=submit]',save);
  await ui.regenerate('image',new Element());assert.equal(calls.length,0);assert.equal(document.activeElement,save);assert.equal(elements.get('#edit-unsaved').classList.contains('hidden'),false);
});

test('late save updates the shelf but never closes or replaces the new route',async()=>{
  const pending=deferred();const {ui,elements,Element,location}=harness(()=>pending.promise);ui.state.currentBook=book();ui.state.route='read';ui.state.renderToken=1;
  const form=new Element();form.values={title:'新标题',text:'保存后的文字。'};elements.set('#edit-form',form);elements.set('.modal',new Element());ui.editPage();
  const saving=form.listeners.submit({preventDefault(){},currentTarget:form});location.hash='#home';ui.route();const homeMarkup=elements.get('#main').innerHTML;
  const updated=book();updated.pages[0].text='保存后的文字。';pending.resolve(response(updated));await saving;
  assert.equal(ui.state.route,'home');assert.equal(ui.state.currentBook,null);assert.equal(elements.get('#main').innerHTML,homeMarkup);assert.equal(ui.state.books[0].pages[0].text,'保存后的文字。');assert.equal(ui.state.editBusy,false);
});

test('background completion refreshes books without forcing navigation or opening a dialog',async()=>{
  const pending=deferred();const {ui,location,storage}=harness(path=>path.includes('/jobs/')?pending.promise:Promise.resolve(response({books:[book()]})));
  ui.state.route='guide';location.hash='#guide';ui.watchJob('job-1','森林冒险',{foreground:false});assert.equal(storage.size,1);
  pending.resolve(response({id:'job-1',status:'completed',progress:100,book_id:'book-1'}));await flush();
  assert.equal(ui.state.job.status,'completed');assert.equal(ui.state.books[0].id,'book-1');assert.equal(location.hash,'#guide');assert.equal(ui.state.modalKind,'');assert.equal(storage.size,0);
});

test('reconnecting a dropped job queries the same job instead of submitting again',async()=>{
  let count=0;const {ui,calls}=harness(path=>{if(path.includes('/jobs/')){if(++count===1)throw new Error('disconnected');return Promise.resolve(response({id:'job-1',status:'completed',progress:100,book_id:'book-1'}));}return Promise.resolve(response({books:[book()]}));});
  ui.watchJob('job-1','森林冒险',{foreground:false});await flush();assert.equal(ui.state.job.status,'connection-error');ui.retryJob();await flush();
  assert.equal(ui.state.job.status,'completed');assert.equal(calls.filter(([path])=>path==='/api/jobs/job-1').length,2);assert.equal(calls.filter(([,options])=>options?.method==='POST').length,0);
});

test('concurrent exports are serialized, and a failure releases the lock',async()=>{
  const pending=deferred();const {ui,Element,calls}=harness(()=>pending.promise);ui.state.currentBook=book();
  const first=ui.exportBook('video',new Element());await ui.exportBook('pdf',new Element());assert.equal(calls.length,1);assert.equal(ui.state.exportPending.format,'video');
  pending.reject(new Error('导出失败'));await first;assert.equal(ui.state.exportPending,null);
});

test('API validation details are shown as readable messages',async()=>{
  const {ui}=harness(()=>response({detail:[{msg:'请填写主角名字'},{msg:'页数必须是 4 或 6'}]},422));
  await assert.rejects(ui.api('/books',{method:'POST',body:'{}'}),/请填写主角名字；页数必须是 4 或 6/);
});

test('unconfigured online providers do not make local demo look unavailable',()=>{
  const {ui,calls}=harness();ui.state.health={mode:'demo',local_audio_available:false,capabilities:{text:false,image:false,audio:false},integration:{mode:'demo',...Object.fromEntries(['text','image','audio'].map(kind=>[kind,{provider:'openai',model:'example-model',configured:false,active:false,missing:['API_KEY']}]))}};
  for(const kind of ['text','image','audio']){const capability=ui.capabilityState(kind);assert.equal(capability.status,'本地示例');assert.equal(capability.cloudStatus,'未配置');}
  const html=ui.renderCapabilities();assert.match(html,/没有在线凭证也能完成创作、编辑和阅读/);assert.match(html,/不会生成可导出的音频文件/);assert.equal(calls.length,0);
});

test('prepared credentials remain inactive in demo mode and expose readable model details',()=>{
  const {ui,calls}=harness();ui.state.health={mode:'demo',local_audio_available:true,integration:{text:{provider:'bailian',model:'qwen-plus',configured:true,active:false,missing:[]}}};
  const capability=ui.capabilityState('text');assert.equal(capability.status,'本地示例');assert.equal(capability.cloudStatus,'已准备');assert.equal(capability.provider,'阿里云百炼');assert.equal(capability.model,'qwen-plus');assert.equal(capability.active,false);assert.match(ui.renderCapabilities(),/切换模型模式后启用/);assert.equal(calls.length,0);
});

test('live capability status follows active metadata and distinguishes missing modalities',()=>{
  const {ui}=harness();ui.state.health={mode:'live',capabilities:{text:true,image:false,audio:false},integration:{text:{provider:'openai',model:'gpt-4o-mini',configured:true,active:true,missing:[]},image:{provider:'bailian',model:'wan2.6-image',configured:false,active:false,missing:['BAILIAN_WORKSPACE_ID']},audio:{provider:'openai',model:'gpt-4o-mini-tts',configured:false,active:false,missing:['TTS_API_KEY']}}};
  assert.equal(ui.capabilityState('text').status,'已启用');assert.equal(ui.capabilityState('image').status,'未配置');assert.equal(ui.capabilityState('audio').status,'未配置');const html=ui.renderCapabilities();assert.match(html,/当前使用主题参考插画/);assert.match(html,/绘本插画尚缺：应用空间/);assert.match(html,/不代表连接、额度或生成质量已经验证/);
});

test('legacy health responses do not mislabel inactive providers as unconfigured',()=>{
  const {ui}=harness();ui.state.health={mode:'demo',capabilities:{text:false,image:false,audio:false}};
  assert.equal(ui.capabilityState('text').cloudStatus,'待确认');ui.state.health={mode:'live',capabilities:{text:true}};assert.equal(ui.capabilityState('text').status,'已启用');assert.equal(ui.capabilityState('text').configured,true);
});

test('model metadata is escaped and capability rendering never initiates a model request',()=>{
  const {ui,calls}=harness();ui.state.health={mode:'live',integration:{text:{provider:'openai',model:'<img src=x onerror=alert(1)>',configured:true,active:true,missing:[]}}};
  const html=ui.renderCapabilities();assert.ok(html.includes('&lt;img src=x onerror=alert(1)&gt;'));assert.ok(!html.includes('<img src=x'));assert.equal(calls.length,0);
});
