"""The documents that are there more than once: one file in several places, or two files of one paper. Nothing is deleted here: the user chooses, in the page or in the folder.

`pairs` finds the files of one paper, at the end of an update (table `twin`); `groups` puts them together with the files in several places, for the page and
the command.
"""
from collections import Counter, defaultdict
from itertools import combinations
import re

from . import pdf, search
from .bibtex import flat
from .letters import folded

RULES = '3'                 # of `pairs`: another number, and the next update looks for them again
SAME = 0.5                  # of two texts in common
SOME = 0.1                  # … when they have one title: that of a journal may be taken for the paper's
TELLING = 20                # letters: a shorter title is that of many (« Introduction », « Lecture notes »)
MOST = 50                   # documents that share some words, or a title: more, and it says nothing of a paper
KNOWN = ('number', 'doi', 'sketch', 'title', 'own_title', 'authors', 'year', 'state')
SHOWN = ('id', 'title', 'authors', 'venue', 'year', 'kind', 'path', 'places', 'folder', 'pages', 'size', 'state', 'reason')
KINDS = ('file', 'paper', 'kept')
MARK = re.compile(r'[0-9a-f]{12}\*[1-9]\d{0,5}(?: [0-9a-f]{12}\*[1-9]\d{0,5})*', re.A)
LONGEST = 100_000           # characters of a mark


# ---------------------------------------------------------------- two files, one paper

def _one_doi(a, b):
    return bool(a['doi'] and b['doi'] and a['doi'].casefold() == b['doi'].casefold())


def _in_common(a, b):
    """What the two texts share, 0 to 1; None when one of them has no text."""
    return pdf.alike(a['sketch'], b['sketch']) if a['sketch'] and b['sketch'] else None


def _titles(d):
    return {t for t in (flat(d['title'] or ''), flat(d['own_title'] or '')) if len(t) >= TELLING}


def _first(authors):
    """The names of the first author, without the initials: « A. Tarn » and « Tarn » are one."""
    return {word for word in re.findall(r'\w+', folded(re.split(r'[,;&]| and | et ', authors or '')[0])) if len(word) > 1}


def _one_title(a, b):
    """One title, and nothing that contradicts it: the same first author, or one that is not known when a file has no text to compare (a scan, a page of slides); the same year, or the next."""
    who, shared = (_first(a['authors']), _first(b['authors'])), _in_common(a, b)
    if not (who[0] <= who[1] or who[1] <= who[0] if all(who) else shared is None) or a['year'] and b['year'] and abs(a['year'] - b['year']) > 1:
        return False
    return bool(_titles(a) & _titles(b)) and (shared is None or shared >= SOME)


def pairs(rows):
    """(a, b) and (b, a), numbers, for the documents that are perhaps one paper: one DOI, half of the text, or one title. `rows`: the columns KNOWN of each."""
    known = {row[0]: dict(zip(KNOWN, row)) for row in rows}
    holders, together, found = defaultdict(set), Counter(), set()
    for number, d in known.items():
        for mark in [('title', t) for t in _titles(d)] + ([('doi', d['doi'].casefold())] if d['doi'] else []):
            holders[mark].add(number)
        for i in range(0, len(d['sketch'] or b''), 4):
            holders[d['sketch'][i:i + 4]].add(number)
    for mark, numbers in holders.items():
        if isinstance(mark, tuple) and mark[0] == 'doi':
            found.update(combinations(sorted(numbers), 2))
        elif len(numbers) < MOST:
            if isinstance(mark, tuple):
                found.update((a, b) for a, b in combinations(sorted(numbers), 2) if _one_title(known[a], known[b]))
            else:
                together.update(combinations(sorted(numbers), 2))
    found.update((a, b) for (a, b), n in together.items() if n > 10 and _in_common(known[a], known[b]) >= SAME)
    return [pair for a, b in found for pair in ((a, b), (b, a))]


# ---------------------------------------------------------------- the groups

def _mark(group):
    """What a group is made of, to know it again: each document and in how many places it is."""
    return ' '.join(f"{d['id']}*{len(d['places'])}" for d in sorted(group, key=lambda d: d['id']))


def _parts(mark):
    return {id: int(n) for id, n in (part.split('*') for part in mark.split(' '))}


