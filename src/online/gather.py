"""One question to several services at once: their answers made one list, each paper once, the best first; and its PDF fetched into a folder.

    online = Online(held)
    online.ask('raman gain', ['arxiv', 'hal'])      sends it, at once
    online.told('raman gain', ['arxiv', 'hal'], seen=0, wait=10)      what has come so far, as soon as something new has

What was answered is kept in memory only, until the program ends or a dozen other questions came. held(doi, title, year): the identifier of the same document in the
library, or None.
"""
from collections import OrderedDict
import hashlib
import math
import os
from pathlib import Path
import re
import secrets
import threading
import time
import traceback

from library import bibtex, venues
from library.letters import folded, indexed

from . import net
from .sources import EACH, SOURCES, Question, of_arxiv

KEPT = 12                                   # questions
DEEPEST = 10                                # times « more » of one question
DEPTH = 8                                   # of a rank: the first of a service is worth little more than its fifth
WEIGHT = {'openalex': 1.4, 'crossref': 1.0, 'arxiv': 1.0, 'hal': 0.7, 'theses': 0.7, 'doaj': 0.7}           # of the order each service gives
LOOSE = {'crossref', 'theses'}              # they answer papers that hold one of the words: half of them at least are wanted here


class Refused(Exception):
    """What cannot be done as asked, in one sentence for the page."""


def flat(title):
    """What is compared of a title: small letters and digits. Too short to tell a paper from another: nothing."""
    return bibtex.flat(title or '')


def _family(name):
    return folded(bibtex.people(name)[0].partition(',')[0]) if name and bibtex.people(name) else ''


class _Search:
    """One question, what each service answered, and the lists made of it: one for each choice of services."""

    def __init__(self, text):
        self.question, self.version, self.new = Question(text), 0, threading.Condition()
        self.state, self.answers, self.lists = {}, {}, {}

    def add(self, name):
        self.state[name] = {'state': 'waiting', 'count': 0, 'total': None, 'why': None, 'more': True, 'first': 0}
        self.answers[name] = []

    def busy(self, names):
        return any(self.state[name]['state'] == 'waiting' for name in names)


