'use strict';

(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const motion = (method, ...args) => {
    try { return window.StoryMotion?.[method]?.(...args); }
    catch { /* Motion failure must never block reading, saving or navigation. */ }
  };
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const icons = {
    home:'<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    create:'<path d="m16 3 5 5-12 12-6 1 1-6Z"/><path d="m13 6 5 5"/>',
    library:'<path d="M4 4h4v16H4zM11 4h4v16h-4zM18 4l3 15"/>',
    book:'<path d="M12 5c-3-2-7-2-10-1v15c3-1 7-1 10 1 3-2 7-2 10-1V4c-3-1-7-1-10 1Z"/><path d="M12 5v15"/>',
    guide:'<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2-3 4M12 17h.01"/>',
    arrow:'<path d="M5 12h14m-5-5 5 5-5 5"/>',
    left:'<path d="m14 6-6 6 6 6"/>',
    right:'<path d="m10 6 6 6-6 6"/>',
    down:'<path d="m6 9 6 6 6-6"/>',
    play:'<path d="m9 5 11 7-11 7Z"/>',
    pause:'<path d="M8 5v14M16 5v14"/>',
    volume:'<path d="m11 4-6 5H2v6h3l6 5ZM15 8a6 6 0 0 1 0 8M18 5a10 10 0 0 1 0 14"/>',
    download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    trash:'<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/>',
    close:'<path d="m6 6 12 12M6 18 18 6"/>',
    check:'<path d="m5 12 4 4L19 6"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
    leaf:'<path d="M20 3C8 1 2 8 5 15c7 5 16 0 15-12ZM3 21 15 9"/>',
    spark:'<path d="m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z"/>',
    clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    person:'<circle cx="12" cy="8" r="3"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
    settings:'<path d="M4 7h16M4 17h16"/><circle cx="8" cy="7" r="3" fill="currentColor"/><circle cx="16" cy="17" r="3" fill="currentColor"/>',
    file:'<path d="M14 2H5v20h14V7Zm0 0v5h5M8 12h8M8 16h8"/>',
    refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 7a8 8 0 0 1 13-2l1.5 2M4 17l1.5 2a8 8 0 0 0 13-2"/>',
    film:'<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18M17 3v18M3 8h4M3 16h4M17 8h4M17 16h4"/>',
    sun:'<circle cx="12" cy="12" r="4"/><path d="M12 1v2M12 21v2M1 12h2M21 12h2M4 4l2 2M18 18l2 2M4 20l2-2M18 6l2-2"/>',
    logs:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'
  };
  const icon = (name, size = 17) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.spark}</svg>`;
  const themes = [
    {name:'森林冒险',key:'forest',en:'INTO THE WOODS',desc:'跟着好奇心，走进森林',label:'一场勇敢的小小探险'},
    {name:'星际旅行',key:'space',en:'AMONG THE STARS',desc:'把梦想，送到星星上',label:'写给小小宇航员的信'},
    {name:'海洋探索',key:'ocean',en:'UNDER THE SEA',desc:'潜入蓝色，发现新朋友',label:'和海洋朋友一起出发'}
  ];
  const themeFor = name => themes.find(t => t.name === name) || themes[0];
  const art = theme => `/static/assets/${themeFor(theme).key}.png`;
  const state = {health:null,books:[],loaded:false,booksError:null,currentBook:null,page:0,route:'home',renderToken:0,search:'',jobToken:0,job:null,jobTimer:null,jobForeground:false,createPending:false,editBusy:false,exportPending:null,audioToken:0,audioLoading:false,audioPlaying:false,audioPaused:false,continuous:false,nativeAudio:null,utterance:null,lastCreate:null,modalReturnFocus:null,modalKind:'',booksRequest:0};
  const jobStorageKey='xingya.pending-job.v1';
  const formatDate = value => {
    if (!value) return '';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? '' : new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit'}).format(d);
  };
  const isDemo = () => state.health?.mode !== 'live';
  const audioLabel = page => page.audio_url ? (page.audio_source==='local-windows' ? '本地语音' : '生成音频') : '设备朗读';
  const audioDescription = page => page.audio_url ? (page.audio_source==='local-windows' ? '使用 Windows 本地中文语音，无需云端配音' : '播放已生成的故事音频') : '设备朗读的音色由浏览器与系统决定';
  const imageLabel = (book,page) => page.image_source==='live' ? '模型生成插画' : ['reference','preset-ai-illustration'].includes(page.image_source)||book.mode==='demo' ? '预置主题插画' : '故事配图 · 来源未标注';
  const activeJob = () => Boolean(state.job&&['queued','running','connection-error'].includes(state.job.status));
  const modalityNames={text:'故事文字',image:'绘本插画',audio:'故事配音'};
  function capabilityState(kind) {
    const health=state.health;
    if(!health)return {kind,name:modalityNames[kind],status:'状态未确认',cloudStatus:'待确认',configured:null,active:false,provider:'未提供',model:'未提供',missing:[],description:'暂时无法读取工坊状态，请重新连接。'};
    const record=health.integration?.[kind];
    // Old health responses can tell us what is active, but cannot prove that an
    // inactive provider is configured. Keep that distinction instead of guessing.
    const active=health.mode==='live'&&(record?record.active===true:health.capabilities?.[kind]===true);
    const configured=typeof record?.configured==='boolean'?record.configured:active?true:null;
    const cloudStatus=active?'已启用':configured===true?'已准备':configured===false?'未配置':'待确认';
    const status=health.mode==='demo'?'本地示例':cloudStatus;
    const local={text:'使用本地模板编排故事。',image:'使用预置主题插画。',audio:health.local_audio_available?'支持 Windows 本地配音，实际结果以逐页音频为准；无音频时使用设备朗读。':'使用浏览器设备朗读；它不会生成可导出的音频文件。'};
    const live={text:active?'按已配置的文字模型创作。':'在线文字创作尚未启用，可以完成配置或使用示例模式。',image:active?'按页请求插画；失败时保留故事并使用参考插画。':'当前使用主题参考插画，在线配图可以稍后配置。',audio:active?'按页请求配音；失败时可使用设备朗读。':'当前使用设备朗读，在线配音可以稍后配置。'};
    return {kind,name:modalityNames[kind],status,cloudStatus,configured,active,
      provider:({openai:'OpenAI',bailian:'阿里云百炼'})[record?.provider]||'未提供',
      model:typeof record?.model==='string'&&record.model.trim()?record.model:'未提供',
      missing:Array.isArray(record?.missing)?record.missing.filter(item=>typeof item==='string'):[],
      description:health.mode==='demo'?local[kind]:live[kind]};
  }
  function renderCapabilities() {
    const modes=['text','image','audio'].map(capabilityState);
    const intro=!state.health?'暂时无法读取工坊状态，请确认本地服务已经启动。':isDemo()?'当前使用本地示例。没有在线凭证也能完成创作、编辑和阅读；已有音频的绘本可继续播放。':'当前使用模型模式。下方显示哪些在线创作能力已按配置启用。';
    const missingLabel=record=>[...new Set(record.missing.map(name=>/WORKSPACE/i.test(name)?'应用空间':/BASE|ENDPOINT|REGION/i.test(name)?'服务地址':/MODEL/i.test(name)?'模型名称':'访问凭证'))].join('、');
    return `<section class="capabilities-panel" aria-labelledby="capabilities-title"><div class="capabilities-heading"><h2 id="capabilities-title">当前创作能力</h2><button class="text-link" data-action="refresh">${icon('refresh',13)}重新读取</button></div><p class="capabilities-intro">${esc(intro)}</p><div class="capabilities-grid">${modes.map(record=>`<section class="capability-item"><div class="capability-title"><h3>${icon(record.kind==='text'?'create':record.kind==='image'?'spark':'volume',15)}${record.name}</h3><span class="capability-status${record.active?' active':''}">${record.status}</span></div><p>${esc(record.description)}</p>${isDemo()&&state.health?`<small>在线生成：${record.cloudStatus}${record.configured?'，切换模型模式后启用':''}</small>`:''}</section>`).join('')}</div><details class="integration-details"><summary>查看供应商与模型</summary><div class="integration-table-wrap"><table class="integration-table"><thead><tr><th scope="col">创作内容</th><th scope="col">供应商</th><th scope="col">模型</th><th scope="col">在线状态</th></tr></thead><tbody>${modes.map(record=>`<tr><th scope="row">${record.name}</th><td>${esc(record.provider)}</td><td class="model-name">${esc(record.model)}</td><td>${record.cloudStatus}</td></tr>`).join('')}</tbody></table></div>${modes.filter(record=>record.missing.length).map(record=>`<p class="integration-missing">${record.name}尚缺：${esc(missingLabel(record))}。</p>`).join('')}<p class="integration-note">状态仅说明配置是否准备好、是否被当前模式采用；这里不会向生成服务发送请求，也不代表连接、额度或生成质量已经验证。配置在服务端管理，页面不接收密钥。</p></details></section>`;
  }
  const getCover = b => safeUrl(b.pages?.[0]?.image_url) || art(b.settings?.theme);
  const safeUrl = value => {
    if (!value || typeof value !== 'string') return '';
    try {const url=new URL(value,location.origin);return ['http:','https:'].includes(url.protocol)?url.href:'';} catch {return '';}
  };
  const bookUrl = id => `#read/${encodeURIComponent(id)}`;
  const foot = () => '<footer class="page-foot"><span>拾光故事匣</span></footer>';
  async function api(path, options={}) {
    let response;const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),30000);
    try {response=await fetch(`/api${path}`,{...options,signal:controller.signal,headers:{...(options.body?{'Content-Type':'application/json'}:{}),...options.headers}});}
    catch(error) {if(error.name==='AbortError')throw new Error(options.method&&options.method!=='GET'?'服务响应超时，提交结果尚未确认。请先查看书架，避免重复提交。':'服务响应超时，请稍后重新连接。');throw new Error('暂时连接不上服务，请确认本地服务正在运行后重试。');}
    finally{clearTimeout(timeout);}
    if (!response.ok) {
      let message=`请求未完成（${response.status}），请稍后重试。`;
      try {const data=await response.json();if(typeof data.detail==='string')message=data.detail;else if(Array.isArray(data.detail))message=data.detail.map(d=>d.msg).join('；');else if(data.error)message=typeof data.error==='string'?data.error:message;}catch{}
      throw new Error(message);
    }
    return response.status===204 ? null : response.json();
  }
  function toast(message,error=false) {
    const el=document.createElement('div');el.className=`toast${error?' error':''}`;el.textContent=message;$('#toast-region').append(el);setTimeout(()=>el.remove(),error?6500:3800);
  }
  function shell() {
    $('#app').innerHTML=`<div class="app-shell"><header class="site-header"><div class="header-inner"><a class="brand" href="#home" aria-label="拾光故事匣首页"><img src="/static/assets/brand.svg?v=792f3e9b1a75" alt=""><strong>拾光故事匣</strong></a><nav class="nav-list" aria-label="主导航"><a href="#home" class="nav-item" data-nav="home" title="绘本工作台">${icon('home')}<span>绘本工作台</span></a><a href="#create" class="nav-item" data-nav="create" title="创作新绘本">${icon('create')}<span>创作新绘本</span></a><a href="#library" class="nav-item" data-nav="library" title="我的书架">${icon('library')}<span>我的书架</span></a><a href="#guide" class="nav-item" data-nav="guide" title="使用指南">${icon('guide')}<span>使用指南</span></a></nav><div class="header-status"><a class="mode-badge" id="mode-badge" href="#guide" aria-label="查看文字、插画与配音能力"><span class="status-dot"></span>正在连接</a></div><span class="sr-only" id="breadcrumb-current">绘本工作台</span></div></header><div class="workspace"><div id="job-banner" class="job-banner hidden" aria-live="polite"></div><main class="main" id="main" tabindex="-1"></main></div></div>`;
  }
  function updateHealth() {
    const badge=$('#mode-badge');
    badge.replaceChildren();
    const dot=document.createElement('span');dot.className=`status-dot${state.health?'':' offline'}`;badge.append(dot);
    badge.append(document.createTextNode(state.health?(isDemo()?'示例模式 · 本地体验':state.health.capabilities?.text?'模型模式 · 已启用':'模型模式 · 待配置'):'服务未连接'));
    badge.title=state.health?(isDemo()?'当前使用模板故事、预置插画及可用的本地语音，非实时模型生成。':'当前已启用模型模式，具体能力由服务端配置决定，见使用指南。'):'请确认后端服务已启动。';
  }
  async function loadBooks() {
    const request=++state.booksRequest;
    try {const data=await api('/books');if(request!==state.booksRequest)return;state.books=Array.isArray(data.books)?data.books:[];state.booksError=null;}
    catch(error){if(request!==state.booksRequest)return;state.booksError=error.message;}
    state.loaded=true;
  }
  function refreshVisibleShelf() {
    if(state.route==='library'&&$('#library-grid'))updateLibrary();
    else if(state.route==='home'&&$('#home-shelf')) {
      $('#home-shelf').innerHTML=shelfContent(state.books.slice(0,3));
      const featured=state.books.find(b=>b.id==='example-forest')||state.books[0];
      const image=$('#hero-cover-image');
      if(featured&&image) {
        const url=getCover(featured);if(image.src!==url)image.src=url;
        $('#hero-cover-title').textContent=featured.title||'森林里的小小勇气';
        $('#hero-cover-theme').textContent=`拾光 · ${themeFor(featured.settings?.theme).name}`;
      }
      motion('enter',$('#main'),state.renderToken);
    }
  }
  function bookCard(book) {
    const count=book.pages?.length || 0;
    return `<article class="book-card"><a class="book-card-link" href="${bookUrl(book.id)}" aria-label="阅读《${esc(book.title)}》"><div class="book-thumbnail"><img src="${esc(getCover(book))}" alt="${esc(book.title)}的封面插画" loading="lazy"><span class="book-tag">${book.mode==='demo'?'示例绘本':esc(book.settings?.theme||'原创绘本')}</span><span class="book-open" aria-hidden="true">${icon('book',18)}</span></div><div class="book-info"><h3>${esc(book.title)}</h3><div class="book-meta"><span>${count} 页 · ${esc(book.settings?.age||'3–8')} 岁</span><span class="date-meta">${formatDate(book.created_at)}</span><span>${icon('volume',13)}有声阅读</span></div></div></a><button class="book-delete" data-action="delete" data-id="${esc(book.id)}" aria-label="删除《${esc(book.title)}》" title="删除绘本">${icon('trash',15)}</button></article>`;
  }
  function shelfContent(books, library=false) {
    if(!state.loaded)return Array.from({length:3},()=>'<div class="loading-skeleton" aria-label="正在加载绘本"></div>').join('');
    if(state.booksError)return `<div class="empty-state">${icon('info',28)}<h3>书架暂时没有打开</h3><p>${esc(state.booksError)}</p><button class="btn btn-secondary" data-action="refresh">${icon('refresh',14)}重新连接</button></div>`;
    if(!books.length)return `<div class="empty-state">${icon('book',30)}<h3>${library&&state.search?'还没找到这个故事':'书架还没有绘本'}</h3><p>${library&&state.search?'换个关键词试试，或创作一个全新的故事。':'创作完成后，绘本会保存在这里。'}</p><a class="btn btn-primary" href="#create">${icon('plus',14)}创作第一本绘本</a></div>`;
    return books.map(bookCard).join('');
  }
  function home() {
    const featured=state.books.find(b=>b.id==='example-forest')||state.books[0];
    $('#main').innerHTML=`<section class="hero" aria-labelledby="hero-title"><div class="hero-copy"><p class="hero-kicker"><span></span>有声绘本创作</p><h1 id="hero-title">把孩子的想象，<br>装进<span class="hero-emphasis">故事匣。</span></h1><p class="hero-description">这一回，让孩子成为故事的主角。</p><div class="hero-actions"><a href="#create" class="btn btn-primary">创作一本绘本${icon('arrow',18)}</a><button class="hero-sample" data-action="sample"><span>${icon('play',15)}</span>先读一本</button></div></div><div class="hero-art" aria-hidden="true"><span class="art-corner art-corner-top"></span><div class="hero-stack"><div class="hero-book-back"><img src="/static/assets/space.png" alt=""><span>星星邮递员</span></div><div class="hero-book"><div class="hero-book-image"><img id="hero-cover-image" src="${esc(featured?getCover(featured):art('森林冒险'))}" alt=""></div><div class="book-cover-label"><span id="hero-cover-theme">拾光 · ${esc(featured?.settings?.theme||'森林冒险')}</span><strong id="hero-cover-title">${esc(featured?.title||'森林里的小小勇气')}</strong></div></div></div><span class="art-corner art-corner-bottom"></span></div></section><section aria-labelledby="themes-title"><div class="section-heading"><h2 id="themes-title"><span class="heading-index" aria-hidden="true">01</span>选一个世界出发</h2><a href="#create" class="text-link">自由创作${icon('arrow',16)}</a></div><div class="theme-grid">${themes.map((t,i)=>`<a href="#create?theme=${encodeURIComponent(t.name)}" class="theme-card ${t.key}" aria-label="创作${t.name}绘本"><div class="theme-image"><img src="/static/assets/${t.key}.png" alt="" loading="lazy"><span aria-hidden="true">0${i+1}</span></div><div class="theme-title"><strong>${t.name}</strong><span class="theme-arrow">${icon('arrow',18)}</span></div></a>`).join('')}</div></section><section aria-labelledby="shelf-title"><div class="section-heading"><h2 id="shelf-title"><span class="heading-index" aria-hidden="true">02</span>我的故事收藏</h2><a href="#library" class="text-link">全部绘本${icon('arrow',16)}</a></div><div class="shelf-grid" id="home-shelf">${shelfContent(state.books.slice(0,3))}</div></section>${foot()}`;
    motion('enter',$('#main'),state.renderToken);
  }
  function modeNotice() {
    if(!state.health)return `<div class="notice">${icon('info',14)}<span>服务未连接，请启动服务后刷新。</span></div>`;
    if(!isDemo()&&!state.health.capabilities?.text)return `<div class="notice error">${icon('info',14)}<span>文字接口未配置，暂时无法创作。<a href="#guide">查看配置说明</a></span></div>`;
    return isDemo()?`<div class="notice">${icon('info',14)}<span>示例模式：模板故事、预置插画。<a href="#guide">查看创作能力</a></span></div>`:`<div class="notice">${icon('info',14)}<span>模型创作 · ${state.health.capabilities?.image?'在线插画':'参考插画'} · ${state.health.capabilities?.audio?'在线配音':'设备朗读'}<a href="#guide">查看创作能力</a></span></div>`;
  }
  function createPage() {
    const query=(location.hash.split('?')[1]||'');const selected=themeFor(new URLSearchParams(query).get('theme'));
    $('#main').innerHTML=`<section class="page-heading create-intro"><h1 class="page-title">创作新绘本</h1><a href="#home" class="text-link">${icon('left',14)}返回工作台</a></section><div class="create-layout"><form id="create-form" class="form-panel"><section class="form-section"><h2 class="form-section-title"><span class="section-number">01</span>主角信息</h2><div class="fields-row"><label class="field"><span class="field-label">主角的名字 <span aria-hidden="true">*</span></span><input class="text-input" name="name" placeholder="例如：小芽" maxlength="20" required autocomplete="off" value="小芽"></label><label class="field"><span class="field-label">孩子的年龄</span><select class="select-input" name="age">${[3,4,5,6,7,8,9,10,11,12].map(n=>`<option value="${n}"${n===5?' selected':''}>${n} 岁</option>`).join('')}</select></label></div><label class="field"><span class="field-label">孩子的兴趣 <span aria-hidden="true">*</span></span><input class="text-input" name="interest" required placeholder="例如：小兔子、星星、会说话的树" maxlength="80" value="小兔子、会说话的树"></label></section><section class="form-section"><h2 class="form-section-title"><span class="section-number">02</span>故事主题</h2><fieldset style="border:0;padding:0;margin:0 0 18px"><legend class="field-label">故事发生在哪里？</legend><div class="choice-grid">${themes.map(t=>`<label class="choice-item theme-choice"><input type="radio" name="theme" aria-label="${t.name}" value="${t.name}"${t.key===selected.key?' checked':''}><span class="choice-box"><img src="/static/assets/${t.key}.png" alt=""><span>${t.name}</span></span></label>`).join('')}</div></fieldset><label class="field"><span class="field-label">成长主题</span><select name="moral" class="select-input"><option value="勇气与自信">勇气与自信</option><option value="友谊与分享">友谊与分享</option><option value="好奇与探索">好奇与探索</option><option value="善良与同理心">善良与同理心</option><option value="耐心与坚持">耐心与坚持</option></select></label></section><section class="form-section"><h2 class="form-section-title"><span class="section-number">03</span>画面与页数</h2><fieldset style="border:0;padding:0;margin:0 0 18px"><legend class="field-label">画面风格${isDemo()?'（示例模式固定）':''}</legend><div class="choice-grid">${(isDemo()?['预置主题插画']:['温暖水彩','梦幻童话','柔和蜡笔']).map((v,i)=>`<label class="choice-item"><input type="radio" name="style" value="${v}"${i===0?' checked':''}><span class="choice-box">${v}</span></label>`).join('')}</div></fieldset><fieldset style="border:0;padding:0;margin:0"><legend class="field-label">绘本长度</legend><div class="choice-grid" style="grid-template-columns:1fr 1fr"><label class="choice-item"><input type="radio" name="page_count" value="4" checked><span class="choice-box">4 页</span></label><label class="choice-item"><input type="radio" name="page_count" value="6"><span class="choice-box">6 页</span></label></div></fieldset></section><div class="form-submit"><button class="btn btn-primary" type="submit">${icon('plus',17)}生成绘本</button></div></form><aside class="preview-aside" aria-label="创作设置预览"><h2 class="preview-label">封面预览</h2><div class="preview-cover"><img id="preview-image" src="/static/assets/${selected.key}.png" alt="主题示意图，非生成结果"><div class="preview-cover-text"><h2 id="preview-title">小芽的<br>${selected.name}</h2></div></div><dl class="preview-details"><div><dt>主角</dt><dd id="preview-name">小芽 · 5 岁</dd></div><div><dt>故事主题</dt><dd id="preview-theme">${selected.name}</dd></div><div><dt>成长主题</dt><dd id="preview-moral">勇气与自信</dd></div><div><dt>绘本设定</dt><dd id="preview-style">温暖水彩 · 4 页</dd></div></dl><p class="preview-caption">主题示意图${isDemo()?' · 示例模式使用预置插画':''}</p><div class="process-note">${modeNotice()}</div></aside></div>${foot()}`;
    const form=$('#create-form');
    if(state.lastCreate){
      const draft={...state.lastCreate,...(new URLSearchParams(query).has('theme')?{theme:selected.name}:{})};
      for(const [name,value] of Object.entries(draft))for(const input of $$(`[name="${name}"]`,form)){if(input.type==='radio')input.checked=input.value===String(value);else input.value=String(value);}
      if(!$('[name="style"]:checked',form))$('[name="style"]',form).checked=true;
    }
    const submit=$('button[type=submit]',form);submit.disabled=state.createPending||Boolean(state.health&&!isDemo()&&!state.health.capabilities?.text);if(state.createPending)submit.innerHTML='<span class="spinner"></span>正在提交';else if(submit.disabled)submit.textContent='文字接口尚未配置';
    form.addEventListener('input',updatePreview);form.addEventListener('change',updatePreview);form.addEventListener('submit',submitCreate);updatePreview();
    motion('enter',$('#main'),state.renderToken);
  }
  function formSettings(form) {
    const data=new FormData(form);return {name:String(data.get('name')||'').trim(),age:Number(data.get('age')),interest:String(data.get('interest')||'').trim(),theme:String(data.get('theme')),moral:String(data.get('moral')),style:String(data.get('style')),page_count:Number(data.get('page_count'))};
  }
  function updatePreview() {
    const data=formSettings($('#create-form'));
    state.lastCreate=data;
    $('#preview-title').textContent=`${data.name||'小主角'}的${data.theme}`;
    const image=$('#preview-image'),url=art(data.theme);
    if(image.getAttribute('src')!==url) {
      image.src=url;
      motion('preview',image,$('#preview-title'));
    }
    $('#preview-name').textContent=`${data.name||'待起名'} · ${data.age} 岁`;
    $('#preview-theme').textContent=data.theme;
    $('#preview-moral').textContent=data.moral;
    $('#preview-style').textContent=`${data.style} · ${data.page_count} 页`;
  }
  async function submitCreate(event) {
    event.preventDefault();if(state.createPending)return;
    if(state.health&&!isDemo()&&!state.health.capabilities?.text){toast('请先配置文字接口，或切回示例模式后重启服务。',true);return;}
    if(activeJob()){toast('已有故事正在处理，可在页顶查看进度。');showJobModal();return;}
    const form=event.currentTarget;if(!form.reportValidity())return;
    const settings=formSettings(form);if(!settings.name||!settings.interest){toast('请填写主角名字和孩子的兴趣。',true);return;}
    const token=state.renderToken;state.createPending=true;state.lastCreate=settings;const btn=$('button[type=submit]',form);btn.disabled=true;btn.innerHTML='<span class="spinner"></span>正在提交';
    try {const result=await api('/books',{method:'POST',body:JSON.stringify(settings)});if(!result.job_id)throw new Error('服务没有返回生成任务，请稍后重试。');watchJob(result.job_id,settings.theme,{foreground:token===state.renderToken&&state.route==='create'});}
    catch(error){toast(error.message,true);}
    finally{state.createPending=false;const currentBtn=$('#create-form button[type=submit]');if(currentBtn){currentBtn.disabled=Boolean(state.health&&!isDemo()&&!state.health.capabilities?.text);currentBtn.innerHTML=currentBtn.disabled?'文字接口尚未配置':`${icon('plus',17)}生成绘本`;}}
  }
  function library() {
    $('#main').innerHTML=`<section class="page-heading"><h1 class="page-title">我的书架</h1><a href="#create" class="btn btn-primary">${icon('plus',15)}创作新绘本</a></section><div class="library-toolbar"><label class="search-field"><span class="sr-only">搜索绘本标题或主角</span>${icon('search',16)}<input type="search" class="text-input" id="library-search" placeholder="搜索标题或主角" maxlength="100" value="${esc(state.search)}"></label><div class="library-tools"><span class="library-count" id="library-count"></span><button class="text-link" data-action="refresh" aria-label="刷新书架">${icon('refresh',13)}刷新</button></div></div><div class="shelf-grid library-grid" id="library-grid"></div>${foot()}`;
    $('#library-search').addEventListener('input',event=>{state.search=event.target.value;updateLibrary();});updateLibrary();
  }
  function updateLibrary() {
    const query=state.search.trim().toLowerCase();const books=state.books.filter(b=>`${b.title} ${b.settings?.name||''} ${b.settings?.theme||''}`.toLowerCase().includes(query));
    $('#library-grid').innerHTML=shelfContent(books,true);$('#library-count').textContent=`共 ${books.length} 本绘本`;
    motion('enter',$('#main'),state.renderToken);
  }
  async function reader(id, token) {
    $('#main').innerHTML='<div class="busy-inline"><span class="spinner"></span>正在翻开故事…</div>';
    try {const book=await api(`/books/${encodeURIComponent(id)}`);if(token!==state.renderToken)return;state.currentBook=book;state.page=0;renderReader();}
    catch(error){if(token===state.renderToken)renderError('这本故事暂时没有打开',error.message);}
  }
  function renderReader() {
    const b=state.currentBook;if(!b||!b.pages?.length){renderError('这本绘本还没有页面','请回到书架检查生成任务，或者重新创作一本绘本。');return;}
    const page=b.pages[state.page];const count=b.pages.length;const character=b.characters?.[0];
    $('#main').classList.add('reader-main');
    $('#main').innerHTML=`<div class="reader-top"><div class="reader-title"><h1>${esc(b.title)}</h1><p>${esc(b.subtitle||`写给 ${b.settings?.name||'小小探险家'} 的专属故事`)} · ${esc(b.settings?.age||'3–8')} 岁 · ${count} 页${b.mode==='demo'?' · 示例绘本':''}</p></div><div class="reader-actions"><a href="#library" class="btn btn-ghost">${icon('left',13)}回到书架</a><button class="btn btn-secondary" data-action="logs" title="查看真实生成记录">${icon('logs',14)}创作记录</button><div class="export-wrap"><button class="btn btn-primary" data-action="export-menu" aria-expanded="false" aria-controls="export-menu">${icon('download',14)}导出绘本${icon('down',12)}</button><div id="export-menu" class="dropdown hidden"><button data-action="export" data-format="pdf">${icon('file',15)}PDF 绘本</button><button data-action="export" data-format="video">${icon('film',15)}MP4 故事视频</button><button data-action="export" data-format="audio">${icon('volume',15)}朗读音频</button><button data-action="export" data-format="json">${icon('settings',15)}JSON 项目数据</button></div></div></div></div><section class="book-spread" tabindex="-1" aria-label="绘本第 ${state.page+1} 页"><div class="spread-art"><img src="${esc(safeUrl(page.image_url)||art(b.settings?.theme))}" alt="${esc(page.title||`第${state.page+1}页`)}的场景插画"><span class="art-label">${imageLabel(b,page)}${page.image_source==='live'?' · '+esc(b.settings?.style||''):''}</span></div><div class="spread-text"><div class="page-chapter" aria-live="polite" aria-atomic="true">第 ${state.page+1} 页 / 共 ${count} 页</div><h2>${esc(page.title)}</h2><div class="story-text" id="story-text">${esc(page.text)}</div><div class="spread-page-number"><span>— ${String(state.page+1).padStart(2,'0')} —</span><button class="edit-page-btn" data-action="edit-page">${icon('create',12)}修改这一页</button></div></div></section><div class="reader-controls"><div class="page-navigation"><button class="icon-btn" data-action="prev" aria-label="上一页"${state.page===0?' disabled':''}>${icon('left',17)}</button><span class="page-counter">${String(state.page+1).padStart(2,'0')} <span>/ ${String(count).padStart(2,'0')}</span></span><button class="icon-btn" data-action="next" aria-label="下一页"${state.page===count-1?' disabled':''}>${icon('right',17)}</button></div><div class="page-dots" aria-label="选择页码">${b.pages.map((p,i)=>`<button class="page-dot${i===state.page?' active':''}" data-action="page" data-page="${i}" aria-label="第 ${i+1} 页"${i===state.page?' aria-current="page"':''}></button>`).join('')}</div><div class="audio-controls"><span class="audio-type" title="${audioDescription(page)}">${audioLabel(page)}</span><button class="btn btn-secondary audio-btn" id="audio-toggle" data-action="narrate" aria-label="${page.audio_url?'播放本页音频':'使用设备朗读本页'}">${icon('play',13)}听故事</button><label class="check-label"><input type="checkbox" id="continuous-audio"${state.continuous?' checked':''}>连播</label></div></div><div class="reader-detail-row"><section class="detail-card"><h3>${icon('leaf',14)}成长主题</h3><p>${esc(b.moral||b.settings?.moral||'带着好奇和勇气，发现生活里的小小美好。')}</p></section><section class="detail-card"><h3>${icon('person',14)}故事主角</h3><p><span class="character-name">${esc(character?.name||b.settings?.name||'小小探险家')}</span> · ${esc(character?.appearance||'每一次探索，都是成长的开始。')}</p></section></div><p class="reader-shortcuts">← → 翻页</p>${foot()}`;
    const sourceRow=document.createElement('div');sourceRow.className='page-source-row';
    sourceRow.textContent=`本页来源 · 文字：${({demo:'故事模板',manual:'手动编辑',live:'模型生成'})[page.text_source]||'未标注'} · 配图：${imageLabel(b,page)} · 声音：${audioLabel(page)}`;
    $('.reader-controls').after(sourceRow);
    if(page.image_needs_review){const note=document.createElement('p');note.className='notice reader-review-note';note.textContent='这一页的文字已修改，插画沿用原图。请核对画面与新文字是否一致，再与孩子共读。';sourceRow.after(note);}
    if(b.warnings?.length){
      const priority=b.generation_issues?.[0]?.message||b.warnings.find(w=>/文字已修改|未经完整|混合内容/.test(w))||b.warnings[0];
      const details=document.createElement('details');details.className='book-notes';const summary=document.createElement('summary');summary.textContent=`${priority}（查看 ${b.warnings.length} 项创作说明）`;details.append(summary);
      const list=document.createElement('ul');for(const warning of b.warnings){const li=document.createElement('li');li.textContent=String(warning);list.append(li);}details.append(list);(sourceRow.nextElementSibling?.classList.contains('reader-review-note')?sourceRow.nextElementSibling:sourceRow).after(details);
    }
    $('#continuous-audio').addEventListener('change',event=>{state.continuous=event.target.checked;});syncAudioButton();syncExportState();
    motion('enter',$('#main'),state.renderToken);
  }
  function navigatePage(index, autoPlay=false) {
    if(state.route!=='read'||!state.currentBook||index===state.page||index<0||index>=state.currentBook.pages.length)return;
    const focusedAction=document.activeElement?.dataset?.action;
    const turn=motion('captureTurn',$('.book-spread'),index>state.page?1:-1);
    stopNarration();state.page=index;renderReader();
    motion('turn',$('.book-spread'),turn);
    if(!autoPlay){
      const focusTarget=focusedAction==='page'?$(`.page-dot[data-page="${index}"]`):['prev','next'].includes(focusedAction)?$(`[data-action="${focusedAction}"]:not(:disabled)`):$('.book-spread');
      (focusTarget||$('.book-spread'))?.focus({preventScroll:true});
    }
    if(autoPlay)playNarration();
  }
  function syncAudioButton() {
    const btn=$('#audio-toggle');if(!btn)return;
    const playing=state.audioPlaying&&!state.audioPaused;
    btn.innerHTML=state.audioLoading?'<span class="spinner"></span>正在加载':`${icon(playing?'pause':'play',13)}${playing?'暂停朗读':state.audioPaused?'继续朗读':'听故事'}`;
    btn.disabled=state.audioLoading;
    const page=state.currentBook?.pages[state.page];
    btn.setAttribute('aria-label',state.audioLoading?'正在加载音频':playing?'暂停朗读':state.audioPaused?'继续朗读':`朗读本页 · ${page?audioLabel(page):''}`);
    btn.setAttribute('aria-pressed',String(playing));
  }
  function stopNarration() {
    ++state.audioToken;state.audioLoading=false;state.audioPlaying=false;state.audioPaused=false;
    if(state.nativeAudio){state.nativeAudio.onended=null;state.nativeAudio.onerror=null;state.nativeAudio.pause();state.nativeAudio=null;}
    if('speechSynthesis' in window)window.speechSynthesis.cancel();state.utterance=null;syncAudioButton();
  }
  function narrationEnded(token) {
    if(token!==state.audioToken||state.route!=='read')return;
    state.audioPlaying=false;state.audioPaused=false;state.nativeAudio=null;state.utterance=null;syncAudioButton();
    if(state.continuous&&state.currentBook&&state.page<state.currentBook.pages.length-1)navigatePage(state.page+1,true);
  }
  async function playNarration() {
    const page=state.currentBook?.pages[state.page];if(state.route!=='read'||!page||state.audioLoading)return;
    if(state.audioPlaying) {
      if(state.nativeAudio) {
        if(state.audioPaused){
          const token=state.audioToken;const audio=state.nativeAudio;state.audioLoading=true;syncAudioButton();
          try{await audio.play();if(token!==state.audioToken){audio.pause();return;}state.audioPaused=false;}
          catch{if(token===state.audioToken){toast('音频暂时无法播放，请重试。',true);stopNarration();}}
          finally{if(token===state.audioToken)state.audioLoading=false;}
        }
        else {state.nativeAudio.pause();state.audioPaused=true;}
      } else if ('speechSynthesis' in window) {
        if(state.audioPaused){window.speechSynthesis.resume();state.audioPaused=false;}else{window.speechSynthesis.pause();state.audioPaused=true;}
      }
      syncAudioButton();return;
    }
    if(page.audio_url) {
      const url=safeUrl(page.audio_url);if(!url){toast('音频地址无效，请重新生成本页音频。',true);return;}
      const token=++state.audioToken;const audio=new Audio(url);state.nativeAudio=audio;state.audioLoading=true;syncAudioButton();
      audio.onended=()=>narrationEnded(token);audio.onerror=()=>{if(token!==state.audioToken)return;stopNarration();toast('这段音频暂时无法播放，可以在编辑窗口重新生成。',true);};
      try{await audio.play();if(token!==state.audioToken){audio.pause();return;}state.audioPlaying=true;}
      catch{if(token===state.audioToken){stopNarration();toast('浏览器暂时无法播放音频，请检查音频服务后重试。',true);}}
      finally{if(token===state.audioToken){state.audioLoading=false;syncAudioButton();}}
    } else {
      if(!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window)){toast('当前浏览器不支持设备朗读，请使用支持中文朗读的浏览器，或在编辑窗口生成本地/云端音频。',true);return;}
      window.speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(`${page.title}。${page.text}`);
      utterance.lang='zh-CN';utterance.rate=.88;utterance.pitch=1.04;
      const voice=window.speechSynthesis.getVoices().find(v=>/zh[-_]CN/i.test(v.lang))||window.speechSynthesis.getVoices().find(v=>v.lang.startsWith('zh'));if(voice)utterance.voice=voice;
      const token=++state.audioToken;
      utterance.onend=()=>{if(state.utterance===utterance)narrationEnded(token);};utterance.onerror=event=>{if(state.utterance!==utterance)return;stopNarration();if(event.error!=='canceled'&&event.error!=='interrupted')toast('设备朗读暂时不可用，请检查系统中文语音设置。',true);};
      state.utterance=utterance;state.audioPlaying=true;window.speechSynthesis.speak(utterance);syncAudioButton();
    }
  }
  function guide() {
    $('#main').innerHTML=`<section class="page-heading"><h1 class="page-title">使用指南</h1><a href="#create" class="text-link">去创作${icon('arrow',15)}</a></section>${renderCapabilities()}<div class="guide-layout"><section class="guide-card"><div class="guide-icon">${icon('create',21)}</div><h2>创作绘本</h2><p>在「创作新绘本」填写主角名字、年龄和兴趣，选择故事主题与成长方向，再设定风格和页数，点击「生成绘本」。</p><ul><li>年龄决定故事表达和阅读难度。</li><li>主题将文字与插画组织成同一场冒险。</li><li>完成后自动进入阅读页，绘本会保存在书架。</li></ul></section><section class="guide-card"><div class="guide-icon">${icon('volume',21)}</div><h2>阅读与朗读</h2><p>用翻页按钮或键盘方向键阅读。点击「听故事」朗读当前页，勾选「连播」后可连续阅读全书，翻页时会停止当前朗读。</p><ul><li>已有音频时，播放真实配音；本地语音会明确标注。</li><li>Windows 本地中文配音无需云端；没有音频时使用设备朗读。</li><li>设备音色随操作系统与浏览器而不同。</li></ul></section><section class="guide-card"><div class="guide-icon">${icon('spark',21)}</div><h2>示例模式与模型模式</h2><p>示例模式可直接体验完整流程：模板故事、预置主题插画、Windows 本地中文配音（可用时）与设备朗读。它不调用实时生成模型，适合了解产品和验证操作流程。</p><ul><li>模型模式需在服务端环境配置中提供 API 密钥。</li><li>模型、图像及音频能力可分别配置。</li><li>配置方法请参照项目 README 与部署指南。</li></ul></section><section class="guide-card"><div class="guide-icon">${icon('download',21)}</div><h2>修改、保存与导出</h2><p>点击阅读页「修改这一页」可直接保存文字，也可以输入修改方向，让系统重新生成文字、插画或音频。示例模式的生成能力有限。</p><ul><li>PDF 适合打印；JSON 保留绘本结构与设置。</li><li>视频与音频导出依赖后端的媒体处理能力。</li><li>创作记录保留步骤与消息，便于检查生成过程。</li></ul></section></div><section class="guide-banner"><h2>共读提示</h2><p>生成的故事与画面可以作为亲子共读素材。分享给孩子前，建议先读一遍；不要在创作设定中填写真实联系方式、住址等私人信息。</p></section>${foot()}`;
    motion('enter',$('#main'),state.renderToken);
  }
  function renderError(title,message) {
    $('#main').innerHTML=`<section class="error-panel">${icon('book',35)}<h1 style="margin-top:16px">${esc(title)}</h1><p>${esc(message)}</p><button class="btn btn-secondary" data-action="retry-route">${icon('refresh',14)}再试一次</button> <a href="#library" class="btn btn-primary">回到书架</a></section>`;
    motion('enter',$('#main'),state.renderToken);
  }
  function openModal(html,{closable=true,label='操作窗口',kind=''}={}) {
    state.modalReturnFocus=document.activeElement;state.modalToken=(state.modalToken||0)+1;stopNarration();
    state.modalKind=kind;
    $('#modal-root').innerHTML=`<div class="modal-backdrop" data-closable="${closable}"><section class="modal" role="dialog" aria-modal="true" aria-label="${esc(label)}" tabindex="-1">${html}</section></div>`;
    motion('dialog',$('#modal-root'));
    $('#app').inert=true;document.body.classList.add('modal-open');requestAnimationFrame(()=>{
      const modal=$('.modal');if(!modal)return;(kind==='edit'?$('input',modal)||modal:modal).focus({preventScroll:true});
    });
  }
  function closeModal() {
    motion('stop',$('#modal-root'));
    if(state.modalKind==='job')state.jobForeground=false;
    state.modalKind='';state.modalToken=(state.modalToken||0)+1;$('#modal-root').replaceChildren();$('#app').inert=false;document.body.classList.remove('modal-open');if(state.modalReturnFocus?.isConnected)state.modalReturnFocus.focus();
  }
  function modalHeader(title,closable=true) {
    return `<div class="modal-header"><h2>${esc(title)}</h2>${closable?`<button class="modal-close" data-action="close-modal" aria-label="关闭窗口">${icon('close',19)}</button>`:''}</div>`;
  }
  function confirmDelete(id) {
    const b=state.books.find(book=>String(book.id)===id);if(!b)return;
    openModal(`${modalHeader('和这个故事说再见？')}<p class="modal-description">《${esc(b.title)}》将从书架删除。这个操作无法撤销，建议先导出想保留的绘本。</p><div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">留在书架</button><button class="btn btn-danger" data-action="confirm-delete" data-id="${esc(id)}">确认删除</button></div>`,{label:'确认删除绘本'});
  }
  async function deleteBook(id,btn) {
    btn.disabled=true;const modalToken=state.modalToken;const routeToken=state.renderToken;
    try{await api(`/books/${encodeURIComponent(id)}`,{method:'DELETE'});++state.booksRequest;state.books=state.books.filter(b=>String(b.id)!==id);if(state.modalToken===modalToken)closeModal();toast('绘本已从书架移除。');if(routeToken===state.renderToken)refreshVisibleShelf();}
    catch(error){toast(error.message,true);btn.disabled=false;}
  }
  function editPage() {
    if(state.editBusy){toast('上一项修改还在保存，请稍候。');return;}
    const b=state.currentBook;const p=b?.pages[state.page];if(!p)return;
    const demo=isDemo(), textEnabled=demo||state.health?.capabilities?.text, imageEnabled=!demo&&state.health?.capabilities?.image,audioEnabled=demo?state.health?.local_audio_available:state.health?.capabilities?.audio;
    openModal(`${modalHeader('编辑绘本页面')}<p class="modal-description">正在修改第 ${state.page+1} 页。保存文字会清除旧配音，配图保留供你核对；可以再生成对应音频或配图。</p><form id="edit-form"><label class="field"><span class="field-label">页面标题</span><input class="text-input" name="title" required maxlength="80" value="${esc(p.title)}"></label><label class="field"><span class="field-label">故事正文</span><textarea class="text-area" name="text" required maxlength="2000">${esc(p.text)}</textarea></label><p id="edit-unsaved" class="notice hidden" role="status">文字还有未保存的修改。请先保存，再重新打开本页生成配图或音频。</p><div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">暂不修改</button><button class="btn btn-primary" type="submit" data-edit-mutation>${icon('check',14)}保存文字</button></div></form><div class="regeneration-area"><h3>${demo?'用预设规则改写这一页':'让模型重新创作这一页'}</h3><p class="field-hint" id="regeneration-help" style="margin-bottom:10px">${demo?'示例模式仅识别「简短」「对话」关键词，其余方向使用默认细节模板；配图为固定插画，不能重画。':'先保存文字修改，再重新生成。图像、音频按钮按当前接口配置开放。'}</p><label class="field"><span class="sr-only">重新生成的修改方向</span><textarea class="text-area" id="regen-instruction" maxlength="500" placeholder="${demo?'输入「简短」或「增加对话」，留空使用默认细节':'例如：让主角主动帮助朋友，语气更温柔一些'}"></textarea></label><div class="regeneration-buttons"><button class="btn btn-secondary btn-small" data-action="regenerate" data-kind="text" data-edit-mutation${textEnabled?'':' disabled'}>${icon('refresh',12)}${demo?'模板改写':'重写文字'}</button><button class="btn btn-secondary btn-small" data-action="regenerate" data-kind="image" data-edit-mutation aria-describedby="regeneration-help"${imageEnabled?'':' disabled'}>${icon('spark',12)}${imageEnabled?'重画插图':'配图未配置'}</button><button class="btn btn-secondary btn-small" data-action="regenerate" data-kind="audio" data-edit-mutation aria-describedby="regeneration-help"${audioEnabled?'':' disabled'}>${icon('volume',12)}${audioEnabled?(demo?'本地配音':'重配音频'):'配音未配置'}</button></div></div>`,{label:'编辑绘本页面',kind:'edit'});
    const modalToken=state.modalToken,routeToken=state.renderToken;
    $('#edit-form').addEventListener('submit',async event=>{
      event.preventDefault();const form=event.currentTarget;if(!form.reportValidity())return;const data=new FormData(form);const title=String(data.get('title')).trim(),text=String(data.get('text')).trim();if(!title||!text){toast('标题和正文都需要写一点内容。',true);return;}
      if(state.editBusy)return;
      if(activeJob()){toast('已有故事任务正在处理，请先等它完成。',true);return;}
      const buttons=$$('[data-edit-mutation]',$('.modal')).filter(btn=>!btn.disabled);state.editBusy=true;buttons.forEach(btn=>btn.disabled=true);
      try{const updated=await api(`/books/${encodeURIComponent(b.id)}/pages/${encodeURIComponent(p.id)}`,{method:'PATCH',body:JSON.stringify({title,text})});upsertBook(updated);if(routeToken===state.renderToken&&state.modalToken===modalToken){state.currentBook=updated;closeModal();renderReader();}toast('这一页已经保存，旧配音已清除。');}
      catch(error){toast(error.message,true);}
      finally{state.editBusy=false;buttons.forEach(btn=>{if(btn.isConnected)btn.disabled=false;});}
    });
  }
  function hasUnsavedEdit() {
    const form=$('#edit-form'),page=state.currentBook?.pages[state.page];if(!form||!page)return false;
    const data=new FormData(form);return String(data.get('title')).trim()!==page.title.trim()||String(data.get('text')).trim()!==page.text.trim();
  }
  async function regenerate(kind,btn) {
    if(state.editBusy)return;
    if(activeJob()){toast('已有故事任务正在处理，可在页顶查看进度。');return;}
    if(hasUnsavedEdit()){$('#edit-unsaved')?.classList.remove('hidden');$('#edit-form button[type=submit]')?.focus();return;}
    const b=state.currentBook;const p=b?.pages[state.page];if(!p)return;const instruction=$('#regen-instruction')?.value.trim()||'';
    const token=state.renderToken,modalToken=state.modalToken;const buttons=$$('[data-edit-mutation]',$('.modal')).filter(button=>!button.disabled);state.editBusy=true;buttons.forEach(button=>button.disabled=true);
    try{const result=await api(`/books/${encodeURIComponent(b.id)}/pages/${encodeURIComponent(p.id)}/regenerate`,{method:'POST',body:JSON.stringify({kind,instruction})});if(!result.job_id)throw new Error('服务没有返回生成任务，请稍后重试。');watchJob(result.job_id,b.settings?.theme,{foreground:token===state.renderToken&&modalToken===state.modalToken});}
    catch(error){toast(error.message,true);}
    finally{state.editBusy=false;buttons.forEach(button=>{if(button.isConnected)button.disabled=false;});}
  }
  function upsertBook(book) {
    ++state.booksRequest;state.booksError=null;state.loaded=true;
    const i=state.books.findIndex(b=>b.id===book.id);if(i<0)state.books.unshift(book);else state.books[i]=book;
  }
  function persistJob() {
    try {if(activeJob())sessionStorage.setItem(jobStorageKey,JSON.stringify(state.job));else sessionStorage.removeItem(jobStorageKey);}catch{/* The app remains usable when browser storage is unavailable. */}
  }
  function updateJobBanner() {
    const banner=$('#job-banner');if(!banner)return;
    const job=state.job;banner.classList.toggle('hidden',!job);if(!job){banner.replaceChildren();return;}
    let text,actions;
    if(job.status==='completed'){text=job.warning_count?job.message:'故事已完成，可以开始阅读。';actions=`<button class="text-link" data-action="read-job">阅读绘本${icon('arrow',13)}</button>`;}
    else if(job.status==='failed'){text=`本次任务未完成：${job.error||job.message}`;actions='<button class="text-link" data-action="job-details">查看详情</button>';}
    else if(job.status==='connection-error'){text='任务连接暂时中断，服务端可能仍在处理。';actions='<button class="text-link" data-action="retry-job">重新连接进度</button>';}
    else {text=`${job.message||'故事正在处理中'} · ${Math.round(Number(job.progress)||0)}%`;actions='<button class="text-link" data-action="job-details">查看进度</button>';}
    const html=`<div class="job-banner-text">${icon(job.status==='completed'?'check':job.status==='failed'||job.status==='connection-error'?'info':'clock',15)}<span>${esc(text)}</span></div><div class="job-banner-actions">${actions}${activeJob()?'':`<button class="banner-dismiss" data-action="dismiss-job" aria-label="关闭任务提示">${icon('close',15)}</button>`}</div>`;
    if(banner.innerHTML!==html)banner.innerHTML=html;
  }
  function showJobModal() {
    const job=state.job;if(!job)return;
    if(job.status==='completed'){openJobBook();return;}
    state.jobForeground=true;
    if(job.status==='failed'||job.status==='connection-error'){
      const connection=job.status==='connection-error';
      openModal(`${modalHeader(connection?'暂时无法确认进度':'这次创作遇到了一点波折')}<p class="modal-description">${esc(job.error||job.message||'请稍后再试。')}</p>${connection?`<div class="notice">${icon('info',14)}<span>连接中断不代表生成失败，任务可能仍在处理。重新连接只查询原任务，不会重复提交。</span></div><button class="text-link forget-job" data-action="forget-job">停止跟踪原任务（不会取消生成）</button>`:''}<div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">稍后查看</button><button class="btn btn-primary" data-action="${connection?'retry-job':'job-library'}">${connection?'重新连接':'查看书架'}</button></div>`,{label:'生成任务提示',kind:'job'});return;
    }
    const progress=Math.max(0,Math.min(100,Number(job.progress)||0));
    openModal(`${modalHeader('正在生成绘本')}<div class="job-panel"><div class="job-art"><img src="${art(job.theme)}" alt="主题插画"></div><h3>正在准备故事与媒体</h3><p>${isDemo()?'正在组合模板故事、预置插画和可用的本地语音。':'正在按已配置的模型能力准备故事与媒体。'}</p><div class="job-progress" role="progressbar" aria-label="绘本生成进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${progress}"><span id="job-progress" style="width:${progress}%"></span></div><div class="job-status"><span id="job-message" role="status">${esc(job.message||'等待服务处理')}</span><span id="job-percent" aria-hidden="true">${Math.round(progress)}%</span></div><p class="job-note">收起窗口后继续查看后台进度，完成时同步书架。刷新当前标签页可恢复跟踪；关闭标签页不会取消服务端任务，稍后可到书架查看。</p></div><div class="modal-actions"><button class="btn btn-secondary btn-small" data-action="stop-job">收起进度，后台继续</button></div>`,{label:'绘本生成进度',kind:'job'});
  }
  function updateJobModal() {
    if(state.modalKind!=='job'||!$('#job-progress'))return;
    const progress=Math.max(0,Math.min(100,Number(state.job?.progress)||0));
    $('#job-progress').style.width=`${progress}%`;$('.job-progress').setAttribute('aria-valuenow',String(progress));$('#job-message').textContent=state.job?.message||'服务正在处理';$('#job-percent').textContent=`${Math.round(progress)}%`;
  }
  async function openJobBook() {
    const id=state.job?.book_id;if(!id){toast('任务没有返回绘本位置，请刷新书架查看。',true);return;}
    closeModal();if(location.hash===bookUrl(id))route();else location.hash=bookUrl(id);
  }
  function retryJob() {
    if(!state.job)return;
    watchJob(state.job.id,state.job.theme,{foreground:state.modalKind==='job',restore:{...state.job,status:'queued',error:null,startedAt:Date.now(),message:'正在重新连接原任务'}});
  }
  function watchJob(id,theme,{foreground=true,restore=null}={}) {
    clearTimeout(state.jobTimer);const token=++state.jobToken;
    state.job={id,theme,status:'queued',progress:0,message:'已提交，等待服务处理',startedAt:Date.now(),...restore};
    state.jobForeground=foreground;persistJob();updateJobBanner();if(foreground)showJobModal();
    const poll=async()=>{
      if(token!==state.jobToken)return;
      try{
        const job=await api(`/jobs/${encodeURIComponent(id)}`);if(token!==state.jobToken)return;
        state.job={...state.job,...job};persistJob();updateJobBanner();updateJobModal();
        if(job.status==='failed'){if(state.jobForeground&&state.modalKind==='job')showJobModal();toast('本次任务未完成，可以查看页顶提示中的详情。',true);return;}
        if(job.status==='completed'){
          const autoOpen=state.jobForeground&&state.modalKind==='job',routeToken=state.renderToken,pageIndex=state.page;
          if(autoOpen)closeModal();const modalToken=state.modalToken;
          await loadBooks();if(token!==state.jobToken)return;refreshVisibleShelf();toast(job.warning_count?job.message:state.booksError?'故事已完成，书架连接暂时中断，可直接打开绘本。':'你的故事已经准备好了，书架已更新。',Boolean(job.warning_count));
          if(autoOpen&&routeToken===state.renderToken&&modalToken===state.modalToken&&job.book_id){
            if(location.hash!==bookUrl(job.book_id))location.hash=bookUrl(job.book_id);
            else {try{const book=await api(`/books/${encodeURIComponent(job.book_id)}`);if(routeToken!==state.renderToken||token!==state.jobToken)return;state.currentBook=book;state.page=Math.min(pageIndex,book.pages.length-1);renderReader();}catch(error){toast(error.message,true);}}
          }
          return;
        }
        if(Date.now()-state.job.startedAt>20*60*1000)throw new Error('查看进度已超时。服务端任务可能仍在运行，可以重新连接原任务，或稍后刷新书架。');
        state.jobTimer=setTimeout(poll,state.jobForeground?1100:2200);
      }catch(error){
        if(token!==state.jobToken)return;
        state.job={...state.job,status:'connection-error',error:error.message};persistJob();updateJobBanner();
        if(state.jobForeground&&state.modalKind==='job')showJobModal();
      }
    };poll();
  }
  function restoreJob() {
    try{const saved=JSON.parse(sessionStorage.getItem(jobStorageKey)||'null');if(saved&&typeof saved.id==='string'&&saved.id.length<=100&&Date.now()-saved.startedAt<86400000)watchJob(saved.id,saved.theme,{foreground:false,restore:saved});else sessionStorage.removeItem(jobStorageKey);}catch{/* Ignore invalid or unavailable browser storage. */}
  }
  function syncExportState() {
    const pending=Boolean(state.exportPending);
    $$('[data-action="export"]').forEach(btn=>btn.disabled=pending);
    const trigger=$('[data-action="export-menu"]');if(trigger){trigger.disabled=pending;trigger.setAttribute('aria-busy',String(pending));trigger.innerHTML=pending?'<span class="spinner"></span>正在导出':`${icon('download',14)}导出绘本${icon('down',12)}`;}
  }
  async function exportBook(format,btn) {
    if(state.exportPending){toast('已有导出正在准备，请稍候。');return;}
    if(!['pdf','video','audio','json'].includes(format))return;
    const b=state.currentBook;if(!b)return;state.exportPending={bookId:b.id,format};syncExportState();const old=btn.innerHTML;btn.innerHTML='<span class="spinner"></span>正在准备导出';
    try{
      const response=await fetch(`/api/books/${encodeURIComponent(b.id)}/export?format=${encodeURIComponent(format)}`);
      if(!response.ok){let msg=`导出未完成（${response.status}）。`;try{const data=await response.json();if(typeof data.detail==='string')msg=data.detail;}catch{}throw new Error(msg);}
      const blob=await response.blob();if(!blob.size)throw new Error('导出文件为空，请稍后重试。');
      const disposition=response.headers.get('Content-Disposition')||'';const utfName=disposition.match(/filename\*=UTF-8''([^;]+)/i);const plainName=disposition.match(/filename="?([^";]+)"?/i);let filename=`${b.title}.${format==='video'?'mp4':format==='audio'?'mp3':format}`;
      try{if(utfName)filename=decodeURIComponent(utfName[1]);else if(plainName)filename=plainName[1];}catch{}
      filename=filename.replace(/[\\/:*?"<>|]/g,'_');const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);toast('文件已准备好，请查看浏览器下载。');
      $('#export-menu')?.classList.add('hidden');$('[data-action="export-menu"]')?.setAttribute('aria-expanded','false');
    }catch(error){toast(error instanceof TypeError?'导出连接中断，请确认服务仍在运行后重试。':error.message||'导出连接中断，请稍后重试。',true);}
    finally{state.exportPending=null;if(btn.isConnected)btn.innerHTML=old;syncExportState();}
  }
  async function showLogs() {
    const b=state.currentBook;if(!b)return;
    openModal(`${modalHeader('创作记录')}<div class="busy-inline"><span class="spinner"></span>正在读取创作记录</div>`,{label:'创作记录'});
    const modalToken=state.modalToken;
    try{
      const result=await api(`/books/${encodeURIComponent(b.id)}/logs`);if(!$('.modal')||state.modalToken!==modalToken)return;
      const metrics=b.metrics||{};
      $('.modal').innerHTML=`${modalHeader('创作记录')}<p class="modal-description">${b.mode==='demo'?'示例模式：使用模板与预置插画。':'模型模式：使用服务端配置的生成能力。'}<br>耗时 ${Number(metrics.duration_seconds||0).toFixed(1)} 秒 · 模型调用 ${Number(metrics.api_calls||0)} 次 · 缓存命中 ${Number(metrics.cache_hits||0)} 次 · 版本 ${Number(b.revision||1)}</p><ul class="log-list">${result.logs?.length?result.logs.map(log=>`<li><small>${esc(log.timestamp)} · ${esc(log.step)}</small>${esc(log.message)}</li>`).join(''):'<li>这本绘本暂时没有记录。</li>'}</ul><div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">继续阅读</button></div>`;
    }catch(error){if($('.modal')&&state.modalToken===modalToken)$('.modal').innerHTML=`${modalHeader('创作记录暂时没有打开')}<p class="modal-description">${esc(error.message)}</p><div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">关闭</button><button class="btn btn-primary" data-action="logs">重新读取</button></div>`;}
  }
  async function refresh() {
    const token=state.renderToken;const buttons=$$('[data-action="refresh"]');buttons.forEach(btn=>btn.disabled=true);
    const [healthResult]=await Promise.allSettled([api('/health'),loadBooks()]);state.health=healthResult.status==='fulfilled'?healthResult.value:null;updateHealth();
    if(token===state.renderToken){refreshVisibleShelf();if(state.route==='guide')guide();}
    buttons.forEach(btn=>{if(btn.isConnected)btn.disabled=false;});
  }
  function route() {
    const raw=location.hash.slice(1)||'home';const path=raw.split('?')[0];const [name,id]=path.split('/');const token=++state.renderToken;
    motion('stop',$('#main'));
    closeModal();stopNarration();state.currentBook=null;state.route=name;$('#main').classList.remove('reader-main');
    const active=name==='read'?'library':name;
    $$('.nav-item').forEach(a=>{const selected=a.dataset.nav===active;a.classList.toggle('active',selected);if(selected)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
    const labels={home:'绘本工作台',create:'创作新绘本',library:'我的书架',read:'绘本阅读',guide:'使用指南'};
    $('#breadcrumb-current').textContent=labels[name]||'绘本工作台';document.title=`${labels[name]||'绘本工作台'} · 拾光故事匣`;
    if(name==='create')createPage();else if(name==='library')library();else if(name==='guide')guide();else if(name==='read'&&id){let decoded;try{decoded=decodeURIComponent(id);}catch{decoded=id;}reader(decoded,token);}else home();
    if((name==='library'||name==='home')&&state.loaded)loadBooks().then(()=>{if(token===state.renderToken)refreshVisibleShelf();});
    requestAnimationFrame(()=>{if(token===state.renderToken)$('#main').focus({preventScroll:true});});
    window.scrollTo({top:0,behavior:'instant'});
  }
  document.addEventListener('click',async event=>{
    const target=event.target.closest('[data-action]');
    if(!target){if(!event.target.closest('.export-wrap')){$('#export-menu')?.classList.add('hidden');$('[data-action="export-menu"]')?.setAttribute('aria-expanded','false');}if(event.target.classList.contains('modal-backdrop')&&event.target.dataset.closable==='true')closeModal();return;}
    if(target.disabled)return;
    const action=target.dataset.action;
    if(action==='sample') {const book=state.books.find(b=>b.id==='example-forest')||state.books.find(b=>b.mode==='demo')||state.books[0];if(book)location.hash=bookUrl(book.id);else if(!state.loaded)toast('书架还在加载，请稍候。');else if(state.booksError)toast(state.booksError,true);else{toast('书架还没有示例，可以先创作一本绘本。');location.hash='#create';}}
    else if(action==='delete')confirmDelete(target.dataset.id);
    else if(action==='confirm-delete')deleteBook(target.dataset.id,target);
    else if(action==='close-modal')closeModal();
    else if(action==='refresh')refresh();
    else if(action==='retry-route')route();
    else if(action==='prev')navigatePage(state.page-1);
    else if(action==='next')navigatePage(state.page+1);
    else if(action==='page')navigatePage(Number(target.dataset.page));
    else if(action==='narrate')playNarration();
    else if(action==='edit-page')editPage();
    else if(action==='regenerate')regenerate(target.dataset.kind,target);
    else if(action==='logs')showLogs();
    else if(action==='export-menu'){const menu=$('#export-menu');menu.classList.toggle('hidden');target.setAttribute('aria-expanded',String(!menu.classList.contains('hidden')));}
    else if(action==='export')exportBook(target.dataset.format,target);
    else if(action==='stop-job'){closeModal();toast('已收起进度。后台继续处理，完成后书架会自动更新。');}
    else if(action==='job-details')showJobModal();
    else if(action==='retry-job')retryJob();
    else if(action==='read-job')openJobBook();
    else if(action==='dismiss-job'){if(!activeJob()){state.job=null;updateJobBanner();}}
    else if(action==='forget-job'){++state.jobToken;clearTimeout(state.jobTimer);closeModal();state.job=null;persistJob();updateJobBanner();toast('已停止跟踪，原任务不会被取消。稍后可刷新书架查看。');}
    else if(action==='job-library'){const token=state.renderToken;closeModal();await loadBooks();if(token!==state.renderToken)return;if(location.hash==='#library')library();else location.hash='#library';}
  });
  document.addEventListener('keydown',event=>{
    const modal=$('.modal');
    if(modal){
      if(event.key==='Escape'&&$('.modal-backdrop')?.dataset.closable==='true'){event.preventDefault();closeModal();return;}
      if(event.key==='Tab'){const focusable=$$('button:not(:disabled),a[href],input:not(:disabled),textarea:not(:disabled),select:not(:disabled),[tabindex="0"]',modal);const first=focusable[0],last=focusable.at(-1);if(!first){event.preventDefault();modal.focus();}else if(event.shiftKey&&(document.activeElement===first||document.activeElement===modal)){event.preventDefault();last.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}}return;
    }
    if(event.key==='Escape'){$('#export-menu')?.classList.add('hidden');$('[data-action="export-menu"]')?.setAttribute('aria-expanded','false');return;}
    if(state.route==='read'&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName||'')){
      if(event.key==='ArrowLeft'){event.preventDefault();navigatePage(state.page-1);}
      if(event.key==='ArrowRight'){event.preventDefault();navigatePage(state.page+1);}
    }
  });
  window.addEventListener('hashchange',route);
  window.addEventListener('beforeunload',stopNarration);
  // Bootstrap is kept separate so the state-transition checks can run without a browser.
  shell();route();restoreJob();
  Promise.allSettled([api('/health'),loadBooks()]).then(([result])=>{
    state.health=result.status==='fulfilled'?result.value:null;updateHealth();
    if(state.route==='home')refreshVisibleShelf();else if(state.route==='library')library();else if(state.route==='guide')guide();else if(state.route==='create')createPage();
  });
})();
