'use strict';

// Decorative motion owns no application state, network requests or navigation.
(() => {
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)');
  const finePointer = window.matchMedia?.('(hover: hover) and (pointer: fine)');
  const compact = window.matchMedia?.('(max-width: 600px)');
  const animations = new Map();
  const sessions = new Map();
  const turns = new Set();
  const ease = 'cubic-bezier(.22,1,.36,1)';
  const allowed = element => Boolean(element?.isConnected && element.animate && !reduce?.matches && !document.hidden);

  function animate(element, frames, options = {}) {
    if (!allowed(element)) return null;
    try {
      const animation = element.animate(frames, {duration:480, easing:ease, fill:'backwards', ...options});
      animations.set(animation, element);
      const release = () => animations.delete(animation);
      animation.finished.then(release, release);
      return animation;
    } catch { return null; }
  }

  function stop(root) {
    for (const [animation, element] of animations) {
      if (!root || root.contains(element)) {
        animations.delete(animation);
        animation.cancel();
      }
    }
    for (const turn of [...turns]) if (!root || root.contains(turn.element)) turn.dispose();
    for (const [element, session] of sessions) {
      if (!root || root === element || root.contains(element)) {
        session.observer?.disconnect();
        session.bindings.forEach(binding => binding.dispose());
        sessions.delete(element);
      }
    }
  }

  function bindHero(root, session) {
    const art = root.querySelector('.hero-art');
    const stack = art?.querySelector('.hero-stack');
    if (!stack || session.bindings.some(binding => binding.element === art)) return;
    let frame = 0;
    let point = null;
    const reset = () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      stack.style.removeProperty('--tilt-x');
      stack.style.removeProperty('--tilt-y');
    };
    const move = event => {
      if (reduce?.matches || !finePointer?.matches || event.pointerType === 'touch') return;
      point = {x:event.clientX, y:event.clientY};
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (!stack.isConnected || !point) return;
        const box = art.getBoundingClientRect();
        if (!box.width || !box.height) return;
        const x = Math.max(-1, Math.min(1, (point.x-box.left)/box.width*2-1));
        const y = Math.max(-1, Math.min(1, (point.y-box.top)/box.height*2-1));
        stack.style.setProperty('--tilt-x', `${(-y*3).toFixed(2)}deg`);
        stack.style.setProperty('--tilt-y', `${(x*4).toFixed(2)}deg`);
      });
    };
    art.addEventListener('pointermove', move, {passive:true});
    art.addEventListener('pointerleave', reset);
    session.bindings.push({element:art, dispose:() => {
      reset();
      art.removeEventListener('pointermove', move);
      art.removeEventListener('pointerleave', reset);
    }});
  }

  function reveal(element, delay = 0) {
    animate(element, [
      {opacity:0, transform:'translate3d(0,18px,0)'},
      {opacity:1, transform:'translate3d(0,0,0)'}
    ], {duration:560, delay});
  }

  function enter(root, epoch) {
    if (!allowed(root)) return;
    let session = sessions.get(root);
    if (!session || session.epoch !== epoch) {
      stop(root);
      session = {epoch, seen:new Set(), observed:new Set(), bindings:[], observer:null};
      if (window.IntersectionObserver) {
        session.observer = new IntersectionObserver(entries => {
          for (const entry of entries) if (entry.isIntersecting) {
            session.observer.unobserve(entry.target);
            session.observed.delete(entry.target);
            if (root.contains(entry.target)) reveal(entry.target, Number(entry.target.dataset.motionDelay) || 0);
          }
        }, {threshold:.08, rootMargin:'0px 0px 60px 0px'});
      }
      sessions.set(root, session);
    }
    for (const element of [...session.observed]) if (!root.contains(element)) {
      session.observer.unobserve(element);
      session.observed.delete(element);
    }
    session.bindings = session.bindings.filter(binding => {
      if (root.contains(binding.element)) return true;
      binding.dispose();
      return false;
    });
    const once = (key, run) => {
      if (session.seen.has(key)) return;
      session.seen.add(key);
      run();
    };
    root.querySelectorAll('.hero-copy > *').forEach((element, i) => once(`hero-copy-${i}`, () => reveal(element, i*70)));
    for (const [selector, shift, angle, delay] of [
      ['.hero-book-back',30,9,90], ['.hero-book',42,-13,190]
    ]) {
      const element = root.querySelector(selector);
      if (element) once(selector, () => {
        const base = window.getComputedStyle(element).transform;
        const transform = base === 'none' ? '' : base;
        animate(element, [
          {opacity:0, transform:`${transform} translate3d(0,${shift}px,0) rotate(${angle}deg)`},
          {opacity:1, transform:base}
        ], {duration:880, delay});
      });
    }
    const groups = [
      '.page-heading', '.section-heading', '.theme-card', '.book-card',
      '.form-panel', '.preview-aside', '.reader-top', '.book-spread',
      '.reader-controls', '.capabilities-panel', '.guide-card'
    ];
    for (const selector of groups) root.querySelectorAll(selector).forEach((element, i) => {
      const identity = selector === '.book-card' ? element.querySelector('a')?.getAttribute('href') : i;
      once(`${selector}-${identity}`, () => {
        element.dataset.motionDelay = String(['.theme-card','.book-card','.guide-card'].includes(selector) ? i%3*65 : 0);
        if (session.observer) {
          session.observed.add(element);
          session.observer.observe(element);
        } else reveal(element, Number(element.dataset.motionDelay));
      });
    });
    bindHero(root, session);
  }

  function preview(image, title) {
    if (!allowed(image)) return;
    for (const [animation, element] of animations) if (element === image || element === title) {
      animations.delete(animation);
      animation.cancel();
    }
    animate(image, [{opacity:.25, transform:'scale(1.035)'}, {opacity:1, transform:'scale(1)'}], {duration:440});
    reveal(title, 40);
  }

  function dialog(root) {
    const backdrop = root?.querySelector('.modal-backdrop');
    const modal = root?.querySelector('.modal');
    animate(backdrop, [{opacity:0},{opacity:1}], {duration:160});
    animate(modal, [{opacity:0,transform:'translateY(16px) scale(.985)'},{opacity:1,transform:'translateY(0) scale(1)'}], {duration:300});
  }

  function copyFace(element) {
    if (!element) return null;
    const copy = element.cloneNode(true);
    for (const node of [copy, ...copy.querySelectorAll('*')]) {
      for (const name of ['id','for','aria-live','aria-controls','aria-labelledby','aria-describedby','data-action','data-page','data-id']) node.removeAttribute(name);
      if (node.matches('a,button,input,select,textarea,[tabindex]')) node.setAttribute('tabindex','-1');
    }
    return copy;
  }

  function captureTurn(spread, direction) {
    for (const turn of [...turns]) turn.dispose();
    if (!allowed(spread)) return null;
    const result = {direction:direction < 0 ? -1 : 1};
    if (!compact?.matches) {
      result.art = copyFace(spread.querySelector('.spread-art'));
      result.text = copyFace(spread.querySelector('.spread-text'));
    }
    return result;
  }

  function turn(spread, snapshot) {
    if (!snapshot || !allowed(spread)) return;
    if (compact?.matches || !snapshot.art || !snapshot.text) {
      animate(spread, [
        {opacity:.55,transform:`translate3d(${snapshot.direction*18}px,0,0)`},
        {opacity:1,transform:'translate3d(0,0,0)'}
      ], {duration:340});
      return;
    }
    let overlay = null;
    let context = null;
    try {
      const forward = snapshot.direction > 0;
      overlay = document.createElement('div');
      overlay.className = `book-turn${forward ? '' : ' is-reverse'}`;
      overlay.setAttribute('aria-hidden','true');
      overlay.inert = true;
      const under = forward ? snapshot.art : snapshot.text;
      under.classList.add('book-turn-under');
      const leaf = document.createElement('div');
      leaf.className = 'turn-leaf';
      const front = forward ? snapshot.text : snapshot.art;
      front.classList.add('turn-face','turn-front');
      const back = copyFace(spread.querySelector(forward ? '.spread-art' : '.spread-text'));
      if (!back) return;
      back.classList.add('turn-face','turn-back');
      const shade = document.createElement('div');
      shade.className = 'turn-shade';
      leaf.append(front, back, shade);
      overlay.append(under, leaf);
      spread.append(overlay);
      const leafAnimation = animate(leaf, [
        {transform:'rotateY(0deg)'},
        {transform:`rotateY(${snapshot.direction*-42}deg)`, offset:.28},
        {transform:`rotateY(${snapshot.direction*-138}deg)`, offset:.76},
        {transform:`rotateY(${snapshot.direction*-180}deg)`}
      ], {duration:680, easing:'cubic-bezier(.4,0,.2,1)', fill:'forwards'});
      if (!leafAnimation) { overlay.remove(); return; }
      const others = [
        animate(under, [{opacity:1},{opacity:1,offset:.35},{opacity:0}], {duration:600,fill:'forwards'}),
        animate(shade, [{opacity:.03},{opacity:.24,offset:.5},{opacity:0}], {duration:680})
      ];
      let disposed = false;
      let timer = 0;
      context = {element:overlay, dispose:() => {
        if (disposed) return;
        disposed = true;
        clearTimeout(timer);
        for (const animation of [leafAnimation, ...others]) if (animation) {
          animations.delete(animation);
          animation.cancel();
        }
        overlay.remove();
        turns.delete(context);
      }};
      turns.add(context);
      timer = setTimeout(context.dispose, 950);
      leafAnimation.finished.then(context.dispose, context.dispose);
    } catch {
      context?.dispose();
      overlay?.remove();
    }
  }

  reduce?.addEventListener?.('change', () => { if (reduce.matches) stop(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  window.addEventListener('pagehide', () => stop());
  window.StoryMotion = Object.freeze({enter, preview, dialog, captureTurn, turn, stop});
})();