class Online:
    def __init__(self, held=lambda doi, title, year: None, holds=lambda ident: False):
        self.held, self.holds, self.lock, self.searches, self.papers, self.fetches, self.threads = held, holds, threading.RLock(), OrderedDict(), {}, {}, []

    # ------------------------------------------------------------ the question

    def ask(self, text, names, more=False):
        """Sends the question to those of these services that were not asked it, or did not answer; more: the next papers of those that have some."""
        names = [name for name in names if name in SOURCES]
        key = ' '.join(text.split())
        if not names:
            raise Refused('No service is chosen')
        with self.lock:
            search = self.searches.get(key)
            if search is None:
                search = _Search(text)
                if not search.question:
                    raise Refused('Which words?')
                self.searches[key] = search
                while len(self.searches) > KEPT:
                    self.searches.popitem(last=False)
            self.searches.move_to_end(key)
        with search.new:                    # after the other lock, never inside it: told() takes them in the other order
            wanted = [n for n in names if n not in search.state or search.state[n]['state'] == 'failed' or more and search.state[n]['state'] == 'answered' and search.state[n]['more']]
            for name in wanted:
                if name not in search.state:
                    search.add(name)
                search.state[name]['state'] = 'waiting'
        for name in wanted:
            threading.Thread(target=self._one, args=(search, name), name=f'ask {name}', daemon=True).start()

    def _one(self, search, name):
        state, works, why = search.state[name], None, None
        try:
            total, works = SOURCES[name].ask(search.question, state['first'])
        except net.Failed as error:
            why = str(error)
        except Exception as error:          # one service does not stop the others
            traceback.print_exc()
            why = f'an error of the program ({type(error).__name__})'
        with search.new:
            if works is None:
                state.update(state='failed', why=why)
            else:
                search.answers[name] += works
                first = state['first'] + EACH
                state.update(state='answered', why=None, count=len(search.answers[name]), total=total, first=first, more=first < total and first < EACH * DEEPEST)
            search.version += 1
            search.lists.clear()
            search.new.notify_all()

    def told(self, text, names, seen=0, wait=0.0):
        """What has come, once there is more than what was `seen`, or after `wait` seconds; None when this was not asked."""
        with self.lock:
            search = self.searches.get(' '.join(text.split()))
        if search is None:
            return None
        with search.new:
            names = [name for name in SOURCES if name in names and name in search.state]
            if not names:
                return None
            search.new.wait_for(lambda: search.version > seen or not search.busy(names), wait)
            papers = search.lists.get(tuple(names))
            if papers is None:
                papers = search.lists[tuple(names)] = self._made(search, names)
            sources = {name: {k: search.state[name][k] for k in ('state', 'count', 'total', 'why', 'more')} for name in names}
            version, busy = search.version, search.busy(names)
        with self.lock:                     # another list, with fewer services, may have told less of the same papers
            self.papers.update((p['id'], p) for p in papers)
        return {'version': version, 'busy': busy, 'sources': sources, 'papers': [self.shown(p) for p in papers]}

    # ------------------------------------------------------------ one list

    def _made(self, search, names):
        papers, by = [], {}
        for name in names:
            for rank, work in enumerate(search.answers[name]):
                marks = self._marks(work)
                paper = next((by[m] for m in marks if m in by and _same(by[m], work, m)), None)
                if paper is None:
                    paper = {'work': None, 'ranks': {}, 'all': []}
                    papers.append(paper)
                paper['all'].append((name, work))
                paper['ranks'].setdefault(name, rank)
                for mark in marks:
                    by.setdefault(mark, paper)
        out, taken = [], set()
        for paper in papers:
            paper.update(_joined(paper['all']))
            told, holds = _judged(search.question, paper)
            if holds and (told >= 0.5 or not set(paper['ranks']) <= LOOSE):
                given = {name: WEIGHT[name] / (DEPTH + rank) for name, rank in paper['ranks'].items()}
                if 'hal' in given and 'theses' in given:            # one deposit, told twice
                    given['theses'] = 0
                paper['score'] = sum(given.values()) * (0.25 + told ** 2) * (1 + 0.15 * math.log10(1 + (paper['cited'] or 0)))
                out.append(self._known(paper, taken))
        return sorted(out, key=lambda p: -p['score'])

    @staticmethod
    def _marks(work):
        title = flat(work.title)
        return [m for m in (work.arxiv and f'arxiv {work.arxiv}', work.doi and not of_arxiv(work.doi) and f'doi {work.doi.lower()}', title and f'title {title}') if m]

    def _known(self, paper, taken):
        """The same paper keeps its identifier from one answer to the next, whatever was joined to it since. taken: those of the list; a conference paper and the article
        made of it have one title, and are two."""
        marks = sorted({m: None for _, work in paper['all'] for m in self._marks(work)}, key=lambda m: m.startswith('title '))

        def other(ident):
            was = self.papers.get(ident)
            return ident in taken or bool(was) and (_two(was['doi'], paper['doi']) or bool(was['year'] and paper['year'] and abs(was['year'] - paper['year']) > 2))
        with self.lock:
            ident = next((self.papers[m] for m in marks if m in self.papers and not other(self.papers[m])), None)
            if ident is None:
                made = (hashlib.sha256(m.encode()).hexdigest()[:12] for m in (*marks, repr(paper['all'][0]), *map(str, range(len(taken) + 1))))
                ident = next(i for i in made if not other(i))
            for mark in marks:
                self.papers.setdefault(mark, ident)
            self.papers[ident] = paper
        taken.add(ident)
        paper['id'] = ident
        return paper

    def paper(self, ident):
        with self.lock:
            found = self.papers.get(ident) if isinstance(ident, str) and re.fullmatch(r'[0-9a-f]{12}', ident) else None
        if found is None:
            raise Refused('This paper is no longer in the list: search again')
        return found

    def shown(self, paper):
        fetch, held = self.fetches.get(paper['id']), self.held(paper['doi'], paper['title'], paper['year'])
        if fetch and fetch['state'] == 'here' and not held and not os.path.isfile(fetch['path']):
            fetch = None                        # fetched, then taken away: it may be fetched again
        if not held and fetch and fetch['document'] and self.holds(fetch['document']):
            held = fetch['document']            # the file says another title than the services do
        return {**{k: paper[k] for k in ('id', 'title', 'authors', 'year', 'venue', 'kind', 'doi', 'arxiv', 'abstract', 'cited')}, 'pdf': bool(paper['pdfs']), 'page': self.page(paper),
                'sources': list(paper['ranks']), 'held': held, 'fetch': fetch and {k: v for k, v in fetch.items() if k != 'stop'}}

    @staticmethod
    def page(paper):
        """Where a person reads about it: the publisher's page by its DOI, else the page of the service."""
        return f'https://doi.org/{paper["doi"]}' if paper['doi'] else paper['page']

    def reference(self, paper, registered=None):
        """The BibTeX entry in the one form, and what is to be looked at. registered: what Crossref gives for its DOI."""
        if registered:
            kind, f = registered
        else:
            holder = {'thesis': 'school', 'book': 'publisher'}.get(paper['kind'], 'journal')
            kind = {'thesis': 'phdthesis', 'book': 'book'}.get(paper['kind'], 'article')
            f = {'author': ' and '.join(paper['authors']), 'title': paper['title'], 'year': str(paper['year'] or ''), holder: paper['venue'] or '', 'doi': paper['doi'] or ''}
            if paper['arxiv'] and (paper['venue'] or 'arXiv') == 'arXiv':
                f.update(journal='arXiv', eprint=paper['arxiv'], doi='')
            elif not paper['doi']:
                f['url'] = paper['page'] or ''
        (kind, _, f), notes = bibtex.standard((kind, '', {k: v for k, v in f.items() if v}))
        return (kind, bibtex.key(f), f), notes

    # ------------------------------------------------------------ the PDF

    def fetch(self, ident, folder, done=lambda path, sha: None):
        """The PDF of this paper into the folder, in a thread; told() says how far. done: called with the file and its SHA-256."""
        paper = self.paper(ident)
        if not paper['pdfs']:
            raise Refused('No free PDF is known')
        with self.lock:
            now = self.fetches.get(ident)
            if now and now['state'] == 'coming':
                return
            self.fetches[ident] = now = {'state': 'coming', 'done': 0, 'total': None, 'why': None, 'document': None, 'path': None, 'stop': threading.Event()}
            thread = threading.Thread(target=self._fetch, args=(paper, Path(folder), now, done), name='fetch', daemon=True)
            self.threads = [t for t in self.threads if t.is_alive()] + [thread]
            thread.start()

    def _fetch(self, paper, folder, now, done):
        beside, why, new = folder / f'.{secrets.token_hex(6)}.part', None, not folder.exists()

        def told(n, total):
            now.update(done=n, total=total)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _swept(folder)
            for url in paper['pdfs'][:4]:
                try:
                    with open(beside, 'wb') as file:
                        sha = net.pdf(url, file, told, now['stop'].is_set)
                        file.flush()
                        os.fsync(file.fileno())
                    path = put(beside, folder, file_name(paper))
                    now.update(path=str(path), document=sha.hex()[:12])
                    done(path, sha)
                    now['state'] = 'here'
                    return
                except net.Failed as error:
                    why = why or str(error)
            now.update(state='failed', why=why)
        except net.Cancelled:
            now.update(state='failed', why='stopped')
        except OSError as error:
            now.update(state='failed', why=f'{folder}: {error.strerror}')
        except Exception as error:
            traceback.print_exc()
            now.update(state='failed', why=f'an error of the program ({type(error).__name__})')
        finally:
            try:
                beside.unlink(missing_ok=True)
                if new and now['state'] == 'failed':
                    folder.rmdir()              # made for nothing
            except OSError:
                pass

    def coming(self):
        return {ident: {k: v for k, v in f.items() if k != 'stop'} for ident, f in list(self.fetches.items())}

    def stop(self, ident=None, seconds=0):
        """This fetch, or all of them; their files half come are taken away, for which they are given so many seconds."""
        for one, fetch in list(self.fetches.items()):
            if ident in (None, one):
                fetch['stop'].set()
        end = time.monotonic() + seconds
        for thread in self.threads if seconds else ():
            thread.join(max(0, end - time.monotonic()))


