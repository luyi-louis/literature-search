"""One form for every reference, the form of a thesis made regular.

    @article{AB-Martin2016,                         initials of the first author, a dash, the name, the year
        author       = {Martin, Anne B. and Durand, Paul},      « Last, First », joined by « and »
        title        = {Made-up Title on {WDM} Links},          as published; what must keep its capitals between braces
        journal      = {J. Lightwave Technol.},     one writing for each journal and each conference (venues.py)
        volume       = {18},
        number       = {6},
        pages        = {61--74},                    two dashes
        year         = {2016},
        doi          = {10.1000/made.up}            the DOI alone, never a link; no url beside it
    }

Every « = » in one column, 80 characters at most in a line: a long title takes several, the authors are cut between two names.

of(document, …) -> (entry, notes)        read(text) -> entries        standard(entry) -> (entry, notes)        write(entry) -> text
Letters are written as such (é, ü), for biber. A field that is not known is absent, and a note names it: nothing is invented.
"""
import html
import re
import unicodedata
from pathlib import Path

from . import header, venues

FIELDS = {                                  # in their order; what a kind of document does not list is dropped, and said
    'article': ('author', 'title', 'journal', 'volume', 'number', 'pages', 'year', 'doi', 'eprint', 'eprinttype', 'url', 'note'),
    'inproceedings': ('author', 'title', 'booktitle', 'pages', 'year', 'doi', 'url', 'note'),
    'book': ('author', 'editor', 'title', 'edition', 'volume', 'series', 'publisher', 'address', 'year', 'isbn', 'doi', 'url', 'note'),
    'incollection': ('author', 'title', 'booktitle', 'editor', 'edition', 'chapter', 'pages', 'publisher', 'address', 'year', 'isbn', 'doi', 'url', 'note'),
    'phdthesis': ('author', 'title', 'school', 'type', 'year', 'doi', 'url', 'note'),
    'techreport': ('author', 'title', 'institution', 'type', 'number', 'year', 'doi', 'url', 'note'),
    'misc': ('author', 'title', 'howpublished', 'year', 'eprint', 'eprinttype', 'doi', 'url', 'note'),
}
KINDS = {'conference': 'inproceedings', 'inbook': 'incollection', 'online': 'misc', 'electronic': 'misc', 'www': 'misc', 'unpublished': 'misc', 'thesis': 'phdthesis',
         'report': 'techreport', 'mastersthesis': 'phdthesis', 'proceedings': 'book', 'manual': 'misc', 'booklet': 'misc', 'periodical': 'misc'}
NEEDED = {'article': ('author', 'title', 'journal', 'volume', 'pages', 'year'), 'inproceedings': ('author', 'title', 'booktitle', 'year'), 'book': ('author', 'title', 'publisher', 'year'),
          'incollection': ('author', 'title', 'booktitle', 'publisher', 'year'), 'phdthesis': ('author', 'title', 'school', 'year'), 'techreport': ('author', 'title', 'institution', 'year'),
          'misc': ('author', 'title', 'year')}
