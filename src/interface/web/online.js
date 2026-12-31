/* The papers that are not here: the words go to the open services when the user says so, never while typing; what they answer is one
   list, with the PDFs that are free. The page's own field is used. B.online(host, {start, input, seek, said, left}) →
   {show(words, go), again(), typed(), key(ev), leave(), asked(), found()}. go: ask them; else only what they said before. */
'use strict';
(function () {
  const B = window.BIB, HIT = 47;                          // pixels: a paper of the list (views.css)
  const ELSEWHERE = [['scholar', 'Google Scholar'], ['ieee', 'IEEE Xplore'], ['optica', 'Optica']];
  const MOST_AUTHORS = 12;

  B.online = (host, {start, input, seek, said, left: counted}) => {
    let waiting = null, words = '', now = null, papers = [], chosen = -1, touched = false, free = false, newest = false, turn = 0, services = start.services, fetches = {}, left = null;

    const bar = B.el('div', 'group services'), body = B.el('div', 'body'), panel = B.el('div', 'panel results'), list = B.el('div', 'list'), aside = B.el('aside', 'panel card'), wide = B.el('div', 'wide');
    list.id = 'far'; list.tabIndex = 0;
    for (const [k, v] of Object.entries({role: 'grid', 'aria-label': 'Papers'})) list.setAttribute(k, v);
    aside.setAttribute('aria-label', 'Paper');
    panel.append(list); body.append(panel, aside); host.append(bar, body, wide);
    const more = () => now && !now.busy && Object.values(now.sources).some(s => s.more);
    const rows = B.Rows(list, {draw: i => (i < papers.length ? line(papers[i], i) : further()), height: () => HIT, need: () => {}});
    // looked at, the list or the card stays as it is: what comes late goes under it
    for (const kind of ['wheel', 'pointerdown', 'touchstart', 'focusin']) body.addEventListener(kind, () => { touched = true; }, {passive: true});

    /* ---- the question ---- */
    const on = () => services.filter(s => s.on);
    async function show(q, go) {
      q = q.trim();
      if (!go && now && q === words) {                      // back from a document, or from another view: as it was
        draw();
        if (left) { rows.reset(papers.length + (more() ? 1 : 0), left); left = null; again(); }
        return;
      }
      left = null;
      if (q !== words) { now = null; papers = []; chosen = -1; touched = false; }
      words = q;
      await ask(go ? {} : {known: true});
    }
    async function ask(how) {
      const mine = ++turn;
      if (waiting) waiting.abort();                        // the browser keeps six lines to the server, and each wait holds one
      const own = waiting = new AbortController();
      if (!words || !on().length) { now = null; papers = []; chosen = -1; draw(); return; }
      draw(!how.known);
      let r = await B.act('/api/online', {q: words, ...how});
      while (mine === turn && r.ok) {
        if (!r.asked) { now = null; papers = []; chosen = -1; break; }
        take(r);
        if (!r.busy) return;
        r = await B.ask('/api/online', {q: words, seen: r.version}, own.signal);
      }
      if (mine === turn) draw();
    }
    // the best first; once the user has begun to look at the list, what still comes goes under it
    function take(r, anew = false, held = touched) {
      const key = chosen >= 0 && papers[chosen] ? papers[chosen].id : null, place = rows.place();
      now = r;
      if (!anew) for (const p of r.papers) if (p.fetch) fetches[p.id] = p.fetch;
      let all = r.papers.filter(p => !free || p.pdf || p.held);
      if (newest) all.sort((a, b) => (b.year || 0) - (a.year || 0));
      if (held && !anew) {
        const by = new Map(all.map(p => [p.id, p])), before = papers.map(p => by.get(p.id)).filter(Boolean), known = new Set(before);
        all = [...before, ...all.filter(p => !known.has(p))];
      }
      papers = all;
      chosen = held && key ? papers.findIndex(p => p.id === key) : -1;
      if (chosen < 0 && papers.length) chosen = 0;
      draw();
      rows.reset(papers.length + (more() ? 1 : 0), held && !anew ? place : undefined);
      follow();
    }
    const change = () => { if (now) take(now, true); else draw(); };

    /* ---- what is in the bar: the services, each with its number; free PDFs, order; the sites that no program may ask ---- */
    async function toggle(service) {
      const off = services.filter(s => (s.id === service.id ? s.on : !s.on)).map(s => s.id), r = await B.act('/api/settings', {not_asked: off});
      if (!r.ok) return;
      services = r.services;
      const asked = now !== null, added = !service.on;
      if (asked) await ask(added ? {} : {known: true}); else draw();
    }
    function drawBar(asking) {
      const focused = bar.contains(document.activeElement) ? document.activeElement.dataset.id : null;
      const chip = (id, title, pressed, act, ...content) => { const b = B.button('chip' + (pressed ? ' on' : ''), title, act, ...content); b.dataset.id = id; b.setAttribute('aria-pressed', pressed); return b; };
      const chips = services.map(s => {
        const told = s.on && now && now.sources[s.id], waits = s.on && (told ? told.state === 'waiting' : asking), failed = told && told.state === 'failed';
        const title = !s.on ? `${s.name} is not asked` : failed ? `${s.name}: ${told.why}` : told && !waits ? `${s.name}: the first ${B.count(told.count)} of ${B.count(told.total)}` : `${s.name} is asked`;
        return chip(s.id, title, s.on, () => toggle(s), B.el('span', '', s.name), B.el('span', 'n' + (failed ? ' warn' : ''), failed ? '⚠' : waits ? '…' : told ? B.count(told.count) : ''));
      });
      const list = now ? [B.el('span', 'gap'), chip('pdf', 'Only those whose PDF is free, or here', free, () => { free = !free; change(); }, 'PDF'),
        chip('newest', 'The newest first', newest, () => { newest = !newest; change(); }, 'Newest')] : [];
      const away = words ? [B.el('span', 'gap'), ...ELSEWHERE.map(([site, name]) => { const b = B.button('chip away', `These words at ${name}, in your browser`, () => B.act('/api/online/open', {site, q: input.value.trim() || words}), name, B.sign('outside', 14)); b.dataset.id = site; return b; })] : [];
      bar.replaceChildren(...chips, ...list, ...away);
      const b = focused && [...bar.children].find(k => k.dataset.id === focused);
      if (b) b.focus();
    }

    /* ---- one paper ---- */
    const by = p => (p.authors.length > 3 ? `${p.authors[0]} et al.` : p.authors.join(', '));
    const tag = p => (p.held ? [B.el('span', 'tag here', 'in my library')] : p.pdf ? [B.el('span', 'tag', 'PDF')] : []);
    const later = async p => {
      const r = p.wanted ? await B.act('/api/wanted/drop', {ids: [p.wanted]}) : await B.act('/api/wanted', {id: p.id});
      if (!r.ok) return;
      const there = now && now.papers.find(k => k.id === p.id), id = p.wanted ? null : (r.added[0] || r.known[0]);
      if (there) there.wanted = id;
      p.wanted = id;
      counted(r.left); drawCard();
    };
    const local = p => ({id: p.held, title: p.title, authors: p.authors.join(', '), venue: p.venue, year: p.year, kind: p.kind, passages: []});
    function line(p, i) {
      const n = B.el('div', 'hit' + (i === chosen ? ' on' : '')), kind = B.el('span', 'kind'), about = B.el('span', 'about'), head = B.el('div', 'head'), title = p.held ? B.link('title', local(p), 1, p.title) : B.el('span', 'title', p.title);
      if (p.held) { title.textContent = p.title; title.tabIndex = -1; } else title.title = p.title;
      n.id = `far-${i}`; n.setAttribute('role', 'row'); n.setAttribute('aria-rowindex', i + 1); n.setAttribute('aria-selected', i === chosen);
      kind.append(B.sign(p.kind)); kind.title = B.kind(p.kind);
      head.append(title, ...tag(p));
      about.append(head, B.el('div', 'meta', [by(p), p.venue, p.year].filter(Boolean).join(' · ')));
      for (const c of [kind, about]) c.setAttribute('role', 'gridcell');
      n.append(kind, about);
      n.addEventListener('click', ev => { choose(i); if (!ev.target.closest('a')) list.focus({preventScroll: true}); });
      return n;
    }
    function further() {
      const n = B.el('div', 'further');
      n.append(B.button('chip', 'The next papers of each service', () => { touched = true; ask({more: true}); }, 'More'));
      return n;
    }
    function choose(i) {
      if (!papers.length) return;
      const before = chosen;
      touched = true;
      chosen = Math.max(0, Math.min(papers.length - 1, i));
      rows.again(before); rows.again(chosen);
      rows.reveal(chosen);
      drawCard(); active();
    }
    function active() { for (const n of [input, list]) if (chosen >= 0) n.setAttribute('aria-activedescendant', `far-${chosen}`); else n.removeAttribute('aria-activedescendant'); }

    /* ---- the card ---- */
    let drawn = '', written = null, live = null;
    function drawCard() {
      const p = papers[chosen], told = p ? fetches[p.id] : null, looks = JSON.stringify([p, told && {...told, done: 0, total: 0}]);
      aside.hidden = !p;
      if (looks === drawn) { if (live && told) live(told); return; }
      live = null;
      const other = !p || !drawn.startsWith(`[{"id":"${p.id}"`), focused = aside.contains(document.activeElement) ? document.activeElement.dataset.id : null;
      drawn = looks;
      if (!p) { aside.replaceChildren(); return; }
      if (written && written.id !== p.id) written = null;
      const about = B.el('div', 'about'), acts = B.el('div', 'acts'), facts = B.el('div', 'facts'), names = p.authors.slice(0, MOST_AUTHORS).join(', '), rest = p.authors.length - MOST_AUTHORS;
      const act = (id, cls, title, run, ...content) => { const b = B.button(`chip ${cls}`, title, run, ...content); b.dataset.id = id; return b; };
      facts.append(B.el('span', '', B.kind(p.kind)), ...(p.cited ? [B.el('span', '', `cited ${B.many(p.cited, 'time')}`)] : []), B.el('span', '', p.sources.map(id => services.find(s => s.id === id).name).join(', ')));
      about.append(B.el('h2', '', p.title), B.el('div', 'by', rest > 0 ? `${names} and ${B.many(rest, 'other')}` : names), B.el('div', 'dim', [p.venue, p.year].filter(Boolean).join(' · ')), facts);
      const number = p.doi || (p.arxiv && `arXiv:${p.arxiv}`);
      if (number) { const doi = B.button('doi', p.doi ? 'Copy the DOI' : 'Copy the number', () => B.copy(number, doi), number); doi.dataset.id = 'doi'; about.append(doi); }
      const coming = told && told.state === 'coming', said = B.el('div', 'why');
      if (p.held) { const open = B.link('chip strong', local(p), 1, 'Open (Enter)'); open.dataset.id = 'main'; open.append('Open'); acts.append(open); }
      else if (coming) {
        const line = B.el('progress'), size = B.el('span');
        live = t => { if (t.total) { line.max = t.total; line.value = t.done; } size.textContent = B.size(t.done); };
        live(told);
        acts.append(act('stop', 'work-on', 'Stop', ev => { if (ev.detail < 2) B.act('/api/fetch/stop', {id: p.id}); }, line, size, B.el('span', 'dim', '■')));
      } else if (told && told.state === 'here') acts.append(act('main', '', told.path, () => {}, 'Reading…'));
      else if (p.pdf) acts.append(act('main', 'strong', 'Download the PDF into the library (Enter)', () => fetchIt(p), B.sign('fetch', 16), 'Download'));
      if (p.page) acts.append(act('page', p.held || p.pdf ? '' : 'strong', `${p.page}, in your browser`, () => B.act('/api/online/open', {id: p.id}), 'Publisher\'s page', B.sign('outside', 16)));
      const copy = act('bibtex', '', p.doi ? 'Copy the reference in BibTeX; its DOI is sent to api.crossref.org' : 'Copy the reference in BibTeX', () => bibtex(p, copy), B.sign('copy', 16), 'BibTeX');
      acts.append(copy);
      const failed = told && told.state === 'failed' && told.why !== 'stopped';
      if (!p.held && !coming) { const b = act('later', p.wanted ? 'on' : failed ? 'strong' : '', p.wanted ? 'In the list To download: take it off' : 'Keep it in the list To download', () => later(p), B.sign('later', 16), p.wanted ? 'To download' : 'Later'); b.setAttribute('aria-pressed', Boolean(p.wanted)); acts.append(b); }
      if (told && told.state === 'failed' && !p.held) said.textContent = told.why === 'stopped' ? 'Stopped' : `The PDF did not come: ${told.why}`;
      aside.replaceChildren(about, acts, said, ...(written ? [written.node] : []), ...(p.abstract ? [B.el('h3', '', 'Abstract'), B.el('p', 'abstract', p.abstract)] : []));
      if (other) aside.scrollTop = 0;
      const b = focused && aside.querySelector(`[data-id="${focused}"]`);
      if (b) b.focus();
    }
    async function bibtex(p, button) {
      const at = document.activeElement === button;
      button.disabled = true;
      const r = await B.act('/api/online/bibtex', {id: p.id});
      button.disabled = false;
      if (at) button.focus();
      if (!r.ok || !papers[chosen] || papers[chosen].id !== p.id) return;
      B.copy(r.text, button);
      const shown = B.el('div', 'reference'), old = aside.querySelector('.reference');
      shown.append(B.el('pre', '', r.text.trim()), ...(r.notes.length ? [B.el('div', 'why', r.notes.join(' · '))] : []));
      if (old) old.replaceWith(shown); else aside.querySelector('.acts').nextSibling.after(shown);
      written = {id: p.id, node: shown};
    }

    /* ---- a PDF on its way: how far it is, then the index reads it ---- */
    let looking = false;
    async function fetchIt(p) {
      const r = await B.act('/api/fetch', {id: p.id});
      if (!r.ok) return;
      fetches = r.fetches;
      drawCard();
      follow();
    }
    async function follow() {
      if (looking) return;
      looking = true;
      while (Object.values(fetches).some(f => f.state === 'coming')) {
        await new Promise(done => setTimeout(done, 300));
        const r = await B.api('/api/fetched');
        if (!r.ok) break;
        for (const [id, f] of Object.entries(r.fetches)) {
          if (f.state === 'here' && fetches[id] && fetches[id].state === 'coming') { B.toast(`Downloaded: ${f.path.split(/[\\/]/).pop()}`); B.follow(); }
        }
        fetches = r.fetches;
        drawCard();
      }
      looking = false;
    }
    // the index has changed: which papers are here now
    async function again() {
      if (!now || now.busy) return;
      const mine = turn, r = await B.api('/api/online', {q: words, known: true});
      if (r.ok && r.asked && mine === turn) take(r, false, true);
    }

    /* ---- what is shown ---- */
    function draw(asking = false) {
      const busy = asking || Boolean(now && now.busy);
      host.dataset.busy = busy;
      body.hidden = !papers.length;
      wide.hidden = !body.hidden;
      drawBar(asking);
      said(now ? `${B.many(papers.length, 'paper')}${busy ? ' …' : ''}` : '');
      list.setAttribute('aria-rowcount', papers.length);
      if (!wide.hidden) wide.replaceChildren(empty(busy));
      drawCard();
      if (host.isConnected) active();
    }
    function empty(busy) {
      const box = B.el('div', 'middle'), say = (sign, text, ...rest) => { box.append(B.sign(sign, 56), B.el('p', '', text), ...rest); return box; };
      if (!on().length) return say('globe', 'No service is chosen');
      if (busy) return say('globe', 'Asking', B.el('progress'));
      if (!now) return say('globe', 'Enter searches these services', B.el('p', 'dim', 'Only your words are sent to them'));
      const states = Object.values(now.sources), failed = states.filter(s => s.state === 'failed');
      if (failed.length === states.length) return say('globe', 'No service answered', B.el('p', 'dim', [...new Set(failed.map(s => s.why))].join(' · ')), B.button('chip', 'Ask them again', seek, '↻ Again'));
      return say('glass', free && now.papers.length ? 'No free PDF' : 'Nothing found', ...(free && now.papers.length ? [B.button('chip', 'Those without a free PDF too', () => { free = false; change(); }, `× PDF`)] : []));
    }

    /* ---- the keys ---- */
    const main = () => { if (aside.querySelector('[data-id="stop"]')) return; const b = aside.querySelector('[data-id="main"]') || aside.querySelector('[data-id="page"]'); if (b) b.click(); };
    function key(ev) {
      const at = ev.target, mine = at === input, free = mine || at === list || at === document.body, held = ev.ctrlKey || ev.metaKey || ev.altKey;
      const way = held ? 0 : {ArrowDown: 1, ArrowUp: -1, PageDown: rows.page(), PageUp: -rows.page()}[ev.key];
      if (ev.key === 'Enter' && free && !held) { ev.preventDefault(); if (input.value.trim() !== words || !now) seek(); else if (touched) main(); }
      else if (way && papers.length && (free || !aside.contains(at) && !bar.contains(at))) { ev.preventDefault(); if (!mine) list.focus({preventScroll: true}); choose(chosen + way); }
      else if (at === list && (ev.key === 'Home' || ev.key === 'End')) { ev.preventDefault(); choose(ev.key === 'Home' ? 0 : papers.length - 1); }
    }

    return {show, again, key, words: () => words, found: () => papers.length, leave: () => { left = rows.place(); input.removeAttribute('aria-activedescendant'); }};
  };
})();
