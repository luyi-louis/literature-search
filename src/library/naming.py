"""The names of the library, « (2023, Name, OECC) Title.pdf », and what a PDF says for its own. Nothing is written here, nothing asked of any service.

    follows('(2018, Zhang, ACP) Title.pdf') -> True             a month may follow the year: « 2018-10 »
    propose(path, 'Papers/Zhang ACP18 title.pdf') -> {'state': 'sure' | 'check', 'year': 2018, 'author': 'Zhang', 'venue': 'ACP', 'title': '…', 'why': 'venue', …}
    file_name(that) -> '(2018, Zhang, ACP) Title.pdf'          « s.d. », « s.a. », « s.i. » for a year, an author, a venue that nobody knows

The title comes from the data of the PDF or from the largest letters of its first page, and must be printed there; the year and the venue from its DOI, its heading, its
foot; the first author is read under the title in two ways that ignore each other, the place of the words on the page and the order of the text. What the former name
says counts as a witness. « sure »: two witnesses agree for each, and none says otherwise; else « check », with what is to be looked at in `why`.
"""
from datetime import date
import difflib
import html
import re
import subprocess
import unicodedata

from . import header, names, pdf, venues
from .letters import folded

FORM = re.compile(r'\((?:\d{4}(?:-\d\d)?|s\.d\.), [^,()]+, [^,()]+\) \S.*', re.S)
NOBODY = {'year': 's.d.', 'author': 's.a.', 'venue': 's.i.'}
WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
RANK = re.compile(r'^\W*(?:line\s*\d+\s*:?\s*)?(?:1\s*st\b\W*)?', re.I)              # « line 1: 1st Name », left there by the model of the IEEE
MARKS = re.compile(r'[\d*†‡§¶#,;∗⋆✉].*$')
NOT_A_NAME = re.compile(r'\b(?:univ|instit|laborator|lab\b|college|school|dep(?:artmen)?t|faculty|corporation|inc\b|ltd|cent(?:er|re)|research|technolog|engineering|scien|academy'
                        r'|state|national|e-?mail|abstract|photonic|electronic|optic|communication|information|network|invited|paper)', re.I)
PARTICLES = {'de', 'da', 'dal', 'das', 'di', 'do', 'dos', 'du', 'del', 'della', 'der', 'den', 'des', 'la', 'le', 'van', 'von', 'ter', 'el', 'al', 'bin'}
FAMILIES = set('''bai cai cao chen cheng cui dai deng ding dong du fan fang feng fu gao gong gu guo han hao he hou hu huang jia jiang jin kang kong lai lei li liang liao lin liu long lu luo ma
    mao meng mo pan peng qian qin qiu ren shao shen shi song su sun tan tang tian tu wan wang wei wen wu xia xiang xiao xie xiong xu xue yan yang yao ye yi yin yu yuan zeng zhan zhang zhao zheng
    zhong zhou zhu zou zuo'''.split())
MARGIN = re.compile(r'©\s*(?:19|20)\d\d|\bdoi:\s*10\.', re.I)                 # the line of the publisher, up the margin, that falls between title and authors
SMALL_CAPITALS = re.compile(r'\b([^\W\d_]) (?=[^\W\d_]{2,}\b)')               # « M IRA O LDENBROOK », as Optica sets its authors
SPARE = {'“': "'", '”': "'", '"': "'", '/': '-', '\\': '-', '|': '-', '*': '', '?': '', '<': '', '>': ''}         # what Windows refuses in a name
LONGEST = 240                                                                 # bytes: 255 at most on the discs, less what a copy adds


def follows(name):
    return bool(FORM.fullmatch(names.stem(unicodedata.normalize('NFC', name))))


def file_name(row, end='.pdf'):
    def clean(text):
        return ' '.join(''.join(SPARE.get(c, c) for c in re.sub(r'\s*:\s*', ' - ', ' '.join(str(text).split())) if c >= ' ').split())
    title = clean(row['title']).rstrip('. ')
    head = '({}) '.format(', '.join(' '.join(re.sub('[,()]', ' ', clean(row.get(k) or '')).split()) or nobody for k, nobody in NOBODY.items()))
    while len((head + title + end).encode()) > LONGEST and title:
        title = title.rpartition(' ')[0] or title[:-1]
    return head + title + end


# ---------------------------------------------------------------- what the page prints

def letters(text):
    return re.sub(r'[\W_]', '', folded(text))


