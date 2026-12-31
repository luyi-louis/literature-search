/* The papers to download later: closed ones, and free ones that their site refuses to a program. One line a paper; at its side what is known of it and its page, which opens in the user's browser, where his accounts are:
   one at a time, never all at once. The PDF that his browser brings is recognised, and its paper leaves the list.
   B.wanted(host, {input, said, left, moved}) → {show(words), again(), plain(), key(ev), leave(), found()}      left(n): how many are still to be fetched; moved(): the index is about to change */
'use strict';
(function () {
  const B = window.BIB, HIT = 47;                          // pixels: a paper of the list (views.css)
  const WHY = [['closed', 'Closed', 'An account is needed'], ['refused', 'Refused', 'Free, but not given to a program: by hand, in the browser'], ['silent', 'No answer', 'Free, but its site did not answer']];
  const plainly = text => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();

  B.wanted = (host, {input, said, left, moved}) => {
    let words = '', which = '', project = '', now = null, papers = [], chosen = -1, place = null, timer = null, told = null;

    const bar = B.el('div', 'group services'), body = B.el('div', 'body'), panel = B.el('div', 'panel results'), list = B.el('div', 'list'), aside = B.el('aside', 'panel card'), wide = B.el('div', 'wide');
    list.id = 'wanted'; list.tabIndex = 0;
    for (const [k, v] of Object.entries({role: 'grid', 'aria-label': 'Papers to download'})) list.setAttribute(k, v);
    aside.setAttribute('aria-label', 'Paper');
    panel.append(list); body.append(panel, aside); host.append(bar, body, wide);
    const rows = B.Rows(list, {draw: i => line(papers[i], i), height: () => HIT, need: () => {}});
    const here = p => Boolean(p.here || p.got), named = p => p.title || p.doi || p.link || p.key;

    /* ---- the list, and what the browser brought since ---- */
    async function show(q) {
      words = q.trim();
      if (now) { take(now, true); if (place) { rows.reset(papers.length, place); place = null; } }
      await look();
    }
    const again = () => look();
    // the PDFs that came are looked for each time he comes back to the list
    async function look() {
      clearTimeout(timer);
      const r = await B.api('/api/wanted/look', {});
      if (!r.ok) { if (!r.gone) B.toast(r.message); return; }
      take(r, Boolean(now));
      if (r.looking) timer = setTimeout(follow, 500);
    }
    async function follow() {
      clearTimeout(timer);
      const r = await B.api('/api/wanted');
      if (!r.ok) return;
      take(r, true);
      if (r.looking && host.isConnected) timer = setTimeout(follow, 500);
    }
    window.addEventListener('focus', () => { if (host.isConnected) look(); });
    const holds = p => { const text = plainly([p.title, p.authors, p.venue, p.year, p.doi, p.key, ...p.projects].join(' ')); return plainly(words).split(/\s+/).every(w => text.includes(w)); };
    function take(r, stays) {
      const id = stays && papers[chosen] ? papers[chosen].id : null, at = rows.place(), before = chosen;
      if (told !== null) {
        const came = r.taken.slice(told).map(t => t.name);
        if (came.length) { B.toast(came.length > 1 ? `${B.count(came.length)} came` : `Here: ${came[0]}`); moved(); }
      }
      told = r.taken.length;
      now = r;
      left(r.left);
      const there = now.papers.filter(p => here(p) === (which === 'here'));
      if (project && !there.some(p => p.projects.includes(project))) project = '';
      papers = there.filter(p => (!which || which === 'here' || p.why === which) && (!project || p.projects.includes(project)) && holds(p));
      const same = id ? papers.findIndex(p => p.id === id) : -1;
      chosen = !papers.length ? -1 : same >= 0 ? same : stays ? Math.min(Math.max(0, before), papers.length - 1) : 0;
      draw();
      rows.reset(papers.length, stays ? at : undefined);
    }
    const plain = () => { if (!which && !project) return false; which = project = ''; if (now) take(now, false); return true; };
    const act = async (path, given) => { const r = await B.act(path, given); if (r.ok) take(r, true); return r; };

    /* ---- the reasons, the projects, those that are here; one more, and the list as a file ---- */
    function drawBar() {
      const focused = bar.contains(document.activeElement) ? document.activeElement.dataset.id : null;
      const waiting = now.papers.filter(p => !here(p)), done = now.papers.length - waiting.length, count = keep => waiting.filter(keep).length;
      const chip = (id, name, title, on, n, go) => {
        const text = B.el('span', 'name', name), b = B.button('chip' + (on ? ' on' : n ? '' : ' none'), title, go, text, B.el('span', 'n', B.count(n)));
        text.dataset.name = name; b.dataset.id = id; b.setAttribute('aria-pressed', on);
        return b;
      };
      const pick = k => () => { which = which === k ? '' : k; take(now, false); };
      const projects = [...new Set(waiting.flatMap(p => p.projects))].sort((a, b) => a.localeCompare(b));
      const tool = (id, title, go, ...content) => { const b = B.button('chip', title, go, ...content); b.dataset.id = id; return b; };
      bar.replaceChildren(...WHY.map(([k, name, title]) => chip(k, name, title, which === k, count(p => p.why === k), pick(k))), chip('here', 'Here', 'Those that came', which === 'here', done, pick('here')),
        ...(projects.length ? [B.el('span', 'gap'), ...projects.map(name => chip(`project ${name}`, name, `Asked for by ${name}`, project === name, count(p => p.projects.includes(name)), () => { project = project === name ? '' : name; if (which === 'here') which = ''; take(now, false); }))] : []),
        B.el('span', 'gap'), tool('add', 'DOIs, links, or a list in a file', add, '+ Papers'),
        ...(now.papers.length ? [tool('tsv', 'This list in a table', () => save('tsv'), B.sign('fetch', 16), '.tsv'), tool('bib', 'This list in BibTeX', () => save('bib'), B.sign('fetch', 16), '.bib')] : []));
      const b = focused && [...bar.children].find(k => k.dataset.id === focused);
      if (b) b.focus();
    }
    async function save(form) {
      const r = await B.ask('/api/wanted/file', {form});
      if (!r.ok) { if (!r.gone) B.toast(r.message); return; }
      const link = B.el('a');
      link.href = URL.createObjectURL(new Blob([r.text], {type: 'text/plain'}));
      link.download = `to-download.${form}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    }
    async function add() {
      const text = B.el('textarea'), file = B.el('input'), whose = B.el('input'), names = B.el('datalist'), row = B.el('label', 'choose');
      text.rows = 7; text.placeholder = '10.1364/…\nhttps://…'; text.spellcheck = false; text.setAttribute('aria-label', 'DOIs or links, one a line');
      file.type = 'file'; file.accept = '.tsv,.bib,.txt'; file.title = 'A list in a file: .tsv or .bib';
      file.addEventListener('change', async () => { if (file.files[0]) text.value = await file.files[0].text(); });
      names.id = 'projects'; names.append(...[...new Set(now.papers.flatMap(p => p.projects))].map(v => { const o = B.el('option'); o.value = v; return o; }));
      whose.setAttribute('list', 'projects'); whose.maxLength = 100; whose.value = project; whose.placeholder = 'Project';
      row.append(whose, names);
      if (!await B.dialog([B.el('h2', '', 'Papers to download'), text, file, row], [['Cancel', null], ['Add', true, 'chip strong']], 'wanting') || !text.value.trim()) return;
      const r = await act('/api/wanted', {text: text.value, project: whose.value.trim()});
      if (!r.ok) return;
      B.toast([r.added.length && `${B.count(r.added.length)} added`, r.known.length && `${B.count(r.known.length)} there before`, !r.added.length && !r.known.length && 'Nothing added'].filter(Boolean).join(' · '));
      for (const id of r.added) {                          // a DOI alone: its title is asked for, one after the other
        const p = now.papers.find(k => k.id === id);
        if (p && p.doi && !p.title) { const known = await B.api('/api/wanted/complete', {id}); if (known.ok) take(known, true); else if (known.gone) return; }
      }
    }

    /* ---- one paper ---- */
    const by = p => { const all = p.authors.split(';').map(a => a.trim().replace(/,.*$/, '')).filter(Boolean); return all.length > 3 ? `${all[0]} et al.` : all.join(', '); };
    function line(p, i) {
      const n = B.el('div', 'hit' + (i === chosen ? ' on' : '')), kind = B.el('span', 'kind'), about = B.el('span', 'about'), head = B.el('div', 'head'), under = B.el('div', 'under'), title = B.el('span', 'title', named(p));
      n.id = `wanted-${i}`; n.setAttribute('role', 'row'); n.setAttribute('aria-rowindex', i + 1); n.setAttribute('aria-selected', i === chosen);
      title.title = named(p);
      kind.append(B.sign(p.kind)); kind.title = B.kind(p.kind);
      if (p.first) { const s = B.el('span', 'lit-star', '★'); s.title = 'First'; head.append(s); }
      head.append(title);
      if (p.opened && !here(p)) { const s = B.el('span', 'tag', 'opened'); s.title = p.opened; head.append(s); }
      under.append(B.el('span', 'meta', [by(p), p.venue, p.year].filter(Boolean).join(' · ') || p.projects.join(', ')));
      const why = WHY.find(([k]) => k === p.why);
      if (!here(p) && why) { const s = B.el('span', 'spare', why[1].toLowerCase()); s.title = p.said || why[2]; under.append(s); }
      about.append(head, under);
      for (const c of [kind, about]) c.setAttribute('role', 'gridcell');
      n.append(kind, about);
      n.addEventListener('click', () => { list.focus({preventScroll: true}); choose(i); });
      n.addEventListener('dblclick', main);
      return n;
    }
    function choose(i) {
      if (!papers.length) return;
      const before = chosen;
      chosen = Math.max(0, Math.min(papers.length - 1, i));
      rows.again(before); rows.again(chosen);
      rows.reveal(chosen);
      drawCard(); active();
    }
    function active() { for (const n of [input, list]) if (chosen >= 0) n.setAttribute('aria-activedescendant', `wanted-${chosen}`); else n.removeAttribute('aria-activedescendant'); }

    let drawn = '';
    function drawCard() {
      const p = papers[chosen], looks = p ? JSON.stringify(p) : '';
      aside.hidden = !p;
      if (looks === drawn) return;
      const focused = aside.contains(document.activeElement) ? document.activeElement.dataset.id : null;
      drawn = looks;
      if (!p) { aside.replaceChildren(); return; }
      const about = B.el('div', 'about'), acts = B.el('div', 'acts'), facts = B.el('div', 'facts'), why = WHY.find(([k]) => k === p.why);
      const button = (id, cls, title, go, ...content) => { const b = B.button(`chip ${cls}`, title, go, ...content); b.dataset.id = id; return b; };
      about.append(B.el('h2', '', named(p)), B.el('div', 'by', p.authors), B.el('div', 'dim', [p.venue, p.year].filter(Boolean).join(' · ')));
      facts.append(B.el('span', '', B.kind(p.kind)), ...p.projects.map(name => B.el('span', '', name)), B.el('span', '', `since ${B.date(p.since).replace(/,.*$/, '')}`), ...(p.opened ? [B.el('span', '', `opened ${B.date(p.opened).replace(/,.*$/, '')}`)] : []));
      about.append(facts);
      if (p.doi) { const doi = B.button('doi', 'Copy the DOI', () => B.copy(p.doi, doi), p.doi); doi.dataset.id = 'doi'; about.append(doi); }
      const outside = (id, title, cls, given, name) => button(id, cls, title, () => act('/api/wanted/open', {id: p.id, ...given}), name, B.sign('outside', 16));
      if (p.here) { const open = B.link('chip strong', {id: p.here, title: named(p), kind: p.kind, passages: []}, 1, 'Open (Enter)'); open.dataset.id = 'main'; open.append('Open'); acts.append(open); }
      else {
        const page = p.doi || p.link;
        if (page) acts.append(outside('main', `In your browser, with your accounts (Enter). Its PDF, saved in ${now.incoming}, comes here by itself`, 'strong', {}, 'Publisher\'s page'));
        acts.append(outside(page ? 'scholar' : 'main', 'Its title at Google Scholar, in your browser', page ? '' : 'strong', {site: 'scholar'}, 'Google Scholar'));
        const star = button('first', 'star' + (p.first ? ' on' : ''), p.first ? 'No longer first' : 'Before the others', () => act('/api/wanted/change', {id: p.id, first: !p.first}), '★');
        star.setAttribute('aria-pressed', p.first);
        acts.append(star);
      }
      if (!p.here) acts.append(button('got', '', p.got ? 'Still to be downloaded' : 'It is here, or no longer needed', () => act('/api/wanted/change', {id: p.id, got: !p.got}), p.got ? '↶ To download' : '✓ Got it'));
      if (!p.title && p.doi) acts.append(button('complete', '', 'Its title and authors; the DOI is sent to api.crossref.org', () => act('/api/wanted/complete', {id: p.id}), 'Title'));
      acts.append(button('drop', '', 'Take it off the list', () => drop(p), '×'));
      const reason = B.el('div', 'why', here(p) ? '' : [why && why[2], p.said].filter(Boolean).join(' · '));
      aside.replaceChildren(about, acts, reason);
      aside.scrollTop = 0;
      const b = focused && aside.querySelector(`[data-id="${focused}"]`);
      if (b) b.focus();
    }
    async function drop(p) {
      const r = await act('/api/wanted/drop', {ids: [p.id]});
      if (r.ok && r.gone) B.toast('Taken off the list', ['Undo', () => act('/api/wanted/back', {undo: r.undo})]);
    }

    /* ---- what is shown ---- */
    function draw() {
      if (!now || !host.isConnected) return;
      body.hidden = !papers.length;
      wide.hidden = !body.hidden;
      drawBar();
      said(which === 'here' ? `${B.many(papers.length, 'paper')} here` : `${B.many(papers.length, 'paper')}${papers.length < now.left ? ` of ${B.count(now.left)}` : ''}`);
      list.setAttribute('aria-rowcount', papers.length);
      if (!wide.hidden) {
        const box = B.el('div', 'middle'), none = !now.papers.length, all = !none && !now.left && which !== 'here' && !words;
        box.append(B.sign('later', 56), B.el('p', '', none ? 'No paper to download' : all ? 'Every paper is here' : 'Nothing found'));
        if (none) box.append(B.button('chip strong', 'DOIs, links, or a list in a file', add, '+ Papers'));
        wide.replaceChildren(box);
      }
      drawCard(); active();
    }

    /* ---- the keys ---- */
    const main = () => { const b = aside.querySelector('[data-id="main"]'); if (b) b.click(); };
    function key(ev) {
      const at = ev.target, mine = at === input, free = mine || at === list || at === document.body, held = ev.ctrlKey || ev.metaKey || ev.altKey;
      const way = held ? 0 : {ArrowDown: 1, ArrowUp: -1, PageDown: rows.page(), PageUp: -rows.page()}[ev.key];
      if (ev.key === 'Enter' && free && !held) { ev.preventDefault(); if (!ev.repeat) main(); }
      else if (way && free) { ev.preventDefault(); if (!mine) list.focus({preventScroll: true}); choose(chosen + way); }
      else if (at === list && (ev.key === 'Home' || ev.key === 'End')) { ev.preventDefault(); choose(ev.key === 'Home' ? 0 : papers.length - 1); }
    }

    return {show, again, plain, key, found: () => papers.length, leave: () => { place = rows.place(); clearTimeout(timer); input.removeAttribute('aria-activedescendant'); }};
  };
})();
