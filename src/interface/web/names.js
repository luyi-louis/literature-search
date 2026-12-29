/* Files that have not the name of the library, « (2018, Zhang, ACP) Title.pdf »: one line a file, the name proposed above the one it has; at its side its first page and
   the four parts of the name, to be corrected. A press renames, and Undo gives the former name back.
   B.names(host, {input, said, moved}) → {show(words), again(), plain(), key(ev), leave(), found()}
   B.rename({id, place}, moved): the same four parts in a dialog, for any document. */
'use strict';
(function () {
  const B = window.BIB, HIT = 47, AT_ONCE = 200;           // pixels: a file of the list (views.css); files in one request
  const FIELDS = [['year', 'Year'], ['author', 'First author'], ['venue', 'Venue'], ['title', 'Title']];
  const STATES = [['sure', 'Sure', 'The PDF and its former name agree, or two readings of its page'], ['check', 'To check', 'Something is missing, or two readings differ']];
  const last = place => place.split('/').pop();

  // the four parts, and the name they make as they are typed; `go`: Enter
  function parts(file, proposal, go) {
    const box = B.el('div', 'naming'), made = B.el('div', 'made'), fields = {};
    let turn = 0;
    for (const [key, label] of FIELDS) {
      const row = B.el('label', key), field = B.el(key === 'title' ? 'textarea' : 'input'), doubt = proposal.why.split(', ').some(w => w === key || key === 'author' && w.startsWith('family'));
      field.value = proposal[key] || ''; field.spellcheck = false; field.maxLength = 500;
      if (key === 'title') field.rows = 3;
      if (key === 'year') field.inputMode = 'numeric';
      if (doubt) { row.classList.add('doubt'); row.title = 'To check'; }
      if (key !== 'title') field.placeholder = {year: 's.d.', author: 's.a.', venue: 's.i.'}[key];
      field.addEventListener('input', () => look());
      field.addEventListener('keydown', ev => { if (ev.key === 'Enter' && !ev.isComposing) { ev.preventDefault(); go(key); } });
      row.append(B.el('span', 'dim', label), field);
      fields[key] = field;
      box.append(row);
    }
    box.append(made);
    const value = () => ({id: file.id, place: file.place, ...Object.fromEntries(FIELDS.map(([k]) => [k, fields[k].value.trim()]))});
    const look = B.later(120, async () => {
      const mine = ++turn, r = await B.api('/api/rename', {files: [value()], look: true});
      if (mine === turn) tell(r.ok ? r.name : r.message, !r.ok);
    });
    const tell = (text, wrong) => { made.textContent = text; made.classList.toggle('warn', Boolean(wrong)); };
    tell(proposal.refused || proposal.name, proposal.refused);
    return {node: box, value, focus: key => { fields[key].focus(); if (key !== 'title') fields[key].select(); }};
  }

  // the files renamed, some at a time; what was refused is said, the rest is done
  let going = false;
  async function send(files, moved) {
    if (going) return false;
    going = true;
    const undo = [], refused = [];
    let done = 0, name = '';
    for (let i = 0; i < files.length; i += AT_ONCE) {
      const r = await B.api('/api/rename', {files: files.slice(i, i + AT_ONCE)});
      if (r.gone) break;
      if (r.ok) { undo.push(r.undo); done += r.done; name = r.name; refused.push(...r.refused); } else refused.push(...files.slice(i, i + AT_ONCE).map(() => ({why: r.message})));
    }
    going = false;
    if (done) moved();
    const wrong = refused.length ? files.length > 1 ? `${B.many(refused.length, 'file')} not renamed: ${refused[0].why}` : refused[0].why : '';
    const back = async () => {
      for (const key of undo.reverse()) if (!(await B.act('/api/unname', {undo: key})).ok) { moved(); return; }
      moved();
      B.toast(done > 1 ? 'Their former names again' : 'Its former name again');
    };
    if (done) B.toast([done > 1 ? `${B.count(done)} renamed` : name, wrong].filter(Boolean).join(' · '), ['Undo', back]); else if (wrong) B.toast(wrong);
    return done > 0;
  }

  B.rename = async (file, moved) => {
    const r = await B.ask('/api/name', {id: file.id, place: file.place});
    if (!r.ok) { if (!r.gone) B.toast(r.message); return; }
    const form = parts(file, r.proposal, () => form.node.closest('form').querySelector('.strong').click()), former = B.el('p', 'dim former', r.file);
    const answer = B.dialog([B.el('h2', '', 'Rename'), former, form.node], [['Cancel', null], ['Rename', true, 'chip strong']], 'rename');
    form.focus('title');
    if (await answer) await send([form.value()], moved);
  };

  B.names = (host, {input, said, moved}) => {
    let words = null, which = '', now = null, files = [], chosen = -1, turn = 0, left = null, timer = null, form = null;

    const bar = B.el('div', 'group'), body = B.el('div', 'body'), panel = B.el('div', 'panel results'), list = B.el('div', 'list'), aside = B.el('aside', 'panel card'), wide = B.el('div', 'wide');
    list.id = 'names'; list.tabIndex = 0;
    for (const [k, v] of Object.entries({role: 'grid', 'aria-label': 'Files to name'})) list.setAttribute(k, v);
    aside.setAttribute('aria-label', 'Name');
    panel.append(list); body.append(panel, aside); host.append(bar, body, wide);
    const rows = B.Rows(list, {draw: i => line(files[i], i), height: () => HIT, need: () => {}});

    /* ---- the question; asked again while the PDFs are being read ---- */
    async function show(q) {
      q = q.trim();
      if (now && q === words) { draw(); rows.reset(files.length, left || rows.place()); left = null; again(); return; }
      words = q;
      await ask(false);
    }
    const again = () => ask(Boolean(now));
    const same = (a, b) => a.id === b.id && a.place === b.place;
    async function ask(stays) {
      clearTimeout(timer);
      const mine = ++turn, r = await B.ask('/api/names', {q: words, state: which});
      if (mine !== turn) return;
      if (!r.ok) { if (!r.gone) B.toast(r.message); return; }
      const before = stays && files[chosen], place = rows.place(), at = before ? r.files.findIndex(f => same(f, before)) : -1;
      now = r; files = r.files;
      chosen = !files.length ? -1 : at >= 0 ? at : stays ? Math.min(Math.max(0, chosen), files.length - 1) : 0;
      draw();
      rows.reset(files.length, stays ? place : undefined);
      if (r.left && host.isConnected) timer = setTimeout(again, 900);
    }
    const plain = () => { if (!which) return false; which = ''; ask(false); return true; };

    /* ---- the states, and all those that are sure at once: only while they are what is shown ---- */
    function drawBar() {
      const focused = bar.contains(document.activeElement) ? document.activeElement.title : null;
      bar.replaceChildren(...STATES.map(([k, name, title]) => {
        const text = B.el('span', 'name', name), b = B.button('chip' + (which === k ? ' on' : now.counts[k] ? '' : ' none'), title, () => { which = which === k ? '' : k; ask(false); }, text, B.el('span', 'n', B.count(now.counts[k])));
        text.dataset.name = name;
        b.setAttribute('aria-pressed', which === k);
        return b;
      }));
      if (which === 'sure' && files.length > 1 && !now.left) bar.append(B.el('span', 'gap'), B.button('chip strong', 'Every file of this list takes the name proposed', ev => { if (ev.detail < 2) every(); }, `Rename the ${B.count(files.length)}`));
      const b = focused && [...bar.children].find(k => k.title === focused);
      if (b) b.focus();
    }
    const every = async () => { await send(files.map(f => ({id: f.id, place: f.place, ...Object.fromEntries(FIELDS.map(([k]) => [k, f.proposal[k]]))})), moved); again(); };

    /* ---- one file in the list ---- */
    const doc = f => ({id: f.id, title: last(f.place), kind: f.kind, places: [f.place]});
    function line(f, i) {
      const n = B.el('div', 'hit' + (i === chosen ? ' on' : '')), kind = B.el('span', 'kind'), about = B.el('span', 'about'), head = B.el('div', 'head'), under = B.el('div', 'under'), p = f.proposal;
      const title = B.el('span', 'title', p ? p.name : '…'), former = B.el('span', 'meta', last(f.place));
      n.id = `names-${i}`; n.setAttribute('role', 'row'); n.setAttribute('aria-rowindex', i + 1); n.setAttribute('aria-selected', i === chosen);
      title.title = p ? p.name : 'Being read'; former.title = f.place.replace('//', '/');
      kind.append(B.sign(f.kind)); kind.title = B.kind(f.kind);
      head.append(title);
      if (p && p.state === 'sure') { const s = B.el('span', 'tag here', '✓'); s.title = 'Sure'; head.append(s); }
      under.append(former);
      if (p && p.state !== 'sure') { const s = B.el('span', 'spare', p.why || 'name taken'); s.title = p.refused || 'To check'; under.append(s); }
      about.append(head, under);
      for (const c of [kind, about]) c.setAttribute('role', 'gridcell');
      n.append(kind, about);
      n.addEventListener('click', () => { list.focus({preventScroll: true}); choose(i); });
      n.addEventListener('dblclick', () => B.read(doc(f), 1));
      return n;
    }
    function choose(i) {
      if (!files.length) return;
      const before = chosen;
      chosen = Math.max(0, Math.min(files.length - 1, i));
      rows.again(before); rows.again(chosen);
      rows.reveal(chosen);
      drawCard(); active();
    }
    function active() { for (const n of [input, list]) if (chosen >= 0) n.setAttribute('aria-activedescendant', `names-${chosen}`); else n.removeAttribute('aria-activedescendant'); }

    /* ---- its first page, and the parts of its name: drawn once, so that what is typed there stays ---- */
    let drawn = '';
    const picture = B.later(160, (of, box, id) => {
      if (of !== drawn) return;
      const img = B.el('img');
      img.alt = ''; img.decoding = 'async';
      img.addEventListener('load', () => box.replaceChildren(img));
      img.src = `/thumb?id=${encodeURIComponent(id)}&page=1`;
    });
    function drawCard() {
      const f = files[chosen], looks = f ? JSON.stringify(f) : '';
      aside.hidden = !f;
      if (looks === drawn) return;
      drawn = looks; form = null;
      if (!f) { aside.replaceChildren(); return; }
      const first = B.link('first', doc(f), 1, 'Open the first page'), paper = B.el('span', 'paper'), acts = B.el('div', 'acts'), row = B.el('div', 'copied-to'), path = B.el('span', 'way');
      paper.append(B.sign(f.kind, 48)); first.append(paper);
      path.append(...B.steps(f.place).map(p => `${B.folder(p.split('/').pop())} › `), B.el('span', 'file', last(f.place)));
      path.title = f.place.replace('//', '/');
      row.append(B.button('sign', `Open the folder of ${path.title}`, () => B.act('/api/reveal', {id: f.id, place: f.place}), B.sign('folder', 18)), path);
      if (f.proposal) {
        form = parts(f, f.proposal, one);
        acts.append(B.button('chip strong', 'Rename, and go to the next (Enter in a field)', ev => { if (ev.detail < 2) one(); }, 'Rename'));
      }
      aside.replaceChildren(...(form ? [form.node, acts] : [B.el('div', 'dim', 'Being read')]), row, first);
      aside.scrollTop = 0;
      picture(looks, paper, f.id);
    }
    // field: the one he was in; the next file is taken there
    async function one(field) {
      const f = files[chosen], given = form && form.value();
      if (!given || !await send([given], moved)) return;
      const at = files.findIndex(k => same(k, f));
      if (at >= 0) { files.splice(at, 1); chosen = Math.min(at, files.length - 1); }
      const state = f.proposal.state;
      now.counts[state] = Math.max(0, now.counts[state] - 1);
      const place = rows.place();
      draw(); rows.reset(files.length, place);
      if (chosen >= 0) rows.reveal(chosen);
      if (typeof field === 'string' && form) form.focus(field); else (files.length ? list : input).focus({preventScroll: true});
    }

    /* ---- what is shown ---- */
    function draw() {
      if (!now || !host.isConnected) return;
      const all = now.counts.sure + now.counts.check + now.left;
      body.hidden = !files.length;
      wide.hidden = !body.hidden;
      bar.hidden = !all;
      drawBar();
      said(`${B.many(all, 'file')}${now.left ? ` · ${B.count(now.left)} to read` : ''}`, 'Whose name is not « (year, author, venue) Title »');
      list.setAttribute('aria-rowcount', files.length);
      if (!wide.hidden) { const box = B.el('div', 'middle'); box.append(B.sign('tag', 56), B.el('p', '', words || which ? 'Nothing found' : 'Every file has its name')); wide.replaceChildren(box); }
      drawCard(); active();
    }

    /* ---- the keys ---- */
    aside.addEventListener('keydown', ev => { if (ev.key === 'Escape' && /^(INPUT|TEXTAREA)$/.test(ev.target.tagName)) { ev.preventDefault(); ev.stopPropagation(); list.focus({preventScroll: true}); } });
    function key(ev) {
      const at = ev.target, mine = at === input, free = mine || at === list || at === document.body, held = ev.ctrlKey || ev.metaKey || ev.altKey;
      const way = held ? 0 : {ArrowDown: 1, ArrowUp: -1, PageDown: rows.page(), PageUp: -rows.page()}[ev.key];
      if (ev.key === 'Enter' && free && !held) { ev.preventDefault(); if (files[chosen]) B.read(doc(files[chosen]), 1); }
      else if (ev.key === 'ArrowRight' && at === list && !held && form) { ev.preventDefault(); form.focus('title'); }
      else if (way && free) { ev.preventDefault(); if (!mine) list.focus({preventScroll: true}); choose(chosen + way); }
      else if (at === list && (ev.key === 'Home' || ev.key === 'End')) { ev.preventDefault(); choose(ev.key === 'Home' ? 0 : files.length - 1); }
    }

    return {show, again, plain, key, found: () => (now ? now.counts.sure + now.counts.check + now.left : 0), leave: () => { left = rows.place(); clearTimeout(timer); input.removeAttribute('aria-activedescendant'); }};
  };
})();