SMALL = {'a', 'an', 'the', 'on', 'of', 'in', 'for', 'and', 'to', 'with', 'by', 'from', 'using', 'le', 'la', 'les', 'l', 'un', 'une', 'de', 'des', 'du', 'd', 'et', 'en', 'sur'}
NAMES = """Alamouti Bayes Bayesian Bell Bragg Brillouin Ethernet Euler Fabry Fourier Fresnel Gauss Gaussian Godard Gordon Haus Hermite Hilbert Jones Kalman Kerr Kramers Kronig Lagrange
Laguerre Lorentzian Mach Manakov Markov Maxwell Monte Carlo Mueller Nyquist Perot Pockels Poincaré Poisson Raman Rayleigh Reed Sagnac Schrödinger Shannon Solomon Stokes Taylor Turing Viterbi
Volterra Wiener Zehnder""".split()
WIDTH, LONGEST = 80, 12                     # characters in a line; the longest name of a field: howpublished
UNIT = re.compile(r'[GTM](b|bit|baud|bps|sample|symbol)s?')
PARTICLES = {'van', 'von', 'de', 'der', 'den', 'da', 'di', 'del', 'della', 'dal', 'dos', 'du', 'la', 'le', 'ten', 'ter', 'el', 'al', 'bin', 'ben'}
ACCENTS = {'`': '\u0300', "'": '\u0301', '^': '\u0302', '~': '\u0303', '=': '\u0304', 'u': '\u0306', '.': '\u0307', '"': '\u0308', 'r': '\u030a', 'H': '\u030b', 'v': '\u030c', 'c': '\u0327', 'k': '\u0328'}
LETTERS = {'ss': 'ß', 'o': 'ø', 'O': 'Ø', 'l': 'ł', 'L': 'Ł', 'ae': 'æ', 'AE': 'Æ', 'oe': 'œ', 'OE': 'Œ', 'aa': 'å', 'AA': 'Å', 'i': 'ı', 'j': 'ȷ'}


# ------------------------------------------------------------------ reading

def read(text):
    """[(kind, key, {field: value})]: braces and quotes, strings joined by #, @string; comments and what is broken are passed over."""
    return [entry for _, _, entry, _ in _entries(text)]


def _entries(text):
    """(where it begins, where it ends, entry, what its fields repeat) of each; the end is None when something in it was not understood."""
    found, strings, at = [], {}, 0
    while True:
        start = re.compile(r'@\s*(\w+)\s*[{(]').search(text, at)
        if not start:
            return found
        line = text.rfind('\n', 0, start.start()) + 1
        at = start.end()
        if text[line:start.start()].lstrip().startswith('%'):
            continue
        kind = start[1].lower()
        if kind in ('comment', 'preamble'):
            continue
        key = re.compile(r'\s*([^\s,={}"]+)\s*,').match(text, at)
        if kind != 'string' and not key:
            continue
        at, fields, twice = key.end() if key and kind != 'string' else at, {}, []
        while True:
            name = re.compile(r'[\s,]*([A-Za-z][\w:+\-]*)\s*=\s*').match(text, at)
            if not name:
                break
            value, at = _value(text, name.end(), strings)
            if fields.setdefault(name[1].lower(), value) != value:
                twice.append((name[1].lower(), value))
        if kind == 'string':
            strings.update(fields)
        else:
            end = re.compile(r'[\s,]*[})]').match(text, at)
            found.append((start.start(), end.end() if end else None, (kind, key[1], fields), twice))


def _value(text, at, strings):
    parts = []
    while True:
        if text[at:at + 1] in ('{', '"'):
            closing, depth, begin = '}' if text[at] == '{' else '"', 0, at + 1
            at += 1
            while at < len(text):
                c = text[at]
                if c == '\\':
                    at += 2
                    continue
                if c == closing and not depth:
                    break
                depth += (c == '{') - (c == '}')
                at += 1
            parts.append(text[begin:at])
            at += 1
        else:
            word = re.compile(r'[^\s,#}]*').match(text, at)
            parts.append(strings.get(word[0].lower(), word[0]))
            at = word.end()
        more = re.compile(r'\s*#\s*').match(text, at)
        if not more:
            return re.sub(r'[ \t\r\n]+', ' ', ''.join(parts)).strip(' '), at          # a thin or an unbreakable space stays
        at = more.end()


