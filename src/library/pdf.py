"""One PDF read by Poppler: its text page by page, mended for the index, and what it says of itself: DOI, title, authors, years."""
from collections import Counter
from dataclasses import dataclass, field, replace
from heapq import nsmallest
import html
import os
import re
import shutil
import signal
import subprocess
import time
import unicodedata
import zlib

from .letters import folded, plain
from .names import PLACE

try:
    import resource
except ImportError:         # Windows
    resource = None

LIMIT = 900                 # seconds of work for one file, however busy the machine is; of the clock on Windows
FEW_WORDS = 3               # a page, on average: under it the document is a scan, or pictures
SCAN = 'scan'               # the reason of a document whose state is ok, but whose text was read on its pictures


class Stopped(Exception):
    pass


class TooLong(Exception):
    pass


class Failed(Exception):
    """Poppler did not do its work: killed for want of memory, one of its libraries missing. It says nothing of the document."""


@dataclass
class Reading:
    state: str = 'ok'
    reason: str | None = None
    count: int | None = None                        # of pages
    size: int = 0                                   # of the file, as it was read
    pages: list = field(default_factory=list)       # one line of text a page, '' for a page without text
    doi: str | None = None
    title: str | None = None                        # the PDF's own data
    authors: str | None = None
    own_title: str | None = None                    # the same, when the first pages say it too
    own_authors: str | None = None
    years: tuple = ()                               # those the first page and the DOI give for its publication
    sketch: bytes = b''                             # what its text has in common with another one (alike)


# On Linux the program that reads dies with the one that started it, killed included.
WITH_ME = ['setpriv', '--pdeathsig', 'KILL'] if shutil.which('setpriv') else []


def _run(command, stop, limit):
    """(exit code, output, errors); the wish to stop kills it."""
    command, low = ([*WITH_ME, 'nice', '-n', '10', *command], {}) if resource else ([os.fsdecode(c) for c in command], {'creationflags': subprocess.BELOW_NORMAL_PRIORITY_CLASS})
    process, begun = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **low), time.monotonic()
    try:
        if resource:                                # SIGXCPU at the limit; SIGKILL then comes from elsewhere
            resource.prlimit(process.pid, resource.RLIMIT_CPU, (limit, limit + 5))
        while True:
            try:
                out, errors = process.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if stop():
                    raise Stopped from None
                if not resource and time.monotonic() - begun > limit:
                    raise TooLong from None
    finally:
        if process.returncode is None:
            process.kill()
            process.communicate()
    if resource and process.returncode == -signal.SIGXCPU:
        raise TooLong
    if resource and process.returncode in (-signal.SIGKILL, -signal.SIGTERM, 126, 127):
        raise Failed
    return process.returncode, out.decode('utf-8', 'replace'), errors.decode('utf-8', 'replace')


def read(path, stop=lambda: False, limit=LIMIT):
    try:
        code, text, errors = _run(['pdftotext', '-enc', 'UTF-8', path, '-'], stop, limit)
        if code and not text.strip():
            return Reading('unreadable', 'encrypted' if 'password' in errors else 'not a PDF' if 'not be a PDF' in errors else 'damaged')
        _, information, _ = _run(['pdfinfo', '-enc', 'UTF-8', path], stop, limit)
        _, xmp, _ = _run(['pdfinfo', '-meta', '-enc', 'UTF-8', path], stop, limit)
    except TooLong:
        return Reading('unreadable', 'too long to read')
    sheets = text.split('\f')
    if len(sheets) > 1 and not sheets[-1].strip():
        sheets.pop()                                # a form feed ends each page, the last one too
    about = dict(line.partition(':')[::2] for line in information.splitlines() if ':' in line)
    pages = mend(sheets, stop)
    state, reason = _legible(pages)
    doi = doi_in(sheets, ' '.join(about.get(k, '') for k in ('Title', 'Subject', 'Keywords')), xmp)
    title, authors = (_line(re.sub(r'<[^<>]{1,40}>', ' ', html.unescape(about.get(k, '')))) or None for k in ('Title', 'Author'))
    return Reading(state, reason, len(sheets), 0, pages, doi, title, authors, *owned(title, authors, pages), years_in(sheets, doi), sketch_of(pages))


def scanned(reading, text):
    """A scan with the text that a program read on its pictures (scans.py), a form feed after each page; None when it is not of these pages, or holds hardly a word. For the search: a digit
    misread would make another paper of it, so that neither a DOI nor a year is taken there."""
    sheets = text.split('\f')
    if not sheets[-1].strip():
        sheets.pop()
    pages = mend(sheets)
    if len(pages) != reading.count or _legible(pages)[0] != 'ok':
        return None
    title, authors = owned(reading.title, reading.authors, pages)
    return replace(reading, state='ok', reason=SCAN, pages=pages, own_title=title, own_authors=authors, sketch=sketch_of(pages))


