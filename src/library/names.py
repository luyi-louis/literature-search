"""Year, authors, venue, title and kind read in the name of a file and of its folders. What is not written there is None.

    (2018, Zhang, ACP) Title.pdf      ( ENSSAT, NAME ) Title.pdf      (Name, 2020) Title.pdf      (s.d., s.a., ENS) Title.pdf
    Zhang et al. - 2018 - Title.pdf   (as Zotero and Mendeley write it)
"""
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
import re
import unicodedata

KINDS = {'article': 'article articles papers publications', 'book': 'book books livres textbooks', 'course': 'course courses cours lectures', 'thesis': 'thesis theses thèse thèses'}
KINDS = {word: kind for kind, words in KINDS.items() for word in words.split()}

# Without a year in front, the order of name and institution varies: an institution or a publisher known as such tells them apart.
PLACE = re.compile(r"""
    x | ens(ta|sat|ib|ea|ma)?\b.* | enib | tpt? | imt\b.* | iogs | insa\b.* | espci | esiee | supelec | centrale\b.* | upmc | ueb | ujf | ubo | ulm | uqam | ipr
    | mit | epfl | ethz? | dtu | tu[ -].* | tue | ucl[ab]? | ucs[bcd] | nasa | cern | cea | cnrs | nptel | ieee | osa | spie\b.* | itu | delft | stanford
    | harvard | berkeley | cambridge | oxford | coursera | [up]-\w+ | .*\b(uni|univ|universit[a-zé]*|[ée]cole|institut\w*|polytech\w*|politecnico|coll[èe]ge
    | lyc[ée]e | t[ée]l[ée]com | acad[ée]mi[ae] )\b.* | t[ée]l[ée]com ?paris(tech)?
    | .*\b(press | [ée]ditions | springer | wiley | elsevier | dunod | pearson | intech(open)? | mcgraw[- ]hill | prentice[- ]hall | artech\ house | masson | ellipses)\b.*
    """, re.X | re.I)
UNKNOWN = {'s.d.', 's.d', 's.a.', 's.a', 's.i.', 's.i', 's.é.', 's.e.', 's.l.', 's.n.', 'n.d.', 'anon', 'anonymous', 'unknown', 'inconnu', ''}
UNTITLED = {'no title', 'untitled', 'sans titre'}
STATE = re.compile(r'(?:final|draft|copy|copie|new|old|revised|corrected|corrig[ée]e?|signed|sign[ée]e?|scan(?:ned)?|print|preprint|unpublished|version.*|part\b.*|vol\b.*)', re.I)          # « (Final) Report » is by nobody
REMARK = re.compile(r'(?:^|\s+)(?:notes?|draft|ppt|slides|poster|copie|tech spec)$', re.I)
YEAR = re.compile(r'(\d{4})(?:-\d\d){0,2}')
BRACKET = re.compile(r'\s*\(([^()]*)\)\s*(.*)', re.S)
CUT = re.compile(r'\s*\((\d{4}[^,()]*,[^,()]+,\s*[\w&.-]*\.)\s+([^()]+)')          # « (2020, Name, nat. Title », the bracket lost
DASHES = re.compile(r'([^\W\d_][^\d/]{0,80}?) - ((?:1[5-9]|20)\d\d) - (.+)', re.S)         # « Zhang et al. - 2018 - Title »
FOLDER = re.compile(r'(.+?) ---? (.+)')                                       # « ENSSAT --- NAME »


@dataclass(frozen=True)
class Suggestion:
    year: int | None = None
    authors: str | None = None
    venue: str | None = None
    title: str | None = None
    kind: str = 'other'


def tidy(text):
    """One line, composed accents, spaces for underscores; a title cut short by its dash says so."""
    text = re.sub('[\ufb00-\ufb06]', lambda m: unicodedata.normalize('NFKC', m[0]), text)                # ﬁ, ﬂ copied from a PDF
    text = ' '.join(re.sub('[\x00-\x1f\U00010000-\U0010ffff]', ' ', unicodedata.normalize('NFC', text)).replace('_', ' ').split())
    return re.sub(r'(\w)-$', r'\1…', text).strip(' -')