def covers(kept, mark):
    """A group kept as it is stays so while nothing is added to it: one more copy, or one more document, and it is told again."""
    kept, now = _parts(kept), _parts(mark)
    return all(kept.get(id, 0) >= n for id, n in now.items())


def cut(mark, places):
    """What is left of the mark of a group once the index says in how many `places` each document still is ({id: n}); None: nothing is there twice."""
    left = {id: min(n, places.get(id, 0)) for id, n in _parts(mark).items()}
    return ' '.join(f'{id}*{n}' for id, n in left.items() if n) if sum(left.values()) > 1 else None


def _together(documents, there):
    """The groups: documents tied to one another, the most telling first; each after the first is tied to one before it. `there`: {number: the places that count}, or None, all of them."""
    by, seen = {}, set()
    for d in documents.values():
        if d['twins'] or len(d['places']) > 1:
            places = d['places'] if there is None else [p for p in d['places'] if p in there.get(d['number'], ())]
            if places:
                by[d['id']] = d | {'places': places, 'path': places[0], 'folder': search.top(places[0])}
    for d in by.values():
        d['twins'] = [id for id in d['twins'] if id in by]
    # the one to compare the others with: it has a text, its name says the most and adds the least (« … - second copy »), it is in the most places, it is the longest
    order = sorted((d for d in by.values() if d['twins'] or len(d['places']) > 1),
                   key=lambda d: (d['state'] != 'ok', -sum(d[k] is not None for k in ('authors', 'venue', 'year')), len(d['title']), -len(d['places']), -(d['pages'] or 0), d['id']))
    for first in order:
        if first['id'] in seen:
            continue
        group = [first]
        seen.add(first['id'])
        for d in group:
            more = sorted(set(d['twins']) - seen)
            seen.update(more)
            group += [by[id] for id in more]
        yield group


def spare(documents, there=None):
    """How many files there are more than needed."""
    return sum(sum(len(d['places']) for d in group) - 1 for group in _together(documents, there))


def groups(db, query='', *, which=None, kept=(), there=None):
    """{total, files, free, counts, groups}: see the contract. `which`: 'file', 'paper', 'kept' or None; `kept`: the marks of the groups that the user leaves as they are;
    `there`: {number: its places that count}."""
    if which not in (None, *KINDS):
        raise ValueError(f'Unknown kind: {which}. Known: {", ".join(KINDS)}')
    kept = [mark for mark in kept if MARK.fullmatch(mark)]
    told, counts = [], Counter()
    found = list(_together(db.documents(), there)) if db else []
    if found and query.strip():
        held = search.matching(db, query, {d['number']: d for group in found for d in group})
        found = [group for group in found if any(d['number'] in held for d in group)]
    for group in found:
        mark = _mark(group)
        kinds = [kind for kind, holds in (('file', any(len(d['places']) > 1 for d in group)), ('paper', len(group) > 1)) if holds]
        if any(covers(k, mark) for k in kept):
            kinds = ['kept']
        counts.update(kinds)
        if which in kinds or which is None and kinds != ['kept']:
            sizes = [d['size'] or 0 for d in group for _ in d['places']]
            told.append({'mark': mark, 'kinds': kinds, 'files': len(sizes) - 1, 'free': sum(sizes) - max(sizes), 'documents': _told(db, group)})
    told.sort(key=lambda g: (-g['free'], g['mark']))
    return {'total': len(told), 'files': sum(g['files'] for g in told), 'free': sum(g['free'] for g in told), 'counts': {kind: counts[kind] for kind in KINDS}, 'groups': told}


def _told(db, group):
    """The documents of a group, each with what ties it to one of those before it, the first if it can be: `to`, its rank from 0."""
    told, known = [], []
    for d in group:
        row = db.execute(f"SELECT {', '.join(KNOWN)}, modified FROM document WHERE number = ?", (d['number'],)).fetchone()
        now, tie = dict(zip((*KNOWN, 'modified'), row)), None
        if known:
            to = next(i for i, other in enumerate(told) if other['id'] in d['twins'])
            tie = {'to': to, 'doi': _one_doi(now, known[to]), 'text': _in_common(now, known[to]), 'title': bool(_titles(now) & _titles(known[to]))}
        known.append(now)
        told.append({name: d[name] for name in SHOWN} | {'doi': now['doi'], 'modified': now['modified'], 'tie': tie})
    return told
