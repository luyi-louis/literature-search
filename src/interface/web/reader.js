/* The reader: a document in the place of the results, its pages one under the other, drawn by PDF.js (lib/pdfjs) when they come near the view.
   The words are those of the search, or those typed in its field; the server says which pages hold them (/api/document) and where they
   stand in the text of a page (/api/light). The address keeps it all: #q=…&read=ID&page=12&find=…; history.state keeps the exact place.
   B.reader(host, behind, told) → {prepare(), open()}; B.read(d, page) opens a document, B.unread() leaves it. */
'use strict';
(function () {
  const B = window.BIB;
  const GAP = 10, EDGE = 12;                               // pixels: between two pages, on each side
  const FULL = 96 / 72;                                    // pixels for a point at 100 %
  const STEPS = [.1, .17, .25, .33, .5, .67, .75, .9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4, 5, 6, 8];
  const DOTS = 16e6;                                       // of a canvas, at most: beyond, the page is drawn less finely
  const LETTERS = 60000;                                   // of a page, at most, sent to be lit
  const NO_TEXT_IN = /-?\b(?:author|title|venue|year):(?:"[^"]*"?|\S*)|(?<=^|\s)-(?:"[^"]*"?|\S+)/gi;       // what a query wants elsewhere than in the text
  const SENTENCES = {PasswordException: 'This document is protected by a password', InvalidPDFException: 'This document is damaged', MissingPDFException: 'This document is no longer in its place'};

  /* ---- the address: that of the list, and besides the document, its page, its own words ---- */
  B.place = more => {
    const given = new URLSearchParams(location.hash.slice(1));
    for (const k of ['read', 'page', 'find']) given.delete(k);
    for (const [k, v] of Object.entries(more || {})) if (v) given.set(k, v);
    return `${given}` ? `/#${given}` : '/';
  };

  /* ---- PDF.js, asked for once ---- */
  let started = null;
  const start = () => started || (started = new Promise((done, failed) => {
    const s = B.el('script');
    s.src = '/web/pdf.min.js';
    s.addEventListener('load', () => {
      const lib = window.pdfjsLib;
      lib.GlobalWorkerOptions.workerSrc = '/web/pdf.worker.min.js';
      done({lib, worker: new lib.PDFWorker({verbosity: 0})});
    });
    s.addEventListener('error', () => { started = null; s.remove(); failed(new Error('PDF.js')); });
    document.head.append(s);
  }));
  // The only door to PDF.js. isEvalSupported: this version would run code hidden in a font (CVE-2024-4367). Only the parts of the file that are needed are asked.
  const load = ({lib, worker}, id) => lib.getDocument({url: `/file?id=${id}`, worker, isEvalSupported: false, disableStream: true, disableAutoFetch: true, rangeChunkSize: 1 << 18, standardFontDataUrl: '/web/', verbosity: 0});

  B.reader = (host, behind, told) => {
    let doc = null;                                        // the document open: {id, d, pdf, count, sizes, words, found, …}
    let zoom = 'width', turn = 0, boxes = [], breadth = 0, at = {page: 1, y: 0}, current = 1, before = null, side = null, sorry = null;           // sorry: what is shown when a document cannot be
    const sheets = new Map();                              // the pages in the page of the browser: number → {n, node, page, canvas, …}

    /* ---- the parts ---- */
    const bar = B.el('div', 'reader-bar'), body = B.el('div', 'reader-body'), aside = B.el('aside', 'reader-side'), view = B.el('div', 'sheets'), space = B.el('div', 'space');
    const name = B.el('div', 'reader-name'), number = B.el('input', 'number'), count = B.el('span', 'dim'), share = B.el('span', 'share'), field = B.el('div', 'field'), find = B.el('input'), total = B.el('span', 'tally'), slow = B.el('progress', 'slow');
    const group = (cls, ...content) => { const g = B.el('div', `tools ${cls}`); g.append(...content); return g; };
    const tool = (sign, title, act) => B.button('sign', title, act, B.sign(sign));
    const back = tool('back', 'Back to where the link was (Alt+←)', () => history.back()), panel = tool('side', 'Pages found, contents', () => { side = !shownSide(); drawSide(); });
    const wide = tool('width', 'Fit the width (Ctrl+0)', () => zoomTo('width')), whole = tool('sheet', 'Fit the page', () => zoomTo('page'));
    const outside = B.el('a', 'sign'), system = B.button('sign', 'Open in the computer\'s viewer (Ctrl+Enter)', () => B.openHere(doc, current), B.sign('outside'));
    number.type = find.type = 'text'; number.inputMode = 'numeric'; number.title = 'Page'; number.setAttribute('aria-label', 'Page');
    find.placeholder = 'Find'; find.maxLength = 500; find.spellcheck = false; find.title = 'Words in this document (Ctrl+F)'; find.setAttribute('aria-label', 'Words in this document');
    slow.setAttribute('aria-label', 'Opening');
    total.setAttribute('role', 'status'); view.tabIndex = 0; view.setAttribute('role', 'region'); view.setAttribute('aria-label', 'Pages');
    outside.target = '_blank'; outside.rel = 'noopener'; outside.title = 'Open in the browser\'s viewer: print, save (Ctrl+P)'; outside.setAttribute('aria-label', outside.title); outside.append(B.sign('print'));
    field.append(B.sign('glass', 16), find, total, tool('up', 'Previous place (Shift+F3)', () => step(-1)), tool('down', 'Next place (F3)', () => step(1)));
    bar.append(tool('left', 'Back to the results (Esc)', close), panel, name,
      group('', back, tool('up', 'Previous page (←)', () => go(current - 1)), number, count, tool('down', 'Next page (→)', () => go(current + 1))),
      group('zoom', tool('less', 'Smaller (Ctrl+−)', () => nudge(-1)), share, tool('more', 'Larger (Ctrl++)', () => nudge(1)), wide, whole, tool('turn', 'Turn the pages', rotate)),
      field, group('', outside, system));
    view.append(space); body.append(aside, view); host.append(bar, body);

    /* ---- where each page is ---- */
    const size = n => { const [w, h] = doc.sizes[n] || doc.size; return turn % 180 ? [h, w] : [w, h]; };
    function measure() {
      const free = view.clientWidth - 2 * EDGE, high = view.clientHeight - 2 * GAP;
      let y = GAP, most = 0;
      boxes = [null];
      for (let n = 1; n <= doc.count; n++) {
        const [w, h] = size(n), scale = Math.max(.02, zoom === 'width' ? free / w : zoom === 'page' ? Math.min(free / w, high / h) : zoom), box = {y, w: Math.round(w * scale), h: Math.round(h * scale), scale};
        boxes.push(box);
        y += box.h + GAP;
        most = Math.max(most, box.w);
      }
      breadth = Math.max(view.clientWidth, most + 2 * EDGE);
      space.style.width = `${breadth}px`; space.style.height = `${y}px`;
      for (const s of sheets.values()) lay(s);
    }
    const left = n => Math.max(EDGE, Math.round((breadth - boxes[n].w) / 2));
    function lay(s) {
      const b = boxes[s.n];
      s.node.style.transform = `translate(${left(s.n)}px, ${b.y}px)`; s.node.style.width = `${b.w}px`; s.node.style.height = `${b.h}px`;
      s.node.style.setProperty('--scale-factor', b.scale);
    }
    const pageAt = y => { let a = 1, b = doc.count; while (a < b) { const m = (a + b + 1) >> 1; if (boxes[m].y <= y) a = m; else b = m - 1; } return a; };
    // The place is a page and how far down it: it holds when the pages change size.
    const here = () => { const n = pageAt(view.scrollTop + GAP); return {page: n, y: (view.scrollTop + GAP - boxes[n].y) / boxes[n].h}; };
    const topOf = ({page, y}) => boxes[page].y + y * boxes[page].h - GAP;
    let put = null;                                        // the page gone to, shown as such until the next scroll
    function restore() { view.scrollTop = topOf(at); put = {top: view.scrollTop, page: put ? put.page : null}; }
    const seen = n => Math.min(view.scrollTop + view.clientHeight, boxes[n].y + boxes[n].h) - Math.max(view.scrollTop, boxes[n].y);
    function now() {
      if (put && put.page && Math.abs(put.top - view.scrollTop) < 2) return put.page;
      put = null;
      let best = pageAt(view.scrollTop + GAP);
      for (let n = best + 1; n <= doc.count && boxes[n].y < view.scrollTop + view.clientHeight; n++) if (seen(n) > seen(best) + 1) best = n;
      return best;
    }
    function go(page, y = 0) {
      if (!doc || !doc.count) return;
      page = Math.max(1, Math.min(doc.count, page));
      at = {page, y};
      view.scrollTop = topOf(at);
      put = {top: view.scrollTop, page};
      moved();
    }
    // Gone by a link: Back returns.
    function jump(page, y) {
      keepNow();
      history.pushState({depth: depth() + 1, at: {page, y}}, '', address(page));
      doc.aim = null;
      go(page, y);
      drawBar();
    }

    /* ---- the address and the way back ---- */
    const depth = () => (history.state && history.state.depth) || 1;
    const address = page => B.place({read: doc.id, page, find: doc.words !== doc.asked ? doc.words : ''});
    const keepNow = () => { if (doc && doc.count && !doc.closing) history.replaceState({depth: depth(), at}, '', address(current)); };
    const keep = B.later(250, keepNow);
    const textOf = q => (q || '').replace(NO_TEXT_IN, ' ').replace(/\s+/g, ' ').trim();
    function close() {
      if (!doc || doc.closing) return;
      keepNow();
      doc.closing = true;
      history.go(-depth());                                // follow() does the rest
    }
    function follow() {
      const given = new URLSearchParams(location.hash.slice(1)), id = given.get('read') || '', page = parseInt(given.get('page'), 10) || 1, kept = history.state && history.state.at;
      if (!/^[0-9a-f]{12}$/.test(id)) { leave(); return; }
      if (!history.state) {                                // come by the address alone: the list is put behind it
        const whole = location.href;
        history.replaceState(null, '', B.place());
        history.pushState({depth: 1}, '', whole);
      }
      const asked = textOf(given.get('q')), words = given.get('find') || asked;
      if (!doc || doc.id !== id) { open(id, kept || {page, y: 0}, Boolean(kept), asked, words); return; }
      doc.aim = null; doc.closing = false;
      if (doc.words !== words) look(words);
      const to = kept || {page, y: 0};
      go(to.page, to.y);
      drawBar();
    }

    /* ---- a document opened, and left ---- */
    let known = null;                                      // what the list knows of the document asked for
    B.read = (d, page) => { known = d; history.pushState({depth: 1}, '', B.place({read: d.id, page})); follow(); };
    async function open(id, to, exact, asked, words) {
      if (doc) drop();
      const mine = doc = {id, d: known && known.id === id ? known : null, asked, words, found: null, sizes: [], count: 0, aim: exact ? null : {page: to.page, which: 'best'}, spot: null, closing: false};
      known = null; turn = 0; at = to; current = to.page;
      if (!behind.inert) { before = document.activeElement; behind.inert = true; }
      host.hidden = false; view.hidden = false; forgive();
      space.style.height = '0'; space.append(slow);
      find.value = words; number.value = current; count.textContent = '';
      outside.href = `/file?id=${id}#page=${current}`;
      aside.replaceChildren(); drawName(); drawFound(); drawBar();
      view.focus({preventScroll: true});
      const facts = look(words);
      try {
        const ready = await start();
        if (mine !== doc) return;                          // left before it was asked for
        mine.task = load(ready, id);
        const pdf = await mine.task.promise, first = Math.max(1, Math.min(pdf.numPages, to.page));
        if (!mine.d) await facts;
        const page = await pdf.getPage(first).catch(() => null);
        if (mine !== doc) return;
        const v = page && page.getViewport({scale: 1});
        mine.pdf = pdf; mine.count = pdf.numPages; mine.size = v ? [v.width, v.height] : [595, 842];
        at = {...at, page: first};
        count.textContent = `/ ${B.count(mine.count)}`;
        number.style.width = `${String(mine.count).length + 1.6}ch`;
        slow.remove();
        measure();
        go(at.page, at.y);
        drawBar();
        contents(mine);
      } catch (e) { if (mine === doc) refuse(e); }
    }
    function refuse(e) {
      const text = SENTENCES[e && e.name] || 'This document could not be opened', gone = e && e.name === 'MissingPDFException', ways = B.el('div', 'group');
      ways.append(...(gone ? [] : [B.button('chip strong', 'Open in the computer\'s viewer (Ctrl+Enter)', () => B.openHere(doc, current), B.sign('outside', 16), 'Computer\'s viewer')]), B.button('chip', 'Back to the results (Esc)', close, 'Back'));
      forgive();
      sorry = B.el('div', 'middle');
      sorry.append(B.sign('other', 56), B.el('p', '', text), ways);
      body.append(sorry); view.hidden = true;
      drawSide(); drawBar();
      ways.firstChild.focus();
      if (!SENTENCES[e && e.name]) B.api('/api/progress');                                       // is the server still there?
    }
    const forgive = () => { if (sorry) sorry.remove(); sorry = null; };
    function drop() {
      for (const s of [...sheets.values()]) away(s);
      if (doc.task) doc.task.destroy().catch(() => {});
      doc = null;
    }
    function leave() {
      if (!doc) return;
      drop(); forgive();
      host.hidden = true;
      behind.inert = false;
      aside.replaceChildren();
      told();
      if (before && before.isConnected && before !== document.body) before.focus({preventScroll: true}); else (behind.querySelector('input') || behind).focus();
    }
    B.unread = leave;

    /* ---- the pages near the view ---- */
    const busy = {on: null, still: 0};                     // on: the document being drawn; still: a page already drawn waits for the end of a zoom
    function moved() {
      if (!doc || !doc.count) return;
      at = here();
      const n = now();
      if (n !== current || number.value !== String(n)) { current = n; if (document.activeElement !== number) number.value = n; outside.href = `/file?id=${doc.id}#page=${n}`; drawBar(); markFound(); }
      paint();
      keep();
    }
    function paint() {
      // Those within one height of the view, and the ones beside the page read; they leave a height further.
      const top = view.scrollTop, high = view.clientHeight, beside = n => Math.abs(n - current) < 2, within = (n, far) => boxes[n].y < top + (1 + far) * high && boxes[n].y + boxes[n].h > top - far * high;
      for (const s of [...sheets.values()]) if (!within(s.n, 2) && !beside(s.n)) away(s);
      for (let n = Math.max(1, Math.min(current - 1, pageAt(Math.max(0, top - high)))); n <= doc.count && (within(n, 1) || beside(n) || n < current); n++) if ((within(n, 1) || beside(n)) && !sheets.has(n)) {
        const s = {n, node: B.el('div', 'sheet'), places: [], items: null, words: null, drawn: ''};
        s.node.dataset.page = n;
        sheets.set(n, s);
        lay(s);
        space.append(s.node);
      }
      work();
    }
    function away(s) {
      sheets.delete(s.n);
      s.node.remove();
      if (s.task) s.task.cancel();
      if (s.canvas) s.canvas.width = 0;                    // its memory is given back at once
      if (s.page) s.page.cleanup();
    }
    const fineness = b => Math.min(window.devicePixelRatio || 1, Math.sqrt(DOTS / (b.w * b.h)));
    const wanted = s => { const b = boxes[s.n]; return `${b.w} ${b.h} ${fineness(b)}`; };
    // The page in view first, then the next one, then the one before.
    function next() {
      const waiting = [...sheets.values()].filter(s => !s.failed && s.drawn !== wanted(s) && !(s.canvas && performance.now() < busy.still)), rank = s => (seen(s.n) > 0 ? 0 : 1000) + Math.abs(s.n - current) * 2 + (s.n < current ? 1 : 0);
      return waiting.sort((a, b) => rank(a) - rank(b))[0];
    }
    // One queue a document: whatever becomes of a page asked of a document that is closed, the next one does not wait for it.
    async function work() {
      const mine = doc;
      if (busy.on === mine) return;
      busy.on = mine;
      try { for (let s = next(); s; s = mine === doc ? next() : null) await draw(s); } finally { if (busy.on === mine) busy.on = null; }
    }
    const rest = B.later(130, () => { if (doc && doc.count) work(); });
    const viewport = (s, scale) => s.page.getViewport({scale, rotation: (s.page.rotate + turn) % 360});
    // A page long to draw (a mask of 200 million points under a small drawing: five to ten seconds) is seen meanwhile as Poppler draws it.
    function still(s) {
      const img = s.still = B.el('img', 'still');
      img.alt = '';
      img.addEventListener('error', () => img.remove());
      img.src = `/thumb?id=${encodeURIComponent(doc.id)}&page=${s.n}`;
      s.node.prepend(img);
    }
    async function draw(s) {
      const mine = doc, there = () => mine === doc && sheets.get(s.n) === s, late = s.canvas || turn ? 0 : setTimeout(() => { if (there()) still(s); }, 700);
      try {
        if (!s.page) {
          s.page = await mine.pdf.getPage(s.n);
          if (!there()) return;
          const v = s.page.getViewport({scale: 1}), assumed = mine.sizes[s.n] || mine.size;
          mine.sizes[s.n] = [v.width, v.height];
          if (Math.abs(assumed[0] - v.width) > .5 || Math.abs(assumed[1] - v.height) > .5) { const held = put && put.page; measure(); restore(); if (held) put.page = held; paint(); if (!there()) return; }
        }
        if (!s.letters) { read(s); links(s); }
        const box = boxes[s.n], key = wanted(s), fine = fineness(box), canvas = B.el('canvas');
        canvas.width = Math.max(1, Math.round(box.w * fine)); canvas.height = Math.max(1, Math.round(box.h * fine));
        s.task = s.page.render({canvasContext: canvas.getContext('2d', {alpha: false}), viewport: viewport(s, box.scale), transform: [canvas.width / box.w, 0, 0, canvas.height / box.h, 0, 0]});
        await s.task.promise;
        s.task = null;
        if (!there()) { canvas.width = 0; return; }
        if (s.canvas) { s.canvas.replaceWith(canvas); s.canvas.width = 0; } else s.node.prepend(canvas);
        s.canvas = canvas; s.drawn = key;
        if (s.still) s.still.remove();
      } catch (e) {
        s.task = null;
        if (!there() || (e && e.name === 'RenderingCancelledException')) return;
        s.failed = true;
        s.node.append(B.el('p', 'spoilt', 'This page could not be drawn'));
      } finally { clearTimeout(late); }
    }

    /* ---- zoom ---- */
    function zoomTo(z, x = view.clientWidth / 2, y = 0) {  // the point of the page at (x, y) of the view stays there
      if (!doc || !doc.count) return;
      const held = put, n = pageAt(view.scrollTop + y), b = boxes[n], down = (view.scrollTop + y - b.y) / b.h, across = (view.scrollLeft + x - left(n)) / b.w;
      zoom = typeof z === 'number' ? Math.max(STEPS[0], Math.min(STEPS[STEPS.length - 1], z / FULL)) * FULL : z;
      busy.still = performance.now() + 120;
      measure();
      const c = boxes[n];
      view.scrollTop = c.y + down * c.h - y; view.scrollLeft = left(n) + across * c.w - x;
      put = held && held.page ? {top: view.scrollTop, page: held.page} : null;
      moved(); drawBar(); rest();
    }
    const nudge = way => { const z = boxes[current].scale / FULL; zoomTo(FULL * (way > 0 ? STEPS.find(k => k > z * 1.01) || z : [...STEPS].reverse().find(k => k < z * .99) || z)); };
    function rotate() {
      if (!doc || !doc.count) return;
      for (const s of [...sheets.values()]) away(s);
      turn = (turn + 90) % 360;
      measure(); go(current);
    }
    host.addEventListener('wheel', ev => {
      if (doc) doc.aim = null;
      if (!ev.ctrlKey) return;
      ev.preventDefault();                                 // else the whole window grows
      if (!doc || !doc.count) return;
      const r = view.getBoundingClientRect(), notch = Math.abs(ev.deltaY) >= 40;                 // a wheel; else two fingers
      zoomTo(boxes[current].scale * Math.exp(notch ? -Math.sign(ev.deltaY) * .1 : -ev.deltaY / 100), ev.clientX - r.left, Math.max(0, ev.clientY - r.top));
    }, {passive: false});
    view.addEventListener('scroll', moved, {passive: true});
    // A document left while it is being read: PDF.js cancels its request, and nobody waits for the answer any more. Nothing here cancels a request itself.
    window.addEventListener('unhandledrejection', ev => { if (ev.reason && ev.reason.name === 'AbortError') ev.preventDefault(); });
    view.addEventListener('pointerdown', () => { if (doc) doc.aim = null; });
    new ResizeObserver(() => { if (doc && doc.count && view.clientWidth) { const held = put && put.page; busy.still = performance.now() + 120; measure(); restore(); put.page = held || null; moved(); drawBar(); rest(); } }).observe(view);

    /* ---- the letters of a page, over its picture: selected, copied, lit ---- */
    async function read(s) {
      const mine = doc, there = () => mine === doc && sheets.get(s.n) === s, {lib} = await started;
      s.letters = B.el('div', 'letters');
      try {
        const content = await s.page.getTextContent();
        if (!there()) return;
        s.node.append(s.letters);
        s.divs = [];
        await lib.renderTextLayer({textContentSource: content, container: s.letters, viewport: viewport(s, boxes[s.n].scale), textDivs: s.divs}).promise;
        const end = B.el('div', 'end');                    // while text is being chosen, what is beside the letters counts as the end
        s.letters.append(end);
        s.letters.addEventListener('pointerdown', ev => { const r = s.letters.getBoundingClientRect(); if (ev.target !== s.letters) end.style.top = `${Math.max(0, (ev.clientY - r.top) / r.height) * 100}%`; end.classList.add('on'); });
        s.items = content.items.map(i => i.str);
        s.text = content.items.map(i => i.str + (i.hasEOL ? '\n' : '')).join('');
        s.starts = []; let from = 0;
        for (const i of content.items) { s.starts.push(from); from += i.str.length + (i.hasEOL ? 1 : 0); }
      } catch (e) { s.items = []; s.text = ''; s.starts = []; }                                   // the page is still seen
      if (there()) light(s);
    }
    document.addEventListener('pointerup', () => { for (const s of sheets.values()) { const end = s.letters && s.letters.querySelector('.end'); if (end) { end.classList.remove('on'); end.style.top = ''; } } });

    async function light(s) {
      const mine = doc, words = doc.words;
      if (!s.items || s.words === words) { arrive(); return; }
      const r = words && s.text.trim() ? await B.api('/api/light', {q: words, text: s.text.slice(0, LETTERS)}) : {lit: [], best: null};
      if (mine !== doc || sheets.get(s.n) !== s || doc.words !== words) return;
      let lit = r.lit || [];
      if (/[\ud800-\udbff]/.test(s.text)) {                // Python counts one for a letter that JavaScript counts two
        const places = []; let k = 0;
        for (const c of s.text) { places.push(k); k += c.length; }
        lit = lit.map(([a, b]) => [places[a], places[b - 1] + 1]);
      }
      const ranges = new Map();
      let i = 0;
      lit.forEach(([a, b], k) => {
        while (i + 1 < s.starts.length && s.starts[i + 1] <= a) i++;
        for (let j = i; j < s.items.length && s.starts[j] < b; j++) {
          const from = Math.max(0, a - s.starts[j]), to = Math.min(s.items[j].length, b - s.starts[j]);
          if (to > from) { if (!ranges.has(j)) ranges.set(j, []); ranges.get(j).push([from, to, k]); }
        }
      });
      for (const j of s.marked || []) if (!ranges.has(j)) s.divs[j].textContent = s.items[j];
      s.places = lit.map(() => []);
      for (const [j, some] of ranges) {
        s.divs[j].replaceChildren();
        B.lit(s.divs[j], s.items[j], some);
        [...s.divs[j].children].forEach((m, k) => s.places[some[k][2]].push(m));
      }
      s.marked = [...ranges.keys()]; s.best = r.best; s.words = words;
      if (doc.spot && doc.spot.page === s.n) point(doc.spot);
      arrive();
    }

    /* ---- the words found: which pages, and from one place to the next ---- */
    async function look(words, move) {
      const mine = doc;
      doc.words = words; doc.spot = null;
      const r = await B.ask('/api/document', {id: doc.id, q: words});
      if (mine !== doc || doc.words !== words) return;
      if (r.ok) { doc.d = r.document; drawName(); }
      doc.found = r.ok && words ? r.document.passages : [];
      drawFound(); drawBar();
      for (const s of sheets.values()) light(s);
      if (!move || !doc.count) return;
      keep();
      const to = doc.found.find(p => p.page >= current) || doc.found[0];
      if (to) aim(to.page, 'best');
    }
    function aim(page, which) {
      doc.aim = {page, which};
      if (page !== current || seen(page) < 1) go(page);
      arrive();
    }
    function arrive() {
      const a = doc.aim, s = a && sheets.get(a.page);
      if (!s || s.words !== doc.words || !doc.found) return;
      doc.aim = null;
      point({page: s.n, k: a.which === 'last' ? s.places.length - 1 : a.which === 'best' ? s.best || 0 : 0}, true);
    }
    // This place is the one: in its own colour, and brought in view.
    function point(spot, bring) {
      for (const m of space.querySelectorAll('mark.on')) m.classList.remove('on');
      doc.spot = spot;
      const s = sheets.get(spot.page), marks = s && s.places[spot.k];
      if (!marks || !marks.length) return;
      for (const m of marks) m.classList.add('on');
      if (!bring) return;
      const r = marks[0].getBoundingClientRect(), v = view.getBoundingClientRect(), b = boxes[s.n], held = put && put.page;
      if (r.top < v.top + 24 || r.bottom > v.bottom - 24) { at = {page: s.n, y: (r.top - v.top + view.scrollTop - .35 * v.height + GAP - b.y) / b.h}; view.scrollTop = topOf(at); put = {top: view.scrollTop, page: s.n}; moved(); }
      else if (held) put = {top: view.scrollTop, page: s.n};
      if (r.left < v.left || r.right > v.right) view.scrollLeft += r.left - v.left - v.width / 3;
    }
    function step(way) {
      if (!doc || !doc.count) return;
      if (!doc.found || !doc.found.length) { find.focus(); find.select(); return; }
      let {page, k} = doc.spot && seen(doc.spot.page) > 0 ? doc.spot : {page: current, k: null};
      const s = sheets.get(page), places = s && s.words === doc.words ? s.places : [];
      if (k === null) {                                    // nothing pointed at in view: from the top of the view
        const top = view.getBoundingClientRect().top, first = places.findIndex(p => p[0] && p[0].getBoundingClientRect().top >= top);
        k = way > 0 ? (first < 0 ? places.length : first) - 1 : first < 0 ? places.length : first;
      }
      if (places[k + way]) { doc.aim = null; point({page, k: k + way}, true); return; }
      const pages = doc.found.map(p => p.page), after = way > 0 ? pages.find(p => p > page) || pages[0] : pages.filter(p => p < page).pop() || pages[pages.length - 1];
      aim(after, way > 0 ? 'first' : 'last');
    }

    /* ---- the side: the pages found, the contents ---- */
    let tab = 'found';
    const canFound = () => Boolean(doc && doc.found && doc.found.length), canTree = () => Boolean(doc && doc.tree);
    const shownSide = () => (canFound() || canTree()) && !sorry && (side === null ? foreseen() : side);
    // The list knows at once whether the words are in the text: the pages do not change size once drawn.
    const foreseen = () => (doc.found ? canFound() : Boolean(doc.d && doc.d.passages && doc.d.passages.length)) && host.clientWidth > 760;
    const rows = new Map();
    function drawFound() {
      rows.clear();
      const list = B.el('div', 'found-pages');
      for (const p of doc.found || (doc.d && doc.d.passages) || []) {
        const row = B.button('found-page', `Page ${p.page}`, () => { aim(p.page, 'best'); view.focus({preventScroll: true}); }, B.el('span', 'page', `p. ${B.count(p.page)}`), B.lit(B.el('span', 'text'), ...B.crop(p)));
        rows.set(p.page, row);
        list.append(row);
      }
      doc.list = list;
      const mute = doc.d && doc.d.state === 'no_text';
      total.textContent = mute ? 'no text' : doc.found && doc.words ? B.many(doc.found.length, 'page') : '';
      total.classList.toggle('warn', Boolean(mute || (doc.found && doc.words && !doc.found.length)));
      total.title = mute ? 'A scan: its words cannot be found' : 'Pages where the words are';
      tab = 'found';
      drawSide(); markFound();
    }
    function markFound() {
      for (const [page, row] of rows) if (row.classList.toggle('on', page === current) && aside.contains(row)) row.scrollIntoView({block: 'nearest'});
    }
    function drawSide() {
      const some = {found: rows.size > 0, tree: canTree()}, both = some.found && some.tree;
      if (!some[tab]) tab = some.tree ? 'tree' : 'found';
      const open = !sorry && (some.found || some.tree) && (side === null ? foreseen() : side);
      aside.hidden = !open;
      panel.disabled = !(some.found || some.tree) || Boolean(sorry);
      panel.classList.toggle('on', open);
      if (!open) return;
      const tabs = B.el('div', 'sorts');
      for (const [id, label] of [['found', 'Found'], ['tree', 'Contents']]) if (some[id]) { const b = B.button(tab === id ? 'on' : '', label, () => { tab = id; drawSide(); markFound(); }, label); b.setAttribute('aria-pressed', tab === id); tabs.append(b); }
      tabs.classList.toggle('one', !both);
      aside.replaceChildren(tabs, tab === 'found' ? doc.list : doc.tree);
    }
    async function contents(mine) {
      const outline = await mine.pdf.getOutline().catch(() => null);
      if (mine !== doc || !outline || !outline.length) return;
      doc.tree = branch(outline, outline.length < 3 && !(outline.some(i => i.items.length > 60)));
      if (side || !aside.hidden) drawSide(); else panel.disabled = false;
    }
    function branch(items, unfolded) {
      const box = B.el('div', 'tree');
      for (const item of items) {
        const line = B.el('div', 'branch'), title = (item.title || '').replace(/\s+/g, ' ').trim() || '—';
        const fold = B.button('fold', 'Unfold', () => unfold(!under), '▸'), label = B.button('leaf', title, () => reach(item), title);
        let under = null;
        const unfold = on => {
          if (under) { under.remove(); under = null; }
          if (on) { under = branch(item.items, false); line.after(under); }
          fold.textContent = on ? '▾' : '▸'; fold.title = on ? 'Fold' : 'Unfold'; fold.setAttribute('aria-label', fold.title); fold.setAttribute('aria-expanded', on);
        };
        if (item.items.length) line.append(fold); else line.append(B.el('span', 'fold'));
        line.append(label); box.append(line);
        if (item.items.length && unfolded) unfold(true);
      }
      return box;
    }

    /* ---- links, inside the document and out of it ---- */
    const outer = url => /^(?:https?|mailto):/i.test(url || '');
    async function target(dest) {
      const d = typeof dest === 'string' ? await doc.pdf.getDestination(dest) : dest;
      if (!Array.isArray(d)) return null;
      const n = (Number.isInteger(d[0]) ? d[0] : await doc.pdf.getPageIndex(d[0])) + 1, kind = d[1] && d[1].name;
      const [x, y] = kind === 'XYZ' ? [d[2], d[3]] : /^FitB?H$/.test(kind) ? [0, d[2]] : kind === 'FitR' ? [d[2], d[5]] : [0, null];
      if (typeof y !== 'number') return {page: n, y: 0};
      const page = await doc.pdf.getPage(n), v = page.getViewport({scale: 1, rotation: (page.rotate + turn) % 360});
      return {page: n, y: Math.max(0, Math.min(.98, v.convertToViewportPoint(x || 0, y)[1] / v.height))};
    }
    async function reach({dest, url, action}) {
      const mine = doc, named = {NextPage: current + 1, PrevPage: current - 1, FirstPage: 1, LastPage: doc.count}[action];
      if (outer(url)) { const a = B.el('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.click(); return; }
      const to = named ? {page: named, y: 0} : await target(dest).catch(() => null);
      if (mine !== doc) return;
      if (to) { jump(to.page, to.y); view.focus({preventScroll: true}); } else B.toast('This link leads nowhere');
    }
    async function links(s) {
      const all = await s.page.getAnnotations().catch(() => []);
      if (!doc || sheets.get(s.n) !== s) return;
      const v = viewport(s, 1), box = B.el('div', 'links');
      for (const a of all) {
        if (a.subtype !== 'Link' || !(outer(a.url) || a.dest || a.action)) continue;
        const [x1, y1, x2, y2] = v.convertToViewportRectangle(a.rect), n = B.el(outer(a.url) ? 'a' : 'button');
        n.style.left = `${Math.min(x1, x2) / v.width * 100}%`; n.style.top = `${Math.min(y1, y2) / v.height * 100}%`;
        n.style.width = `${Math.abs(x2 - x1) / v.width * 100}%`; n.style.height = `${Math.abs(y2 - y1) / v.height * 100}%`;
        n.tabIndex = -1;
        if (outer(a.url)) { n.href = a.url; n.target = '_blank'; n.rel = 'noopener noreferrer'; n.title = a.url; } else {
          n.type = 'button';
          n.addEventListener('click', () => reach(a));
          n.addEventListener('pointerenter', async () => { const to = a.dest && await target(a.dest).catch(() => null); if (to) n.title = `Page ${to.page}`; }, {once: true});
        }
        box.append(n);
      }
      if (box.firstChild) s.node.append(box);
    }

    /* ---- the bar ---- */
    function drawName() {
      const d = doc.d, about = d ? [d.authors, d.venue, d.year].filter(Boolean).join(' · ') : '';
      name.replaceChildren(B.el('b', '', d ? d.title : ''), B.el('span', 'dim', about));
      name.title = d ? [d.title, about].filter(Boolean).join('\n') : '';
      if (d) document.title = `${d.title} · ${B.NAME}`;
    }
    function drawBar() {
      const ready = Boolean(doc.count);
      back.hidden = depth() < 2;
      for (const b of bar.querySelectorAll('.tools:first-of-type .sign, .zoom .sign, .field .sign')) b.disabled = !ready;
      number.disabled = find.disabled = Boolean(sorry);
      share.textContent = ready ? `${Math.round(boxes[current].scale / FULL * 100)} %` : '';
      wide.classList.toggle('on', zoom === 'width'); whole.classList.toggle('on', zoom === 'page');
      wide.setAttribute('aria-pressed', zoom === 'width'); whole.setAttribute('aria-pressed', zoom === 'page');
    }
    bar.addEventListener('click', ev => { if (ev.detail && doc && ev.target.closest('.sign')) view.focus({preventScroll: true}); });       // the keys go to the pages again
    number.addEventListener('focus', () => number.select());
    number.addEventListener('blur', () => { number.value = current; });
    number.addEventListener('keydown', ev => {
      if (ev.key !== 'Enter') return;
      ev.preventDefault();
      const n = parseInt(number.value.replace(/\D/g, ''), 10);
      if (n) jump(n, 0);
      view.focus({preventScroll: true});
    });
    const typed = B.later(200, () => { if (doc && find.value.trim() !== doc.words) look(find.value.trim(), true); });
    find.addEventListener('input', typed);
    find.addEventListener('keydown', ev => {
      if (ev.key !== 'Enter') return;
      ev.preventDefault();
      if (find.value.trim() !== doc.words) look(find.value.trim(), true); else step(ev.shiftKey ? -1 : 1);
    });

    /* ---- the keys ---- */
    document.addEventListener('keydown', ev => {
      if (!doc || document.querySelector('dialog[open]') || ev.isComposing || ev.target.closest('[class^="tr-"]')) return;                 // a ticket is being written
      const typing = ev.target === find || ev.target === number, control = ev.ctrlKey || ev.metaKey, sideways = view.scrollWidth > view.clientWidth + 1;
      const roll = share => (view.contains(ev.target) || (ev.key === ' ' && ev.target !== document.body) ? null : () => view.scrollBy(0, share * view.clientHeight));     // the browser rolls what has the focus
      const act = control
        ? {f: () => { find.focus(); find.select(); }, g: () => step(ev.shiftKey ? -1 : 1), p: () => outside.click(), Enter: () => B.openHere(doc, current), 0: () => zoomTo('width'), '+': () => nudge(1), '=': () => nudge(1), '-': () => nudge(-1)}[ev.key.length === 1 ? ev.key.toLowerCase() : ev.key]
        : ev.altKey ? (ev.key === 'ArrowLeft' && depth() > 1 ? () => history.back() : null)
          : ev.key === 'Escape' ? () => (typing ? view.focus({preventScroll: true}) : close())
            : ev.key === 'F3' ? () => step(ev.shiftKey ? -1 : 1)
              : typing ? null
                : {'/': () => { find.focus(); find.select(); }, ArrowLeft: sideways ? null : () => go(current - 1), ArrowRight: sideways ? null : () => go(current + 1), Home: () => go(1), End: () => go(doc.count),
                  PageDown: roll(.9), PageUp: roll(-.9), ArrowDown: roll(.08), ArrowUp: roll(-.08), ' ': roll(ev.shiftKey ? -.9 : .9), '+': () => nudge(1), '-': () => nudge(-1)}[ev.key];
      if (doc.aim && !typing && /^(?:Arrow|Page|Home|End| )/.test(ev.key)) doc.aim = null;
      if (!act) return;
      ev.preventDefault();
      act();
    });

    window.addEventListener('popstate', follow);
    host.hidden = true;
    return {prepare: () => start().catch(() => {}), open: () => Boolean(doc), follow};
  };
})();