def _two(one, other):
    """Two DOIs of publishers: two papers."""
    return bool(one and other and one.lower() != other.lower() and not of_arxiv(one) and not of_arxiv(other))


def _same(paper, work, mark):
    """One title is not enough: « Raman amplifiers » was written ten times. The years must be near, and the first author the same when both are told."""
    if not mark.startswith('title '):
        return True
    for _, other in paper['all']:
        if _two(work.doi, other.doi):
            return False
    other = paper['all'][0][1]
    near = not work.year or not other.year or abs(work.year - other.year) <= 2
    one, two = _family(work.authors[0]) if work.authors else '', _family(other.authors[0]) if other.authors else ''
    return near and (not one or not two or one == two or one in two or two in one or bool({_family(a) for a in work.authors} & {_family(a) for a in other.authors}))


FIRST = {name: n for n, name in enumerate(('crossref', 'openalex', 'doaj', 'hal', 'theses', 'arxiv'))}      # who is believed for the venue and the year
FREE = {name: n for n, name in enumerate(('arxiv', 'hal', 'doaj', 'crossref', 'openalex'))}                 # whose PDF comes without a fence


def _joined(told):
    """What the services say of one paper, made one: the published version before the preprint."""
    works = [w for name, w in sorted(told, key=lambda t: (FIRST[t[0]], t[1].venue in ('arXiv', 'HAL', None)))]
    published = [w for w in works if w.venue and not re.search(r'arxiv|^hal\b|cornell university', w.venue, re.I)] or works
    dois = [w.doi for w in published + works if w.doi]
    names = [w.authors for w in published + works if w.authors]
    pdfs = [u for name, w in sorted(told, key=lambda t: FREE.get(t[0], 9)) for u in w.pdfs]
    return {'title': published[0].title, 'authors': max(names, key=len, default=[]) if names else [], 'year': next((w.year for w in published if w.year), None) or next((w.year for w in works if w.year), None),
            'venue': next((w.venue for w in published if w.venue), None), 'kind': next((w.kind for w in works if w.kind != 'other'), 'other'), 'doi': next((d for d in dois if not of_arxiv(d)), dois[0] if dois else None),
            'arxiv': next((w.arxiv for w in works if w.arxiv), None), 'page': next((w.page for w in works if w.page), None), 'pdfs': list(dict.fromkeys(pdfs)), 'abstract': max((w.abstract for w in works), key=len),
            'cited': max((w.cited for w in works if w.cited is not None), default=None)}


