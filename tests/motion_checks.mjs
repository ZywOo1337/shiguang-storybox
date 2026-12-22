// Isolated lifecycle checks. This harness does not render or claim visual QA.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {test} from 'node:test';

const source=fs.readFileSync(new URL('../web/motion.js',import.meta.url),'utf8');
const flush=async()=>{await new Promise(resolve=>setImmediate(resolve));};

function harness({reduced=false,compact=false,animateSupported=true}={}) {
  const allAnimations=[],timers=new Map(),media=new Map();let timerId=0;
  class Element {
    constructor(tag='div',classes='') {
      this.tagName=tag.toUpperCase();this.attrs=new Map();this.children=[];this.parentElement=null;this.dataset={};this.events=new Map();this.style={setProperty(){},removeProperty(){}};this._class='';this.textContent='';
      this.className=classes;this.classList={add:(...names)=>{this.className=[...new Set([...this.className.split(/\s+/).filter(Boolean),...names])].join(' ');}};
      if(!animateSupported)this.animate=undefined;
    }
    set className(value){this._class=value;this.attrs.set('class',value);}get className(){return this._class;}
    get isConnected(){return this===document.body||Boolean(this.parentElement?.isConnected);}
    append(...nodes){for(const node of nodes){node.remove();node.parentElement=this;this.children.push(node);}}
    remove(){if(this.parentElement){this.parentElement.children=this.parentElement.children.filter(n=>n!==this);this.parentElement=null;}}
    setAttribute(k,v){this.attrs.set(k,String(v));if(k==='class')this._class=String(v);}
    getAttribute(k){return this.attrs.get(k)??null;}
    removeAttribute(k){this.attrs.delete(k);}
    matches(selector){return selector.split(',').some(part=>{const s=part.trim();if(s==='*')return true;if(s.startsWith('.'))return this.className.split(/\s+/).includes(s.slice(1));if(s.startsWith('['))return this.attrs.has(s.slice(1,-1));return this.tagName===s.toUpperCase();});}
    querySelectorAll(selector){const found=[];const visit=node=>{for(const child of node.children){if(child.matches(selector))found.push(child);visit(child);}};visit(this);return found;}
    querySelector(selector){return this.querySelectorAll(selector)[0]??null;}
    contains(node){return node===this||this.children.some(child=>child.contains(node));}
    cloneNode(deep){const copy=new Element(this.tagName,this.className);copy.attrs=new Map(this.attrs);copy.textContent=this.textContent;if(deep)copy.append(...this.children.map(n=>n.cloneNode(true)));return copy;}
    addEventListener(name,callback){this.events.set(name,callback);}
    removeEventListener(name){this.events.delete(name);}
    animate(frames,options){let resolve,reject;const animation={element:this,frames,options,cancelled:false,finished:new Promise((a,b)=>{resolve=a;reject=b;}),finish:()=>resolve(),cancel(){this.cancelled=true;reject(new Error('cancelled'));}};allAnimations.push(animation);return animation;}
  }
  const docEvents=new Map(),windowEvents=new Map();
  const document={hidden:false,createElement:tag=>new Element(tag),addEventListener:(name,cb)=>docEvents.set(name,cb)};
  document.body=new Element('body');
  const window={matchMedia:query=>{if(!media.has(query))media.set(query,{matches:query.includes('reduced-motion')?reduced:query.includes('max-width')?compact:false,addEventListener(name,cb){this.change=cb;}});return media.get(query);},getComputedStyle:()=>({transform:'none'}),addEventListener:(name,cb)=>windowEvents.set(name,cb)};
  const context=vm.createContext({window,document,requestAnimationFrame:()=>1,cancelAnimationFrame(){},setTimeout:fn=>{const id=++timerId;timers.set(id,fn);return id;},clearTimeout:id=>timers.delete(id),console});
  vm.runInContext(source,context,{filename:'web/motion.js'});
  const spread=()=>{const el=new Element('section','book-spread'),art=new Element('div','spread-art'),text=new Element('div','spread-text');art.append(new Element('img'));const live=new Element('div','page-chapter');live.setAttribute('aria-live','polite');text.append(live);const story=new Element('div','story-text');story.setAttribute('id','story-text');story.textContent='本页故事';const edit=new Element('button','edit-page-btn');edit.setAttribute('data-action','edit-page');text.append(story,edit);el.append(art,text);document.body.append(el);return el;};
  return {motion:window.StoryMotion,Element,document,window,media,timers,allAnimations,spread,docEvents};
}