def stem(name):
    return re.sub(r'\.pdf$', '', name, flags=re.I)


def _year(text):
    found = YEAR.fullmatch(text)
    return int(found[1]) if found and 1500 <= int(found[1]) <= date.today().year + 1 else None


def _capital(name):
    """« dal forno » is Dal Forno; a name with a capital somewhere is left as it was typed."""
    return name.title() if name and name.islower() else name


def _fields(bracket):
    """(year, authors, venue) of what stands between the brackets."""
    parts = [REMARK.sub('', part.strip()) if part.strip() else '' for part in tidy(bracket).split(',')]
    year = next((y for y in map(_year, parts) if y), None)
    in_order = bool(YEAR.fullmatch(parts[0])) or parts[0].casefold() in ('s.d.', 's.d', 'n.d.')
    if in_order:
        # (year, authors, venue): a place is held by « s.a. », a remark such as « draft » holds none.
        rest = [p for p, whole in zip(parts[1:], bracket.split(',')[1:]) if p or not whole.strip()]
        authors, venue = (rest + ['', ''])[:2]
        if len(rest) == 1 and PLACE.fullmatch(authors):
            authors, venue = '', authors
    else:
        rest = [p for p in parts if p and not p[0].isdigit() and not re.fullmatch(r'[A-Z]+\d+', p)]
        places = [p for p in rest if PLACE.fullmatch(p)]
        names = [p for p in rest if p not in places]
        venue = places[0] if len(places) == 1 else ''
        authors = names[0] if len(names) == 1 and not (len(parts) == 1 and STATE.fullmatch(names[0])) else ''
        if not (venue or authors) and bracket[:1] == ' ' and len(rest) > 1 and rest[1].isupper():
            venue, authors = rest[:2]                                       # « ( Place, NAME ) », always written so with a space
    known = [None if p.casefold() in UNKNOWN or not re.search(r'[^\W\d_]', p) else p for p in (authors, venue)]
    return year, _capital(known[0]), known[1]


def telling(name):
    """Do words make this name, or is it the number of a publisher (« 1-s2.0-S0030401820304567-main »)?"""
    return len(re.findall(r'[^\W\d_]{3,}', name)) > 2


def _split(name):
    """((year, authors, venue), title) of a name that begins with a bracket; else None."""
    found = BRACKET.fullmatch(name) or CUT.fullmatch(name)
    return (_fields(found[1]), tidy(found[2]) or None) if found else None


def _dashed(name):
    """The same of « Zhang et al. - 2018 - Title »; « Unknown - 2018 - No Title » when nothing was known."""
    found = DASHES.fullmatch(tidy(name))
    if found:
        authors = re.sub(r'\s+et\.? al\.?$', '', found[1])
        return (_year(found[2]), None if authors.casefold() in UNKNOWN else authors, None), None if found[3].casefold() in UNTITLED else found[3]


def suggest(relative_path):
    *folders, name = PurePosixPath(unicodedata.normalize('NFC', relative_path)).parts
    kind = 'other'
    for folder in reversed(folders):
        kind = KINDS.get(re.split(r'[_ ]', folder.casefold())[-1] if '_' in folder else folder.casefold(), 'other')         # « B___S_Articles », « Articles »
        if kind != 'other':
            break
    split = _dashed(stem(name)) or _split(stem(name))
    if split:
        return Suggestion(*split[0], split[1], kind)
    # A chapter, a problem sheet: whose it is stands in the name of its folder.
    for folder in reversed(folders):
        split = _split(folder)
        if split:
            return Suggestion(*split[0], None, kind)
        found = FOLDER.fullmatch(tidy(folder))
        if found and PLACE.fullmatch(found[1]):
            return Suggestion(None, _capital(found[2]), found[1], None, kind)
    return Suggestion(kind=kind)