def plain_title(text):
    """« Mach&#x2013;Zehnder in H<inf>2</inf>O »: codes and tags of the publisher taken off."""
    text = re.sub(r'/spl (\w+)/', lambda m: {'times': '×', 'mu': 'µ', 'lambda': 'λ'}.get(m[1], ''), text or '')
    return ' '.join(re.sub(r'</?(?:inf|sup|sub|i|b|tex|tex-math|mml:\w+)\b[^>]*>', '', html.unescape(html.unescape(text)), flags=re.I).split())


def _title_ends(parts, wanted, limit):
    """(likeness, how many parts, from the first, make the title)"""
    got, best = '', (0, 0)
    for n, part in enumerate(parts[:limit], 1):
        got += letters(part)
        if len(got) > 0.6 * len(wanted):
            best = max(best, (difflib.SequenceMatcher(None, got, wanted, autojunk=False).ratio(), n), key=lambda b: b[0])
        if len(got) > 1.4 * len(wanted):
            break
    return best


def _under(parts, title, limit, starts):
    """Where the title ends among the parts, None when it is not there."""
    wanted = letters(title)
    found = [(*_title_ends(parts[i:], wanted, limit), i) for i in starts]
    likeness, n, i = max(found, key=lambda f: (f[0], -f[2]), default=(0, 0, 0))
    return (i, i + n) if likeness >= 0.85 else None


def tidy_name(text):
    text = ' '.join(text.split())
    if len(SMALL_CAPITALS.findall(text)) > 1 and text.isupper():
        text = SMALL_CAPITALS.sub(r'\1', text)
    text = MARKS.sub('', RANK.sub('', text))
    return ' '.join(re.sub(r"[^\w.\-'’ ]", ' ', re.split(r'\s+(?:and|&)\s+', text, flags=re.I)[0]).split())


def _level(words):
    """Not those that go up the margin."""
    return [w for w in words if len(w[4]) < 4 or w[3] - w[1] < 1.5 * (w[2] - w[0])]


def by_place(words, title):
    """The words of the first line under the title, from the left, up to a comma, a mark or a wide gap."""
    wanted = letters(title)
    words = _level(words)
    starts = [i for i, w in enumerate(words) if letters(w[4]) and wanted.startswith(letters(w[4])[:5])][:30]
    span = _under([w[4] for w in words], title, 60, starts)
    if not span:
        return ''
    of_title = words[slice(*span)]
    low, size = max(w[3] for w in of_title), max(w[3] - w[1] for w in of_title)
    after = [w for w in words if w[1] > low - 0.35 * size and re.search(r'\w', w[4])]            # on the page, wherever the text puts them
    top = min((w[1] for w in after), default=0)
    line, right = [], None
    for x, y, end, _, word in sorted(w for w in after if abs(w[1] - top) < 5):
        if right is not None and x - right > 14:
            break
        line.append(word)
        right = end
        if re.search(r'[,;\d*†‡]$', word) and len(tidy_name(' '.join(line)).split()) > 1:
            break
    return tidy_name(' '.join(line))


def by_order(text, title):
    """The line that follows the title in the text."""
    lines = [line for line in text.splitlines() if re.search(r'[^\W\d_]{2}', line) and not MARGIN.search(line)]
    span = _under(lines, title, 7, [i for i, line in enumerate(lines) if letters(title).startswith(letters(line)[:8])][:12])
    return tidy_name(lines[span[1]]) if span and span[1] < len(lines) else ''


def largest(words):
    """The title as it is set: the largest letters of the upper part of the page, three words at least, that are not the name of a journal."""
    words = [w for w in _level(words) if w[4].strip()]
    foot = max((w[3] for w in words), default=0)
    blocks, last = [], None
    for w in words:
        size = w[3] - w[1]
        if last is None or abs(size - last[0]) > 0.08 * last[0] or w[1] - last[1] > 2.2 * size or last[1] - w[1] > 0.6 * size:
            blocks.append([size, w[1], []])
        blocks[-1][2].append(w[4])
        last = size, w[1]
    good = [(size, -top, ' '.join(text)) for size, top, text in blocks if top < 0.6 * foot and len(re.findall(r'[^\W\d_]{2,}', ' '.join(text))) > 2 and len(letters(' '.join(text))) > 14
            and not venues.find(' '.join(text)) and len(text) < 31]
    return max(good, default=(0, 0, ''))[2]


def is_name(name, title):
    words = name.split()
    return (2 <= len(words) <= 5 and not NOT_A_NAME.search(name) and all(w[0].isupper() or w in PARTICLES for w in words)
            and letters(name) not in letters(title))


def family(name):
    """The last word, with the particles before it: « Jan de Vries » is de Vries, « QASEM » Qasem."""
    words = re.sub(r'(?:\s+(?:Jr|Sr|II|III)\.?)+$', '', name).split()
    first = len(words) - 1
    while first > 1 and words[first - 1].casefold() in PARTICLES:
        first -= 1
    last = words[-1]
    return ' '.join([*words[first:-1], last.title() if last.isupper() or last.islower() else last])