test('reduced motion leaves content visible and creates no turning overlay',()=>{
  const h=harness({reduced:true});const page=h.spread();h.motion.enter(page,1);h.motion.turn(page,h.motion.captureTurn(page,1));
  assert.equal(h.allAnimations.length,0);assert.equal(page.querySelector('.book-turn'),null);assert.equal(page.querySelector('.story-text').textContent,'本页故事');
});

test('unsupported animation APIs retain the static reader',()=>{
  const h=harness({animateSupported:false}),page=h.spread();h.motion.enter(page,1);h.motion.turn(page,h.motion.captureTurn(page,1));
  assert.equal(h.allAnimations.length,0);assert.equal(page.children.length,2);
});

test('page-turn copies cannot duplicate live IDs, actions or announcements',async()=>{
  const h=harness(),old=h.spread();const snapshot=h.motion.captureTurn(old,1),page=h.spread();old.remove();h.motion.turn(page,snapshot);
  const overlay=page.querySelector('.book-turn');assert.ok(overlay);assert.equal(overlay.getAttribute('aria-hidden'),'true');assert.equal(overlay.inert,true);
  for(const attr of ['id','data-action','aria-live'])assert.equal(overlay.querySelectorAll(`[${attr}]`).length,0);
  assert.ok(page.querySelector('.story-text').getAttribute('id'));assert.equal(page.querySelector('button').getAttribute('data-action'),'edit-page');
  h.motion.stop();await flush();
});

test('finishing a turn removes its temporary DOM and fallback timer',async()=>{
  const h=harness(),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));h.allAnimations[0].finish();await flush();
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(h.timers.size,0);assert.equal(page.querySelector('.story-text').textContent,'本页故事');
});

test('a rapid second turn first releases the previous temporary page',async()=>{
  const h=harness(),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));const first=h.allAnimations[0];
  const next=h.motion.captureTurn(page,-1);assert.equal(page.querySelector('.book-turn'),null);assert.equal(first.cancelled,true);
  h.motion.turn(page,next);assert.equal(page.querySelectorAll('.book-turn').length,1);assert.equal(h.timers.size,1);h.motion.stop();await flush();
});

test('changing reduced-motion preference during a turn releases the overlay',async()=>{
  const h=harness(),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));
  const preference=h.media.get('(prefers-reduced-motion: reduce)');preference.matches=true;preference.change();await flush();
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(h.timers.size,0);assert.ok(h.allAnimations.every(a=>a.cancelled));
});

test('narrow screens use an immediate-content transition with no 3D copy',async()=>{
  const h=harness({compact:true}),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(page.children.length,2);assert.equal(h.allAnimations.length,1);h.motion.stop();await flush();
});

test('leaving the reading container cleans up visual work without altering its text',async()=>{
  const h=harness(),root=new h.Element('main');h.document.body.append(root);const page=h.spread();root.append(page);h.motion.turn(page,h.motion.captureTurn(page,1));h.motion.stop(root);await flush();
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(page.querySelector('.story-text').textContent,'本页故事');assert.equal(h.timers.size,0);
});

test('backgrounding the document releases animation work',async()=>{
  const h=harness(),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));h.document.hidden=true;h.docEvents.get('visibilitychange')();await flush();
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(h.timers.size,0);
});

test('an animation failure cannot leave a cover over the real page',()=>{
  const h=harness(),page=h.spread();const snapshot=h.motion.captureTurn(page,1);
  const create=h.document.createElement;h.document.createElement=tag=>{const el=create(tag);el.animate=()=>{throw new Error('unavailable');};return el;};h.motion.turn(page,snapshot);
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(page.children.length,2);
});

test('refreshing data in one view animates only newly added books',async()=>{
  const h=harness(),root=new h.Element('main'),heading=new h.Element('section','page-heading');h.document.body.append(root);root.append(heading);
  const addBook=id=>{const card=new h.Element('article','book-card'),link=new h.Element('a');link.setAttribute('href','#read/'+id);card.append(link);root.append(card);return card;};
  addBook('a');h.motion.enter(root,1);const previous=h.allAnimations.length;
  const added=addBook('b');h.motion.enter(root,1);assert.equal(h.allAnimations.length,previous+1);assert.equal(h.allAnimations.at(-1).element,added);
  h.motion.stop();await flush();
});

test('a stalled animation still releases its decorative overlay',async()=>{
  const h=harness(),page=h.spread();h.motion.turn(page,h.motion.captureTurn(page,1));
  for(const finish of [...h.timers.values()])finish();await flush();
  assert.equal(page.querySelector('.book-turn'),null);assert.equal(h.timers.size,0);assert.ok(h.allAnimations.every(a=>a.cancelled));
});
