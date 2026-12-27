/* The side bar of the page.
   Copyright 2026 Louis Tomczyk. Licensed under the Apache License, Version 2.0 (see LICENSE). */
(function (root) {
  'use strict';

  var AUTHOR = 'ℓouis';
  var FOOT = [
    { id: 'report', icon: '✎', label: 'Report', title: 'Report a bug or suggestion' },
    { id: 'help', icon: '?', label: 'Help', title: 'Help' },
    { id: 'settings', icon: '⚙', label: 'Settings', title: 'Settings' }
  ];
  var LIMIT = 12, PAGE_LIMIT = 6;

  /** Lower case, no accents, single spaces: what the search compares. */
  function fold(text) {
    var s = String(text == null ? '' : text).toLowerCase();
    if (s.normalize) s = s.normalize('NFD').replace(/[̀-ͯ]/g, '');
    return s.replace(/\s+/g, ' ').trim();
  }

  /** How well an item answers the words: 0 = not at all. */
  function score(item, words, whole) {
    var label = fold(item.label), hay = label + ' ' + fold(item.detail) + ' ' + fold(item.keywords);
    for (var i = 0; i < words.length; i++) if (hay.indexOf(words[i]) < 0) return 0;
    if (label === whole) return 4;
    if (label.indexOf(whole) === 0) return 3;
    if (label.indexOf(whole) >= 0) return 2;
    return 1;
  }

  /** Rank items (already of one kind) for a query; at most `limit`. */
  function rank(items, query, limit) {
    var whole = fold(query), words = whole.split(' ').filter(Boolean);
    if (!words.length) return [];
    var out = [];
    items.forEach(function (item, n) {
      var s = score(item, words, whole);
      if (s) out.push({ item: item, s: s, n: n });
    });
    out.sort(function (a, b) { return b.s - a.s || a.n - b.n; });
    return out.slice(0, limit).map(function (x) { return x.item; });
  }

  /** The words of the page: one hit per element whose own text holds the query. */
  function findInPage(rootNode, query, skip, limit) {
    var skips = [].concat(skip || []);
    var want = fold(query), hits = [], seen = [];
    if (!rootNode || want.length < 2) return hits;
    (function walk(node) {
      if (hits.length >= limit || !node) return;
      if (skips.indexOf(node) >= 0) return;
      if (node.nodeType === 1) {
        var tag = String(node.tagName || '').toLowerCase();
        if (tag === 'script' || tag === 'style' || tag === 'template' || tag === 'noscript') return;
        if (node.hidden || (node.getAttribute && node.getAttribute('aria-hidden') === 'true')) return;
      }
      if (node.nodeType === 3) {
        var text = String(node.nodeValue || ''), at = fold(text).indexOf(want);
        var parent = node.parentNode;
        if (at >= 0 && parent && seen.indexOf(parent) < 0) {
          seen.push(parent);
          var clean = text.replace(/\s+/g, ' ').trim();
          var cut = fold(clean).indexOf(want);
          var from = Math.max(0, cut - 30);
          var snippet = (from ? '…' : '') + clean.slice(from, cut + want.length + 60) +
                        (cut + want.length + 60 < clean.length ? '…' : '');
          hits.push({ label: snippet, detail: 'In this page', element: parent });
        }
        return;
      }
      var kids = node.childNodes || node.children || [];
      for (var i = 0; i < kids.length && hits.length < limit; i++) walk(kids[i]);
    })(rootNode);
    return hits;
  }

  function mount(options) {
    var o = options || {};
    var doc = o.document || root.document;
    var key = String(o.key || 'suite') + '.suite-side';
    var storage = null;
    try { storage = o.storage || root.localStorage; } catch (e) { storage = null; }
    // the bar's own words, in another language when the host gives them (words: { Report: 'Signaler', ... })
    var words = o.words || {};
    function w(text) { return Object.prototype.hasOwnProperty.call(words, text) ? String(words[text]) : text; }

    function el(tag, cls, text) {
      var n = doc.createElement(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    }

    // ── the bar ──────────────────────────────────────────────────────────────
    var side = o.element || el('nav');
    side.className = ((side.className || '') + ' suite-side').trim();
    if (!side.getAttribute('aria-label')) side.setAttribute('aria-label', String(o.name || 'Application'));
    while (side.firstChild) side.removeChild(side.firstChild);

    var top = el('div', 'suite-top');
    var brand = el('div', 'suite-brand');
    var name = el('span', 'suite-name', o.name || '');
    var version = el('span', 'suite-version');
    var author = el('span', 'suite-author', o.author || AUTHOR);
    brand.appendChild(name); brand.appendChild(version); brand.appendChild(author);
    var foldButton = el('button', 'suite-fold', '‹');
    foldButton.type = 'button';
    top.appendChild(brand); top.appendChild(foldButton);

    var find = el('button', 'suite-find', '🔍');
    find.type = 'button';
    find.title = w('Search (unfolds the bar)');
    find.setAttribute('aria-label', w('Search'));

    var form = el('form', 'suite-search');
    form.setAttribute('role', 'search');
    form.setAttribute('autocomplete', 'off');
    var input = el('input', 'suite-q');
    input.type = 'search';
    input.setAttribute('maxlength', '200');
    input.setAttribute('spellcheck', 'false');
    input.setAttribute('placeholder', o.placeholder || w('Search…'));
    input.setAttribute('aria-label', w('Search') + ' ' + (o.name || ''));
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    form.appendChild(input);

    var body = el('div', 'suite-body');
    var foot = el('div', 'suite-foot');
    var footEntries = {};
    var ticket = null, ticketWatch = null;     // the ticket template's handle (linkTicket)
    FOOT.forEach(function (f) {
      var action = o[f.id];
      // Report: the host's function, or the ticket template's own button (ticket: handle, or report: 'ticket'
      // and linkTicket(handle) once the template is mounted): one click opens its Report window
      if (f.id === 'report' && typeof action !== 'function' && (o.ticket || action === 'ticket')) {
        action = function () { if (ticket && ticket.button) ticket.button.click(); };
      }
      if (typeof action !== 'function') {
        if (root.console && root.console.warn) root.console.warn('SuiteShell: no ' + f.id + ' given; the charter wants it');
        return;
      }
      var b = entryButton({ icon: f.icon, label: w(f.label), title: (o.titles && o.titles[f.id]) || w(f.title) });
      b.setAttribute('data-suite', f.id);
      var dot = el('span', 'suite-dot'); dot.hidden = true;
      if (f.id === 'report') dot.title = w('A draft is waiting');
      b.appendChild(dot);
      if (f.id === 'report') { var badge = el('span', 'suite-badge'); badge.hidden = true; b.appendChild(badge); }
      b.addEventListener('click', function () { action(); });
      foot.appendChild(b);
      footEntries[f.id] = b;
    });

    // the host's own ids, kept by its tests and its other scripts (ids: { q: 'side-q', settings: ... })
    var ids = o.ids || {};
    [['brand', brand], ['name', name], ['version', version], ['author', author], ['fold', foldButton],
     ['find', find], ['search', form], ['q', input], ['body', body], ['foot', foot],
     ['report', footEntries.report], ['help', footEntries.help], ['settings', footEntries.settings]
    ].forEach(function (pair) { if (ids[pair[0]] && pair[1]) pair[1].id = String(ids[pair[0]]); });

    side.appendChild(top); side.appendChild(find); side.appendChild(form);
    side.appendChild(body); side.appendChild(foot);
    if (!o.element) {
      var parent = o.parent || doc.body;
      if (parent.firstChild) parent.insertBefore(side, parent.firstChild); else parent.appendChild(side);
    }

    function entryButton(item) {
      var b = el('button', 'suite-entry');
      b.type = 'button';
      var icon = el('span', 'suite-icon');
      icon.setAttribute('aria-hidden', 'true');
      if (item.img) {
        var img = el('img'); img.setAttribute('src', item.img); img.setAttribute('alt', ''); icon.appendChild(img);
      } else if (item.icon) {
        icon.textContent = item.icon;
      } else {
        icon.className += ' suite-letter';
        icon.textContent = item.letter || String(item.label || '?').charAt(0).toUpperCase();
      }
      var label = el('span', 'suite-label', item.label || '');
      if (item.sub) label.appendChild(el('span', 'suite-sub', item.sub));
      b.appendChild(icon); b.appendChild(label);
      b.title = item.title || item.label || '';
      b.setAttribute('aria-label', item.label || '');
      return b;
    }

    // ── the host's entries ───────────────────────────────────────────────────
    var navItems = [], navButtons = {};
    function setNav(items) {
      navItems = (items || []).slice();
      navButtons = {};
      while (body.firstChild) body.removeChild(body.firstChild);
      var group = null;
      navItems.forEach(function (item) {
        if (item.group && item.group !== group) {
          group = item.group;
          body.appendChild(el('div', 'suite-group', group));
        }
        var b = entryButton(item);
        if (item.domId) b.id = String(item.domId);
        if (item.id != null) { b.setAttribute('data-suite-id', String(item.id)); navButtons[item.id] = b; }
        b.addEventListener('click', function () { if (item.onSelect) item.onSelect(item); });
        body.appendChild(b);
      });
    }
    function active(id) {
      Object.keys(navButtons).forEach(function (k) {
        var on = String(k) === String(id);
        navButtons[k].classList.toggle('suite-active', on);
        if (on) navButtons[k].setAttribute('aria-current', 'page'); else navButtons[k].removeAttribute('aria-current');
      });
    }
    if (o.nav) setNav(o.nav);

    // ── the version, the badge, the draft, the theme ──────────────────────────
    function setVersion(v) {
      var s = String(v == null ? '' : v).trim();
      version.textContent = s ? (/^v/i.test(s) ? s : 'v' + s) : '';
      version.hidden = !s;
    }
    setVersion(o.version);
    function reportTitle() {
      var b = footEntries.report;
      if (!b) return;
      var badge = b.querySelector('.suite-badge'), dot = b.querySelector('.suite-dot');
      var parts = [];
      if (!badge.hidden) parts.push(badge.textContent + ' ' + w('open'));
      if (!dot.hidden) parts.push(w('draft waiting'));
      b.title = w('Report a bug or suggestion') + (parts.length ? ' · ' + parts.join(', ') : '');
      b.setAttribute('aria-label', w('Report') + (parts.length ? ': ' + parts.join(', ') : ''));
    }
    function setBadge(n) {
      var b = footEntries.report;
      if (!b) return;
      var badge = b.querySelector('.suite-badge'), count = Number(n) || 0;
      badge.textContent = count ? String(count) : '';
      badge.hidden = !count;
      reportTitle();
    }
    function setDraft(waiting) {
      var b = footEntries.report;
      if (!b) return;
      b.querySelector('.suite-dot').hidden = !waiting;
      reportTitle();
    }
    /** A dot on Help or Settings (tone: "warn", the default, or "bad"), and the entry's title. */
    function mark(id, on, opts) {
      var b = footEntries[id];
      if (!b || id === "report") return;
      var d = b.querySelector(".suite-dot");
      d.hidden = !on;
      d.className = "suite-dot" + (opts && opts.tone === "bad" ? " suite-bad" : "");
      if (opts && opts.title != null) b.title = String(opts.title);
    }
    function setTitle(id, text) { var b = footEntries[id]; if (b && id !== "report") b.title = String(text); }
    /** The ticket template's handle (TicketReport.mount): its button hidden, the bar's Report entry clicks it, and
        its count of open tickets and its draft dot are the entry's badge and dot, kept in step. */
    function linkTicket(handle) {
      if (ticketWatch && ticketWatch.disconnect) ticketWatch.disconnect();
      ticket = handle || null;
      if (!ticket || !ticket.button) return;
      var tb = ticket.button;
      tb.hidden = true;
      if (tb.style) tb.style.display = 'none';   // report.css's display: inline-flex beats [hidden]
      function copy() {
        var c = tb.querySelector('.tr-count'), d = tb.querySelector('.tr-dot');
        setBadge(c && !c.hidden ? Number(String(c.textContent).replace(/\D+/g, '')) || 0 : 0);
        setDraft(!!(d && !d.hidden));
      }
      copy();
      var MO = root.MutationObserver;
      if (MO) {
        ticketWatch = new MO(copy);
        ticketWatch.observe(tb, { subtree: true, childList: true, characterData: true, attributes: true,
                                  attributeFilter: ['hidden'] });
      }
      return copy;
    }
    function setTheme(theme) {
      if (theme === 'light' || theme === 'dark') side.setAttribute('data-suite-theme', theme);
      else side.removeAttribute('data-suite-theme');
    }

    // the list of what the search found (made before the fold, which closes it)
    var list = el('ul', 'suite-results');
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', w('Search results'));
    list.hidden = true;
    (doc.body || side).appendChild(list);

    // ── folding ──────────────────────────────────────────────────────────────
    function isFolded() { return side.getAttribute('data-suite-side') === 'folded'; }
    function setFolded(folded, keep) {
      if (folded) side.setAttribute('data-suite-side', 'folded'); else side.removeAttribute('data-suite-side');
      if (doc.documentElement && doc.documentElement.setAttribute) {
        if (folded) doc.documentElement.setAttribute('data-suite-side', 'folded');
        else if (doc.documentElement.removeAttribute) doc.documentElement.removeAttribute('data-suite-side');
      }
      foldButton.textContent = folded ? '›' : '‹';
      foldButton.setAttribute('aria-expanded', String(!folded));
      foldButton.title = folded ? w('Unfold the bar') : w('Fold the bar');
      foldButton.setAttribute('aria-label', foldButton.title);
      if (folded) closeResults();
      if (keep && storage) { try { storage.setItem(key, folded ? 'folded' : 'open'); } catch (e) { /* this visit only */ } }
      if (keep && o.onFold) o.onFold(folded);
    }
    var kept = null;
    try { kept = storage ? storage.getItem(key) : null; } catch (e) { kept = null; }
    setFolded(kept === 'folded', false);
    foldButton.addEventListener('click', function () { setFolded(!isFolded(), true); });
    find.addEventListener('click', function () { setFolded(false, true); input.focus(); });

    // ── the search ───────────────────────────────────────────────────────────
    var shown = [], chosen = -1;

    function footItems() {
      var items = [];
      FOOT.forEach(function (f) {
        if (!footEntries[f.id]) return;
        items.push({ label: w(f.label), detail: f.id === 'report' ? w('Report a bug or suggestion') + ' · ' + w('Tickets & changelog') : w(f.title),
                     keywords: f.id === 'report' ? 'ticket tickets bug suggestion changelog' : '',
                     run: function () { o[f.id](); } });
      });
      return items;
    }
    function results(query) {
      var q = String(query || '');
      if (!fold(q)) return [];
      var nav = rank(navItems.concat(o.entries || []).filter(function (i) { return i.onSelect; }).map(function (i) {
        return { label: i.label, detail: i.group ? w('Go to') + ' · ' + i.group : w('Go to'), keywords: i.keywords,
                 run: function () { i.onSelect(i); } };
      }), q, LIMIT);
      var actions = rank(footItems().concat(o.topics || []), q, LIMIT);
      var own = [];
      (o.providers || []).forEach(function (p) {
        try { own = own.concat(p(q, fold(q)) || []); } catch (e) { /* a provider that fails gives nothing */ }
      });
      var all = nav.concat(actions, own);
      var room = Math.max(0, LIMIT - all.length);
      if (room) {
        var where = o.findIn ? o.findIn() : doc.body;
        all = all.concat(findInPage(where, q, [side, list], Math.min(room, PAGE_LIMIT)).map(function (h) {
          return { label: h.label, detail: w(h.detail), element: h.element, run: function () { goTo(h.element); } };
        }));
      }
      return all.slice(0, LIMIT);
    }
    var foundTimer = null, foundElement = null;
    function goTo(element) {
      if (!element) return;
      if (element.scrollIntoView) element.scrollIntoView({ block: 'center' });
      if (foundElement && foundElement.classList) foundElement.classList.remove('suite-found');
      foundElement = element;
      if (element.classList) element.classList.add('suite-found');
      if (foundTimer) root.clearTimeout(foundTimer);
      foundTimer = root.setTimeout(function () {
        if (foundElement && foundElement.classList) foundElement.classList.remove('suite-found');
        foundElement = null;
      }, 1600);
    }
    function place() {
      if (!input.getBoundingClientRect) return;
      var r = input.getBoundingClientRect();
      list.style.left = Math.round(r.left) + 'px';
      list.style.top = Math.round(r.bottom + 4) + 'px';
      list.style.width = Math.round(Math.max(r.width, 320)) + 'px';
    }
    function draw() {
      while (list.firstChild) list.removeChild(list.firstChild);
      if (!shown.length) {
        list.appendChild(el('li', 'suite-none', w('Nothing found')));
      }
      shown.forEach(function (item, n) {
        var li = el('li', 'suite-hit');
        li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', String(n === chosen));
        li.appendChild(el('span', 'suite-hit-label', item.label));
        if (item.detail) li.appendChild(el('span', 'suite-hit-detail', item.detail));
        li.addEventListener('mousedown', function (e) { e.preventDefault(); });
        li.addEventListener('click', function () { runItem(n); });
        list.appendChild(li);
      });
    }
    function openResults(query) {
      shown = results(query);
      chosen = shown.length && !o.onSearch ? 0 : -1;   // with onSearch, Enter searches until ↓ ↑ choose
      if (!fold(query)) { closeResults(); return; }
      draw(); place();
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    }
    function closeResults() {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
    }
    function runItem(n) {
      var item = shown[n];
      closeResults();
      if (item && item.run) item.run(item);
    }
    input.addEventListener('input', function () {
      if (o.onInput) o.onInput(input.value);
      openResults(input.value);
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (list.hidden) { openResults(input.value); }
        else if (shown.length) {
          chosen = chosen < 0 ? (e.key === 'ArrowDown' ? 0 : shown.length - 1)
                              : (chosen + (e.key === 'ArrowDown' ? 1 : -1) + shown.length) % shown.length;
          draw();
        }
        e.preventDefault();
      } else if (e.key === 'Escape') {
        if (!list.hidden) closeResults();
        else { input.value = ''; if (o.onInput) o.onInput(''); }
        e.preventDefault();
      }
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!list.hidden && chosen >= 0) { runItem(chosen); return; }
      if (o.onSearch && o.onSearch(input.value)) { closeResults(); return; }
      openResults(input.value);
    });
    input.addEventListener('blur', function () { root.setTimeout(closeResults, 150); });
    if (root.addEventListener) root.addEventListener('resize', function () { if (!list.hidden) place(); });

    if (o.ticket) linkTicket(o.ticket);

    return {
      element: side, body: body, input: input, list: list,
      nav: setNav, active: active, setVersion: setVersion, setBadge: setBadge, setDraft: setDraft,
      setTheme: setTheme, fold: function (folded) { setFolded(!!folded, true); }, folded: isFolded,
      results: results, search: function (q) { input.value = String(q || ''); openResults(input.value); },
      mark: mark, setTitle: setTitle, linkTicket: linkTicket,
      close: closeResults, entry: function (id) { return footEntries[id] || navButtons[id] || null; }
    };
  }

  root.SuiteShell = { version: '1.3', mount: mount, fold: fold, rank: rank, findInPage: findInPage };
})(typeof window !== 'undefined' ? window : this);