def _judged(question, paper):
    """(how much of the question its card holds, 0 to 1; whether it is wanted at all): what a service cannot be asked is looked at here."""
    if question.doi or question.arxiv:
        return 1, not question.doi or (paper['doi'] or '').lower() == question.doi.lower()
    card = {'title': folded(indexed(paper['title'])), 'authors': folded(indexed(' ; '.join(paper['authors']))), 'venue': folded(indexed(paper['venue'] or '')), 'abstract': folded(indexed(paper['abstract']))}
    venue, worth = venues.find(paper['venue']), []
    for clause in question.clauses:
        places = clause.finder()
        if clause.unwanted:
            if any(places(card[c]) for c in ((clause.column,) if clause.column else ('title', 'abstract'))):
                return 0, False
        elif clause.column == 'venue':
            named = venues.find(' '.join(clause.words))
            if card['venue'] and not places(card['venue']) and not (named and venue == named):
                return 0, False
        elif clause.column:
            if card[clause.column] and not places(card[clause.column]):
                return 0, False
        else:
            worth.append(1 if places(card['title']) else 0.6 if places(card['abstract']) or places(card['authors']) or places(card['venue']) else 0)
    for first, last in question.years:
        if paper['year'] and not (first or 0) <= paper['year'] <= (last or 9999):
            return 0, False
    for first, last in question.not_years:
        if paper['year'] and (first or 0) <= paper['year'] <= (last or 9999):
            return 0, False
    return sum(worth) / len(worth) if worth else 1, True


# ---------------------------------------------------------------- the name of the file

FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')


def _short(venue):
    """JLT for the Journal of Lightwave Technology; what is not in the table stays, forty characters at most."""
    known = venues.find(venue)
    if known:
        codes = [name for name in venues.codes(known) if re.fullmatch(r'[A-Z][A-Z-]{1,7}', name)]
        return codes[0] if codes else known.short
    return venue if len(venue) <= 40 else venue[:40].rsplit(' ', 1)[0]


def file_name(paper):
    """« (2018, Zhang, ACP) Title.pdf »: what names.py reads best."""
    first = next(iter(bibtex.people(paper['authors'][0])), 's.a.').partition(',')[0] if paper['authors'] else 's.a.'
    parts = [str(paper['year'] or 's.d.'), first, _short(paper['venue'] or 's.i.')]
    parts = [' '.join(FORBIDDEN.sub(' ', re.sub(r'[(),]', ' ', p)).split()) or 's.i.' for p in parts]
    title = ' '.join(FORBIDDEN.sub(' ', re.sub(r'\s*:\s+', ' - ', paper['title'])).split()).strip(' .')
    name = f'({", ".join(parts)}) {title or "Untitled"}'
    name = name.encode()[:200].decode('utf-8', 'ignore').rstrip(' .-')          # bytes: what a disk takes, with room for « (2).pdf »
    return name + '.pdf'


def _alike(one, other):
    return other.is_file() and one.stat().st_size == other.stat().st_size and one.read_bytes() == other.read_bytes()


def _swept(folder):
    """The files half come of a program that was killed leave the folder."""
    for file in folder.glob('.*.part'):
        try:
            if re.fullmatch(r'\.[0-9a-f]{12}\.part', file.name) and time.time() - file.stat().st_mtime > net.LONGEST:
                file.unlink()
        except OSError:
            pass


def put(beside, folder, name):
    """The file under its name, never in the place of another: « … (2).pdf »."""
    stem = name.removesuffix('.pdf')
    for n in range(1, 1000):
        path = folder / (name if n == 1 else f'{stem} ({n}).pdf')
        try:
            os.link(beside, path)
            return path
        except FileExistsError:
            if _alike(beside, path):
                return path                 # fetched before
        except OSError:                     # a disk without links
            try:
                file = open(path, 'xb')
            except FileExistsError:
                if _alike(beside, path):
                    return path
                continue
            try:
                with file, open(beside, 'rb') as made:
                    while piece := made.read(1 << 20):
                        file.write(piece)
                return path
            except BaseException:           # the disk is full: no half of a PDF under its name
                path.unlink(missing_ok=True)
                raise
    raise OSError(0, f'too many files named {name}')