def letters(text):
    """The LaTeX of an accent, a dash or a sign, as the letter it prints."""
    def accent(m):
        letter = {'\\i': 'i', '\\j': 'j'}.get(m[2], m[2])
        return unicodedata.normalize('NFC', letter + ACCENTS[m[1]])
    text = re.sub(r'\{?\\([`\'^~=."])\s*\{?(\\[ij](?![A-Za-z])|[A-Za-z])\}?\}?', accent, text)
    text = re.sub(r'\{?\\([uvHckr])(?:\s+|\s*\{)(\\[ij]|[A-Za-z])\}{0,2}', accent, text)
    text = re.sub(r'\{?\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L)(?![A-Za-z])\s*(?:\{\})?\}?', lambda m: LETTERS[m[1]], text)
    text = re.sub(r'\\([&%#_])', r'\1', text).replace('---', '—').replace('~', ' ')
    return ' '.join(unicodedata.normalize('NFC', text).split())


# ------------------------------------------------------------------ one form

def standard(entry, *, full_names=False):
    """The entry in the one form, and what is to be looked at: ['volume is missing', …]. full_names: journals written in full."""
    kind, key, given = entry
    notes, f = [], {name: letters(value) for name, value in given.items() if value.strip(' {}')}
    kind = KINDS.get(kind, kind if kind in FIELDS else 'misc')
    if 'date' in f and 'year' not in f:
        f['year'] = f['date']
    if 'year' in f:
        year = re.search(r'\b(1[5-9]|20)\d\d\b', f['year'])
        f['year'] = year[0] if year else notes.append(f'year not understood: {f["year"]}')
    for old, new in (('journaltitle', 'journal'), ('issue', 'number'), ('location', 'address'), ('organization', 'publisher')):
        if old in f:
            f.setdefault(new, f[old])
    kind = _venue(kind, f, notes, full_names)
    for who in ('author', 'editor'):
        if who in f:
            f[who] = ' and '.join(people(f[who]))
    if 'title' in f:
        f['title'] = title(f['title'])
    for name in ('publisher', 'school', 'institution', 'address', 'series', 'howpublished', 'booktitle', 'journal'):
        if f.get(name):
            f[name] = _safe(f[name].replace('{', '').replace('}', ''))
    if f.get('pages'):
        f['pages'] = re.sub(r'(?<=\w)\s*[-‐‑–—]+\s*(?=\w)', '--', f['pages']) if re.fullmatch(r'[A-Za-z]*\d+\s*[-‐‑–—]+\s*[A-Za-z]*\d+', f['pages']) else f['pages']
    if f.get('edition'):
        f['edition'] = re.sub(r'\s*(ed\.?|edition)$', '', f['edition'], flags=re.I)
    _identifiers(f, notes)
    notes += [f'{name} missing' for name in NEEDED[kind] if not f.get(name) and not (name == 'author' and f.get('editor'))]
    return (kind, key, {name: f[name] for name in FIELDS[kind] if f.get(name)}), notes


def _venue(kind, f, notes, full_names):
    """journal or booktitle in its one writing; an article of a conference, a paper of arXiv, take the kind they are."""
    holder = 'journal' if kind == 'article' else 'booktitle'
    said = f.get(holder) or f.get({'journal': 'booktitle', 'booktitle': 'journal'}[holder])
    if kind not in ('article', 'inproceedings') or not said:
        return kind
    said = said.strip('{} ')
    venue = venues.find(said)
    f.pop('journal', None)
    f.pop('booktitle', None)
    if venue is None:
        f[holder] = said
        notes.append(f'{holder} not in the table: {said}')
        return kind
    if venue.kind == 'preprint':
        number = re.search(r'\d{4}\.\d{4,5}|[a-z\-]+/\d{7}', ' '.join(f.get(n, '') for n in ('eprint', 'doi', 'url', 'volume', 'pages', 'note')) + ' ' + said)
        if number:
            f.update(eprint=number[0], eprinttype='arxiv')      # biblatex's name for archiveprefix, which would not fit before the « = »
        else:
            f['howpublished'] = 'arXiv'
        return 'misc'
    kind = 'article' if venue.kind == 'journal' else 'inproceedings'
    f['journal' if kind == 'article' else 'booktitle'] = venue.name if full_names else venue.short
    return kind


