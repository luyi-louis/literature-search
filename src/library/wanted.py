"""The papers wanted and not here: a list kept for the day when they can be fetched, private/wanted.json. No page, no network.

    wanted = Wanted(private)
    wanted.add(read(text), project='splices')      from a .tsv, a .bib, or DOIs and links pasted -> {'added': […], 'known': […]}
    wanted.papers()                                 [PAPER, …], those to be fetched first, first

PAPER: {id, key, doi, link, title, authors, year, venue, kind, why, said, projects, first, since, opened, got}. `why`: closed (an account is needed), refused (free, but not to a program), silent (its site did
not answer), or '' when it is not said; `said`: the words of the site, or of the file. `got`: said here by the user; that the library holds it is looked at by the caller, never written.
No password, no account, no cookie is ever part of it. The file is written whole beside its place, then put in it in one move; one that cannot be read is set aside, never overwritten.
"""
import csv
from datetime import date, datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import threading

from . import bibtex

SCHEMA = 'literature-search/wanted/1'
WHY = {'closed': 'closed', 'refused': 'free, refused to a program', 'silent': 'free, no answer in time', '': 'not said'}
TEXTS = ('key', 'doi', 'link', 'title', 'authors', 'venue', 'kind', 'why', 'said', 'since', 'opened')
COLUMNS = ('key', 'doi', 'link', 'title', 'authors', 'year', 'venue', 'kind', 'why', 'said', 'project', 'order', 'state', 'since')
OTHERS = {'why it is not here': 'why', 'how': 'note', 'author': 'authors', 'journal': 'venue', 'url': 'link', 'projects': 'project'}         # columns of another name
KINDS = {'article': 'article', 'inproceedings': 'article', 'incollection': 'book', 'book': 'book', 'phdthesis': 'thesis'}
MOST, LONGEST = 5000, 1000                          # papers; characters of a field
DOI = re.compile(r'10\.\d{4,9}/[^\s"<>]+')
SHOWN = re.compile(r'[\x00-\x1f\x7f]')


class Unwanted(Exception):
    """What cannot be kept or read, in one sentence."""


def _line(value):
    return ' '.join(SHOWN.sub(' ', str(value if value is not None else '')).split())[:LONGEST]


def doi_of(text):
    """The DOI of a text or of a link to it, in small letters, or ''."""
    found = DOI.search(text or '')
    doi = found[0].rstrip('.,;:\'"') if found else ''
    while doi[-1:] in (')', ']', '}') and doi.count('(') < doi.count(')') + doi.count(']') + doi.count('}'):
        doi = doi[:-1].rstrip('.,;:')
    return doi.lower()


def _why(text):
    """(why, what was said) of the words of a file: « closed », « free, refused to a program (403) », « free, no answer in time »."""
    low = text.lower()
    if low in WHY:
        return low, ''
    if low in WHY.values():
        return next(k for k, v in WHY.items() if v == low), ''
    if re.match(r'closed|an account is needed|ferm', low):
        return 'closed', text
    if re.search(r'refus|a page, not a pdf|no pdf given|not tried', low):
        return 'refused', text
    if re.search(r'no answer|too long|not be reached|cut on the way|not there|later|error', low):
        return 'silent', text
    return '', text


def why_failed(reason):
    """Why it is not here, of a download that did not come (online/net.py)."""
    return _why(reason or '')


