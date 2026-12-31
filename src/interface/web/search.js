/* The page: one field and nothing else, until something is typed; then the facets that filter, the documents found, the card of the one
   chosen. Search gives the pages where the words are; Library shows every document in one table; Duplicates (duplicates.js), what is there more
   than once; Names (names.js), the files to be named; Online (online.js), the papers that are not here; To download (wanted.js), those that are wanted. The same words in all, kept in the address with the filters.
   B.page(host, start) → {show(view), told(progress), view(), found(), busy(), onView(act), onLeft(act)} */
'use strict';
(function () {
  const B = window.BIB, BLOCK = 50;                        // documents asked at once
  const EMPTY = {view: 'search', q: '', kind: '', folder: '', from: '', to: '', state: '', starred: '', sort: ''};
  const FILTERS = ['kind', 'folder', 'from', 'to', 'state', 'starred'];
  const STATES = [['no_text', 'No text', 'Scans: found by their name only'], ['unreadable', 'Unreadable', 'Their text could not be read']];
  const COLUMNS = [['title', 'Title'], ['authors', 'Authors'], ['venue', 'Venue'], ['year', 'Year'], ['pages', 'Pages'], ['folder', 'Folder']];
  // what an address may ask; the rest of it is left out
  const KNOWN = {view: /^(search|library|duplicates|names|online|wanted)$/, kind: /^(article|book|course|thesis|other)$/, from: /^(\d{1,4}|none)$/, to: /^\d{1,4}$/, state: /^(no_text|unreadable)$/, starred: /^1$/, sort: /^-?(title|authors|venue|year|pages|folder)$/};
  const MOST_FOLDERS = 60;                                 // of the row of folders: a manager of references makes one a document
  const HIT = 47, ROW = 31;                                // pixels: a document found, a line of the table (views.css)

  B.page = (host, start) => {
    let state = {...EMPTY}, answer = null, items = [], chosen = -1, starred = start.starred, overview = start.overview;
    const table = () => state.view === 'library', far = () => state.view === 'online', twice = () => state.view === 'duplicates', naming = () => state.view === 'names', awaiting = () => state.view === 'wanted', apart = () => far() || twice() || naming() || awaiting(), filtered = () => FILTERS.some(k => state[k]), bare = () => !state.q.trim() && !filtered();
    const unfiltered = () => set(Object.fromEntries(FILTERS.map(k => [k, ''])));

    /* ---- the parts of the page ---- */
    const field = B.el('div', 'field'), input = B.el('input'), total = B.el('span', 'total'), clear = B.button('sign clear', 'Empty (Esc)', () => { set({q: ''}); input.focus(); }, '×');
    const abroad = B.button('chip', 'These words in the open services of the Internet', () => seek(), B.sign('globe', 18), 'Online'), ask = B.button('chip strong', 'Send these words to the services (Enter)', () => seek(), 'Search');
    const drop = B.button('chip', 'Every kind, folder and year (Esc)', unfiltered, '× Filters'), sorts = B.el('div', 'sorts'), work = B.el('div', 'work'), line = B.el('div', 'line'), facets = B.el('div', 'facets'), notes = B.el('div', 'notes');
    const body = B.el('div', 'body'), panel = B.el('div', 'panel results'), heads = B.el('div', 'entry heads'), hint = B.el('div', 'hint'), list = B.el('div', 'list'), aside = B.el('aside', 'panel card'), wide = B.el('div', 'wide'), away = B.el('div', 'online'), doubles = B.el('div', 'online twice'), unnamed = B.el('div', 'online twice'), waiting = B.el('div', 'online');
    input.type = 'text'; input.id = 'q'; input.placeholder = 'Search'; input.autocomplete = 'off'; input.spellcheck = false; input.maxLength = 500;
    for (const [k, v] of Object.entries({role: 'combobox', 'aria-label': 'Search', 'aria-expanded': 'true', 'aria-controls': 'found', 'aria-autocomplete': 'list'})) input.setAttribute(k, v);
    total.setAttribute('role', 'status');
    list.id = 'found'; list.tabIndex = 0;
    for (const [k, v] of Object.entries({role: 'grid', 'aria-label': 'Documents'})) list.setAttribute(k, v);
    aside.setAttribute('aria-label', 'Document');
    field.append(B.sign('glass'), input, total, clear);
    const lists = B.el('div', 'group');
    lists.append(B.button('chip', 'The list of the whole library in a file: its tree, the size and the SHA-256 of each file', B.exported, 'Export'), B.button('chip', 'What a disk, or a folder, holds that the library, or another folder, has not', B.compared, 'Compare'));
    line.append(field, ask, drop, sorts, abroad, lists, work);
    panel.append(hint, heads, list);
    body.append(panel, aside);
    // on the front page: what is still to be downloaded
    const reminder = B.el('div', 'reminder');
    let toFetch = start.wanted, onLeft = () => {};
    const drawReminder = () => { reminder.replaceChildren(...(toFetch ? [B.button('chip', 'Closed, or refused to a program: with your accounts, in your browser', () => goTo('wanted'), B.sign('later', 18), `${B.many(toFetch, 'paper')} to download`)] : [])); };
    drawReminder();
    host.append(line, notes, reminder, facets, body, wide);

    const card = B.card(aside, {folder: folder => set({folder}), star, starred: id => starred.includes(id), moved: () => moved(), close: () => (table() ? close : null)});
    const rows = B.Rows(list, {draw: i => (answer.table ? lineOf : hit)(items[i], i), need,
      height: () => (answer.table ? ROW : HIT)});

    /* ---- one document ---- */
    const marks = d => {
      const out = [];
      if (starred.includes(d.id)) out.push(B.el('span', 'lit-star', '★'));
      if (d.state === 'no_text') out.push(B.el('span', 'tag', 'no text'));
      if (d.state === 'unreadable') out.push(B.el('span', 'tag warn', d.reason || 'unreadable'));
      if (d.places.length > 1) out.push(B.el('span', 'tag', `× ${d.places.length}`));
      if (d.twins.length) { const n = B.el('span', 'tag', `≈ ${d.twins.length + 1}`); n.title = 'Perhaps the same as another document'; out.push(n); }
      return out;
    };
    const base = (cls, i) => {
      const on = i === chosen, act = () => { choose(i); list.focus({preventScroll: true}); }, n = B.el('div', cls + (on ? ' on' : ''));
      n.id = `row-${i}`; n.setAttribute('role', 'row'); n.setAttribute('aria-rowindex', i + 1); n.setAttribute('aria-selected', on);
      n.addEventListener('click', ev => { if (ev.target.closest('a') && ev.detail > 1) ev.preventDefault(); else act(); });
      n.addEventListener('dblclick', ev => { if (!ev.target.closest('a')) open(); });
      return n;
    };
    const cell = (cls, ...content) => { const c = B.el('span', cls); c.setAttribute('role', 'gridcell'); c.append(...content.filter(v => v !== null && v !== undefined)); return c; };
    const titled = (d, page) => { const a = B.link('title', d, page, d.title); a.tabIndex = -1; return B.lit(a, d.title, d.title_lit); };

    function hit(d, i) {
      const n = base('hit', i);
      if (!d) { n.classList.add('waiting'); return n; }
      const head = B.el('div', 'head');
      head.append(titled(d, B.best(d)), ...marks(d));
      const under = B.el('div', 'under'), meta = B.el('span', 'meta', [d.authors, d.venue, d.year].filter(Boolean).join(' · ') || B.folder(d.folder));
      meta.title = meta.textContent;
      under.append(meta, ...pagesOf(d));
      const top = cell('about', head, under);
      const kind = cell('kind', B.sign(d.kind));
      kind.title = B.kind(d.kind);
      n.append(kind, top);
      return n;
    }
    // the pages where the words stand, in order, as many as the line holds, the best one always; their text is in the card
    const ruler = B.el('canvas').getContext('2d');
    function pagesOf(d) {
      if (!d.found.length) return [];
      ruler.font = `13px ${getComputedStyle(list).fontFamily}`;
      const digit = ruler.measureText('0').width, wide = text => digit * String(text).length + 10, best = B.best(d);
      let room = (list.clientWidth - 52) * 0.62 - 12 - wide('p. '), n = 0;                 // what `.meta` leaves (views.css)
      const last = d.found.length, rest = wide(`+ ${last}`) + wide(best);
      while (n < last && room - wide(d.found[n]) >= (n + 1 < last ? rest : 0)) room -= wide(d.found[n++]);
      const shown = d.found.slice(0, n);
      if (n < last && best > (shown.at(-1) || 0)) shown.push(best);
      const out = B.el('span', 'where', 'p. ');
      for (const page of shown) {
        const a = B.link(page === best && last > 1 ? 'at best' : 'at', d, page);
        a.textContent = page;
        a.tabIndex = -1;
        out.append(a);
      }
      if (shown.length < last) out.append(B.el('span', 'rest', `+ ${last - shown.length}`));
      return [out];
    }
    // the folders of a document, below the one chosen
    const inside = d => B.steps(d.path).filter(p => !d.path.startsWith(`${state.folder}/`) || p.length > state.folder.length).map(p => B.folder(p.split('/').pop())).join(' › ');
    function lineOf(d, i) {
      const n = base('entry', i);
      n.classList.toggle('odd', i % 2 === 1);
      if (!d) { n.classList.add('waiting'); return n; }
      const kind = cell('kind', B.sign(d.kind, 18)), title = cell('named', titled(d, B.best(d)), ...marks(d)), where = cell('dim', inside(d));
      kind.title = B.kind(d.kind); where.title = d.path.replace('//', '/');
      const rest = [cell('dim', d.authors), cell('dim', d.venue), cell('number', d.year), cell('number', d.pages && B.count(d.pages)), where];
      rest[0].title = d.authors || ''; rest[1].title = d.venue || '';
      n.append(kind, title, ...rest);
      return n;
    }

    /* ---- questions: as typed; two on their way at most, and an answer never replaces a newer one ---- */
    let last = 0, seen = 0, flying = 0, next = null, wanted = null;
    const given = more => ({q: state.q, ...Object.fromEntries(FILTERS.map(k => [k, state[k]])), sort: state.sort, limit: BLOCK, ...more});
    const answered = asked => answer !== null && answer.asked === JSON.stringify(asked);
    const waiters = [];                                    // what waits for the answer to what is typed now
    // where he is in the list: the first row in view, the document he chose, its card open or not
    const where = () => { const d = picked && (items[chosen] || card.shown()); return {top: rows.place(), row: chosen, id: d ? d.id : null, card: Boolean(card.shown())}; };
    // what the state asks: here, or of the services when he says so
    let asking = false;
    function find(place) { const go = asking; asking = false; if (far()) { draw(); online.show(state.q, go); } else if (twice()) { draw(); duplicates.show(state.q); } else if (naming()) { draw(); names.show(state.q); } else if (awaiting()) { draw(); toGet.show(state.q); } else search(place); }
    function seek() {
      const q = input.value.trim();
      input.focus();
      if (!q) return;
      asking = true;
      set({view: 'online', q});
      if (asking) find();                                  // the same words, once more
    }
    // place: where the list was left; none: a new list, from its top
    async function search(place = null) {
      last++;
      wanted = place;
      if (flying >= 2) { next = {place}; return; }
      flying++;
      const mine = last, asked = {...state}, tops = [...new Set((place ? [place.top[0], Math.max(0, place.row)] : [0]).map(i => Math.floor(i / BLOCK) * BLOCK))];
      const replies = await Promise.all(tops.map(offset => B.ask('/api/search', given({offset})))), wrong = replies.find(r => !r.ok);
      flying--;
      if (mine > seen && !wrong) { seen = mine; take(replies, asked, tops, place); }
      else if (wrong) { waiters.length = 0; if (!wrong.gone) B.toast(wrong.message); }
      if (next) { const {place: other} = next; next = null; last--; search(other); }
      else if (seen === last) for (const act of waiters.splice(0)) act();
    }
    // the same question once more: the index or the stars have changed
    const again = () => (far() ? online.again() : twice() ? (draw(), duplicates.again()) : naming() ? (draw(), names.again()) : awaiting() ? (draw(), toGet.again()) : search(answered(state) ? where() : wanted));
    function take(replies, asked, tops, place) {
      const {total, ...r} = replies[0];
      answer = {...r, total, asked: JSON.stringify(asked), table: asked.view === 'library', q: asked.q, words: Boolean(asked.q.trim()), number: seen};
      awaited = null;
      items = new Array(total);
      blocks.clear();
      replies.forEach(({documents}, k) => { blocks.add(tops[k]); documents.forEach((d, i) => { if (tops[k] + i < total) items[tops[k] + i] = d; }); });
      const id = place && place.id, there = id ? items.findIndex(d => d && d.id === id) : -1;
      const stays = id && there < 0 && card.shown() && card.shown().id === id;       // its star taken away in the list of stars: the card is still there to put it back
      picked = there >= 0 || Boolean(stays);
      chosen = there >= 0 ? there : stays || answer.table || bareHome() || !total ? -1 : 0;
      draw();
      rows.reset(items.length, place ? place.top : undefined);
      if (chosen >= 0 && (!answer.table || place.card)) card.show(items[chosen], answer.q); else if (!stays) card.hide();
      layout();
      active();
    }
    // the rows about to be seen that are not here yet
    const blocks = new Set();
    function need(from, to) {
      for (let b = Math.floor(from / BLOCK) * BLOCK; b < to; b += BLOCK) if (!blocks.has(b)) { blocks.add(b); more(b, answer.number); }
    }
    async function more(offset, number) {
      const r = await B.ask('/api/search', given({offset}));
      if (answer.number !== number) return;
      if (!r.ok || seen !== last) { blocks.delete(offset); return; }
      r.documents.forEach((d, i) => { if (offset + i < items.length) items[offset + i] = d; });
      rows.changed();
      if (awaited !== null && items[awaited]) { const i = awaited; awaited = null; choose(i); }
    }

    /* ---- the one chosen ---- */
    let awaited = null, picked = false;                    // picked: by the user, not the first of the list
    function choose(i) {
      if (!items.length) return;
      i = Math.max(0, Math.min(items.length - 1, i));
      const before = chosen;
      chosen = i;
      picked = true;
      rows.again(before); rows.again(i);
      rows.reveal(i);
      active();
      later();
      if (items[i]) { awaited = null; card.show(items[i], answer.q); layout(); } else awaited = i;
    }
    // the card of the table, closed; the row stays chosen: the arrows go on from it
    function close() {
      if (aside.contains(document.activeElement)) list.focus({preventScroll: true});
      card.hide(); layout(); later();
    }
    function active() { if (apart()) return; for (const n of [input, list]) if (chosen >= 0 && !bareHome()) n.setAttribute('aria-activedescendant', `row-${chosen}`); else n.removeAttribute('aria-activedescendant'); }
    // once the answer to what is typed now is here
    const settled = act => { if (seen === last) act(); else waiters.push(act); };
    const show = d => B.link('', d, B.best(d)).click();
    const open = outside => settled(() => {
      const d = items[Math.max(0, chosen)];
      if (bareHome()) return;
      if (!items.length) nearest(); else if (d && outside) B.openHere(d); else if (d) show(d);
    });
    const nearest = () => { if (answer.did_you_mean) { set({q: answer.did_you_mean}); input.focus(); } };
    async function star(id, on) {
      const r = await B.act('/api/star', {id, on});
      if (!r.ok) return;
      starred = r.starred;
      card.stars();
      rows.changed();
      again();
    }

    /* ---- the state, and the address that keeps it ---- */
    let onView = () => {};
    const viewed = () => { drawWork(); drawNotes(); onView(); };
    // where he is goes with the address, for Back and for a reload; the address of a document read is the reader's
    const keep = () => { if (!host.inert && answered(state)) history.replaceState({place: where()}, ''); }, later = B.later(200, keep);
    list.addEventListener('scroll', later, {passive: true});
    let typed = -1e9;                                      // ms: when the last letter was
    function set(change, typing, place) {
      const before = state, after = {...state, ...change};
      if (!typing) { input.value = after.q; clear.hidden = !after.q; }
      if (same(after, before) && !host.inert) return;
      const now = performance.now(), replace = typing && now - typed < 1500;      // a word being typed is one step back, not one a letter
      typed = typing ? now : -1e9;
      if (!replace) keep();
      if (after.view !== before.view && answered(before)) left[before.view] = {asked: question(before), sort: before.sort, place: where()};
      state = after;
      const address = `#${new URLSearchParams(Object.entries(state).filter(([k, v]) => v && v !== EMPTY[k]))}`;
      history[replace ? 'replaceState' : 'pushState'](null, '', address === '#' ? location.pathname : address);
      if (host.inert) B.unread();                          // the column was used while a document was read
      if (state.view !== before.view) viewed();
      if (!same(after, before)) find(place);
    }
    // the other view as it was left, if the words and the filters are the same; the one he is in: everything taken off, or back from a document
    const left = {}, question = s => JSON.stringify([s.q, ...FILTERS.map(k => s[k])]);
    function goTo(view) {
      const was = left[view] && left[view].asked === question(state) ? left[view] : {sort: ''};
      if (view === 'duplicates' && view === state.view && !host.inert) duplicates.plain();
      if (view === 'names' && view === state.view && !host.inert) names.plain();
      if (view === 'wanted' && view === state.view && !host.inert) toGet.plain();
      if (view === state.view) set(host.inert ? {} : {...EMPTY, view}); else set({view, q: input.value, sort: was.sort}, false, was.place);
      input.focus();
    }
    const same = (a, b) => Object.keys(EMPTY).every(k => a[k] === b[k]);
    function fromAddress() {
      const before = state, given = new URLSearchParams(location.hash.slice(1)), fit = (k, v) => v && (!KNOWN[k] || KNOWN[k].test(v));
      state = Object.fromEntries(Object.keys(EMPTY).map(k => [k, fit(k, given.get(k)) ? given.get(k).slice(0, input.maxLength) : EMPTY[k]]));
      input.value = state.q;
      typed = -1e9;
      if (answer && same(state, before)) { later(); return; }         // back from a document: the list is as it was
      viewed();
      find(history.state ? history.state.place : null);
    }

    /* ---- the facets ---- */
    // change: what it puts in force, read again at the click, which may come before the answer to the one before
    const chip = (cls, title, on, change, ...content) => {
      const b = B.button(`chip ${cls}${on ? ' on' : ''}`, title, () => set(Object.keys(change).every(k => state[k] === change[k]) ? Object.fromEntries(Object.keys(change).map(k => [k, ''])) : change), ...content);
      b.setAttribute('aria-pressed', on);
      return b;
    };
    // the width of a chip is that of its largest number and of its name in bold: those after it do not move under the mouse
    const number = (n, most) => { const s = B.el('span', 'n', n === null ? '' : B.count(n)); s.style.minWidth = `${B.count(Math.max(n, most || 0)).length}ch`; return s; };
    const named = name => { const s = B.el('span', 'name', name); s.dataset.name = name; return s; };
    const facet = (key, value, name, count, most, {title = name, sign = null} = {}) => {
      const on = state[key] === value;
      return chip(count === 0 ? 'none' : '', title, on, {[key]: value}, ...(sign ? [B.sign(sign, 18)] : []), named(name), number(count, most));
    };
    // chips that are there only while in force: years that are no decade, a folder below the top, a list in Search. Taken off, they stay
    // while the mouse is on them, without a number: a second click puts them back
    const hovered = () => facets.matches(':hover');
    let span = null, deep = null, lately = [];
    const counts = list => new Map(list.map(f => [f.value, f.count]));
    const kinds = () => { const n = counts(answer.facets.kind), all = counts(overview.kinds); return B.KINDS.map(([k, name]) => facet('kind', k, name, n.get(k) || 0, all.get(k), {sign: k})); };
    // every decade of the library in its place, those the words do not reach dimmed; beyond `most`, the oldest in one
    const decades = most => {
      const n = counts(answer.facets.decade), all = new Map(), out = [];
      for (const {value, count} of overview.years) { const d = value === null ? null : Math.floor(value / 10) * 10; all.set(d, (all.get(d) || 0) + count); }
      for (const d of n.keys()) if (!all.has(d)) all.set(d, 0);
      const every = [...all.keys()].filter(d => d !== null).sort((a, b) => b - a), recent = every.length > most ? every.slice(0, most - 1) : every, old = every.slice(recent.length);
      const sum = (of, from) => from.reduce((s, d) => s + (of.get(d) || 0), 0);
      const add = (from, to, name, count, most) => { const on = state.from === from && state.to === to; out.push(chip(count === 0 ? 'none' : '', name, on, {from, to}, named(name), number(count, most))); return on; };
      let on = recent.map(d => add(String(d), String(d + 9), `${d}s`, sum(n, [d]), sum(all, [d]))).some(Boolean);
      if (old.length) on = add('', String(old[0] + 9), `before ${old[0] + 10}`, sum(n, old), sum(all, old)) || on;
      if (all.has(null)) on = add('none', '', 'No year', sum(n, [null]), sum(all, [null])) || on;
      const lone = !on && Boolean(state.from || state.to);
      span = lone ? {from: state.from, to: state.to} : hovered() ? span : null;
      if (span) {
        const {from, to} = span, within = overview.years.filter(y => y.value !== null && y.value >= from && y.value <= (to || 9999)).reduce((s, y) => s + y.count, 0);
        add(from, to, from % 10 === 0 && to - from === 9 ? `${from}s` : from === to ? from : `${from || '…'}–${to || '…'}`, lone ? answer.total : null, within);
      }
      return out;
    };
    // the folders at the top, and one below them chosen in a card or in an address
    const folders = () => {
      const n = answer.facets.folder.map(f => ({...f, value: f.value || '/'})), all = new Map(overview.folders.map(f => [f.value || '/', f.count]));
      const lone = Boolean(state.folder) && !n.some(f => f.value === state.folder);
      if (lone) deep = {path: state.folder, most: Math.max(answer.total, deep && deep.path === state.folder ? deep.most : 0)}; else if (!hovered()) deep = null;
      return [...(deep ? [facet('folder', deep.path, B.folder(deep.path.split('/').pop()), lone ? answer.total : null, deep.most, {title: deep.path, sign: deep.path.includes('/', 1) ? 'folder' : null})] : []),
        ...n.filter(f => !deep || f.value !== deep.path).slice(0, MOST_FOLDERS).map(f => facet('folder', f.value, B.folder(f.value), f.count, all.get(f.value), {title: f.value === '/' ? 'In no folder' : f.value})),
        ...(n.length > MOST_FOLDERS ? [B.el('span', 'dim', `and ${B.many(n.length - MOST_FOLDERS, 'folder')}: type their names`)] : [])];
    };
    const states = () => { const n = counts(answer.facets.state); return STATES.filter(([k]) => overview[k] || state.state === k).map(([k, name, title]) => facet('state', k, name, n.get(k) || 0, overview[k], {title})); };
    const stars = () => {
      const n = answer.facets.starred.length ? answer.facets.starred[0].count : 0;
      return starred.length || state.starred ? [chip('star' + (n ? '' : ' none'), 'Starred', Boolean(state.starred), {starred: '1'}, '★', number(n, starred.length))] : [];
    };

    let unfolded = false, width = 0, pinned = [];          // pinned: chips in force that the folded row would hide, put first; they stay there while the mouse is on them
    const row = B.el('div', 'group'), unfold = B.button('chip more', 'Every folder', () => { unfolded = !unfolded; drawFacets(); }, ''), second = B.el('div', 'second');
    second.append(row, unfold);
    function drawFacets() {
      const focused = facets.contains(document.activeElement) ? document.activeElement.title : null;
      const one = B.el('div', 'group'), lists = states();
      const tail = table() ? [] : lists.filter(b => b.classList.contains('on') || hovered() && lately.includes(b.title));
      lately = tail.map(b => b.title);
      if (!hovered()) pinned = [];
      row.replaceChildren(...stars(), ...(table() ? [...lists, B.el('span', 'gap')] : []), ...folders());
      row.prepend(...[...row.children].filter(b => pinned.includes(b.title)));
      row.className = 'group clipped' + (unfolded ? ' unfolded' : '');
      unfold.textContent = unfolded ? '▴' : '⋯';
      facets.replaceChildren(one, second);
      width = facets.clientWidth;
      for (let most = width > 1400 ? 9 : 5; most > 3; most--) {     // on one line, if fewer decades make it so
        one.replaceChildren(...kinds(), B.el('span', 'gap'), ...decades(most), ...tail);
        if (one.clientHeight < 40) break;
      }
      fold();
      const b = focused && [...facets.querySelectorAll('button')].find(k => k.title === focused);
      if (b) b.focus();
    }
    function fold() {
      unfold.hidden = !unfolded && row.scrollHeight <= row.clientHeight + 2;
      if (unfolded || unfold.hidden) return;
      const under = [...row.children].filter(b => b.classList.contains('on') && b.offsetTop > row.firstChild.offsetTop + 2);
      pinned.push(...under.map(b => b.title));
      row.prepend(...under);
    }
    row.addEventListener('focusout', ev => { if (!row.contains(ev.relatedTarget)) row.scrollTop = 0; });
    new ResizeObserver(() => { if (!facets.hidden && facets.clientWidth !== width) drawFacets(); }).observe(facets);

    /* ---- what is shown: the list, or one of the other states ---- */
    const bareHome = () => bare() && state.view === 'search' && overview.documents > 0;
    function draw() {
      ask.hidden = !far();
      input.setAttribute('aria-controls', far() ? 'far' : twice() ? 'twice' : naming() ? 'names' : awaiting() ? 'wanted' : 'found');
      const here = far() ? away : awaiting() ? waiting : !overview.documents ? null : twice() ? doubles : naming() ? unnamed : null;
      for (const [part, view] of [[away, online], [doubles, duplicates], [unnamed, names], [waiting, toGet]]) if (part !== here && part.isConnected) { view.leave(); part.remove(); }
      if (here) {
        host.dataset.view = state.view;
        if (!here.isConnected) host.append(here);
        for (const n of [body, wide, facets, sorts, drop, abroad, lists]) n.hidden = true;
        clear.hidden = !input.value;
        drawWork();
        return;
      }
      const none = !overview.documents, home = bareHome(), empty = !none && !home && !items.length;
      host.dataset.view = none ? 'none' : home ? 'home' : empty ? 'empty' : state.view;
      body.hidden = none || home || empty;
      wide.hidden = home || !body.hidden;
      abroad.hidden = none || home || table() || !state.q.trim();
      facets.hidden = none || home || (empty && !filtered());
      sorts.hidden = none || home || empty || table() || !state.q.trim();       // without words, the newest first is the only order
      drop.hidden = body.hidden || !filtered();
      heads.hidden = !table();
      lists.hidden = none || !table();
      clear.hidden = !input.value;
      total.textContent = home || none || !answer ? '' : B.many(answer.total, 'document');
      total.title = answer ? `${Math.round(answer.milliseconds)} ms` : '';
      list.setAttribute('aria-rowcount', items.length);
      if (!answer && !none) return;
      if (!facets.hidden) drawFacets();
      if (!sorts.hidden) drawSorts();
      if (table()) drawHeads();
      hint.hidden = body.hidden || !answer.did_you_mean;
      if (!hint.hidden) hint.replaceChildren(...suggestion());
      if (!wide.hidden) wide.replaceChildren(none ? nothingYet() : nothing());
      layout();
    }
    const layout = () => { aside.hidden = !card.shown(); };

    function drawSorts() {
      sorts.replaceChildren(...[['', 'Relevance'], ['-year', 'Newest']].map(([sort, name]) => { const b = B.button(state.sort === sort ? 'on' : '', name, () => set({sort}), name); b.setAttribute('aria-pressed', state.sort === sort); return b; }));
    }
    function drawHeads() {
      const focused = heads.contains(document.activeElement) ? document.activeElement.title : null, sort = state.sort || (state.q.trim() ? '' : '-year');
      heads.replaceChildren(B.el('span'), ...COLUMNS.map(([id, name]) => {
        const up = sort === id, down = sort === `-${id}`, begin = ['year', 'pages'].includes(id) ? [`-${id}`, id] : [id, `-${id}`];
        const b = B.button((up || down ? 'on' : '') + (['year', 'pages'].includes(id) ? ' number' : ''), name, () => set({sort: sort === begin[0] ? begin[1] : sort === begin[1] ? '' : begin[0]}), name, B.el('span', 'way', up ? '▲' : down ? '▼' : ''));
        b.setAttribute('aria-sort', up ? 'ascending' : down ? 'descending' : 'none');
        return b;
      }));
      const b = focused && [...heads.querySelectorAll('button')].find(k => k.title === focused);
      if (b) b.focus();
    }

    /* ---- nothing found: the nearest words, or without the filters ---- */
    const suggestion = () => [B.el('span', '', 'Did you mean'), B.button('chip strong', 'The nearest words of the library', nearest, answer.did_you_mean)];
    function nothing() {
      const box = B.el('div', 'middle'), ways = B.el('div', 'group');
      const near = answer.did_you_mean;
      if (near) ways.append(...suggestion());
      if (filtered()) ways.append(B.button('chip', 'Every kind, folder and year', unfiltered, '× Filters'));
      if (!near && state.q) ways.append(B.button('chip', 'Empty (Esc)', () => { set({q: ''}); input.focus(); }, '× Words'));
      if (state.q.trim()) ways.append(B.button('chip', 'These words in the open services of the Internet', () => seek(), B.sign('globe', 18), 'Search online'));
      box.append(B.sign('glass', 56), B.el('p', '', 'Nothing found'), ways);
      return box;
    }
    /* ---- the index still to be made ---- */
    let progress = start.progress, library = start.library;
    let byHand = false;                                    // asked by him: then « Nothing new » is an answer
    let quiet = false;                                     // he has just moved a file from here: it is known
    const moved = () => { quiet = true; B.follow(); };
    const update = () => B.act('/api/update', {}).then(r => { if (r.ok) B.follow(); }), retry = () => { byHand = true; update(); };
    async function first() {
      const folder = await B.choose('A folder of documents');
      if (folder && (await B.act('/api/settings', {folders: [folder]})).ok) B.follow();
    }
    function nothingYet() {
      const box = B.el('div', 'middle'), ways = B.el('div', 'group');
      if (!library.chosen) {
        ways.append(B.button('chip strong', 'The first of them; Settings takes the others', first, 'Choose a folder'));
        box.append(B.sign('folder', 56), B.el('p', '', 'Where are your documents?'), ways);
      } else if (!library.here) {
        ways.append(B.button('chip strong', 'Another folder', () => B.settings(), 'Choose'), B.button('chip', 'Look again', retry, '↻ Again'));
        box.append(B.sign('folder', 56), B.el('p', '', 'The library is not there, or is empty'), B.el('p', 'dim path', library.path), ways);
      } else if (progress.running) {
        const bar = B.el('progress');
        if (progress.stage === 'read') { bar.max = progress.total || 1; bar.value = progress.done; }
        box.append(B.sign('shelf', 56), B.el('p', '', 'First reading'), bar, B.el('p', 'dim', progress.stage === 'read' ? `${B.count(progress.done)} / ${B.count(progress.total)}` : 'Looking at the folders'));
      } else {
        ways.append(B.button('chip strong', 'Read the library', retry, '↻ Read'), B.button('chip', 'Another folder', () => B.settings(), 'Choose'));
        box.append(B.sign('shelf', 56), B.el('p', '', progress.error || 'No document'), ways);
      }
      return box;
    }

    /* ---- the index brought up to date, behind the page ---- */
    function drawWork() {
      const read = progress.running && progress.stage === 'read' && progress.total > 0;
      if (read) {
        const bar = B.el('progress'), stop = B.button('chip work-on', 'Stop reading', () => B.act('/api/stop', {}), bar, B.el('span', '', `${B.count(progress.done)} / ${B.count(progress.total)}`), B.el('span', 'dim', '■'));
        bar.max = progress.total; bar.value = progress.done;
        work.replaceChildren(stop);
      } else if ((table() || twice() || naming()) && library.here && !progress.error && !half()) {     // else the note has it
        const when = overview.updated ? B.date(overview.updated) : 'not complete';
        work.replaceChildren(B.button('chip', `Look for new documents. Last: ${when}`, retry, progress.running ? '…' : '↻'));
      } else work.replaceChildren();
      work.hidden = !work.firstChild || !overview.documents || bareHome();
    }
    const half = () => !progress.running && (!overview.updated || Boolean(progress.report && progress.report.stopped));
    function drawNotes() {
      const note = (...content) => { const n = B.el('div', 'note'); n.append(...content); return n; }, again = title => B.button('chip', title, retry, '↻');
      const out = !overview.documents || far() || awaiting() ? [] : !library.chosen
        ? [note(B.el('span', 'rest', 'Where are your documents?'), B.button('chip', 'The first of them; Settings takes the others', first, 'Choose a folder'))]
        : !library.here
        ? [note(B.el('span', '', 'The library is not there, or is empty'), B.el('span', 'dim', library.path), again('Look again'), B.button('chip', 'Another folder', () => B.settings(), 'Choose'))]
        : progress.error ? [note(B.el('span', 'rest', progress.error), again('Look again'))]
          : half() ? [note(B.el('span', 'rest', 'Some documents are not read yet'), again('Read them'))] : [];
      notes.replaceChildren(...out);
    }
    let ended = start.progress.ended;
    async function told(now) {
      const before = {done: progress.done, here: library.here};
      if (now) { progress = now.progress; library = now.library; }
      const over = progress.ended !== ended, moved = progress.running && progress.done !== before.done;
      ended = progress.ended;
      drawWork(); drawNotes();
      if (over || (moved && !overview.documents) || before.here !== library.here) {
        const r = await B.api('/api/start'), first = !overview.documents;
        const had = overview.spare;
        if (r.ok) { overview = r.overview; starred = r.starred; onLeft(r.wanted); }
        const report = over && progress.report, more = report ? Math.max(0, Math.min(report.added, overview.spare - had)) : 0;
        const changed = report ? [[report.added, 'new'], [report.changed, 'changed'], [report.moved, 'moved'], [report.removed, 'gone'], [more, 'there twice']].filter(([n]) => n) : [];
        if (changed.length && !first && (!quiet || byHand)) B.toast(changed.map(([n, word]) => `${B.count(n)} ${word}`).join(' · '));
        else if (over && byHand && !changed.length && !(report && report.stopped)) B.toast(library.here ? progress.error || 'Nothing new' : 'Still not there');
        if (over) byHand = false;
        if (over && !progress.running) quiet = false;
        drawWork(); drawNotes();
        if (library.here && !before.here && !progress.running) update();
        if (far() || awaiting()) { if (over) again(); } else if (over || overview.documents) again(); else draw();
      } else if (!overview.documents && !far() && !awaiting()) draw();
    }

    /* ---- the keys: from anywhere in the page the arrows go through the documents, a letter goes in the field ---- */
    // a button pressed with the mouse does not take the focus: Enter, after it, is for the document
    host.addEventListener('mousedown', ev => { if (ev.target.closest('button')) ev.preventDefault(); });
    let from = null;                                       // inside the pages of the card, entered with →: what ← goes back to
    host.addEventListener('focusin', ev => { if (!aside.contains(ev.target)) from = null; });
    // online, what is typed waits for Enter
    input.addEventListener('input', () => { if (far()) clear.hidden = !input.value; else set({q: input.value}, true); });
    document.addEventListener('keydown', ev => {
      if (host.inert || document.querySelector('dialog[open]') || ev.isComposing) return;
      const at = ev.target, typing = /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName) || at.isContentEditable, mine = at === input, held = ev.ctrlKey || ev.metaKey || ev.altKey;
      const free = mine || at === list || at === document.body, within = aside.contains(at);
      if (ev.key === '/' && !typing && !held) { ev.preventDefault(); input.focus(); input.select(); return; }
      if ((typing && !mine) || !host.contains(at) && at !== document.body) return;
      const one = {ArrowDown: 1, ArrowUp: -1}[ev.key], way = one || (within ? 0 : {PageDown: rows.page(), PageUp: -rows.page()}[ev.key]);
      const atEnd = !mine || input.selectionStart === input.value.length;
      if (ev.key === 'Escape') {
        ev.preventDefault();
        if (table() && card.shown()) { close(); return; }
        if (input.value) set({q: ''}); else if (twice()) duplicates.plain(); else if (naming()) names.plain(); else if (awaiting()) toGet.plain(); else if (filtered() && !far()) unfiltered();
        input.focus();
      } else if (!typing && !held && ev.key.length === 1 && ev.key !== ' ') { input.focus(); input.setSelectionRange(input.value.length, input.value.length); }
      else if (apart()) (far() ? online : twice() ? duplicates : naming() ? names : toGet).key(ev);
      else if (ev.key === 'Enter' && free) { ev.preventDefault(); open(ev.ctrlKey || ev.metaKey); }
      else if (ev.altKey) { /* the browser's */ }
      else if (body.hidden) { /* no list */ }
      else if (ev.key === 'ArrowRight' && free && atEnd && !held && !ev.shiftKey && card.shown()) { if (card.enter()) { ev.preventDefault(); from = mine ? input : list; } }
      else if (ev.key === 'ArrowLeft' && within && from) { ev.preventDefault(); from.focus(); }
      else if (one && from && at.closest('.passages')) { ev.preventDefault(); card.step(one); }
      else if (way) { ev.preventDefault(); if (!mine) list.focus({preventScroll: true}); settled(() => choose(chosen + way)); }
      else if (at === list && (ev.key === 'Home' || ev.key === 'End')) { ev.preventDefault(); choose(ev.key === 'Home' ? 0 : items.length - 1); }
    });
    window.addEventListener('popstate', fromAddress);
    // on the front page there is one place to type, and nothing else to go back to
    document.addEventListener('close', ev => { if (ev.target.tagName === 'DIALOG' && host.dataset.view === 'home' && !host.inert) input.focus(); }, true);

    const saying = view => (text, title = '') => { if (view()) { total.textContent = text; total.title = title; } };
    const online = B.online(away, {start, input, seek, said: saying(far), left: n => onLeft(n)}), duplicates = B.duplicates(doubles, {input, update, moved, bin: start.trash, said: saying(twice)}), names = B.names(unnamed, {input, moved, said: saying(naming)}), toGet = B.wanted(waiting, {input, moved, said: saying(awaiting), left: n => onLeft(n)});
    drawWork(); drawNotes(); draw();
    fromAddress();
    input.focus();
    return {onView: act => { onView = act; }, onLeft: act => { onLeft = n => { toFetch = n; drawReminder(); act(n); }; onLeft(start.wanted); }, show: goTo, view: () => state.view, told, found: () => (far() ? online.found() : twice() ? duplicates.found() : naming() ? names.found() : awaiting() ? toGet.found() : answer ? answer.total : 0), busy: () => progress.running};
  };
})();
