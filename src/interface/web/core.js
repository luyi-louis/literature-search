/* What the page shares: elements, signs, requests, words lit, dialogs, and rows of which only those in view are in the page.
   The text of a document is hostile input: it enters the page as text (textContent), never as HTML. */
'use strict';
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const B = window.BIB = {NAME: 'Literature Search'};

  B.el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  };
  B.button = (cls, title, act, ...content) => {
    const b = B.el('button', cls);
    b.type = 'button'; b.title = title; b.setAttribute('aria-label', title);
    b.append(...content);
    b.addEventListener('click', act);
    return b;
  };

  /* ---- signs, 20 × 20 ---- */
  const SIGNS = {
    article: 'M5,2.5H12L15.5,6V17.5H5ZM12,2.5V6H15.5M7.5,9.5H13M7.5,12H13M7.5,14.5H11',
    book: 'M10,5C8,3.5 5,3.5 2.5,4V15.5C5,15 8,15 10,16.5C12,15 15,15 17.5,15.5V4C15,3.5 12,3.5 10,5ZM10,5V16.5',
    course: 'M2.5,3.5H17.5V13H2.5ZM10,13V15M6.5,17.5L10,15L13.5,17.5M5.5,10L8.5,7L11,9L14.5,6',
    thesis: 'M10,4L1.5,8L10,12L18.5,8ZM5,9.7V14C7,16 13,16 15,14V9.7M18.5,8V13.5',
    other: 'M5,2.5H12L15.5,6V17.5H5ZM12,2.5V6H15.5',
    glass: 'M8.5,2.5A6,6 0 1 0 8.5,14.5A6,6 0 1 0 8.5,2.5ZM13,13L17.5,17.5',
    shelf: 'M3,3.5H6.5V16.5H3ZM6.5,3.5H10V16.5H6.5ZM11.5,4.5L14.8,3.7L17.5,15.8L14.2,16.5Z',
    globe: 'M10,2.5A7.5,7.5 0 1 0 10,17.5A7.5,7.5 0 1 0 10,2.5ZM2.5,10H17.5M10,2.5C6,6.5 6,13.5 10,17.5C14,13.5 14,6.5 10,2.5',
    fetch: 'M10,3V13M5.5,8.8L10,13.3L14.5,8.8M3.5,17H16.5',
    folder: 'M2.5,4.5H8L9.5,6.5H17.5V16H2.5Z', bin: 'M3.5,5.5H16.5M8,5.5V3.5H12V5.5M5,5.5L5.8,17H14.2L15,5.5M8.4,8.5V14M11.6,8.5V14',
    outside: 'M8,4H4V16H16V12M11,3.5H16.5V9M16.5,3.5L9.5,10.5',
    copy: 'M7,7H16.5V17H7ZM13,7V3.5H3.5V13.5H7',
    pages: 'M6.5,2.5H16.5V14.5H6.5ZM6.5,5H3.5V17.5H13.5V14.5',
    left: 'M8.5,4L2.5,10L8.5,16M2.5,10H17.5', back: 'M7,3.5L3,7.5L7,11.5M3,7.5H12A4.5,4.5 0 0 1 12,16.5H8', side: 'M2.5,3.5H17.5V16.5H2.5ZM7.5,3.5V16.5',
    up: 'M4.5,12.5L10,7L15.5,12.5', down: 'M4.5,7.5L10,13L15.5,7.5', less: 'M4.5,10H15.5', more: 'M4.5,10H15.5M10,4.5V15.5',
    width: 'M2.5,4V16M17.5,4V16M5,10H15M7.5,7.5L5,10L7.5,12.5M12.5,7.5L15,10L12.5,12.5', sheet: 'M5.5,2.5H14.5V17.5H5.5Z', turn: 'M15.5,7A6.5,6.5 0 1 0 16.5,10.5M15.8,2.8V7.2H11.4',
    tag: 'M3,3.5H10L17.3,10.8L10.8,17.3L3,9.5ZM6.4,6.9V7',
    pen: 'M3.5,16.5L4.5,12.5L13,4L16,7L7.5,15.5ZM11,6L14,9',
    print: 'M6,7V2.5H14V7M6,14H3V7H17V14H14M6,11.5H14V17.5H6Z',
    later: 'M4,2.5H12V9M4,2.5V17.5H9M6.5,6H9.5M6.5,9H9.5M14,10.5V16.5M11,13.8L14,16.8L17,13.8',
  };
  B.sign = (name, size = 20) => {
    const s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
    for (const [k, v] of Object.entries({width: size, height: size, viewBox: '0 0 20 20', class: `sign-${name}`, 'aria-hidden': 'true'})) s.setAttribute(k, v);
    p.setAttribute('d', SIGNS[name] || SIGNS.other);
    s.append(p);
    return s;
  };
  B.KINDS = [['article', 'Articles', 'Article'], ['book', 'Books', 'Book'], ['course', 'Courses', 'Course'], ['thesis', 'Theses', 'Thesis'], ['other', 'Other', 'Other']];
  B.kind = kind => B.KINDS.find(([k]) => k === kind)[2];

  /* ---- words and numbers ---- */
  B.count = n => Number(n || 0).toLocaleString('en-GB');
  B.many = (n, one, more = `${one}s`) => `${B.count(n)} ${n === 1 ? one : more}`;
  B.size = bytes => {
    const units = ['B', 'kB', 'MB', 'GB', 'TB'], k = Math.min(units.length - 1, Math.max(0, Math.floor(Math.log10(bytes || 1) / 3)));
    return k ? `${(bytes / 1000 ** k).toFixed(2)} ${units[k]}` : `${bytes || 0} B`;
  };
  B.date = iso => { const d = new Date(iso); return Number.isNaN(+d) ? '' : d.toLocaleString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'}); };
  // without the letters or the number that only sort it: « B___P_Photonics », « 3_Photonics », « P_Photonics » → « Photonics »; « 3D_materials » and « X_rays » stay; of a whole path, its last folder
  B.folder = name => (name ? (/^([\\/]|[A-Za-z]:)/.test(name) && name.split(/[\\/]+/).filter(Boolean).pop() || name).replace(/^(?:[A-Z0-9]_{3}(?:[A-Z0-9]{1,2}_+)*|(?:[A-Z]{1,2}_+)?\d{1,2}_+|[A-Z]_(?=[A-Z][a-z]))(?=.)/, '').replace(/_+/g, ' ') : '/');
  // the folders of a place, each with the path that filters on it. In another folder than the first: « /a/folder//sub/name.pdf »
  B.steps = path => {
    const cut = path.lastIndexOf('//'), out = cut < 0 ? [] : [path.slice(0, cut)], names = (cut < 0 ? path : path.slice(cut + 2)).split('/').slice(0, -1);
    for (const name of names) out.push(out.length ? `${out[out.length - 1]}${cut >= 0 && out.length === 1 ? '//' : '/'}${name}` : name);
    return out;
  };
  // the text with some of its characters lit, from `ranges` [[start, end[, …]
  B.lit = (node, text, ranges) => {
    let at = 0;
    for (const [from, to] of ranges || []) {
      if (from < at || to <= from) continue;
      node.append(text.slice(at, from), B.el('mark', '', text.slice(from, to)));
      at = to;
    }
    node.append(text.slice(at));
    return node;
  };
  // one line of a passage: begun a few words before its first word lit
  const BEFORE = 36;
  B.crop = ({text, lit}) => {
    const first = lit.length ? lit[0][0] : 0;
    if (first <= BEFORE) return [text, lit];
    const from = text.indexOf(' ', first - BEFORE) + 1, start = from > 0 && from <= first ? from : first;
    return [`…${text.slice(start)}`, lit.map(([a, b]) => [a - start + 1, b - start + 1])];
  };
  B.aside = ev => ev.button > 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey;          // a click meant for another tab
  B.best = d => (d.passages && d.passages.length ? d.passages[0].page : 1);

  /* ---- the server ---- */
  const gone = B.el('div', 'gone', `${B.NAME} is closed: start it again`);
  gone.setAttribute('role', 'alert');
  B.api = async (path, body, signal) => {
    let reply;
    try { reply = await fetch(path, body === undefined ? {signal} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
    catch (e) { if (signal && signal.aborted) return {ok: false, gone: true}; document.body.append(gone); return {ok: false, message: gone.textContent, gone: true}; }
    gone.remove();
    return reply.ok ? reply.json() : {ok: false, message: `${reply.status} ${await reply.text()}`};
  };
  B.ask = (path, given, signal) => B.api(`${path}?${new URLSearchParams(Object.entries(given).filter(([, v]) => v !== null && v !== undefined && v !== ''))}`, undefined, signal);
  B.act = async (path, body) => { const r = await B.api(path, body); if (!r.ok && !r.gone) B.toast(r.message); return r; };
  // the last call wins: once, `wait` ms after it
  B.later = (wait, run) => { let timer = null; return (...given) => { clearTimeout(timer); timer = setTimeout(run, wait, ...given); }; };

  /* ---- words said, dialogs ---- */
  let said = null;
  // way: [name, what it does], a button that stays longer
  B.toast = (text, way) => {
    if (said) said.remove();
    const n = said = B.el('div', 'toast', text);
    n.setAttribute('role', 'status');
    if (way) n.append(B.button('chip', '', () => { n.remove(); way[1](); }, way[0]));
    document.body.append(n);
    setTimeout(() => n.remove(), way ? 12000 : 4000);
  };
  // content: nodes; answers: [[label, value, class]]; resolves the value of the button pressed, null on Escape
  B.dialog = (content, answers = [], cls = '') => new Promise(done => {
    const d = B.el('dialog', cls), form = B.el('form'), foot = B.el('div', 'answers');
    let value = null;
    form.method = 'dialog';
    for (const [label, v, look] of answers) { const b = B.el('button', look || 'chip', label); b.addEventListener('click', () => { value = v; }); foot.append(b); }
    form.append(...content, foot);
    d.append(form);
    document.body.append(d);
    d.addEventListener('close', () => { d.remove(); done(value); });
    d.addEventListener('pointerdown', ev => {              // outside it: on its veil, not on its own scroll bar
      const box = d.getBoundingClientRect();
      if (ev.target === d && (ev.clientX < box.left || ev.clientX > box.right || ev.clientY < box.top || ev.clientY > box.bottom)) d.close();
    });
    d.showModal();
    d.scrollTop = 0;                                       // the button that has the focus is at its foot
  });
  B.copy = async (text, button) => {
    try { await navigator.clipboard.writeText(text); } catch (e) { B.toast('The clipboard is refused by this browser'); return; }
    button.classList.add('copied');
    setTimeout(() => button.classList.remove('copied'), 1400);
  };

  /* ---- rows: only those in view are in the page ----
     draw(i) → a node; height(i) in pixels; need(from, to): rows on the point of being seen */
  B.Rows = (host, {draw, height, need}) => {
    const space = B.el('div', 'space'), shown = new Map();
    let tops = [0], count = 0;
    host.append(space);
    const measure = () => { tops = [0]; for (let i = 0; i < count; i++) tops.push(tops[i] + height(i)); space.style.height = `${tops[count]}px`; };
    const at = y => {                                      // the row at this height
      let a = 0, b = count - 1;
      while (a < b) { const m = (a + b + 1) >> 1; if (tops[m] <= y) a = m; else b = m - 1; }
      return a;
    };
    function paint() {
      const from = count ? Math.max(0, at(host.scrollTop) - 3) : 0, to = count ? Math.min(count, at(host.scrollTop + host.clientHeight) + 4) : 0;
      for (const [i, n] of shown) if (i < from || i >= to) { n.remove(); shown.delete(i); }
      let next = null;
      for (let i = to - 1; i >= from; i--) {
        let n = shown.get(i);
        if (!n) {
          n = draw(i);
          n.style.transform = `translateY(${tops[i]}px)`;
          n.style.height = `${height(i)}px`;
          shown.set(i, n);
          space.insertBefore(n, next);
        }
        next = n;
      }
      if (to > from) need(from, to);
    }
    host.addEventListener('scroll', paint, {passive: true});
    const forget = () => { for (const n of shown.values()) n.remove(); shown.clear(); };
    let wide = 0;                                          // a row is drawn for its width
    new ResizeObserver(() => { if (host.clientWidth !== wide) { wide = host.clientWidth; forget(); } paint(); }).observe(host);
    return {
      // `place`: the first row in view, and the pixels of it that are above
      reset(n, [first, above] = [0, 0]) { count = n; forget(); measure(); host.scrollTop = tops[Math.min(first, count)] + above; paint(); },
      place: () => { const i = count ? at(host.scrollTop) : 0; return [i, host.scrollTop - tops[i]]; },
      // rows came in the place of those that were waiting: what is in view stays where it is
      changed() {
        const first = count ? at(host.scrollTop) : 0, within = host.scrollTop - tops[first];
        forget(); measure();
        host.scrollTop = tops[first] + within;
        paint();
      },
      again(i) { const n = shown.get(i); if (n) { n.remove(); shown.delete(i); paint(); } },
      reveal(i) {
        const top = tops[i], bottom = tops[i + 1];
        if (top < host.scrollTop) host.scrollTop = top; else if (bottom > host.scrollTop + host.clientHeight) host.scrollTop = bottom - host.clientHeight;
        paint();
      },
      page: () => Math.max(1, at(host.scrollTop + host.clientHeight) - at(host.scrollTop) - 1),
      node: i => shown.get(i),
    };
  };
})();
