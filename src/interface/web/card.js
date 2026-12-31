/* A document chosen: its first page, what is known of it, every passage found, its places. B.card(host, {folder, star, starred, moved, close})
   show(d, query) draws at once what the list knows, then the rest when it comes; hide(). `close()` gives what closes it, or null. */
'use strict';
(function () {
  const B = window.BIB, MOST = 100;                        // passages written at once

  B.openHere = (d, page) => B.act('/api/open', {id: d.id, page: page || B.best(d)});
  // the document in the reader, at the page: a true link, which opens it in another tab with the middle button or Ctrl
  B.link = (cls, d, page, title) => {
    const a = B.el('a', cls);
    a.href = B.place({read: d.id, page}); a.target = '_blank'; a.rel = 'noopener'; a.title = title || `Open at page ${page}`;
    a.addEventListener('click', ev => { if (!B.aside(ev)) { ev.preventDefault(); B.read(d, page); } });
    return a;
  };

  B.card = (host, {folder, star, starred, moved, close}) => {
    let now = null, asked = 0, words = '';

    const facts = d => {
      const line = B.el('div', 'facts');
      const say = (text, cls = '', title = '') => { const s = B.el('span', cls, text); if (title) s.title = title; line.append(s); };
      say(B.kind(d.kind));
      if (d.pages) say(B.many(d.pages, 'page'));
      say(B.size(d.size), '', d.modified ? `Of ${d.modified}` : '');
      if (d.state !== 'ok') say(d.state === 'no_text' ? 'no text' : d.reason || 'unreadable', 'warn', d.state === 'no_text' ? 'A scan: found by its name only' : 'Its text could not be read');
      else if (d.reason === 'scan') say('scan', '', 'Its words were read on its pictures: some may be wrong');
      return line;
    };

    const passages = (d, whole) => {
      const box = B.el('div', 'passages');
      const write = from => {
        for (const p of d.passages.slice(from, from + MOST)) {
          const row = B.el('div', 'found'), a = B.link('passage', d, p.page);
          a.append(B.el('span', 'page', `p. ${B.count(p.page)}`), B.lit(B.el('span', 'text'), p.text, p.lit));
          row.append(a, B.button('sign away', `Page ${p.page} in the computer's viewer`, () => B.openHere(d, p.page), B.sign('outside', 16)));
          box.append(row);
        }
        const left = d.passages.length - from - MOST;
        if (left > 0) {
          const more = B.button('chip more', 'More pages', () => {
            const focused = more === document.activeElement;
            more.remove();
            write(from + MOST);
            if (focused) box.children[from + MOST].querySelector('a').focus();
          }, `+ ${B.many(left, 'page')}`);
          box.append(more);
        }
      };
      write(0);
      if (!d.passages.length) return [];
      const head = B.el('h3', '', whole ? B.many(d.passages.length, 'page') : 'Pages');
      head.title = 'Pages where the words are';
      return [head, box];
    };

    const places = d => {
      const box = B.el('div', 'places');
      for (const place of d.places) {
        const row = B.el('div', 'way');
        row.title = place.replace('//', '/');
        for (const path of B.steps(place)) row.append(B.button('', `Only ${path.replace('//', '/')}`, () => folder(path), B.folder(path.split('/').pop())), B.el('span', 'dim', '›'));
        row.append(B.el('span', 'file', place.split('/').pop()), B.button('sign pen', 'Rename this file', () => B.rename({id: d.id, place}, moved), B.sign('pen', 15)));
        box.append(row);
      }
      return [B.el('h3', '', d.places.length > 1 ? `${d.places.length} places` : 'Place'), box];
    };

    const same = d => {
      if (!d.same || !d.same.length) return [];
      const box = B.el('div', 'places');
      for (const other of d.same) {
        const row = B.el('div', 'same');
        row.title = other.path;
        row.append(B.link('', other, 1, `Open ${other.path}`), B.el('div', 'dim', [other.authors, other.venue, other.year].filter(Boolean).join(' · ')));
        row.firstChild.append(other.title);
        box.append(row);
      }
      return [B.el('h3', '', 'Perhaps the same'), box];
    };

    let written = null;                                    // the reference shown: the card, drawn again once it is all here, keeps it
    async function bibtex(button, complete) {
      const id = now.id, r = await (complete ? B.act('/api/crossref', {id}) : B.ask('/api/bibtex', {id}));
      if (!now || now.id !== id) return;
      if (!r.ok) { if (!complete) B.toast(r.message); return; }
      B.copy(r.text, button);
      const shown = B.el('div', 'reference'), old = host.querySelector('.reference');
      shown.append(B.el('pre', '', r.text.trim()), ...(r.notes.length ? [B.el('div', 'why', r.notes.join(' · '))] : []));
      if (r.crossref) { const ask = B.button('chip', 'Sends the DOI of this document to api.crossref.org, and nothing else', () => { ask.disabled = true; bibtex(ask, true).finally(() => { ask.disabled = false; }); }, 'Complete with Crossref'); shown.append(ask); }
      if (old) old.replaceWith(shown); else host.querySelector('.acts').after(shown);
      written = {id, node: shown};
    }

    function draw(d, whole) {
      const top = B.el('div', 'top'), about = B.el('div', 'about'), acts = B.el('div', 'acts'), first = B.link('first', d, 1, 'Open the first page');
      const title = B.lit(B.el('h2'), d.title, d.title_lit), by = B.el('div', 'by', d.authors || ''), where = B.el('div', 'dim', [d.venue, d.year].filter(Boolean).join(' · '));
      const said = (text, cls, about) => { const n = B.el('div', cls, text); n.title = `${about} written in the PDF`; return n; };
      const at = B.best(d), open = B.link('chip strong', d, at, `Open at page ${at} (Enter)`);
      first.append(picture(d));
      if (close()) about.append(B.button('sign close', 'Close (Esc)', close(), '×'));
      about.append(title, ...(d.own_title ? [said(d.own_title, 'dim', 'The title')] : []), by, ...(d.own_authors ? [said(d.own_authors, 'dim', 'The authors')] : []), where, facts(d));
      if (d.own_year) { const year = B.el('span', '', `${d.year ? ' · ' : ''}${d.own_year} in the PDF`); year.title = 'The year of its first page'; where.append(year); }
      if (d.doi) { const doi = B.button('doi', 'Copy the DOI', () => B.copy(d.doi, doi), d.doi); about.append(doi); }
      top.append(first, about);
      open.append('Open');
      const copy = B.button('chip', 'Copy the reference in BibTeX', () => bibtex(copy), B.sign('copy', 16), 'BibTeX'), on = starred(d.id);
      const mark = B.button('chip star' + (on ? ' on' : ''), on ? 'Take the star away' : 'Star', () => star(d.id, !starred(d.id)), on ? '★' : '☆');
      mark.setAttribute('aria-pressed', on);
      acts.append(open, B.button('chip', 'Open in the computer\'s viewer (Ctrl+Enter)', () => B.openHere(d), B.sign('outside', 16)),
        B.button('chip', 'Open folder', () => B.act('/api/reveal', {id: d.id}), B.sign('folder', 16)), copy, mark);
      if (d.state === 'no_text') acts.append(B.scan(d, () => more(++asked)));
      if (written && written.id !== d.id) written = null;
      host.replaceChildren(top, acts, ...(written ? [written.node] : []), ...same(d), ...passages(d, whole), ...places(d));
    }

    // the picture is asked once the choice rests: a key held down on the list asks for none
    let drawn = {id: null, node: null};
    const load = B.later(160, (id, box) => {
      if (!now || now.id !== id) return;
      const img = B.el('img');
      img.alt = ''; img.decoding = 'async';
      img.addEventListener('load', () => box.replaceChildren(img));
      img.src = `/thumb?id=${encodeURIComponent(id)}&page=1`;
    });
    function picture(d) {
      if (drawn.id === d.id) return drawn.node;
      const box = B.el('span', 'paper');
      box.append(B.sign(d.kind, 48));
      drawn = {id: d.id, node: box};
      if (d.state !== 'unreadable') load(d.id, box);
      return box;
    }

    const more = B.later(90, async mine => {
      if (mine !== asked) return;
      const r = await B.ask('/api/document', {id: now.id, q: words});
      if (mine !== asked || !r.ok) return;
      now = r.document;
      const at = host.scrollTop, focused = host.contains(document.activeElement) ? document.activeElement.title : null;
      draw(now, true);
      host.scrollTop = at;
      const b = focused && [...host.querySelectorAll('button, a')].find(k => k.title === focused);
      if (b) b.focus();
    });

    return {
      show(d, query) {
        if (now && now.id === d.id && words === query) return;
        now = d; words = query;
        host.hidden = false;
        host.scrollTop = 0;
        draw(d, false);
        more(++asked);
      },
      hide() { if (drawn.node && !drawn.node.querySelector('img')) drawn = {id: null, node: null};       // it did not have the time to come: asked again
        now = null; asked++; host.hidden = true; host.replaceChildren(); },
      stars() {
        if (!now) return;
        const focused = host.contains(document.activeElement);
        draw(now, true);
        if (focused) host.querySelector('.acts .star').focus();
      },
      shown: () => now,
      // by the keyboard: into its pages, or its first button; then from one to the next
      enter() { const first = host.querySelector('.passage') || host.querySelector('.strong'); if (first) first.focus(); return Boolean(first); },
      step(way) { const all = [...host.querySelectorAll('.passage, .more')], next = all[all.indexOf(document.activeElement) + way]; if (next) next.focus(); },
    };
  };
})();