IN_A_DOI = re.compile(r'10\.(?:1109|1364|1038)/([A-Za-z-]+|\d{1,4}(?=\.\d{4,})|s\d{5}(?=-))\d*[.-]')
PHYSICAL = re.compile(r'10\.1103/(PhysRev[A-Za-z]*|RevModPhys)\.')
# The codes of the publishers that are not those of the table of venues.
CODES = {'LPT': 'PTL', '68': 'PTL', '50': 'JLT', '3': 'JQE', '49': 'JSAC', '2944': 'JSTQE', 'MCOM': 'ComMag', 'LCOMM': 'CommL', 'COMST': 'IEEE Communications Surveys & Tutorials', 'TCOMM': 'TCOM', 'LSP': 'SPL',
         'GLOCOM': 'GLOBECOM', 'OPEX': 'OE', 'TBC': 'TransBroad', 'nphoton': 'nat.phot', 's41566': 'nat.phot', 's41377': 'LSA', 's41598': 'nat.sci.rep', 's41467': 'nat.com', 'ncomms': 'nat.com',
         's41586': 'nat', 'nature': 'nat', 's41567': 'Nature Physics', 'nphys': 'Nature Physics', 'srep': 'nat.sci.rep'}
MEETING = re.compile(r'\b(ECOC|OFC(?:/NFOEC)?|OECC|CLEO|ICTON|ACP|IPC|OFS|GLOBECOM|ICASSP|ISIT)\b(?:/[A-Z]+)?[\s,’\']*((?:19|20)\d\d)\b|\b((?:19|20)\d\d)\s+(?:[A-Z][\w-]+ ){0,9}?\(?(ECOC|OFC|OECC|CLEO|ICTON|ACP|IPC)\b')


def printed_place(text, doi):
    """(venue as the library writes it, years) from the DOI, the heading, the foot; '' and [] when nothing is sure."""
    line = ' '.join(text.split())
    code, journal = IN_A_DOI.match(doi or ''), header.place(line)
    meeting = MEETING.search(line[:400]) or MEETING.search(line[-400:])
    physical = PHYSICAL.match(doi or '')
    said = [code and CODES.get(code[1], code[1]), physical and re.sub('(?<=[a-z])(?=[A-Z])', ' ', physical[1]), journal.get('journal'), meeting and (meeting[1] or meeting[4])]
    venue = next(filter(None, map(venues.find, filter(None, said))), None)
    preprint = None if venue else header.arxiv(line)
    years = [int(y) for y in (journal.get('year'), meeting and (meeting[2] or meeting[3])) if y] + sorted(pdf.years_in([text], doi), reverse=True)
    if preprint and re.match(r'\d{4}\.', preprint):
        years.append(2000 + int(preprint[:2]))
    return (venues.codes(venue) or [venue.short])[0] if venue else 'arXiv' if preprint else '', list(dict.fromkeys(years))


# ---------------------------------------------------------------- what the former name says

PLACE_AND_YEAR = re.compile(r"([^\W\d_][^\W\d_.\-]{1,11})[ ']?((?:19|20)\d\d|\d\d)(?![\d-])")


def _whole(year):
    year = int(year)
    return year if year > 99 else year + (2000 if year <= date.today().year % 100 + 1 else 1900)


def said(place):
    """{year, author, venue, title}, '' for what is not there, and `rest`, the words of its bracket that are none of them for sure: « (Bly, JLT 2021) Title », « 10-13 (Riverside, Bly, 2010) Title », « Title Bly JLT09 »."""
    name = names.tidy(names.stem(place.rpartition('/')[2]))
    lead = re.match(r'(\d{1,4}-\d{1,4}) (?=\()', name)                          # pages of a journal, put first to sort them
    if lead:
        name = name[lead.end():]
    known = names.suggest(name)
    found = {'year': known.year or '', 'author': known.authors or '', 'venue': known.venue or '', 'title': known.title or (name if names.telling(name) else ''), 'rest': []}
    bracket = names.BRACKET.fullmatch(name)
    if bracket and not all(found[k] for k in ('year', 'author', 'venue', 'title')):
        rest = []
        for part in filter(None, map(str.strip, bracket[1].split(','))):
            both = PLACE_AND_YEAR.fullmatch(part)
            if both and part not in (found['venue'], found['author']):
                found['year'], part = found['year'] or _whole(both[2]), both[1]
            if venues.find(part):
                found['venue'] = found['venue'] or part
            elif re.fullmatch(r'\d{4}', part):
                found['year'] = found['year'] or int(part)
            elif part.casefold() not in names.UNKNOWN and part not in (found['venue'], found['author']) and not names.PLACE.fullmatch(part):
                rest.append(part)
        if not found['author'] and len(rest) == 1:
            found['author'] = names._capital(rest[0])
        elif not found['author']:
            found['rest'] = rest
        found['title'] = names.tidy(bracket[2])
    elif not bracket:
        for both in PLACE_AND_YEAR.finditer(name):
            if venues.find(both[1]):
                found['venue'], found['year'] = found['venue'] or both[1], found['year'] or _whole(both[2])
    if lead and found['title']:
        found['title'] += f', p. {lead[1]}'
    return found


