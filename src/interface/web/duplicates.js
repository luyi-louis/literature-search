/* What is there more than once: one line a group, and at its side its documents, first page under first page, with what says that they are the same and where
   each copy is: its folder opens in the computer's own manager, and one press puts it in the computer's trash, from where it comes back.
   B.duplicates(host, {input, said, update, moved, bin}) → {show(words), again(), plain(), key(ev), leave(), found()} */
'use strict';
(function () {
  const B = window.BIB, HIT = 47;                          // pixels: a group of the list (views.css)
  const KINDS = [['file', 'Same file', 'One file in several places'], ['paper', 'Same paper', 'Several files of one paper, perhaps: the same DOI, text or title'], ['kept', 'Kept', 'Those you leave as they are']];

  B.duplicates = (host, {input, said, update, moved, bin}) => {
    let words = null, which = '', now = null, groups = [], chosen = -1, turn = 0, left = null, away = false, waiters = null;       // away: a folder was opened from here; waiters: what waits for the answer

    const bar = B.el('div', 'group'), body = B.el('div', 'body'), panel = B.el('div', 'panel results'), list = B.el('div', 'list'), aside = B.el('aside', 'panel card'), wide = B.el('div', 'wide');
    list.id = 'twice'; list.tabIndex = 0;
    for (const [k, v] of Object.entries({role: 'grid', 'aria-label': 'Duplicates'})) list.setAttribute(k, v);
    aside.setAttribute('aria-label', 'Copies');
    panel.append(list); body.append(panel, aside); host.append(bar, body, wide);
    const rows = B.Rows(list, {draw: i => line(groups[i], i), height: () => HIT, need: () => {}});

    /* ---- the question ---- */
    async function show(q) {
      q = q.trim();
      if (now && q === words) { draw(); rows.reset(groups.length, left || rows.place()); left = null; again(); return; }        // as it was left, then as it is
      words = q;
      await ask(false);
    }
    const again = () => ask(Boolean(now) && !waiters);
    // stays: the same question, the index has changed: the place in the list and the group chosen are kept, or the one that took its place
    async function ask(stays) {
      if (!stays) waiters = waiters || [];
      const mine = ++turn, r = await B.ask('/api/duplicates', {q: words, which});
      if (mine !== turn) return;
      const then = waiters || [];
      waiters = null;
      if (!r.ok) { if (!r.gone) B.toast(r.message); return; }
      const first = stays && groups[chosen] ? groups[chosen].documents[0].id : null, place = rows.place();
      now = r; groups = r.groups;
      const at = first ? groups.findIndex(g => g.documents.some(d => d.id === first)) : -1;
      chosen = !groups.length ? -1 : at >= 0 ? at : stays ? Math.min(Math.max(0, chosen), groups.length - 1) : 0;
      draw();
      rows.reset(groups.length, stays ? place : undefined);
      for (const act of then) act();
    }
    const settled = act => { if (waiters) waiters.push(act); else act(); };
    // every kind again; false when nothing was chosen
    const plain = () => { if (!which) return false; which = ''; ask(false); return true; };

    /* ---- the kinds ---- */
    function drawBar() {
      const focused = bar.contains(document.activeElement) ? document.activeElement.title : null;
      bar.replaceChildren(...KINDS.filter(([k]) => k !== 'kept' || now.counts.kept || which === k).map(([k, name, title]) => {
        const text = B.el('span', 'name', name), b = B.button('chip' + (which === k ? ' on' : now.counts[k] ? '' : ' none'), title, () => { which = which === k ? '' : k; ask(false); }, text, B.el('span', 'n', B.count(now.counts[k])));
        text.dataset.name = name;
        b.setAttribute('aria-pressed', which === k);
        return b;
      }));
      const b = focused && [...bar.children].find(k => k.title === focused);
      if (b) b.focus();
    }

    /* ---- one group in the list ---- */
    const most = g => Math.max(...g.documents.map(d => d.places.length));
    const by = d => [d.authors, d.venue, d.year].filter(Boolean).join(' · ');
    function line(g, i) {
      const d = g.documents[0], n = B.el('div', 'hit' + (i === chosen ? ' on' : '')), kind = B.el('span', 'kind'), about = B.el('span', 'about'), head = B.el('div', 'head'), under = B.el('div', 'under'), title = B.link('title', d, 1, d.title);
      const tag = (text, why) => { const s = B.el('span', 'tag', text); s.title = why; return s; }, places = most(g);
      n.id = `twice-${i}`; n.setAttribute('role', 'row'); n.setAttribute('aria-rowindex', i + 1); n.setAttribute('aria-selected', i === chosen);
      title.textContent = d.title; title.tabIndex = -1;
      kind.append(B.sign(d.kind)); kind.title = B.kind(d.kind);
      head.append(title, ...(places > 1 ? [tag(`× ${places}`, `The same file in ${places} places`)] : []), ...(g.documents.length > 1 ? [tag(`≈ ${g.documents.length}`, `${g.documents.length} files of one paper, perhaps`)] : []));
      const size = B.el('span', 'spare', B.size(g.free));
      size.title = 'What the copies take, the largest file apart';
      under.append(B.el('span', 'meta', by(d) || B.folder(d.folder)), size);
      about.append(head, under);
      for (const c of [kind, about]) c.setAttribute('role', 'gridcell');
      n.append(kind, about);
      n.addEventListener('click', ev => { if (!ev.target.closest('a')) list.focus({preventScroll: true}); choose(i); });
      return n;
    }
    function choose(i) {
      if (!groups.length) return;
      const before = chosen;
      chosen = Math.max(0, Math.min(groups.length - 1, i));
      rows.again(before); rows.again(chosen);
      rows.reveal(chosen);
      drawCard(); active();
    }
    function active() { for (const n of [input, list]) if (chosen >= 0) n.setAttribute('aria-activedescendant', `twice-${chosen}`); else n.removeAttribute('aria-activedescendant'); }

    /* ---- its documents ---- */
    const share = text => (text > 0.99 ? 'same text' : `${Math.round(100 * text)}% of the text`);
    const tied = (t, all) => {
      const n = B.el('div', 'tie', [t.doi && 'same DOI', t.text !== null && share(t.text), t.title && 'same title', t.to > 0 && `as no. ${t.to + 1}`].filter(Boolean).join(' · '));
      n.title = `Compared with: ${all[t.to].title}`;
      return n;
    };
    let drawn = '';
    // the first pages are asked for once the choice rests
    const pictures = B.later(160, of => {
      if (of !== drawn) return;
      for (const box of aside.querySelectorAll('.paper[data-id]')) {
        const img = B.el('img');
        img.alt = ''; img.decoding = 'async';
        img.addEventListener('load', () => box.replaceChildren(img));
        img.src = `/thumb?id=${encodeURIComponent(box.dataset.id)}&page=1`;
      }
    });
    function drawCard() {
      const g = groups[chosen], looks = g ? JSON.stringify(g) : '';
      aside.hidden = !g;
      if (looks === drawn) return;
      drawn = looks;
      if (!g) { aside.replaceChildren(); return; }
      const kept = g.kinds[0] === 'kept', acts = B.el('div', 'acts');
      acts.append(B.button('chip', kept ? 'Told again among the duplicates' : 'These stay as they are: no longer told, until one more comes', ev => { if (ev.detail < 2) keep(g, !kept); }, kept ? 'No longer kept' : 'Keep all'));
      aside.replaceChildren(acts, ...g.documents.map((d, i) => {
        const box = B.el('section', 'copy'), top = B.el('div', 'top'), first = B.link('first', d, 1, 'Open the first page'), paper = B.el('span', 'paper'), about = B.el('div', 'about'), title = B.el('h2'), open = B.link('', d, 1, 'Open'), facts = B.el('div', 'facts'), places = B.el('div', 'places');
        paper.append(B.sign(d.kind, 48));
        if (d.state !== 'unreadable') paper.dataset.id = d.id;
        first.append(paper);
        open.append(g.documents.length > 2 ? `${i + 1}. ${d.title}` : d.title);
        title.append(open);
        const say = (text, cls = '', why = '') => { const s = B.el('span', cls, text); if (why) s.title = why; facts.append(s); };
        if (d.pages) say(B.many(d.pages, 'page'));
        say(B.size(d.size), '', d.modified ? `Of ${d.modified}` : '');
        if (d.state !== 'ok') say(d.state === 'no_text' ? 'no text' : d.reason || 'unreadable', 'warn');
        about.append(title, B.el('div', 'dim', by(d)), facts, ...(d.tie ? [tied(d.tie, g.documents)] : []));
        for (const place of d.places) {
          const row = B.el('div', 'copied-to'), path = B.el('span', 'way');
          path.title = place.replace('//', '/');
          path.append(...B.steps(place).map(p => `${B.folder(p.split('/').pop())} › `), B.el('span', 'file', place.split('/').pop()));
          row.append(B.button('sign', `Open the folder of ${path.title}`, async () => { if ((await B.act('/api/reveal', {id: d.id, place})).ok) away = true; }, B.sign('folder', 18)), path,
            ...(bin ? [B.button('sign bin', 'Move this file to the trash; the others stay', ev => { if (ev.detail < 2) discard(d, place); }, B.sign('bin', 18))] : []));
          places.append(row);
        }
        top.append(first, about);
        box.append(top, places);
        return box;
      }));
      aside.scrollTop = 0;
      pictures(looks);
    }
    // what a button of the card does changes the card: who came by the keyboard goes on in the list
    async function act(address, given) {
      const mine = aside.contains(document.activeElement), r = await B.act(address, given);
      if (!r.ok) return r;
      await again();
      if (mine) (groups.length ? list : input).focus({preventScroll: true});
      return r;
    }
    const keep = (g, on) => act('/api/duplicates', {mark: g.mark, keep: on});
    let going = false;                                     // one at a time: the card changes under the mouse
    async function discard(d, place) {
      if (going) return;
      going = true;
      const r = await act('/api/trash', {id: d.id, place});
      going = false;
      moved();                                             // refused: something has changed there
      if (!r.ok) { again(); return; }
      B.toast(`In the trash: ${place.split('/').pop()}`, ['Undo', async () => { if ((await act('/api/restore', {undo: r.undo})).ok) { moved(); B.toast('Back in its folder'); } }]);
    }
    // back from the file manager: what was deleted there leaves the list at once, then the index
    window.addEventListener('focus', () => { if (away && host.isConnected) { again(); update(); } });

    /* ---- what is shown ---- */
    function draw() {
      if (!now || !host.isConnected) return;
      body.hidden = !groups.length;
      wide.hidden = !body.hidden;
      bar.hidden = !Object.values(now.counts).some(Boolean);
      drawBar();
      said(`${B.many(now.total, 'duplicate')}${now.free ? ` · ${B.size(now.free)}` : ''}`, `${B.many(now.files, 'file')} more than needed`);
      list.setAttribute('aria-rowcount', groups.length);
      if (!wide.hidden) { const box = B.el('div', 'middle'); box.append(B.sign('pages', 56), B.el('p', '', words ? 'Nothing found' : 'No duplicate')); wide.replaceChildren(box); }
      drawCard(); active();
    }

    /* ---- the keys ---- */
    function key(ev) {
      const at = ev.target, mine = at === input, free = mine || at === list || at === document.body, held = ev.ctrlKey || ev.metaKey || ev.altKey;
      const way = held ? 0 : {ArrowDown: 1, ArrowUp: -1, PageDown: rows.page(), PageUp: -rows.page()}[ev.key];
      if (ev.key === 'Enter' && free && !held) { ev.preventDefault(); settled(() => { const g = groups[chosen]; if (g && host.isConnected) B.read(g.documents[0], 1); }); }
      else if (way && free) { ev.preventDefault(); if (!mine) list.focus({preventScroll: true}); settled(() => choose(chosen + way)); }
      else if (at === list && (ev.key === 'Home' || ev.key === 'End')) { ev.preventDefault(); choose(ev.key === 'Home' ? 0 : groups.length - 1); }
    }

    return {show, again, plain, key, found: () => (now ? now.total : 0), leave: () => { left = rows.place(); away = false; input.removeAttribute('aria-activedescendant'); }};
  };
})();