def _identifiers(f, notes):
    link = re.compile(r'^(https?://)?(dx\.|www\.)?doi\.org/|^doi:\s*', re.I)
    if 'doi' not in f and link.match(f.get('url', '')):
        f['doi'] = f['url']
    if 'doi' in f:
        doi = link.sub('', f['doi'].replace('{', '').replace('}', '')).rstrip('.,; ')
        if re.fullmatch(r'10\.\d{4,9}/\S+', doi):
            f['doi'] = doi
            f.pop('url', None)
        else:
            notes.append(f'not a DOI: {f.pop("doi")}')
    if f.get('url') and not re.match(r'https?://', f['url']):
        f['url'] = 'https://' + f['url']


def people(text):
    """['Martin, Anne', …]; a body between braces, a single word and « others » as they are."""
    out = []
    for name in re.split(r'(?:^|(?<![\s,;])[\s,;]+)(?:and|AND)\s+|(?<!\s)\s*;\s*', text.strip()):
        name = re.sub(r'(?<=\w)- (?=\w)', '-', ' '.join(name.split()))             # a name cut at the end of a line
        more = re.search(r',?\s+et\.? al\.?$', name)
        if more:
            name = name[:more.start()]
        if name.lower().rstrip('.') in ('others', 'et al'):
            out.append('others')
        elif re.fullmatch(r'\{.*\}', name):
            out.append('{' + name.strip('{}') + '}')
        elif name:
            last, first = _split(name.replace('{', '').replace('}', ''))
            out.append(f'{last}, {first}' if first else last)
        if more:
            out.append('others')
    return out


def _split(name):
    if ',' in name:
        last, first = (part.strip() for part in name.split(',', 1))
    else:
        words = name.split()
        at = len(words) - 1
        if at > 1 and words[at].rstrip('.').lower() in ('jr', 'sr', 'ii', 'iii'):
            at -= 1
        while at > 1 and words[at - 1].lower() in PARTICLES:
            at -= 1
        last, first = ' '.join(words[at:]), ' '.join(words[:at])
    if name.isupper() and len(last) > 3:                    # « ANTONIO MECOZZI », not « OFS »
        last, first = (re.sub(r"[^\W\d_]+", lambda m: m[0].capitalize(), part) if len(part) > 3 else part for part in (last, first))
    return last, re.sub(r'(?<=\w\.)(?=[^\W\d_])', ' ', first)                   # « A.R. » -> « A. R. »


def kept(word):
    """Is it wrong in small letters? WDM, 16QAM, dB, GBd, « O » of O-band, Raman; not « Haul » of Long-Haul."""
    capitals = sum(c.isupper() for c in word)
    return bool(capitals > 1 or (capitals and (any(c.isdigit() for c in word) or not word[0].isupper() or (len(word) == 1 and word not in 'AI') or UNIT.fullmatch(word)))
                or re.sub(r"['’]s?$", '', word) in NAMES)


def title(text):
    """Braces around what must keep its capitals: PDM-QPSK, 16QAM, Gb/s, Raman. Those there go, but around mathematics."""
    parts = re.split(r'(\$[^$]*\$)', text)
    def guard(word):
        core = word.strip('{}()[],:;.?!«»"“”\'’')
        return word.replace(core, '{' + core + '}', 1) if core and any(map(kept, re.split(r'[-‐–—/+]', core))) else word
    shout = sum(c.islower() for c in text) < 0.1 * sum(c.isalpha() for c in text)               # a title all in capitals has no acronym to show
    done = [part if part.startswith('$') else _safe(part.replace('{', '').replace('}', '')) for part in parts]
    return ''.join(part if part.startswith('$') or shout else re.sub(r'\S+', lambda m: guard(m[0]), part) for part in done).rstrip('. ')


def _safe(text):
    return re.sub(r'(?<!\\)([&%#_])', r'\\\1', re.sub(r'(?<!\\)[~^]|\\(?![&%#_$A-Za-z])', ' ', text))