def _paper(row):
    """A line of a file, or what the page gives, as it is kept; None when nothing says which paper it is."""
    row = {OTHERS.get(k.strip().lower(), k.strip().lower()): v for k, v in row.items() if isinstance(k, str)}
    p = {k: _line(row.get(k)) for k in TEXTS}
    link = p['link']
    p['doi'] = doi_of(p['doi']) or doi_of(link)
    p['link'] = '' if p['doi'] and re.match(r'https?://(dx\.)?doi\.org/', link, re.I) else link if re.match(r'https?://\S+$', link, re.I) else ''
    p['why'], said = _why(p['why'])
    p['said'] = ' · '.join(dict.fromkeys(t for t in (p['said'], said, '' if link in ('', p['link']) or p['doi'] else link) if t))
    p['kind'] = p['kind'] if p['kind'] in ('article', 'book', 'course', 'thesis', 'other') else 'article' if p['doi'] else 'other'
    year = re.search(r'\b(1[5-9]|20)\d\d\b', str(row.get('year') or ''))
    p['year'] = int(year[0]) if year else None
    given = row.get('projects', row.get('project'))
    p['projects'] = [t for t in dict.fromkeys(map(_line, given if isinstance(given, list) else str(given or '').split(';'))) if t]
    p['first'] = row['first'] is True if 'first' in row else str(row.get('order') or '').strip().lower() == 'first'
    p['got'] = row['got'] is True if 'got' in row else str(row.get('state') or '').strip().lower() in ('here', 'got', 'received')
    p['since'] = p['since'] if re.fullmatch(r'\d{4}-\d\d-\d\d', p['since']) else date.today().isoformat()
    return p if p['doi'] or p['link'] or p['title'] or p['key'] else None


# ------------------------------------------------------------------ files and pasted text

def _bib(text):
    out = []
    for kind, key, f in bibtex.read(text):
        def said(*names):
            return next((bibtex.letters(f[n]).replace('{', '').replace('}', '') for n in names if f.get(n)), '')
        out.append({'key': key, 'doi': f.get('doi', ''), 'link': f.get('url', ''), 'title': said('title'), 'year': f.get('year', ''), 'kind': KINDS.get(bibtex.KINDS.get(kind, kind), 'other'),
                    'authors': '; '.join(bibtex.letters(a).replace('{', '').replace('}', '') for a in bibtex.people(f.get('author') or f.get('editor') or '')), 'venue': said('journal', 'booktitle', 'school', 'publisher')})
    return out


def _table(text):
    rows = csv.DictReader(io.StringIO(text), delimiter='\t', quoting=csv.QUOTE_NONE)
    return [{k: v for k, v in row.items() if isinstance(k, str)} for row in rows]


def read(text):
    """[line of a file or of what was pasted]: a .bib, a .tsv with the names of its columns first, else one DOI or one link a line, or several DOIs in a text."""
    text = text.lstrip('\ufeff')
    if re.search(r'^\s*@\s*\w+\s*[{(]', text, re.M):
        return _bib(text)
    first = text.lstrip().partition('\n')[0].lower().split('\t')
    if len(first) > 1 and {'doi', 'link', 'title', 'key'} & {c.strip() for c in first}:
        return _table(text.lstrip())
    out = []
    for line in text.splitlines():
        dois = list(dict.fromkeys(filter(None, (doi_of(m[0]) for m in DOI.finditer(line)))))
        link = re.search(r'https?://\S+', line)
        out += [{'doi': d} for d in dois] or ([{'link': link[0].rstrip('.,;)')}] if link else [])
    return out


def joined(*lists):
    """Several files said of the same papers, one line a paper: those of the first one, completed by the others (same key, else same DOI). Files of another kind than the first add nothing."""
    first, by = [dict(row) for row in lists[0]], {}
    for row in (r for others in lists[1:] for r in others):
        for mark in filter(None, (row.get('key') and f"key {row['key']}", doi_of(row.get('doi') or '') and f"doi {doi_of(row['doi'])}")):
            by.setdefault(mark, row)
    for row in first:
        other = by.get(f"key {row.get('key')}") or by.get(f"doi {doi_of(row.get('doi') or row.get('link') or '')}") or {}
        row.update({k: v for k, v in other.items() if v and not row.get(k)})
    return first


