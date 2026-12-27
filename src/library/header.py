"""What the first page of an article prints of its place: journal, volume, number, pages, year. Read in the text kept, nothing asked of anyone.

    place('… OPTICS LETTERS, VOL. 7, NO. 2, JANUARY 2003 61 A Made-up Title …', pages=8)
        -> {'journal': 'Optics Letters', 'volume': '7', 'number': '2', 'year': '2003', 'pages': '61--68'}

A journal of the table, a volume, a number, a date, side by side in any order at the head or at the foot of the page: a volume elsewhere is that of a
reference. The page is the number just before or just after them. {} when nothing sure is read.
Judged against references typed by hand for the same papers: volume 89 in 89, number 82 in 83, first page 73 in
74; the authors in the properties of the files, 32 in 32. The authors printed on the page were tried too: wrong once in eight, left out.
"""
import html
import re

from . import venues

HEAD, FOOT = 450, 450                       # characters
MONTH = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?'
DATE = rf'(?:(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?{MONTH}(?:\s*/\s*{MONTH})?(?:\s+\d{{1,2}})?,?\s*)?(?:19|20)\d\d\b'
VOLUME, NUMBER = r'\bvol(?:ume|\b\.*)?\s*(?:[a-z]{1,3}-)?\d+(?!\s+[a-z]{1,3}-\d)(?!\d)', r'\b(?:no|number)\b\.?\s*\d+(?:/\d+)?'
KINDS_OF_TEXT = r'(?:research article|letter|review article|review|article|tutorial|invited paper|memorandum)'


def _printed():
    forms = set()
    for venue in venues.TABLE.values():
        if venue.kind == 'journal':
            forms |= {venue.name, venue.short, venue.name.removeprefix('IEEE '), venue.short.removeprefix('IEEE ')}
    forms |= {'PRL', 'PRA', 'PRB', 'Appl. Phys. Lett.'}
    return '|'.join(re.escape(f).replace(r'\ ', r'\s*').replace(r'\&', '(?:&|and)') for f in sorted(forms, key=len, reverse=True))


JOURNAL = rf'(?<![A-Za-z])(?:ieee\s+)?(?:{_printed()})(?![A-Za-z])'
GAP = r'[\s,./|;:]*'
TOGETHER = re.compile(rf'(?:(?P<before>[A-Z]?\d{{1,6}})\s+(?:{KINDS_OF_TEXT}\s+)?)?(?P<all>(?:(?:{JOURNAL}|{VOLUME}|{NUMBER}|{DATE}){GAP}){{2,5}})(?:doi:\s*\S+\s*\|\s*(?:{JOURNAL})\s*)?(?P<after>[A-Z]?\d{{1,6}}(?:\s*[–-]\s*\d{{1,6}})?)?', re.I)
ARTICLE = re.compile(rf'(?P<journal>{JOURNAL})\s*\|?\s*(?P<volume>\d+)(?:,\s*|:)(?P<article>\d{{5,7}})(?:\(R\))?(?:\s*\((?P<year>(?:19|20)\d\d)\))?', re.I)
PARTS = [(name, re.compile(form, re.I)) for name, form in (('journal', JOURNAL), ('volume', VOLUME), ('number', NUMBER), ('year', DATE))]


def place(text, pages=None, second=''):
    """second: the text of the second page, where the journal is printed when the first one does not name it."""
    found = _place(text, pages)
    if not found and second and pages and pages > 1:
        found = _place(second, None)
        if found.get('pages', '0').isdigit() and len(found.get('pages', '')) < 6 and found.get('pages', '1') != '1':
            first = str(int(found['pages']) - 1)
            found['pages'] = f'{first}--{_later(first, pages)}'
        else:
            found.pop('pages', None)
    return found


def _place(text, pages):
    for part, foot in ((text[:HEAD], False), (text[HEAD:][-FOOT:], True)):
        for m in TOGETHER.finditer(part):
            found = _read(m, pages, part, foot)
            if found:
                return found
        m = ARTICLE.search(part)
        if m:
            venue = venues.find(' '.join(m['journal'].split()))
            return {name: value for name, value in (('journal', venue.name), ('volume', m['volume']), ('year', m['year']), ('pages', m['article'])) if value}
    return {}


def _read(m, pages, part, foot):
    found, rest = {}, m['all']
    for name, form in PARTS:
        one = form.search(rest)
        if one:
            found[name] = ' '.join(one[0].split())
            rest = rest[:one.start()] + '|' + rest[one.end():]
    if 'journal' not in found or 'volume' not in found:
        return None
    venue = venues.find(found['journal'])
    if not venue:
        return None
    found['journal'] = venue.name
    for name in ('volume', 'number', 'year'):
        if name in found:
            found[name] = re.search(r'\d{4}$' if name == 'year' else r'\d+(/\d+)?$', found[name])[0].replace('/', '--')
    first = _page(m, part, found, foot)
    if first and re.search(r'\D', first[1:]):
        found['pages'] = re.sub(r'\s*[–-]\s*', '--', first)
    elif first:
        found['pages'] = f'{first}--{_later(first, pages)}' if pages and pages > 1 and len(first) < 6 else first
    return found


def _page(m, part, found, foot):
    """The number at one side only; a year, or a page 1 that is that of a manuscript, is none."""
    sure = [n for n in (m['before'], m['after']) if n and n != found.get('year') and (n != '1' or found.get('number') == '1')]
    return sure[-1 if foot else 0].upper() if sure else None            # at the foot a day may come before: « 21 January 2008 / Vol. 16 … 753 »


def _later(first, pages):
    letter, number = re.fullmatch(r'([A-Z]?)(\d+)', first).groups()
    return f'{letter}{int(number) + pages - 1}'


# ------------------------------------------------------------------ the authors, the numbers of a conference paper and of arXiv

def listed(properties, surname):
    """The authors in the properties of the file: « M. Westlund;H. Sunnerud;… »; [] unless several whole names, the first being that of the file's name."""
    names = [' '.join(n.split()) for n in re.split(r'(?:\s*[;,]\s*|\s+)(?:and|&)\s+|\s*;\s*|,\s*(?!Jr)', html.unescape(html.unescape(properties or '').replace('&#x', '&#x')))]
    names = [n for n in names if n and not re.fullmatch(r'(?:Jr|Sr)\.?|II|III', n)]
    names = [re.sub(r'^(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+', '', n) for n in names]
    good = surname and len(names) > 1 and venues.bare(surname) in venues.bare(names[0]) and all(len(n.replace('.', '. ').split()) > 1 for n in names)
    return names if good else []


PAPER = re.compile(r'\b((?:M|Tu|W|Th|F|Sa|Su|We|Mo|Fr|Sp[MTW]\w?|Ne[MTW]\w?|J)[\dA-Z]{0,3}[A-Z]\.?\d{0,2}[A-Z]?\.\d{1,3}[a-z]?|[OMTWFJPN][TWMF]?[A-Z]{1,2}\d{1,3})(?:\.pdf)?\b')


def paper(text):
    """« M1J.6 », the number that stands for the pages at OFC and at the congresses of Optica."""
    m = PAPER.search(text[:200])
    return m[1] if m and re.search(r'\bOFC\b|\bOSA\b|Optica|\bNFOEC\b|\bECOC\b|\bACP\b', text[:300]) else None


def arxiv(text):
    """« 2101.00001 » or « physics/0101001 », printed in the margin of the first page."""
    m = re.search(r'\barXiv:\s*(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?', text[:4000] + ' ' + text[-600:])
    return m[1] if m else None