# ------------------------------------------------------------------ the key, the text

WITHOUT = str.maketrans({'ø': 'o', 'Ø': 'O', 'ł': 'l', 'Ł': 'L', 'ß': 'ss', 'æ': 'ae', 'Æ': 'AE', 'œ': 'oe', 'Œ': 'OE', 'ı': 'i'})


def plain(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.translate(WITHOUT)) if not unicodedata.combining(c))


def key(fields, taken=()):
    """« AB-Martin2016 »; taken already: « AB-Martin2016-WDM », the first acronym or word of the title that tells it from the others."""
    first = re.split(r'\s+and\s+', fields.get('author') or fields.get('editor') or '')[0]
    last, _, given = first.partition(',')
    initials = ''.join(part[0] for part in re.split(r'[\s.\-‐]+', plain(re.sub(r'\([^)]*\)', '', given))) if part[:1].isalpha()).upper()
    words = [w for w in re.findall(r'[A-Za-z0-9]+', plain(fields.get('title', ''))) if w.lower() not in SMALL]
    name = re.sub(r'[^A-Za-z0-9]', '', plain(last)) or (words[0].capitalize() if words else 'Anonymous')
    base = f'{initials}-{name}{fields.get("year", "")}' if initials else f'{name}{fields.get("year", "")}'
    if base not in taken:
        return base
    tails = [w for w in words if sum(c.isupper() for c in w) > 1] + [w.capitalize() for w in words if sum(c.isupper() for c in w) < 2]
    return next((k for k in (f'{base}-{tail}' for tail in tails) if k not in taken), None) or next(k for k in (f'{base}-{n}' for n in range(2, 999)) if k not in taken)


def write(entry, twice=()):
    kind, name, fields = entry
    return f'@{kind}{{{name},\n' + ',\n'.join(_field(field, value) for field, value in [*fields.items(), *twice]) + '\n}\n'


def _field(name, value):
    begin = f'    {name:<{LONGEST}} = {{'
    parts = re.split(r'(?<=\sand) ', value) if name in ('author', 'editor') else [value] if name in ('doi', 'url', 'eprint', 'file') else value.split(' ')
    room, lines = WIDTH - len(begin), ['']
    parts = [word for part in parts for word in (part.split(' ') if len(part) > room else [part])]
    parts[-1] += '}'
    for n, part in enumerate(parts):
        comma = n == len(parts) - 1                         # the one that follows the last brace
        if lines[-1] and len(lines[-1]) + 1 + len(part) + comma > room:
            lines.append(part)
        else:
            lines[-1] += ' ' * bool(lines[-1]) + part
    return begin + ('\n' + ' ' * len(begin)).join(lines)


def _again(text, how):
    """The file with each entry written again by how(entry, what its fields repeat) -> text; what is between the entries stays, and so does an entry that was not understood."""
    out, at = [], 0
    for begin, end, entry, twice in _entries(text):
        if end is not None:
            out += [text[at:begin], how(entry, twice).rstrip('\n')]
            at = end
    return ''.join(out) + text[at:]


def aligned(text):
    """A .bib file laid out as here, its values untouched."""
    return _again(text, write)


def whole(text):
    """A .bib file in the one form, in its order: (text, entries, those to look at, each under a comment that says why)."""
    count, seen, to_see = 0, set(), 0

    def one(entry, twice):
        nonlocal count, to_see
        (kind, name, fields), notes = standard(entry)
        if name in seen:
            notes.append('this key is there twice')
        notes += [f'{field} there twice: {value}' for field, value in twice]
        wanted = key(fields)
        mine, right = (re.match(r'([A-Za-z])[A-Za-z]{0,3}-([^-]+\d{4})', k) for k in (name, wanted))
        if mine and right and [g.lower() for g in mine.groups()] != [g.lower() for g in right.groups()]:             # not for an initial left out
            notes.append(f'the authors and the year say {wanted}')
        seen.add(name)
        to_see += bool(notes)
        count += 1
        return ''.join(f'% {note}\n' for note in notes) + write((kind, name, fields))
    text = _again(text, one)
    return text, count, to_see