def write_table(papers):
    """The list as a .tsv, which `read` takes back."""
    out = ['\t'.join(COLUMNS)]
    for p in papers:
        row = {**p, 'link': address(p) or p['link'], 'why': WHY[p['why']], 'project': '; '.join(p['projects']), 'order': 'first' if p['first'] else 'then', 'state': 'here' if p.get('here') or p['got'] else 'wanted', 'year': p['year'] or ''}
        out.append('\t'.join(_line(row.get(c)) for c in COLUMNS))
    return '\n'.join(out) + '\n'


def write_bib(papers):
    out, taken = [], set()
    for p in papers:
        holder = {'thesis': 'school', 'book': 'publisher'}.get(p['kind'], 'journal')
        f = {'author': ' and '.join(a.strip() for a in p['authors'].split(';') if a.strip()), 'title': p['title'], holder: p['venue'], 'year': str(p['year'] or ''), 'doi': p['doi'], 'url': '' if p['doi'] else p['link']}
        f = {k: bibtex._safe(v) if k not in ('doi', 'url') else v for k, v in f.items() if v}
        key = p['key'] if re.fullmatch(r'[^\s,={}"\\%#]+', p['key']) and p['key'] not in taken else bibtex.key(f, taken)
        taken.add(key)
        out.append(bibtex.write(({'thesis': 'phdthesis', 'book': 'book', 'article': 'article'}.get(p['kind'], 'misc'), key, f or {'note': p['key']})))
    return '\n'.join(out)


def address(paper):
    """Where a person fetches it: the publisher's page by its DOI, else its link; '' when neither is known."""
    return f"https://doi.org/{paper['doi']}" if paper['doi'] else paper['link']


# ------------------------------------------------------------------ the list

def _marks(p):
    title = bibtex.flat(p['title'])
    return [m for m in (p['doi'] and f"doi {p['doi']}", p['link'] and f"link {p['link'].rstrip('/').lower()}", title and f'title {title}', p['key'] and not (p['doi'] or p['link'] or title) and f"key {p['key']}") if m]


def _same(one, other, mark):
    """One title is not enough when two DOIs, or two years, say otherwise."""
    return not mark.startswith('title ') or not (one['doi'] and other['doi'] and one['doi'] != other['doi']) and not (one['year'] and other['year'] and abs(one['year'] - other['year']) > 2)


