/* The application: the suite's column, settings, help, tickets, and the sign of life the server waits for. */
'use strict';
(function () {
  const B = window.BIB, $ = id => document.getElementById(id), KEY = 'bibliography.theme';
  const VIEWS = {search: {label: 'Search', title: 'Search in the documents', sign: 'glass'}, library: {label: 'Library', title: 'Every document in one table', sign: 'shelf'},
    duplicates: {label: 'Duplicates', title: 'What is there more than once', sign: 'pages'}, names: {label: 'Names', title: 'Files to be named as the library names them', sign: 'tag'}, online: {label: 'Online', title: 'Search in the open services of the Internet', sign: 'globe'},
    wanted: {label: 'To download', title: 'Papers to download later', sign: 'later'}};
  let start = null, page = null, reader = null, shell = null, watch = null;       // watch: Settings, while it is open

  /* ---- settings: the folders of the library, those left out, that of the PDFs downloaded, the .bib files, the theme ---- */
  const theme = () => document.documentElement.dataset.theme || 'computer';
  function setTheme(name) {
    if (name === 'computer') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = name;
    try { if (name === 'computer') localStorage.removeItem(KEY); else localStorage.setItem(KEY, name); } catch (e) { /* this visit only */ }
  }
  const part = (name, ...content) => { const s = B.el('section'); s.append(B.el('h2', '', name), ...content); return s; };
  const pairs = rows => { const list = B.el('dl', 'pairs'); for (const [a, b] of rows) { const dt = B.el('dt'), dd = B.el('dd'); dt.append(a); dd.append(b); list.append(dt, dd); } return list; };

  // the user's own .bib files: what they hold comes first in a reference; each can be had in the one form, itself untouched
  async function references() {
    const box = B.el('div', 'bibs'), why = B.el('div', 'why'), path = B.el('input'), row = B.el('div', 'choose');
    let files = [];
    const send = async change => { const r = await B.api('/api/references', change); why.classList.remove('said'); why.textContent = r.ok ? '' : r.message; if (r.ok && r.files) { files = r.files; draw(); } return r; };
    const save = async file => {
      const r = await send({standard: file.path});
      if (!r.ok) return;
      const link = B.el('a');
      link.href = URL.createObjectURL(new Blob([r.text], {type: 'text/plain'}));
      link.download = file.path.split(/[\\/]/).pop().replace(/\.bib$/, '-standard.bib');
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
      why.classList.add('said');
      why.textContent = `${B.many(r.entries, 'entry', 'entries')}, ${B.count(r.to_see)} to look at: each says why`;
    };
    const draw = () => box.replaceChildren(...files.map(file => {
      const line = B.el('div', 'bib'), name = B.el('span', 'name' + (file.here ? '' : ' gone'), `\u200e${file.path}`);
      name.title = file.here ? file.path : 'No longer there';
      line.append(name, B.button('chip', 'A copy with every entry in the one form', () => save(file), B.sign('copy', 16), 'Standard copy'),
        B.button('chip', 'Take it off the list', () => send({files: files.filter(f => f !== file).map(f => f.path)}), '×'));
      return line;
    }));
    const add = B.button('chip', 'Read this .bib file', async () => { if (path.value.trim() && (await send({files: [...files.map(f => f.path), path.value]})).ok) path.value = ''; }, 'Add');
    path.placeholder = '/…/bibliography.bib'; path.spellcheck = false; path.setAttribute('aria-label', 'Path of a .bib file');
    path.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); add.click(); } });
    row.append(path, add);
    await send();
    return [box, row, why];
  }

  B.settings = async () => {
    const themes = B.el('div', 'themes');
    const drawThemes = () => themes.replaceChildren(...[['light', '☀', 'Light'], ['dark', '☾', 'Dark'], ['computer', '◐', 'Computer']].map(([id, sign, label]) => {
      const b = B.button('theme' + (theme() === id ? ' on' : ''), label, () => { setTheme(id); drawThemes(); themes.querySelector('.on').focus(); }, B.el('span', 'theme-sign', sign), label);
      b.setAttribute('aria-pressed', theme() === id);
      return b;
    }));
    drawThemes();
    const now = await B.api('/api/settings');
    if (!now.ok) { B.toast(now.message); return; }
    const list = B.el('div', 'bibs'), why = B.el('div', 'why'), going = B.el('div', 'going'), tops = B.el('div', 'kept'), kept = part('Folders read', tops), coming = B.el('div', 'bibs');
    let folders = now.folders;
    const ask = async (change, act) => { const r = await B.api('/api/settings', change); why.textContent = r.ok ? '' : r.message; if (r.ok) await act(r); };
    const send = change => ask(change, r => { draw(r); B.follow(); });
    const named = ({path, here}) => { const name = B.el('span', 'name' + (here ? '' : ' gone'), `\u200e${path}`); name.title = here ? path : `${path}: not there`; return name; };
    const row = (...content) => { const line = B.el('div', 'bib'); line.append(...content); return line; };
    // a folder taken off the list: what leaves is said first
    const without = folder => ask({folders: folders.filter(f => f.path !== folder.path).map(f => f.path), look: true}, async r => {
      const what = [B.el('p', '', `${B.many(r.leaves, 'document')} leave${r.leaves === 1 ? 's' : ''} the index; the files stay where they are`)];
      if (!r.leaves || await B.dialog(what, [['Keep', null], ['Take it off', true, 'chip strong']])) send({folders: folders.filter(f => f.path !== folder.path).map(f => f.path)});
    });
    const add = B.button('chip', 'One more folder of documents, with those inside it', async () => { const path = await B.choose('A folder of documents'); if (path) send({folders: [...folders.map(f => f.path), path]}); }, '+ Folder');
    function draw(r) {
      folders = r.folders;
      list.replaceChildren(...folders.map(f => row(B.sign('folder', 18), named(f), B.button('chip', 'Take this folder off the list', () => without(f), '×'))));
      const other = B.button('chip', 'Another folder for them', async () => { const path = await B.choose('The PDFs downloaded go to', r.downloads.here ? r.downloads.path : ''); if (path) send({downloads: path}); }, 'Change');
      coming.replaceChildren(row(B.sign('fetch', 18), named({path: r.downloads.path, here: true}), other));
      drawTops(r);
    }
    function drawTops(r) {
      const focused = tops.contains(document.activeElement) ? document.activeElement.value : null;
      tops.replaceChildren(...r.tops.map(f => {
        const label = B.el('label'), box = B.el('input');
        box.type = 'checkbox'; box.value = f.value; box.checked = !f.shut && !r.left_out.includes(f.value); box.disabled = Boolean(f.shut);
        box.addEventListener('change', () => send({left_out: [...tops.querySelectorAll('input')].filter(b => !b.checked && !b.disabled).map(b => b.value)}));
        label.title = f.shut ? `${f.value}: not read, ${f.shut}` : f.value;
        label.append(box, B.el('span', 'name', B.folder(f.value)), B.el('span', 'n', f.count ? B.count(f.count) : ''));
        return label;
      }));
      kept.hidden = !r.tops.length;
      kept.firstChild.textContent = r.folders.length > 1 ? `Read in ${B.folder(r.folders[0].path)}` : 'Folders read';
      const box = focused !== null && [...tops.querySelectorAll('input')].find(b => b.value === focused);
      if (box) box.focus();
    }
    // the reading asked for here, followed here: how far it is, then the folders and their numbers
    let ended = now.progress.ended, stands = '';           // stands: what is in the way, said once
    watch = ({progress, library}) => {
      const bar = B.el('progress'), told = progress.stage === 'read' && progress.total;
      if (told) { bar.max = progress.total; bar.value = progress.done; }
      going.replaceChildren(...(progress.running ? [bar, told ? `${B.count(progress.done)} / ${B.count(progress.total)}` : 'Looking at the folders'] : []));
      const fault = progress.running || !library.chosen ? '' : library.here ? progress.error || '' : 'Not there, or empty';
      if (fault !== stands) why.textContent = stands = fault;
      if (progress.ended !== ended) { ended = progress.ended; B.api('/api/settings').then(r => { if (r.ok) draw(r); }); }
    };
    draw(now); watch(now);
    const scans = part('Scans');
    scans.hidden = true;
    B.scanReader().then(r => { if (r) { scans.hidden = false; scans.append(row(B.sign('glass', 18), B.el('span', '', `Read by ${r.name}`), B.el('span', 'dim', r.ready ? 'ready' : r.why || 'not free'))); } });
    const known = [['Version', start.version], ['Licence', 'Apache 2.0'], ['Index', start.private], ...start.notes.map(n => ['⚠', n])];
    await B.dialog([part('Folders of documents', list, add, why, going), kept, part('Downloads', coming), scans, part('My .bib files', ...await references()), part('Theme', themes), part('About', pairs(known))], [['Close', null]], 'settings');
    watch = null;
  };

  /* ---- help ---- */
  const code = text => B.el('code', '', text);
  function help() {
    const column = (...parts) => { const c = B.el('div'); c.append(...parts); return c; };
    B.dialog([
      column(
      part('Words', pairs([
        [code('raman gain'), 'Both words; the last one may be unfinished'], [code('"raman gain"'), 'These words together'], [code('raman -silica'), 'Without silica'],
        [code('author:agrawal'), 'In the authors; also title: and venue:'], [code('title:"raman gain"'), 'Several words need quotes'], [code('year:2002-2010'), 'Or year:2002'],
        [B.el('span', 'dim', 'Accents, capitals'), 'Make no difference']])),
      part('Online', pairs([[code('Enter'), 'Sends your words to the services in blue'], [code('PDF'), 'Free to download'], [B.sign('outside', 16), 'In your browser, with your accounts']])),
      part('In a document', pairs([[code('← →'), 'Page before, page after'], [code('F3'), 'Next place found; Shift+F3, the one before'], [code('Ctrl+F'), 'Words in this document'], [code('Ctrl+wheel'), 'Larger, smaller; also Ctrl++, Ctrl+−'],
        [code('Ctrl+0'), 'Fit the width'], [code('Alt+←'), 'Back to where a link was'], [code('Ctrl+P'), 'The browser\'s viewer: print, save'], [code('Esc'), 'Back to the results']]))),
      column(
      part('Signs', pairs(B.KINDS.map(([k, name]) => [B.sign(k), k === 'other' ? 'Its folder does not say its kind' : name]).concat([[code('× 3'), 'The same document in three places'], [code('≈ 2'), 'Perhaps the same as another document'], [B.sign('bin', 16), 'This file goes to the computer\'s trash; the others stay'], [B.sign('pen', 16), 'Renames this file: (year, first author, venue) Title; s.d., s.a., s.i. for one that nobody knows'], [code('★'), 'Starred'], [B.sign('later', 16), 'To be downloaded later']]))),
      part('Keys', pairs([[code('/'), 'The field'], [code('↑ ↓'), 'Next document'], [code('→'), 'Its other pages; ← comes back'], [code('Enter'), 'Open at the best page'], [code('Ctrl+Enter'), 'Open in the computer\'s viewer'], [code('Esc'), 'Close the card, empty the field, then the filters']]))),
    ], [['Close', null]], 'help');
  }

  /* ---- tickets: the template's window behind the column's Report; the words of a search never go in ---- */
  const view = () => (reader.open() ? 'reader' : page.view());
  function tickets() {
    const token = document.querySelector('meta[name="bib-tickets"]'), T = window.TicketReport;
    if (!token || !T) return null;
    const report = T.mount({project: B.NAME, prefix: 'BIB', appVersion: start.version, transport: 'post', token: token.content, endpoint: '/tickets',
      offered: ['bug', 'suggestion'], storageKey: 'bibliography.ticket-draft', openFolder: true,
      views: [...Object.entries(VIEWS).map(([value, v]) => ({value, label: v.label})), {value: 'reader', label: 'Document'}], view, context: () => ({view: view(), state: B.many(page.found(), {duplicates: 'duplicate', names: 'file', wanted: 'paper'}[view()] || 'document')})});
    window.addEventListener('focus', () => report.refresh());
    return report;
  }

  /* ---- the sign of life, which brings back how far the index is ---- */
  function alive() {
    let timer = null;
    const beat = async () => {
      clearTimeout(timer);
      const r = await B.api('/api/alive', {});
      if (r.ok) { await page.told(r); if (watch) watch(r); }
      timer = setTimeout(beat, r.ok && page.busy() ? 700 : 20000);
    };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) beat(); });
    B.follow = beat;                                       // an update has just been asked for
    beat();
  }

  async function begin() {
    start = await B.api('/api/start');
    if (!start.ok) { $('stage').replaceChildren(B.button('chip', 'Try again', () => location.reload(), `↻ ${start.message}`)); return; }
    page = B.page($('stage'), start);
    shell = window.SuiteShell.mount({element: $('side'), name: B.NAME, version: start.version, key: 'bibliography',
      nav: Object.entries(VIEWS).map(([id, v]) => ({id, label: v.label, title: v.title, onSelect: () => page.show(id)})), report: start.tickets ? 'ticket' : () => {}, help, settings: B.settings});
    try { if (localStorage.getItem('bibliography.suite-side') === null) shell.fold(true); } catch (e) { /* open, then */ }         // a strip of signs until he unfolds it; then as he left it
    for (const [id, v] of Object.entries(VIEWS)) { const icon = shell.entry(id).querySelector('.suite-icon'); icon.classList.remove('suite-letter'); icon.replaceChildren(B.sign(v.sign, 22)); }
    const here = () => { shell.active(page.view()); if (!reader || !reader.open()) document.title = `${VIEWS[page.view()].label} · ${B.NAME}`; };
    reader = B.reader($('reader'), $('stage'), here);
    const report = tickets();
    if (report) shell.linkTicket(report);
    else if (!start.tickets) $('side').querySelector('[data-suite=report]').remove();             // the public copy has no tickets
    page.onView(here);
    const badge = B.el('span', 'suite-badge');              // how many papers are still to be downloaded
    page.onLeft(n => { badge.textContent = n > 999 ? '999+' : n; badge.title = `${B.many(n, 'paper')} to download`; if (n) shell.entry('wanted').append(badge); else badge.remove(); });
    here();
    reader.follow();
    if (start.notes.length) B.toast(start.notes.join(' · '));
    alive();
    (window.requestIdleCallback || setTimeout)(reader.prepare);
  }
  document.addEventListener('DOMContentLoaded', begin);
})();
