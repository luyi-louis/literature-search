"""A query, and the documents that answer it, the best first.

    words, all wanted · the last one may be unfinished · "exact phrase" · -word · author: title: venue: · year:2002 year:2002-2010 · a DOI, a reference pasted
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from itertools import product
import math
import re
import sqlite3
import unicodedata
import zlib

from .bibtex import flat
from .letters import folded, indexed, pattern

SHIFT = 16                  # page number = document << 16 | page
LAST = (1 << SHIFT) - 1
FIRST = 1.25                # the first page, which holds the summary, against the others: the list of references is as rich in words
PASSAGES = 3                # shown for each document
WIDTH = 220                 # characters of a snippet
MOST_CLAUSES = 40           # the rest of a page pasted by mistake is not read
TOO_MANY = 15000            # pages: over it a word says little, and weighing them one by one takes too long
MOST_FORMS = 16             # writings of one phrase
RARE = 5                    # documents: a word that no more hold, and no card, may be a slip

# What a word is worth where it stands; a document's text is worth 3 at most. An author found counts for more than a path and a text together.
WORTH = {'title': 10, 'own_title': 8, 'authors': 5, 'own_authors': 3, 'venue': 3, 'year': 3, 'path': 1.5, 'doi': 1.5}
TEXT = 3
ANOTHER = 0.8               # another writing of the word: its plural, its compound in one word
BEGUN = 0.5                 # a longer word that begins so
FIELDS = {'title': 'title', 'author': 'authors', 'venue': 'venue'}
COLUMNS_OF = {'title': ('title', 'own_title'), 'authors': ('authors', 'own_authors'), 'venue': ('venue',), None: tuple(WORTH)}
STATES = ('no_text', 'unreadable', 'several', 'twins')
SORTS = ('relevance', 'title', 'authors', 'venue', 'year', 'pages', 'folder')


@dataclass
class Results:
    total: int = 0
    milliseconds: float = 0.0
    did_you_mean: str | None = None
    facets: dict = field(default_factory=lambda: {'kind': [], 'folder': [], 'decade': [], 'state': [], 'starred': []})
    documents: list = field(default_factory=list)


def top(path):
    """The top folder of a place; in another folder than the first (« /another/folder//sub/name.pdf »), that folder."""
    return path.rpartition('//')[0] if '//' in path else path.partition('/')[0] if '/' in path else ''


def counted(counter):
    return [{'value': v, 'count': n} for v, n in sorted(counter.items(), key=lambda i: (-i[1], i[0]))]


def dated(counter):
    return [{'value': v, 'count': n} for v, n in sorted(counter.items(), key=lambda i: (i[0] is None, -(i[0] or 0)))]


# ---------------------------------------------------------------- the query

WORD = re.compile(r'[^\W_]+')
PART = re.compile(r'(-?)(?:(author|title|venue|year):)?(?:"([^"]*)("?)|(\S*))', re.I)
QUOTES = str.maketrans('“”„«»', '"""""')
HYPHENS = re.compile(r'[^\W_]+(?:[-\u2010-\u2013][^\W_]+)+')
NUMBER_AND_UNIT = re.compile(r'(\d+)([^\W\d_]{2,})|([^\W\d_]{2,})(\d+)')              # 16QAM, 1550nm, LP01


@dataclass(frozen=True)
class Clause:
    words: tuple            # one word, or the words of a phrase
    column: str | None      # None: anywhere
    unwanted: bool
    unfinished: bool        # its last word may go on
    exact: bool             # in quotes: spelt so
    span: tuple             # its place in the query
    hyphened: bool = False
    doi: bool = False
    also: tuple = ()        # ((words, may go on), …): its compounds in one word, or in two, as the library writes them

    def forms(self):
        """Three lists of (words, may go on): as typed in each spelling, written otherwise, and going on."""
        if self.exact:
            return [(self.words, False)], [], [(self.words, True)] if self.unfinished else []

        def spelt(words, goes):
            return _some([spellings(w, goes and i == len(words) - 1) for i, w in enumerate(words)])
        typed, also = spelt(self.words, self.unfinished), [(f, goes) for words, goes in self.also for f in spelt(words, goes)]
        other = [f for f, _ in also] + [(*f[:-1], number) for f in typed + [f for f, _ in also] for number in numbers(f[-1])]
        return [(f, False) for f in typed], [(f, False) for f in dict.fromkeys(other)], [(f, True) for f in typed if self.unfinished] + [(f, True) for f, goes in also if goes]

    def match(self, *forms, columns=()):
        """For FTS5. The words hold letters and digits only: nothing in them can be read as an operator."""
        forms = ' OR '.join('"{}"{}'.format(' '.join(words), ' *' if goes else '') for words, goes in sum(forms or self.forms(), []))
        return f"{{{' '.join(columns)}}} : ({forms})" if columns else f'({forms})'

    def in_pages(self):
        """The same for the texts, where one letter does not go on: the s of « Gb/s » would begin a word in ten."""
        typed, other, going = self.forms()
        return self.match(typed, other, [(words, goes) for words, goes in going if len(words[-1]) > 1])

    @property
    def in_texts(self):
        """One letter being typed is looked for on the cards only: it would light half the library."""
        return self.column is None and not (self.unfinished and len(self.words) == 1 and len(self.words[0]) == 1)

    def finder(self):
        """A function: the places [(start, end), …] of the clause in a folded text."""
        patterns = [re.compile(r'[\W_]+'.join(map(pattern, words)) + (r'[^\W_]*' if goes else r'(?![^\W_])')) for words, goes in sum(self.forms(), [])]
        return lambda text: [m.span() for p in patterns for m in p.finditer(text) if not m.start() or not text[m.start() - 1].isalnum()]


def _some(lists):
    """The first of the ways to take one of each list: a list too many is cut at its end, never multiplied."""
    lists = [list(l) for l in lists]
    while math.prod(map(len, lists)) > MOST_FORMS:
        max(lists, key=len).pop()
    return list(product(*lists))


# British and American spellings, both ways: fibre fiber, equaliser equalizer, colour color, modelling modeling, analyse analyze, analogue analog.
# A form that does not exist finds nothing, and does no harm.
SPELLINGS = [(re.compile(a), b) for a, b in (
    (r'(?<=\w\w)([tb])re(?=s?$)', r'\1er'), (r'(?<=\w\w)([tb])er(?=s?$)', r'\1re'), (r'(?<=\w\w)([tb])red$', r'\1ered'), (r'(?<=\w\w)([tb])ered$', r'\1red'),
    (r'(?<=\w\w\w)is(?=(e|ed|er|ers|es|ing|ation|ations)$)', 'iz'), (r'(?<=\w\w\w)iz(?=(e|ed|er|ers|es|ing|ation|ations)$)', 'is'),
    (r'(?<=\w\w\w)our', 'or'), (r'(?<=\w\w\w)or(?!i)', 'our'),
    (r'(?<=\w\w\w[aeiou])ll(?=(ed|ing|er|ers)$)', 'l'), (r'(?<=\w\w\w[aeiou])l(?=(ed|ing|er|ers)$)', 'll'),
    (r'(?<=\w\wl)ys(?=(e|ed|er|ers|es|ing)$)', 'yz'), (r'(?<=\w\wl)yz(?=(e|ed|er|ers|es|ing)$)', 'ys'),
    (r'(?<=\w\wlog)ue(?=s?$)', ''), (r'(?<=\w\wlog)(?=s?$)', 'ue'),
    (r'^gr([ea])y(?=(s|ish|scale)?$)', lambda m: f"gr{'a' if m[1] == 'e' else 'e'}y"), (r'alumin(i?)um$', lambda m: f"alumin{'' if m[1] else 'i'}um"),
    (r'(?<=dis)([ck])(?=s?$)', lambda m: 'k' if m[1] == 'c' else 'c'), (r'(?<=program)me(?=s?$)', ''), (r'(?<=^program)(?=s?$)', 'me'), (r'^c(a?)esium$', lambda m: f"c{'' if m[1] else 'a'}esium"),
    (r'^sul(ph|f)(?=(ur|ate|ide))', lambda m: 'sul' + ('f' if m[1] == 'ph' else 'ph')), (r'(?<=(?:defen|offen|licen))([cs])(?=e(s|d)?$)', lambda m: 's' if m[1] == 'c' else 'c'),
    (r'(?<=tun)(e?)(?=able$)', lambda m: '' if m[1] else 'e'), (r'(?<=cance)(ll?)(?=ations?$)', lambda m: 'l' if m[1] == 'll' else 'll'),
    (r'(?<=focu)(ss?)(?=(ed|es|ing)$)', lambda m: 's' if m[1] == 'ss' else 'ss'), (r'^art([ei])(?=fact)', lambda m: 'arti' if m[1] == 'e' else 'arte'))]
# An unfinished word is cut anywhere: equalis, equalisat.
CUT_SHORT = [(re.compile(r'(?<=\w\w\w\w)is(?=(a|at|ati|atio|i|in)?$)'), 'iz'), (re.compile(r'(?<=\w\w\w\w)iz(?=(a|at|ati|atio|i|in)?$)'), 'is')]


def spellings(word, unfinished=False):
    found = [word]
    for form, other in SPELLINGS + (CUT_SHORT if unfinished else []):
        changed = form.sub(other, word, count=1)
        if changed not in found:
            found.append(changed)
    return tuple(found)


# Singular and plural, English and French: wave waves, loss losses, cavity cavities, matrix matrices, spectrum spectra, radius radii, analysis analyses, réseau réseaux, canal canaux.
NUMBERS = [(re.compile(a), b) for a, b in (
    (r'(?<=\w\w\w)(?<![sui])s$', ''), (r'(?<=\w\w[sxz])es$', ''), (r'(?<=\w\w[cs]h)es$', ''), (r'(?<=\w\w)ies$', 'y'), (r'(?<=\w\w)eaux$', 'eau'), (r'(?<=\w\w)aux$', 'al'),
    (r'(?<=\w\w[^aeiou])y$', 'ies'), (r'(?<=\w\w[sxz])$', 'es'), (r'(?<=\w\w[cs]h)$', 'es'), (r'(?<=\w\weau)$', 'x'), (r'(?<=\w\w)al$', 'aux'), (r'(?<=\w\w[^\Wsxz\d_])$', 's'),
    (r'(?<=\w\w)ices$', 'ix'), (r'(?<=\w\w)ices$', 'ex'), (r'(?<=\w\w)[ie]x$', 'ices'), (r'(?<=[aeiouy][sx])is$', 'es'), (r'(?<=[aeiouy][sx])es$', 'is'),
    (r'(?<=\w\w\w)um$', 'a'), (r'(?<=\w\w\w)a$', 'um'), (r'(?<=\w\w\w)us$', 'i'), (r'(?<=\w\w\w)i$', 'us'), (r'(?<=\w\w\w)ae$', 'a'), (r'(?<=\w\w\w[ln])a$', 'ae'),
    (r'(?:(?<=phenomen)|(?<=criteri))on$', 'a'), (r'(?:(?<=phenomen)|(?<=criteri))a$', 'on'))]


def numbers(word):
    """The word in its other number, regular forms only: one that does not exist finds nothing."""
    return [changed for form, other in NUMBERS if (changed := form.sub(other, word, count=1)) != word] if word.isalpha() else []


# A reference pasted whole, known by two of its vol., no., pp.: volume, issue, pages and day are not in the paper as such, first names are cut to a letter, titles of journals are cut short.
BLANK = lambda m: ' ' * len(m[0])
A_REFERENCE = re.compile(r'\b(?:vol|no|pp?|iss)\. ?[a-z]?\d', re.I)
NOT_WANTED = re.compile(r"""^\s*(?:\[\d+\]|\d+\.) | \b(?:vol|nos?|pp?|iss|art|ch)\.\s?[a-z]?\d[\w.:]*(?:\s?[-\u2010-\u2015]\s?\w*\d\w*)? | \bet\.?\sal\b\.? | \b[^\W\d_]\.(?:\s?-?[^\W\d_]\.)*
    | \b(?:jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)\.(?:\s?\d\d?,)? | \bdoi\b\S*(?:\s10\.\S+)? | https?:\S+ | " """, re.X | re.I)
A_DOI = re.compile(r'(?:https?://)?(?:dx\.)?doi\.org/(?=10\.\d{4})|\bdoi\s?:?\s?(?=10\.\d{4})', re.I)


def parse(query):
    """(clauses, years wanted, years unwanted). Whatever is typed is a query."""
    query = unicodedata.normalize('NFC', query).translate(QUOTES)
    reference = len(A_REFERENCE.findall(query)) > 1             # « vol. 2 » alone may be in a title
    query = NOT_WANTED.sub(BLANK, query) if reference else A_DOI.sub(BLANK, query)
    clauses, wanted, unwanted = [], [], []
    for part in PART.finditer(query):
        minus, name, phrase, closed, plain = part.groups()
        name, text = (name or '').lower(), plain if phrase is None else phrase
        if name == 'year' and (years := re.fullmatch(r'(\d{4})?(-?)(\d{0,4})', text)):
            first, dash, last = years.groups()
            last = int(last) if len(last) == 4 else None
            if first or last:
                (unwanted if minus else wanted).append((int(first) if first else None, last if dash else int(first)))
            continue                                # « year:20 »: not finished, no year yet
        text = indexed(text if name in FIELDS or not name else f'{name} {text}').lower()
        if words := WORD.findall(text):
            doi, cut = bool(re.match(r'10\.\d{4,9}/', text)), reference and bool(re.fullmatch(r'[^\W\d_]{3,}\.\W*', text))
            unfinished = not minus and not closed and part.end() == len(query) or cut
            clauses.append(Clause(tuple(words), FIELDS.get(name), bool(minus), unfinished, phrase is not None or doi, part.span(), bool(HYPHENS.fullmatch(text)), doi))
    return clauses[:MOST_CLAUSES], wanted, unwanted


# ---------------------------------------------------------------- compounds

def _compounds(db, clauses):
    """The clauses, each with the other writings of its compound: back-propagation, backpropagation, back propagation."""
    found = [replace(c, also=_joined(c) + _apart(db, c)) if not c.exact else c for c in clauses]
    for i, (a, b) in enumerate(zip(clauses, clauses[1:])):
        if len(a.words) == len(b.words) == 1 and not (a.exact or b.exact or a.unwanted or b.unwanted) and a.column == b.column:
            joined = a.words[0] + b.words[0]
            if re.fullmatch(r'\d+[^\W\d_]{2,5}', joined) or (len(b.words[0]) > 2 or not b.unfinished) and any(place == len(a.words[0]) for place, _ in _places(db, joined, b.unfinished)):
                for n in (i, i + 1):
                    found[n] = replace(found[n], also=(((joined,), b.unfinished), *found[n].also))
    return found


def _joined(clause):
    """« back-propagation » in one word; not « x-r », nor « 2010-2012 »."""
    words = clause.words
    if not clause.hyphened or len(words[-1]) < 2 or any(a[-1].isdigit() and b[0].isdigit() for a, b in zip(words, words[1:])):
        return ()
    return ((''.join(words),), clause.unfinished),


def _apart(db, clause):
    """« backpropagation » in two, where the library puts its hyphen most often."""
    if len(clause.words) > 1:
        return ()
    (word,) = clause.words
    if found := NUMBER_AND_UNIT.fullmatch(word):
        return (tuple(filter(None, found.groups())), clause.unfinished),
    found = sorted(((documents, (w[:place], w[place:])) for w in spellings(word) for place, documents in _places(db, w, clause.unfinished)), reverse=True)[:2]
    # Not « into », that one document in a thousand writes « in-to ».
    (pages,) = found and db.execute('SELECT doc FROM body_word WHERE term = ?', (folded(word),)).fetchone() or (0,)
    return tuple((words, clause.unfinished) for documents, words in found if documents * 200 > pages)


def _places(db, joined, unfinished):
    """[(place of the hyphen, documents)] of a compound that a document writes with it."""
    word = folded(joined)
    if len(word) < 5 or not word.isalpha():
        return []
    return db.execute('SELECT place, sum(documents) FROM compound WHERE joined >= ? AND joined < ? AND place < ? GROUP BY place HAVING sum(documents) > 0 ORDER BY 2 DESC',
                      (word, word + ('\uffff' if unfinished else ' '), len(word) - 1)).fetchall()


# ---------------------------------------------------------------- the search

COLUMNS = ('number', 'id', 'title', 'authors', 'venue', 'year', 'kind', 'places', 'pages', 'size', 'state', 'reason')


class Connection(sqlite3.Connection):
    """It keeps the list of the documents, and where the last words stand, from one question to the next, as long as nobody writes in the index: a query is typed
    letter by letter, and only its last word changes."""
    known, bodies, names = (None, None), None, (None, None)

    def documents(self):
        version = self.execute('PRAGMA data_version').fetchone()
        if self.known[0] != version:
            rows = [dict(zip(COLUMNS, row)) for row in self.execute(f"SELECT {', '.join(COLUMNS)} FROM document WHERE places <> ''")]
            for d in rows:
                d['places'] = d['places'].split('\0')
                d['path'] = d['places'][0]
                d['folder'] = top(d['path'])
                d['twins'] = []
            known = {d['number']: d for d in rows}
            for number, other in self.execute('SELECT document, other FROM twin'):
                if number in known and other in known:
                    known[number]['twins'].append(known[other]['id'])
            self.known, self.bodies = (version, known), {}
        return self.known[1]


    def named(self):
        """{DOI or title, small letters and digits: [(identifier, year)]}: to know whether a paper is here."""
        version = self.execute('PRAGMA data_version').fetchone()
        if self.names[0] != version:
            found = {}
            for id, doi, year, *titles in self.execute("SELECT id, doi, year, title, own_title FROM document WHERE places <> ''"):
                for name in {doi and doi.lower(), *(flat(t) for t in titles if t)} - {None, ''}:
                    found.setdefault(name, []).append((id, year))
            self.names = version, found
        return self.names[1]


def _cards(db, clause):
    """{document: what the clause is worth on its card}."""
    typed, other, going = clause.forms()
    worth, columns = {}, COLUMNS_OF[clause.column]
    values = WORTH | {'doi': 10} if clause.doi else WORTH
    for less, forms in ((BEGUN, going), (ANOTHER, other), (1, typed)):
        for (number,) in db.execute('SELECT rowid FROM card WHERE card MATCH ?', (clause.match(forms, columns=columns),)) if forms else ():
            worth[number] = less
    held = dict.fromkeys(worth, 0)
    for column in columns if worth else ():
        for (number,) in db.execute('SELECT rowid FROM card WHERE card MATCH ?', (clause.match(columns=(column,)),)):
            held[number] = max(held[number], values[column])
    most = max(worth.values(), default=1)           # a word not finished yet, that no card holds as it is, loses nothing
    return {number: held[number] * less / most for number, less in worth.items()}


def _bodies(db, *clauses):
    """{document: (number of pages where the clauses stand together, the first one)}."""
    if not all(c.in_texts for c in clauses):
        return {}
    match = ' AND '.join(c.in_pages() for c in clauses)
    if match not in db.bodies:
        if len(db.bodies) > 200:
            db.bodies.clear()
        rows = db.execute(f'SELECT rowid >> {SHIFT}, count(*), min(rowid) FROM body WHERE body MATCH ? GROUP BY 1', (match,))
        db.bodies[match] = {n: (share, first & LAST) for n, share, first in rows}
    return db.bodies[match]


def _weighed(db, clauses, scores):
    """The pages where the clauses stand together, of the documents of `scores`: {document: [(weight, page), …]}, the best first."""
    pages = defaultdict(list)
    for number, weight in db.execute('SELECT rowid, bm25(body) FROM body WHERE body MATCH ?', (' AND '.join(c.in_pages() for c in clauses),)):
        if number >> SHIFT in scores:               # a negative weight, the best the lowest
            page = number & LAST
            pages[number >> SHIFT].append((weight * FIRST if page == 1 else weight, page))
    for found in pages.values():
        found.sort()
    return pages


def _side_by_side(clauses):
    """All the words one after the other, as they were typed; and so with their compounds in the other writing. One or two letters begin too many words: 300 ms for a detail of the order."""
    typed, other, shared = sum((c.words for c in clauses), ()), (), None
    for c, after in zip(clauses, [*clauses[1:], None]):
        if shared:
            shared = None                           # it was said with the one before
            continue
        shared = next((a for a in c.also if after and a in after.also), None)
        other += (shared or (c.also or ((c.words, False),))[0])[0]
    goes = clauses[-1].unfinished and len(clauses[-1].words[-1]) > 2
    return Clause(typed, None, False, goes, False, (0, 0), also=((other, goes),) if other != typed else ())


def _answer(db, clauses, documents):
    """{document: score} of the documents that hold every clause, {document: its best pages}, the clauses that tell pages apart, and those that hardly a document holds."""
    scores = dict.fromkeys(documents, 0.0)
    wanted = [c for c in clauses if not c.unwanted]
    for clause in clauses:
        if clause.unwanted:
            for number in _cards(db, clause).keys() | _bodies(db, clause).keys():
                scores.pop(number, None)
    if not wanted:
        return scores, {}, [], []
    cards, bodies = [_cards(db, c) for c in wanted], [_bodies(db, c) for c in wanted]
    for card, body in zip(cards, bodies):
        scores = {n: s for n, s in scores.items() if n in card or n in body}
    # A rare word says more than a common one; the weights of the query add up to one.
    rare = [c for c, card, body in zip(wanted, cards, bodies) if not card and len(body) <= RARE]
    rarity = [math.log(1 + len(documents) / (1 + len(card.keys() | body.keys()))) for card, body in zip(cards, bodies)]
    for n in scores:
        # All the words of the query on the card are worth more than each one apart: « digital » alone in a title says little of « digital back propagation ».
        there = [(r / sum(rarity), card[n]) for r, card in zip(rarity, cards) if n in card]
        scores[n] = sum(r * worth for r, worth in there) * sum(r for r, _ in there) ** 0.5

    pages = {}
    spoken = sorted((sum(share for share, _ in body.values()), i) for i, body in enumerate(bodies) if body)
    telling = [wanted[i] for total, i in spoken if total < TOO_MANY] or [wanted[i] for _, i in spoken[:1]]
    if spoken and len(spoken) == sum(c.in_texts for c in wanted):
        if spoken[0][0] < TOO_MANY:
            weighed = _weighed(db, telling, scores)
            pages = {n: [page for _, page in found] for n, found in weighed.items()}
            most = min((found[0][0] for found in weighed.values()), default=-1)
            best = {n: (found[0][0] / most, len(found)) for n, found in weighed.items()}
        else:                                       # words that are nearly everywhere: their pages are all alike
            together = _bodies(db, *(wanted[i] for _, i in spoken)) if len(spoken) > 1 else bodies[spoken[0][1]]
            pages = {n: [first] for n, (_, first) in together.items()}
            best = {n: (0.5, share) for n, (share, _) in together.items() if n in scores}
        for n, (weight, share) in best.items():
            # Its best page, and how much of the document speaks of it: a long book does not win by its length.
            scores[n] += TEXT * weight * (0.5 + 0.5 * share / documents[n]['pages'])
    if len(wanted) > 1 and not any(c.column or c.exact for c in wanted) and (not spoken or spoken[0][0] < TOO_MANY):
        phrase = _side_by_side(wanted)
        for n, (share, _) in _bodies(db, phrase).items():
            if n in scores:
                scores[n] += TEXT / 2 * (0.5 + 0.5 * share / documents[n]['pages'])
        for n, worth in _cards(db, phrase).items():
            if n in scores:
                scores[n] += worth / 5
    return scores, pages, telling, rare


def _in_folder(path, folder):
    return path.startswith(folder.rstrip('/') + '/') if folder else '/' not in path


def _in_years(year, spans):
    return all(year is not None and (first is None or year >= first) and (last is None or year <= last) for first, last in spans)


def _is(d, state):
    return len(d['places']) > 1 if state == 'several' else bool(d['twins']) if state == 'twins' else d['state'] == state


def search(db, query, *, kind=None, folder=None, years=None, state=None, ids=None, starred=(), sort='relevance', limit=50, offset=0):
    if sort.lstrip('-') not in SORTS:
        raise ValueError(f'Unknown sort: {sort}. Known: {", ".join(SORTS)}')
    results = Results()
    if db is None:
        return results
    clauses, wanted, unwanted = parse(query)
    clauses, documents = _compounds(db, clauses), db.documents()
    scores, pages, telling, rare = _answer(db, clauses, documents)
    if len(clauses) == 1 and clauses[0].unfinished:
        # A word typed alone: the documents that hold it come before those of the longer words that it begins (PAM, Pamela).
        whole = replace(clauses[0], unfinished=False, also=tuple((words, False) for words, _ in clauses[0].also))
        for n in _cards(db, whole).keys() | _bodies(db, whole).keys():
            if n in scores:
                scores[n] += 100
    spans = [years] if years and years != 'none' and any(years) else []
    ids, starred = None if ids is None else set(ids), set(starred)
    chosen, kinds, folders, decades, states, stars = [], *(Counter() for _ in range(5))
    for number in scores:
        d = documents[number]
        if not _in_years(d['year'], wanted) or any(_in_years(d['year'], [u]) for u in unwanted):
            continue
        fails = [name for name, holds in (('kind', kind is None or d['kind'] == kind), ('folder', folder is None or any(_in_folder(p, folder) for p in d['places'])),
                                          ('years', _in_years(d['year'], spans) and (years != 'none' or d['year'] is None)), ('state', state is None or _is(d, state)),
                                          ('ids', ids is None or d['id'] in ids)) if not holds]
        if not fails:
            chosen.append(number)
        if fails in ([], ['kind']):
            kinds[d['kind']] += 1
        if fails in ([], ['folder']):
            folders.update({top(p) for p in d['places']})
        if fails in ([], ['years']):
            decades[None if d['year'] is None else d['year'] // 10 * 10] += 1
        if fails in ([], ['state']):
            states.update(s for s in STATES if _is(d, s))
        if fails in ([], ['ids']) and d['id'] in starred:
            stars[True] += 1
    results.total = len(chosen)
    results.facets = {'kind': counted(kinds), 'folder': counted(folders), 'decade': dated(decades), 'state': counted(states), 'starred': counted(stars)}
    positive = [c for c in clauses if not c.unwanted]
    _order(chosen, documents, scores if positive else None, sort)
    finders = [(c, c.finder()) for c in positive]
    chosen = chosen[offset:None if limit is None else offset + limit]
    pages |= _pages(db, [n for n in chosen if n not in pages], telling)
    found = _found(db, chosen, [c for c in positive if c.in_texts])
    results.documents = [_shown(db, documents[n], finders, pages[n][:PASSAGES]) | {'found': found[n] or sorted(pages[n][:PASSAGES])} for n in chosen]
    if positive and (not scores or rare):           # nothing whatever the filters, or a word that may be a slip
        results.did_you_mean = _nearest(db, query, rare if scores else positive, clauses, documents, len(scores))
    return results


def matching(db, query, documents):
    """Those of `documents` that answer a query, in no order: their numbers."""
    clauses, wanted, unwanted = parse(query)
    held = _answer(db, _compounds(db, clauses), documents)[0]
    return {n for n in held if _in_years(documents[n]['year'], wanted) and not any(_in_years(documents[n]['year'], [u]) for u in unwanted)}


def _order(chosen, documents, scores, sort):
    name, reverse = sort.lstrip('-'), sort.startswith('-')
    chosen.sort(key=lambda n: folded(documents[n]['title']))
    if name == 'relevance' and scores:
        chosen.sort(key=lambda n: (-scores[n], -(documents[n]['year'] or 0)), reverse=reverse)
        return
    if name == 'relevance':
        name, reverse = 'year', not reverse
    values = {n: documents[n]['path' if name == 'folder' else name] for n in chosen}
    known, missing = [n for n in chosen if values[n] is not None], [n for n in chosen if values[n] is None]
    known.sort(key=lambda n: folded(values[n]) if isinstance(values[n], str) else values[n], reverse=reverse)
    chosen[:] = known + missing


# ---------------------------------------------------------------- what is shown

def _pages(db, numbers, clauses):
    """{document: the pages that hold the most of the clauses}, for those that no page answers whole. One reading of each word's list serves them all."""
    held = {n: Counter() for n in numbers}
    for clause in clauses if held else ():
        for (number,) in db.execute('SELECT rowid FROM body WHERE body MATCH ?', (clause.in_pages(),)):
            if number >> SHIFT in held:
                held[number >> SHIFT][number & LAST] += 1
    return {n: sorted(count, key=lambda page: (-count[page], page)) for n, count in held.items()}


def _found(db, numbers, texts):
    """{document: every page that holds all the words, in order}. One reading of the words' lists for a whole answer, a part of it for one document."""
    found = {n: [] for n in numbers}
    if texts and found:
        match, first, last = ' AND '.join(c.in_pages() for c in texts), min(found) << SHIFT, max(found) + 1 << SHIFT
        for (number,) in db.execute('SELECT rowid FROM body WHERE body MATCH ? AND rowid >= ? AND rowid < ?', (match, first, last)):
            if number >> SHIFT in found:
                found[number >> SHIFT].append(number & LAST)
    return found


def _shown(db, d, finders, pages):
    title = folded(d['title'])
    shown = {name: value for name, value in d.items() if name != 'number'}
    shown['title_lit'] = _merged(span for c, find in finders if c.column in (None, 'title') for span in find(title))
    shown['passages'] = [_passage(db, d['number'], page, [find for c, find in finders if c.in_texts]) for page in pages]
    return shown


def _merged(spans):
    kept = []
    for start, end in sorted(spans):
        if kept and start <= kept[-1][1]:
            kept[-1][1] = max(end, kept[-1][1])
        else:
            kept.append([start, end])
    return kept


def _passage(db, number, page, finders):
    """The stretch of the page where most of the words stand together."""
    (packed,) = db.execute('SELECT text FROM page WHERE number = ?', (number << SHIFT | page,)).fetchone()
    text = zlib.decompress(packed).decode()
    plain = folded(text)
    hits = sorted((*span, i) for i, find in enumerate(finders) for span in find(plain))
    best, chosen = (0, 0), hits[:1]
    for i, (start, _, _) in enumerate(hits):
        near = [h for h in hits[i:i + 12] if h[1] <= start + WIDTH - 40]
        worth = len({h[2] for h in near}), len(near)
        if worth > best:
            best, chosen = worth, near
    first, last = (chosen[0][0], chosen[-1][1]) if chosen else (0, 0)
    start = max(0, first - max(20, (WIDTH - (last - first)) // 2))
    end = min(len(text), max(last, start + WIDTH))
    if start:
        start = max(text.find(' ', start, first) + 1, start) if first else 0
    if end < len(text):
        end = max(text.rfind(' ', last, end), last)
    before, after = '… ' if start else '', ' …' if end < len(text) else ''
    lit = _merged((max(s, start) - start + len(before), min(e, end) - start + len(before)) for s, e, _ in hits if s < end and e > start)
    return {'page': page, 'text': before + text[start:end] + after, 'lit': lit}


def document(db, id, query=''):
    row = db.execute('SELECT number, places, doi, pdf_title, pdf_authors, own_title, own_authors, own_year, modified FROM document WHERE id = ?', (id,)).fetchone()
    if not row or not row[1]:
        return None
    number, _, doi, pdf_title, pdf_authors, own_title, own_authors, own_year, modified = row
    clauses, documents = [c for c in _compounds(db, parse(query)[0]) if not c.unwanted], db.documents()
    texts = [c for c in clauses if c.in_texts]
    pages = _found(db, [number], texts)[number] or (sorted(_pages(db, [number], texts)[number]) if texts else [])
    d = documents[number]
    twins = [other for other in documents.values() if other['id'] in d['twins']]
    # A paper is on line before its volume is out, never after: a year later than the one of its name contradicts it.
    return _shown(db, d, [(c, c.finder()) for c in clauses], pages) | {
        'found': pages, 'doi': doi, 'pdf_title': pdf_title, 'pdf_authors': pdf_authors, 'own_authors': own_authors, 'modified': modified,
        'own_title': own_title if own_title and not _says(d['title'], own_title) else None, 'own_year': own_year if d['year'] and own_year and own_year > d['year'] else None,
        'same': [{name: other[name] for name in ('id', 'title', 'authors', 'venue', 'year', 'path')} for other in twins]}


def _says(title, own):
    """Does the title hold the words of the other one?"""
    return set(WORD.findall(folded(indexed(own)))) <= set(WORD.findall(folded(indexed(title))))


# ---------------------------------------------------------------- did you mean

def _nearest(db, query, doubtful, clauses, documents, found):
    """The query with the words that are not in the index, or hardly, replaced by their nearest neighbours; None when that finds no more."""
    query = unicodedata.normalize('NFC', query).translate(QUOTES)
    for clause in reversed(doubtful):               # from the end: the places before stay true
        if clause.exact or len(clause.words) > 1 or not clause.words[0].isalpha() or found and len(clause.words[0]) < 5:
            continue
        here = sum(share for share, _ in _bodies(db, clause).values()) + len(_cards(db, clause))
        near = _neighbour(db, folded(clause.words[0]), 20 * here)
        if near:
            start, end = list(WORD.finditer(query, *clause.span))[-1].span()
            query = query[:start] + near + query[end:]
    changed = parse(query)[0]
    if [c.words for c in changed] == [c.words for c in clauses]:
        return None
    return query if len(_answer(db, _compounds(db, changed), documents)[0]) > found else None


def _neighbour(db, word, at_least):
    """The most common word one letter away; else, for a long word, two letters away with the same beginning. Two letters out of five or six make any word of any other."""
    cuts = [(word[:i], word[i:]) for i in range(min(len(word), 30) + 1)]
    letters = 'abcdefghijklmnopqrstuvwxyz'
    near = {a + b[1:] for a, b in cuts if b} | {a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1}
    near |= {a + c + b[1:] for a, b in cuts if b for c in letters} | {a + c + b for a, b in cuts for c in letters}
    near = sorted(near - {word})
    row = db.execute(f"SELECT term FROM word WHERE term IN ({', '.join('?' * len(near))}) AND pages > ? ORDER BY pages DESC LIMIT 1", (*near, at_least)).fetchone()
    if row or len(word) < 7:
        return row and row[0]
    rows = db.execute('SELECT term, pages FROM word WHERE term > ? AND term < ? AND length(term) BETWEEN ? AND ? AND pages > ? ORDER BY pages DESC',
                      (word[0], word[0] + '\uffff', len(word) - 2, len(word) + 2, at_least))
    return next((term for term, _ in rows if len(set(word) ^ set(term)) < 5 and _distance(word, term, 2) == 2), None)


def _distance(a, b, most):
    """Letters to change, add, drop or swap with the next one; anything over `most` once it is passed."""
    before, last = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            cost = min(last[j] + 1, now[-1] + 1, last[j - 1] + (x != y))
            if before and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        if min(now) > most:
            return most + 1
        before, last = last, now
    return last[-1]