# ------------------------------------------------------------------ a document of the library, and the references typed already

class Own:
    """The entries of the user's own .bib files, found by DOI or by title; read again when a file changes, never written."""

    def __init__(self, paths=()):
        self.paths, self._seen, self._by = [Path(p) for p in paths], None, {}

    def find(self, doi, title):
        seen = tuple(_stamp(p) for p in self.paths)
        if seen != self._seen:
            self._by, self._seen = {}, seen
            for path in self.paths:
                try:
                    entries = read(path.read_text('utf-8', 'replace'))
                except OSError:
                    continue
                for entry in entries:
                    for name in (_doi(entry[2].get('doi', '')), flat(entry[2].get('title', ''))):
                        if name:
                            self._by.setdefault(name, entry)
        return self._by.get(_doi(doi or '')) or self._by.get(flat(title or ''))


def _stamp(path):
    try:
        state = path.stat()
        return state.st_mtime_ns, state.st_size
    except OSError:
        return None


def _doi(text):
    m = re.search(r'10\.\d{4,9}/\S+', text)
    return m[0].rstrip('.,;{} ').lower() if m else ''


def _flat_name(name):
    return re.sub(r'[^a-z]', '', plain(name.partition(',')[0]).lower())


def flat(text):
    flat = re.sub(r'[^a-z0-9]', '', plain(letters(text)).lower())
    return flat if len(flat) > 11 else ''


REGISTERED = {'journal-article': 'article', 'proceedings-article': 'inproceedings', 'book-chapter': 'incollection', 'book-section': 'incollection', 'dissertation': 'phdthesis', 'report': 'techreport',
              **dict.fromkeys(('book', 'monograph', 'edited-book', 'reference-book', 'proceedings'), 'book')}


def registered(work):
    """(kind, fields) of what Crossref answers for a DOI (its « message »)."""
    def flat(value):
        value = value[0] if isinstance(value, list) and value else value
        return ' '.join(html.unescape(re.sub(r'<[^<>]*>', '', value)).split()) if isinstance(value, str) else ''
    def names(who):
        people_ = (('{' + flat(p['name']) + '}') if p.get('name') else f'{flat(p.get("family"))}, {flat(p.get("given"))}'.strip(', ') for p in work.get(who) or [])
        return ' and '.join(name for name in people_ if name.strip('{}'))
    kind = REGISTERED.get(work.get('type'), 'misc')
    when = next((parts[0][0] for parts in ((work.get(name) or {}).get('date-parts') for name in ('published-print', 'issued')) if parts and parts[0] and parts[0][0]), '')
    holder, publisher = flat(work.get('container-title')) or flat((work.get('event') or {}).get('name')), flat(work.get('publisher'))
    f = {'author': names('author'), 'editor': names('editor') if kind in ('book', 'incollection') else '', 'title': flat(work.get('title')), 'year': str(when), 'volume': flat(work.get('volume')),
         'number': flat(work.get('issue')), 'pages': flat(work.get('page')) or flat(work.get('article-number')), 'doi': flat(work.get('DOI')),
         {'article': 'journal', 'inproceedings': 'booktitle', 'incollection': 'booktitle'}.get(kind, 'series'): holder,
         {'phdthesis': 'school', 'techreport': 'institution', 'misc': 'howpublished'}.get(kind, 'publisher'): publisher}
    return kind, {name: value for name, value in f.items() if value}


def _alike(one, other):
    """Two writings of one title, one of them perhaps cut or without its small words?"""
    one, other = ({w for w in re.findall(r'[a-z0-9]+', plain(letters(t)).lower()) if len(w) > 2} for t in (one or '', other or ''))
    return bool(one and other) and len(one & other) >= 0.5 * min(len(one), len(other))