def _tell(one, other):
    """The share of the words of a former name that a title holds: « Quiet lines Bly JLT09 » tells its own."""
    one, other = (set(re.findall(r'[^\W_]{3,}', folded(t))) for t in (one, other))
    return len(one & other) / len(one) if one and other else 0


# ---------------------------------------------------------------- the two together

def proposal(file, title, data, words, text, former=None):
    """One line, from what the PDF prints and what its former name says."""
    known, page = former or dict.fromkeys(('year', 'author', 'venue', 'title'), '') | {'rest': []}, letters(text)
    if len(known['rest']) == 2 and len(there := [part for part in known['rest'] if letters(part) in page]) == 1:         # « (Riverside, Bly, 2010) »: the author is printed
        known = known | {'author': there[0], 'venue': known['venue'] or next(part for part in known['rest'] if part != there[0])}
    why, title, set_large = [], plain_title(title), plain_title(largest(words))
    told = letters(title) and len(letters(title)) > 9 and (letters(title) in page or _under(text.splitlines(), title, 7, range(min(40, len(text.splitlines())))))
    if not told and set_large:
        title, told = set_large, former is not None and _tell(known['title'], set_large) >= 0.6
    if known['title'] and (_tell(known['title'], title) < 0.6 and _tell(title, known['title']) < 0.6 or len(re.findall(r'[^\W_]{3,}', known['title'])) < 3):
        title, told = known['title'], letters(known['title']) in page and len(letters(known['title'])) > 14
    if not title or not told:
        why.append('title')

    doi = pdf.doi_in([text], data)
    venue, years = printed_place(text, doi)
    a, b = (by_place(words, title), by_order(text, title)) if title else ('', '')
    good = [n for n in (a, b) if is_name(n, title)]
    name = good[0] if good else ''
    author = family(name) if name else ''
    former_words = letters(file.rpartition('/')[2])
    if known['author'] and letters(known['author']) in page:                    # typed by the user, and printed
        if author and letters(author) != letters(known['author']) and letters(known['author']) not in letters(name):
            why.append('author')
        author = known['author']
    elif known['author']:
        author = known['author'] if not name else author
        why.append('author')
    elif not (author and former is not None and len(letters(author)) > 3 and letters(author) in former_words):
        if letters(a) != letters(b) or len(good) < 2:
            why.append('author')
        elif name.split()[0].casefold() in FAMILIES and len(name.split()) == 2:
            why.append('family name first?')

    year = known['year'] or (years[0] if years else '')
    if known['year'] and years and min(abs(y - known['year']) for y in years) > 1:              # on line one year, in its volume the next
        year = years[0]
        why.append('year')
    elif not year:
        why.append('year')
    typed = venues.find(known['venue']) if known['venue'] else None
    if known['venue'] and venue and typed != venues.find(venue):
        why.append('venue')
    elif not venue and (not known['venue'] or known['venue'] in known['rest']):         # one that no table knows, told from the author by elimination
        why.append('venue')
    venue = venue or known['venue']
    return {'state': 'check' if why else 'sure', 'file': file, 'year': year, 'author': author, 'venue': venue,
            'title': title or names.tidy(names.stem(file.rpartition('/')[2])), 'printed': name or a or b, 'why': ', '.join(why), 'doi': doi or ''}


def _out(*command):
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def read(path, place=None):
    """What this PDF says of itself; with `place`, its former name is heard too."""
    data = _out('pdfinfo', str(path))
    title = re.search(r'^Title:[ \t]*(.*)$', data, re.M)
    boxes = _out('pdftotext', '-l', '1', '-bbox', str(path), '-')
    words = [(*map(float, w[:4]), html.unescape(w[4])) for w in WORD.findall(boxes)]
    return proposal(place or path.name, title[1] if title else '', data, words, _out('pdftotext', '-l', '1', str(path), '-'), said(place) if place else None)


def propose(path, place):
    return read(path, place)
