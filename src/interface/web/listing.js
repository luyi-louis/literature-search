/* The list of the whole library, written in the Downloads, and what a disk or a folder holds that the library, or another folder, has not. The work is the server's; here, what is
   asked, how far it is, then what it says. B.exported() writes the list; B.compared() asks for the two folders. */
'use strict';
(function () {
  const B = window.BIB;
  const STATES = [['same', 'Already there', 'The same content, whatever its name'], ['twice', 'Twice', 'The same content as another file that is new'], ['name', 'Same name', 'Another content: annotated, or another version'],
    ['new', 'New', ''], ['empty', 'Empty', 'Files without a byte'], ['unread', 'Cannot be read', '']];
  const COLUMNS = [['there', 'There', 'Nothing to take'], ['look', 'To look at', 'Same name with another content, or not readable'], ['new', 'New', ''], ['size', 'To take', '']];
  const last = path => path.split(/[\\/]/).filter(Boolean).pop() || path;

  /* asked for, then followed until its end: what it gave, or null when it was stopped or could not be done. `names`: of the folder, then of the disk */
  async function done(title, asked, names) {
    const first = await B.act('/api/listing', asked);
    if (!first.ok) return null;
    const bar = B.el('progress'), line = B.el('div', 'going'), said = B.el('span');
    let open = true;
    line.append(bar, said);
    B.dialog([B.el('h2', '', title), line], [['Stop', null]], 'listing').then(() => { open = false; });
    const box = document.querySelector('dialog.listing');
    for (;;) {
      const r = await B.api('/api/listing');
      if (!open) { await B.api('/api/listing/stop', {}); return null; }
      const now = r.now;
      if (!r.ok || !now.running) {
        box.close();
        if (!r.ok || now.error) B.toast(r.ok ? now.error : r.message);
        return r.ok ? now.report : null;
      }
      if (now.total) { bar.max = now.total; bar.value = now.done; } else bar.removeAttribute('value');
      said.textContent = `${names[(now.stage || '').startsWith('disk') ? 1 : 0]}${now.total ? `: ${B.size(now.done)} / ${B.size(now.total)}` : ''}`;
      await new Promise(next => setTimeout(next, 300));
    }
  }
  const pairs = rows => { const list = B.el('dl', 'pairs'); for (const [name, value, why] of rows) { const dt = B.el('dt', '', name); if (why) dt.title = why; list.append(dt, B.el('dd', '', value)); } return list; };
  const reveal = () => B.act('/api/listing/reveal', {});

  // a folder with the button that takes another one: [its line, what draws it again]
  function chosen(label, title, path, take) {
    const row = B.el('div', 'bib'), name = B.el('span', 'name'), change = B.button('chip', title, async () => { const other = await B.choose(title, path()); if (other) { take(other); draw(); } }, '');
    const draw = () => { name.textContent = path() ? `\u200e${path()}` : ''; name.title = path(); change.textContent = path() ? 'Change' : 'Choose'; };
    if (label) row.append(B.el('span', 'dim', label));
    row.append(B.sign('folder', 18), name, change);
    draw();
    return [row, draw];
  }
  const asked = {disk: '', folder: ''};                    // the last two compared, until the window closes; no folder: the whole library

  B.exported = async () => {
    const now = await B.api('/api/listing');
    if (!now.ok) { B.toast(now.message); return; }
    let folder = '';                                       // none: the whole library
    const [row] = chosen('', 'The folder to list', () => folder || now.folder, path => { folder = path; });
    const what = B.el('p', 'dim', `Every file, whatever its kind: tree, size, date, SHA-256`);
    if (!await B.dialog([B.el('h2', '', 'Export the list'), row, what], [['Export', true, 'chip strong'], ['Cancel', null]], 'listing')) return;
    const r = await done('Export the list', folder ? {folder} : {}, [last(folder || now.folder)]);
    if (!r) return;
    const rows = [['Files', B.count(r.files)], ['Folders', B.count(r.folders)], ['Size', B.size(r.size)], ...(r.unread ? [['Not read', B.count(r.unread), 'Said in the list']] : []), ...r.written.map(path => [path.endsWith('.json') ? 'For a program' : 'To read', path])];
    if (await B.dialog([B.el('h2', '', last(r.folder)), pairs(rows)], [['Open folder', true], ['Close', null, 'chip strong']], 'listing')) reveal();
  };

  B.compared = async () => {
    const now = await B.api('/api/listing');
    if (!now.ok) { B.toast(now.message); return; }
    const two = B.el('div', 'two'), folder = () => asked.folder || now.folder;
    const [disk, drawDisk] = chosen('Files of', 'The disk, or the folder, to look in', () => asked.disk, path => { asked.disk = path; ready(); });
    const [beside, drawBeside] = chosen('not in', 'The folder that may have them already', folder, path => { asked.folder = path === now.folder ? '' : path; ready(); });
    const swap = B.button('chip', 'The other way round', () => { [asked.disk, asked.folder] = [folder(), asked.disk === now.folder ? '' : asked.disk]; drawDisk(); drawBeside(); ready(); }, '⇅');
    const ready = () => { swap.disabled = !asked.disk; const go = document.querySelector('dialog.listing .strong'); if (go) go.disabled = !asked.disk; };
    two.append(disk, beside);
    const said = B.dialog([B.el('h2', '', 'Compare two folders'), two, swap], [['Compare', true, 'chip strong'], ['Cancel', null]], 'listing');
    ready();
    if (!await said) return;
    const r = await done('Compare two folders', {disk: asked.disk, ...(asked.folder ? {folder: asked.folder} : {})}, [last(folder()), last(asked.disk)]);
    if (!r) return;
    const table = B.el('div', 'folders beside'), head = B.el('div', 'row heads');
    for (const [, name, why] of COLUMNS) { const c = B.el('span', 'number', name); c.title = why; head.append(c); }
    head.append(B.el('span', '', 'Folder'));
    table.append(head, ...r.folders.map(f => {
      const row = B.el('div', 'row' + (f.size || f.look || f.new ? '' : ' dim')), name = B.el('span', '', f.path ? `${f.path}${f.own ? ' /' : ''}` : '/');
      name.title = f.own ? `${f.path || '/'}: its files, without its folders` : f.path;
      row.append(...COLUMNS.map(([key]) => B.el('span', 'number', key === 'size' ? (f.size ? B.size(f.size) : '') : f[key] ? B.count(f[key]) : '')), name);
      return row;
    }));
    if (r.more) table.append(B.el('div', 'row dim', `+ ${B.many(r.more, 'folder')}: in the file saved`));
    const counts = pairs(STATES.filter(([key]) => r.counts[key].files).map(([key, name, why]) => [name, `${B.count(r.counts[key].files)}${r.counts[key].size ? ` · ${B.size(r.counts[key].size)}` : ''}`, why]));
    if (!await B.dialog([B.el('h2', '', `Files of ${last(r.disk)} not in ${last(r.folder)}`), counts, table], [['Save', true], ['Close', null, 'chip strong']], 'listing wide')) return;
    const saved = await B.act('/api/listing/save', {});
    if (saved.ok) B.toast(`Saved: ${last(saved.written[0])}`, ['Open folder', reveal]);
  };
})();