def _legible(pages):
    words = re.findall(r'[^\W\d_]{3,}', ' '.join(pages))
    if len(words) < FEW_WORDS * len(pages):
        return 'no_text', None
    # Fonts without a table of letters, or a scan badly read: signs in plenty, and hardly one « the », « of », « de », « la ».
    plain = re.findall('[a-z]+', ' '.join(pages).lower())
    if len(plain) > 300 and sum(w in USUAL for w in plain) < 0.015 * len(plain):
        return 'no_text', 'no word in its letters'
    return 'ok', None


# ---------------------------------------------------------------- the text

WORD = re.compile(r'[^\W\d_]+')
HYPHENED = re.compile(r'(?<![^\W\d_])[^\W\d_]+(?:[-\u2010\u2011][^\W\d_]+)+')         # looked for from the beginning of a word only
CUT = re.compile(r'([^\W\d_])[-\u2010\u2011\u00ad]\n(?=[^\W\d_])')
AWAY = re.compile(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202f\ud800-\uf8ff\ufeff\ufffe\uffff\U00010000-\U0010ffff]')      # controls, private signs, emoji
USUAL = set('the of and to in is for with that de la le et les des un une est du par on as by we are'.split())


def _usual(text):
    words = WORD.findall(text.lower())
    return sum(w in USUAL for w in words) / len(words) if len(words) > 20 else 1


def _plain(text):
    return text if text.isascii() else ''.join(c for c in plain(text) if not unicodedata.combining(c))


def _line(text):
    return ' '.join(AWAY.sub(' ', _plain(text)).split())


def _deciphered(sheet):
    """Some fonts give the number of the glyph for its letter, 29 lower: « 7KH » for « The »."""
    if _usual(sheet) < 0.02:
        moved = ''.join(chr(ord(c) + 29) if '\x03' <= c <= 'a' and c != '\n' else c for c in sheet)
        return moved if _usual(moved) > 0.1 else sheet
    return sheet


def mend(sheets, stop=lambda: False):
    """Each page as one line. Poppler joins the words cut at a line's end: « real-time » cut there is « realtime »,
    and gets its hyphen back when the document writes it more often with it; for the others the search tries both forms."""
    sheets = [CUT.sub(r'\1', _plain(_deciphered(s))).replace('\u00ad', '') for s in sheets]
    whole = '\n'.join(sheets).lower()
    words, wanted = Counter(WORD.findall(whole)), {}
    for form, times in Counter(HYPHENED.findall(whole)).items():
        joined = re.sub(r'[-\u2010\u2011]', '', form)
        if 0 < words[joined] < times:
            wanted[joined] = [i for i, c in enumerate(form) if c in '-\u2010\u2011']

    def hyphened(word):
        text = word[0]
        for place in wanted.get(text.lower(), ()):
            text = f'{text[:place]}-{text[place:]}'
        return text

    pages = []
    for s in sheets:
        if stop():
            raise Stopped
        pages.append(_line(WORD.sub(hyphened, s) if wanted else s))
    return pages


def pairs_in(pages):
    """The compounds of two words written with a hyphen, in small letters."""
    found = {tuple(re.split('[-\u2010\u2011]', m)) for page in pages for m in HYPHENED.findall(page)}
    return frozenset((a.lower(), b.lower()) for a, b in (p for p in found if len(p) == 2))


# ---------------------------------------------------------------- the same text in another file

SHINGLE, KEPT, LOOKED_AT = 5, 64, 30                # words read together; numbers kept; first pages


def sketch_of(pages):
    """The smallest numbers among those of every five words of the first pages: two texts that share much share many of them."""
    words = re.findall(r'[^\W\d_]{3,}', ' '.join(pages[:LOOKED_AT]).lower())
    numbers = {zlib.crc32(' '.join(words[i:i + SHINGLE]).encode()) for i in range(len(words) - SHINGLE + 1)}
    return b''.join(n.to_bytes(4) for n in nsmallest(KEPT, numbers)) if len(numbers) >= KEPT else b''


def alike(a, b):
    """What two texts share, from their sketches: 0 to 1."""
    a, b = ({s[i:i + 4] for i in range(0, len(s), 4)} for s in (a, b))
    return len(set(nsmallest(KEPT, a | b)) & a & b) / KEPT


# ---------------------------------------------------------------- what the document says of itself

NOBODY = re.compile(r'\b(?:society|association|publish\w*|editors?|inc|ltd|copyright)\b', re.I)