def of(document, text='', properties='', own=None, taken=(), full_names=False, second='', known=None):
    """The entry of a document, and what is to be looked at. In this order: what the user typed, what Crossref answered (known: registered()), what the first page
    prints, what the name of the file says.

    document: title, authors (the first alone), venue, year, doi, kind, pages; text, second: its first two pages; properties: the authors of the file's properties.
    """
    printed = header.place(text, document['pages'], second)
    typed = own.find(document['doi'], document['title']) if own else None
    wrong = [f'Crossref gives another title to this DOI: {known[1].get("title", "none")}'] if known and not _alike(document['title'], known[1].get('title')) else []
    known = None if wrong else known        # the DOI of a paper this one cites
    if typed:
        kind, name, f = typed
        more = known[1] if known and known[0] == KINDS.get(kind, kind) else {}
        f = {**{k: v for k, v in printed.items() if k in ('volume', 'number', 'pages') and KINDS.get(kind, kind) == 'article'}, **({'doi': document['doi']} if document['doi'] else {}),
             **{k: v for k, v in more.items() if k != 'publisher' or kind == 'book'}, **{k: v for k, v in f.items() if v.strip(' {}')}}
        entry, notes = standard((kind, name, f), full_names=full_names)
        there, said = (standard(('article', '', more))[0][2], 'at Crossref') if more else (printed, 'on the page')
        for field in ('volume', 'number', 'year') + (('pages',) if more else ()):
            if entry[0] == 'article' and there.get(field) and entry[2].get(field) not in (None, there[field]):
                notes.append(f'{field}: {entry[2][field]} in your file, {there[field]} {said}')
        listed = more.get('author') or ' and '.join(header.listed(properties, document['authors']))
        names = [[_flat_name(n) for n in people(who)] for who in (entry[2].get('author', ''), listed)]
        if names[1] and names[0] != names[1] and 'others' not in names[0]:
            notes.append(f'other authors {"at Crossref" if more.get("author") else "in the PDF"}: ' + ', '.join(n.partition(',')[0] for n in people(listed)))
        return entry, notes + wrong
    if known:
        kind, f = known
        if kind == 'misc' and f.get('howpublished') and venues.find(f['howpublished']):     # a preprint: the server that holds it
            f = {**f, 'howpublished': venues.find(f['howpublished']).short}
        (kind, _, f), notes = standard((kind, '', {**f, 'doi': document['doi'] or f.get('doi', '')}), full_names=full_names)
        return (kind, key(f, taken), f), notes
    f = {'title': document['title'] or '', 'year': str(document['year'] or ''), 'doi': document['doi'] or ''}
    several = header.listed(properties, document['authors'])
    f['author'] = ' and '.join(several) or re.sub(r'\s*(?:&|\bet\b(?!\.? al)|\band\b)\s*', ' and ', document['authors'] or '')
    kind, venue = document['kind'], venues.find(document['venue'])
    if printed or venue:
        kind = 'article'                    # _venue makes a conference paper of it, or a preprint
        f.update({'journal': document['venue'] or ''} | printed)
        if not printed and venue.kind == 'conference':
            f['pages'] = header.paper(text) or ''
        if venue and venue.kind == 'preprint' and not printed:
            f['eprint'] = header.arxiv(text) or ''
    else:
        kind = {'article': 'article', 'book': 'book', 'thesis': 'phdthesis'}.get(kind, 'misc')
        f[{'article': 'journal', 'book': 'publisher', 'phdthesis': 'school'}.get(kind, 'howpublished')] = document['venue'] or ''
    (kind, _, f), notes = standard((kind, '', f), full_names=full_names)
    if not several and f.get('author') and kind in ('article', 'inproceedings', 'misc') and ' and ' not in f['author']:
        notes.insert(0, 'only the first author is known')
    return (kind, key(f, taken), f), notes + wrong