class Wanted:
    def __init__(self, private):
        self.path, self.note, self._lock, self._seen, self._list = Path(private) / 'wanted.json', None, threading.RLock(), None, []

    def _stamp(self):
        try:
            state = self.path.stat()
            return state.st_mtime_ns, state.st_size, state.st_ino
        except OSError:
            return None

    def _read(self):
        """What the file says now: the terminal, or another window, may have written in it since."""
        stamp = self._stamp()
        if stamp is not None and stamp == self._seen:
            return self._list
        try:
            kept = json.loads(self.path.read_bytes().decode('utf-8'))
            if not isinstance(kept, dict) or kept.get('schema') != SCHEMA or not isinstance(kept.get('papers'), list):
                raise ValueError
            papers = []
            for row in kept['papers']:
                p = _paper(row) if isinstance(row, dict) else None
                if p and re.fullmatch(r'[0-9a-f]{12}', str(row.get('id'))):
                    papers.append({'id': row['id'], **p})
            self._list, self._seen = papers, stamp
        except FileNotFoundError:
            self._list, self._seen = [], None
        except OSError as error:
            raise Unwanted(f'{self.path.name} cannot be opened ({error.strerror})') from None
        except (ValueError, RecursionError):
            aside = self.path.with_name(f'wanted.broken-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}.json')
            try:
                os.replace(self.path, aside)
            except OSError as error:
                raise Unwanted(f'{self.path.name} cannot be read, nor set aside ({error.strerror})') from None
            self.note, self._list, self._seen = f'{self.path.name} could not be read: set aside as {aside.name}', [], None
        return self._list

    def _write(self, papers):
        beside = self.path.with_name(f'.{self.path.name}.{secrets.token_hex(4)}')
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(beside, 'w', encoding='utf-8') as f:
                    json.dump({'schema': SCHEMA, 'papers': papers}, f, ensure_ascii=False, indent=1)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(beside, self.path)
            finally:
                beside.unlink(missing_ok=True)
        except OSError as error:
            raise Unwanted(f'Nothing kept: {self.path.name} cannot be written ({error.strerror})') from None
        self._list, self._seen = papers, self._stamp()

    def papers(self):
        """Those to be fetched first, first; then in the order in which they came."""
        with self._lock:
            return [dict(p) for p in sorted(self._read(), key=lambda p: not p['first'])]

    def find(self, *, doi='', title='', year=None, link=''):
        """The paper of the list that this one is, or None."""
        asked = {'doi': doi_of(doi or ''), 'title': title or '', 'year': year, 'link': link or '', 'key': ''}
        with self._lock:
            by = {m: p for p in reversed(self._read()) for m in _marks(p)}
        return next((dict(by[m]) for m in _marks(asked) if m in by and _same(asked, by[m], m)), None)

    def add(self, rows, project='', **more):
        """Each paper once: one that is there keeps what is known of it, and takes what was missing. more: what is said of all of them (why, first). {'added': [id], 'known': [id], 'unread': how many lines say no paper}"""
        with self._lock:
            papers, by, told = [dict(p) for p in self._read()], {}, {'added': [], 'known': [], 'unread': 0}
            for p in papers:
                for m in _marks(p):
                    by.setdefault(m, p)
            for row in rows:
                new = _paper({**row, **{k: v for k, v in more.items() if v}})
                if new is None:
                    told['unread'] += 1
                    continue
                if project and _line(project) not in new['projects']:
                    new['projects'].append(_line(project))
                marks = _marks(new)
                there = next((by[m] for m in marks if m in by and _same(new, by[m], m)), None)
                if there:
                    for k, v in new.items():
                        if k == 'projects':
                            there[k] += [t for t in v if t not in there[k]]
                        elif k == 'why' and v and not there['why'] or k not in ('why', 'got', 'since', 'opened', 'said') and not there[k] and v:
                            there[k] = v
                            if k == 'why':
                                there['said'] = new['said']
                    told['known'].append(there['id'])
                else:
                    if len(papers) >= MOST:
                        raise Unwanted(f'The list is full: {MOST} papers')
                    taken = {p['id'] for p in papers}
                    new = {'id': next(i for i in (hashlib.sha256(f'{marks[0]}{n or ""}'.encode()).hexdigest()[:12] for n in range(MOST + 1)) if i not in taken), **new}
                    papers.append(new)
                    told['added'].append(new['id'])
                    there = new
                for m in _marks(there):
                    by.setdefault(m, there)
            if told['added'] or told['known']:
                self._write(papers)
            return told

    def change(self, ident, **new):
        """first, got, opened, why, said, projects, or what completes it: title, authors, year, venue, kind."""
        with self._lock:
            papers = [dict(p) for p in self._read()]
            there = next((p for p in papers if p['id'] == ident), None)
            if there is None:
                raise Unwanted('This paper is no longer in the list')
            there.update({k: v for k, v in _paper({**there, **new}).items() if k in new or k in ('doi', 'link')})
            self._write(papers)
            return dict(there)

    def drop(self, idents):
        """Taken off the list; what was taken, to be put back."""
        with self._lock:
            papers = self._read()
            gone = [(n, dict(p)) for n, p in enumerate(papers) if p['id'] in idents]
            if gone:
                self._write([p for p in papers if p['id'] not in idents])
            return gone

    def back(self, gone):
        with self._lock:
            papers = list(self._read())
            for n, p in gone:
                if not any(p['id'] == other['id'] for other in papers):
                    papers.insert(min(n, len(papers)), p)
            self._write(papers)