def owned(title, authors, pages):
    """The title and the authors of the PDF's data, None for those its first pages do not say: « untitled », « user », the name of another file."""
    page = folded(' '.join(pages[:2]))
    said = {w for form in (r'[^\W_]+', r'[^\W\d_]+') for w in re.findall(form, page)}                # « Bayvel1 »: a name and its mark
    words = re.findall(r'[^\W_]+', folded(title or ''))
    names = [name.strip() for name in re.split(r'[,;&]|\band\b|\bet\b', authors or '')]
    # An author by the longest word of his name; a name begins with a capital.
    names = [max(re.findall(r'[^\W\d_]+', name), key=len, default='') for name in names if not PLACE.fullmatch(name) and not NOBODY.search(name)]
    names = [folded(n) for n in names if len(n) > 2 and not n.islower()]

    def told(these, least):
        return bool(these) and sum(w in said for w in these) >= least * len(these)
    return title if len(words) > 2 and told(words, 0.8) else None, authors if told(names, 0.6) else None


IN_BRACKETS = re.compile(r'\((?:\w{3,9} )?((?:19|20)\d\d)\)')
PUBLISHED = re.compile(r'(?:(?:©|\(c\))\s*(?:[\w.,&-]+ ){0,4}?|\b(?:published(?: online)?|publication date)\s*:?\s*(?:\d{1,2} )?(?:[^\W\d_]{3,9}\.? )?(?:\d{1,2}, )?)((?:19|20)\d\d)\b', re.I)
IN_A_DOI = re.compile(r'10\.1109/[A-Za-z-]+\d*\.((?:19|20)\d\d)\.')


def years_in(sheets, doi):
    """The years of its publication, as its DOI, a line such as « © 2017 » and the heading of its first page give them."""
    page = next((plain(s) for s in sheets[:2] if s.strip()), '')
    found = IN_A_DOI.findall(doi or '') + IN_BRACKETS.findall(page[:400]) + PUBLISHED.findall(page)
    return tuple(dict.fromkeys(map(int, found)))


# ---------------------------------------------------------------- the DOI

DOI = re.compile(r'\b10\.\d{4,9}/[^\s"<>{}|\\^`\[\]\ufffd\u27e8\u27e9]{1,200}')
NAMED = re.compile(r'(?:\bdoi\b|digital object identifier|doi\.org/)\W*$', re.I)
HAL = re.compile(r'\W{0,9}hal-\d')                    # the cover that HAL adds: « ⟨10.1140/…⟩. ⟨hal-01234567⟩ »
# A title of its own, not its line in an outline: « References ....... 45 »
REFERENCES = re.compile(r'^[^\w\n]*(?:\d+[^\w\n]+)?(?:references|bibliography|bibliographie|références|literature cited)[ \t]*[:.]?[ \t]*$', re.I | re.M)
CITED = re.compile(r'^\s*(?:\[\d+\]|\d{1,3}\.)\s')


def _dois(text):
    """[(place, DOI)], those of a right form only."""
    found = []
    for m in DOI.finditer(text):
        doi = m[0].rstrip('.,;:\'’”*$')
        while doi and doi[-1] in ')]' and doi.count('(') < doi.count(')'):
            doi = doi[:-1].rstrip('.,;:')
        cut = m[0][-1] in '.-/_(' and re.match(r'\n[a-z0-9]', text[m.end():])         # its end is on the next line
        if not cut and re.search(r'/.*\w\)?$', doi) and len(doi) < 100 and '#' not in doi:         # « …/OA_License_v1#VOR » is a licence
            found.append((m.start(), doi))
    return found


def doi_in(sheets, *data):
    """The document's own DOI, or None: a doubt gives None. The PDF's data and the first page with text; when both speak they must agree."""
    own = {doi.casefold(): doi for text in data for _, doi in _dois(text)}
    first, second = ([unicodedata.normalize('NFKC', s) for s in sheets if s.strip()] + ['', ''])[:2]
    end = REFERENCES.search(first)
    page = first[:end.start()] if end else first
    printed = {}
    for place, doi in _dois(page):
        line = page[page.rfind('\n', 0, place) + 1:place]
        if not CITED.match(line) and (place < len(page) / 4 or NAMED.search(page[max(0, place - 40):place]) or HAL.match(page, place + len(doi))):
            printed.setdefault(doi.casefold(), doi)
    if not printed:                                 # the line at the foot of every page, below a list of references that comes first
        again = {doi.casefold() for _, doi in _dois(second)}
        printed = {doi.casefold(): doi for _, doi in _dois(first) if doi.casefold() in again}
    if len(own) == 1 and (len(printed) != 1 or own.keys() == printed.keys()):
        return next(iter(own.values()))
    if len(printed) == 1 and len(own) != 1:         # several in the data: those that a reference manager left there
        return next(iter(printed.values()))
    return None
