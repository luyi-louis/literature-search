/* A folder of this computer, chosen: a browser gives no path, so the page walks through the folders itself.
   B.choose(title, from) → the path, or null. */
'use strict';
(function () {
  const B = window.BIB;

  B.choose = async (title, from = '') => {
    const places = B.el('div', 'group'), line = B.el('div', 'choose'), path = B.el('input'), why = B.el('div', 'why'), list = B.el('div', 'folders'), holds = B.el('div', 'dim');
    let now = null;
    async function go(to) {
      const r = await B.ask('/api/folders', {path: to});
      why.textContent = r.ok ? '' : r.message;
      if (!r.ok) return false;
      const inside = list.contains(document.activeElement);
      now = r;
      path.value = r.path;
      up.disabled = !r.parent;
      places.replaceChildren(...r.places.map(p => B.button('chip' + (p.path === r.path ? ' on' : ''), p.path, () => go(p.path), p.name)));
      const join = name => (/[\\/]$/.test(r.path) ? r.path : r.path + (r.path.includes('\\') ? '\\' : '/')) + name;
      list.replaceChildren(...r.folders.map(name => B.button('', name, ev => { if (ev.detail < 2) go(join(name)); }, B.sign('folder', 18), B.el('span', '', name))));
      list.scrollTop = 0;
      holds.textContent = `${B.many(r.pdfs, 'PDF')} · ${B.many(r.folders.length, 'folder')}`;
      if (inside) (list.firstChild || up).focus();
      return true;
    }
    const up = B.button('chip', 'The folder above', () => { if (now && now.parent) go(now.parent); }, B.sign('up', 16));
    path.spellcheck = false; path.setAttribute('aria-label', 'Path of the folder');
    path.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); go(path.value); } });
    line.append(up, path);
    if (!await go(from) && from) await go('');
    const chosen = await B.dialog([B.el('h2', '', title), places, line, why, list, holds], [['Choose this folder', true, 'chip strong'], ['Cancel', null]], 'chooser');
    return chosen ? path.value.trim() || null : null;
  };
})();
