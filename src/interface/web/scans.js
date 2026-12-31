/* A scan read by the program named for it (../scanning.py): B.scan(d, done) is what the card shows of it, a button, then how far it is; done() once its words are in the index.
   Nothing is there when no program is, or when it is not here now. */
'use strict';
(function () {
  const B = window.BIB, EVERY = 2000;                      // ms between two looks at a scan being read
  let reader = null, scans = {}, shown = null, timer = null;

  const about = s => (s < 90 ? 'a minute' : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`);

  function draw() {
    if (!shown) return;
    const {d, node} = shown, now = scans[d.id], state = now && now.state, wanted = reader && reader.page_s && d.pages ? reader.page_s * d.pages : 0, name = reader ? reader.name : 'the reader';
    const press = B.button('chip', `Sends this PDF to ${name}, which reads its pages: its words are then found${reader && !reader.ready ? `. ${reader.why || 'Not free'} now: it waits for its turn` : ''}`, () => ask('/api/scan', d.id), 'Read', ...(wanted ? [B.el('span', 'n', about(wanted))] : []));
    const stop = () => B.button('chip', 'Stop', () => ask('/api/scan/stop', d.id), '×');
    if (state === 'works') {
      const bar = B.el('progress');
      if (wanted) { bar.max = wanted; bar.value = Math.min(now.seconds, 0.97 * wanted); }
      bar.title = `Read by ${name}`;
      node.replaceChildren(bar, B.el('span', 'dim', wanted ? `${about(Math.max(30, wanted - now.seconds))} left` : `${name} reads it`), stop());
    } else if (state === 'queued' || state === 'waits') node.replaceChildren(B.el('span', 'dim', `Waits for ${name}`), stop());
    else if (state === 'filed') node.replaceChildren(B.el('span', 'dim', 'Read'));
    else node.replaceChildren(...(reader ? [press] : []), ...(state === 'failed' ? [B.el('span', 'warn', `Not read: ${now.why}`)] : []));
  }

  function take(r) {
    if (!r.ok) return;
    if ('reader' in r) reader = r.reader;
    scans = r.scans;
    const done = shown && scans[shown.d.id] && scans[shown.d.id].state === 'done' ? shown.done : null;
    if (Object.values(scans).some(s => s.state === 'done')) B.follow();                                // the list, with what was read
    if (done) done(); else draw();
    clearTimeout(timer);
    if (Object.values(scans).some(s => s.state !== 'failed')) timer = setTimeout(async () => take(await B.api('/api/scans')), EVERY);
  }
  const ask = async (path, id) => take(await B.act(path, {id}));

  B.scan = (d, done) => {
    const fresh = !shown || shown.d.id !== d.id, node = B.el('span', 'scan');
    shown = {d, node, done};
    draw();
    if (fresh) B.ask('/api/scans', {look: 1}).then(take);
    return node;
  };
  B.scanReader = async () => { const r = await B.ask('/api/scans', {look: 1}); return r.ok ? r.reader : null; };
})();
