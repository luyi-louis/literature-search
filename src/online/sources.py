"""The services that are asked, each in its own language. None wants an account nor a key; what each allows is respected (its pause between two questions).

    SOURCES['arxiv'].ask(Question('raman gain'), 0) -> (total, [Work, …])

arXiv: preprints, all with their PDF. HAL: French archives, theses included. OpenAlex: nearly everything, and where each free PDF is. Crossref: what the publishers
register, hence the journals that want an account. DOAJ: the journals in open access. theses.fr: the French theses.
"""
from dataclasses import dataclass, field
import html
import json
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

from library.search import parse, spellings

from . import net

EACH = 25                                   # papers asked at once of each service
TEXT, ABSTRACT, NAMES = 500, 4000, 300      # characters kept of a title or a name, of an abstract; authors kept: an answer may hold anything


@dataclass
class Work:
    """A paper as a service tells it; None or empty: it does not say."""
    title: str
    authors: list = field(default_factory=list)     # « Anne B. Martin »
    year: int | None = None
    venue: str | None = None
    kind: str = 'article'                           # article, book, thesis, other
    doi: str | None = None
    arxiv: str | None = None
    page: str | None = None                         # where a person reads about it
    pdfs: list = field(default_factory=list)        # where the PDF is free, the surest first
    abstract: str = ''
    cited: int | None = None                        # by how many papers


class Question:
    """What is typed in the field, in the forms of the library's search: words, "phrases", -without, author:, title:, venue:, year:2002-2010; or a DOI, a number of arXiv."""

    def __init__(self, text):
        self.text = ' '.join(text.split())
        self.clauses, self.years, self.not_years = parse(self.text)
        doi = re.search(r'10\.\d{4,9}/[^\s"<>]+', self.text)
        self.doi = doi[0].rstrip('.,;)') if doi else None
        number = re.search(r'(?:arxiv[:./]\s?|abs/|^)(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?\b', self.text, re.I)
        self.arxiv = number[1] if number and (not self.doi or 'arxiv' in self.doi.lower()) else None
        if self.arxiv:
            self.doi = None
        self.wanted = [c for c in self.clauses if not c.unwanted]

    @classmethod
    def of(cls, question, clauses):
        """The same, of these clauses alone."""
        part = cls('')
        part.clauses, part.wanted = clauses, [c for c in clauses if not c.unwanted]
        return part

    def __bool__(self):
        return bool(self.doi or self.arxiv or self.wanted)

    def lucene(self, columns, year=None, no='NOT'):
        """In the language that most of them speak. columns: the names of their fields by ours, '' for anywhere; a list: any of them. year: how a span of years is written."""
        def one(clause):
            words = [[w] for w in clause.words] if clause.exact else [spellings(w) for w in clause.words]
            forms = [' '.join(w[min(i, len(w) - 1)] for w in words) for i in range(max(map(len, words)))]
            forms = [f'"{f}"' if ' ' in f else f for f in dict.fromkeys(forms)]
            names = columns.get(clause.column) or columns.get(None) or ''
            names = names if isinstance(names, list) else [names]
            told = [f'{name}:{f}' if name else f for name in names for f in forms]
            return told[0] if len(told) == 1 else f'({" OR ".join(told)})'
        asked = ' AND '.join(one(c) for c in self.wanted) + ''.join(f' {no} {one(c)}' for c in self.clauses if c.unwanted)
        return asked + ''.join(f' AND {year(first or 1000, last or 9999)}' for first, last in self.years if year)

    def plain(self, *columns):
        """The words alone, those of these columns, for a service that weighs them by itself."""
        return ' '.join(' '.join(c.words) for c in self.wanted if (c.column or None) in columns)

    def span(self):
        """The years wanted, in one span: (first, last), either may be None."""
        first, last = [a for a, _ in self.years if a], [b for _, b in self.years if b]
        return max(first, default=None), min(last, default=None)


@dataclass
class Source:
    name: str
    host: str
    address: object                         # (question, first) -> what follows https://host, or None when it cannot be asked this
    read: object                            # bytes -> (total, [Work, …])
    pause: float = 1.0                      # seconds between two questions
    accept: str = 'application/json'
    last: float = 0.0
    turn: object = field(default_factory=threading.Lock)

    def ask(self, question, first=0):
        address = self.address(question, first)
        if address is None:
            return 0, []
        with self.turn:                     # one at a time, as they all ask
            time.sleep(max(0.0, self.last + self.pause - time.monotonic()))
            try:
                body = net.page(f'https://{self.host}{address}', self.accept)
            finally:
                self.last = time.monotonic()
        try:
            total, works = self.read(body)
            if type(total) is not int or total < 0:
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, ET.ParseError):
            raise net.Failed('answered something not understood') from None
        works = [w for w in works[:2 * EACH] if w.title]
        for w in works:
            w.authors = [name for name in w.authors[:NAMES] if re.search(r'\w', name)]
            w.year = w.year if type(w.year) is int and 1400 <= w.year <= 2200 else None
            w.cited = w.cited if type(w.cited) is int and 0 <= w.cited < 10 ** 8 else None
        return total, works


def _query(path, **given):
    return path + '?' + urllib.parse.urlencode({k: v for k, v in given.items() if v not in (None, '')})


def text(value, most=TEXT):
    """One line, without the signs of a page."""
    if isinstance(value, list):
        value = value[0] if value else ''
    value = value[:8 * most] if isinstance(value, str) else ''
    value = html.unescape(re.sub(r'</?[A-Za-z][^<>]{0,200}>', ' ' if '<p' in value or '<jats' in value else '', value))
    return ' '.join(re.sub('[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\ufeff\ud800-\udfff]', ' ', value).split())[:most]


def _abstract(value):
    return re.sub(r'^(abstract|summary|résumé)[\s:.]+(?=[A-ZÀ-Ý])', '', text(value, ABSTRACT), flags=re.I)


def _year(value):
    found = re.search(r'\b(1[5-9]|20)\d\d\b', str(value or '')[:TEXT])
    return int(found[0]) if found else None


def _doi(value):
    found = re.search(r'10\.\d{4,9}/\S+', value[:TEXT]) if isinstance(value, str) else None
    return found[0].rstrip('.,; ') if found else None


def of_arxiv(*values):
    """The number of arXiv in an address or a DOI: « 1804.03226 », without its version."""
    for value in values:
        found = re.search(r'arxiv(?:\.org/(?:abs|pdf)/|[.:])(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})', value[:TEXT], re.I) if isinstance(value, str) else None
        if found:
            return found[1]


def _link(value):
    return value.strip() if isinstance(value, str) and len(value) < 2000 and re.match(r'https?://\S+$', value.strip()) else None


# ---------------------------------------------------------------- arXiv

ATOM = {'a': 'http://www.w3.org/2005/Atom', 'x': 'http://arxiv.org/schemas/atom', 'o': 'http://a9.com/-/spec/opensearch/1.1/'}


def _arxiv(q, first):
    if q.arxiv:
        return _query('/api/query', id_list=q.arxiv)
    if q.doi:
        return _query('/api/query', search_query=f'doi:"{q.doi}"', max_results=EACH)
    asked = q.lucene({None: 'all', 'authors': 'au', 'title': 'ti', 'venue': 'jr'}, lambda a, b: f'submittedDate:[{a}01010000 TO {b}12312359]', 'ANDNOT')
    return _query('/api/query', search_query=asked, start=first, max_results=EACH, sortBy='relevance')


def _read_arxiv(body):
    if b'<!DOCTYPE' in body or not body.lstrip().startswith(b'<') or b'\0' in body or re.match(rb'\s*<\?xml[^>]*encoding\s*=\s*.(?!utf-8)', body, re.I):       # a few letters of it may fill the memory
        raise ValueError
    feed, works = ET.fromstring(body), []
    for entry in feed.iterfind('a:entry', ATOM):
        def said(name):
            return text(entry.findtext(name, '', ATOM))
        number = of_arxiv(said('a:id'))
        if number:
            works.append(Work(said('a:title'), [text(a.text) for a in entry.iterfind('a:author/a:name', ATOM)], _year(said('a:published')), _journal(said('x:journal_ref')) or 'arXiv', 'article',
                              _doi(said('x:doi')), number, f'https://arxiv.org/abs/{number}', [f'https://arxiv.org/pdf/{number}'], _abstract(said('a:summary'))))
    return int(feed.findtext('o:totalResults', '0', ATOM)), works


def _journal(reference):
    """« Phys. Rev. Applied 7, 034021 (2017) » is Phys. Rev. Applied."""
    return re.split(r'[,;(]|\s+(?:vol|no|pp?)\b|\s+\d', reference, maxsplit=1, flags=re.I)[0].strip(' .') or None


# ---------------------------------------------------------------- OpenAlex

ALEX = 'id,doi,title,publication_year,type,authorships,primary_location,best_oa_location,locations,abstract_inverted_index,cited_by_count'
ALEX_KINDS = {'book': 'book', 'monograph': 'book', 'dissertation': 'thesis', 'article': 'article', 'preprint': 'article', 'review': 'article', 'letter': 'article', 'conference-paper': 'article',
              'book-chapter': 'article', 'proceedings-article': 'article'}


def _openalex(q, first):
    if q.doi or q.arxiv:
        return _query('/works', filter=f'doi:{(q.doi or "10.48550/arxiv." + q.arxiv).lower()}', select=ALEX)
    by = {name: Question.of(q, [c for c in q.clauses if c.column == name]) for name in (None, 'authors', 'title')}
    a, b = q.span()
    kept = [f'{field}.search:{part.lucene({name: ""})}' for (name, part), field in zip(by.items(), ('title_and_abstract', 'raw_author_name', 'title')) if part.wanted]
    if not kept:
        return None
    return _query('/works', filter=','.join(kept + [f'publication_year:{a or ""}-{b or ""}'] * bool(a or b)), select=ALEX, per_page=EACH, page=first // EACH + 1)


def _read_openalex(body):
    found, works = json.loads(body), []
    for w in found['results']:
        places = [p for p in (w.get('best_oa_location'), w.get('primary_location'), *(w.get('locations') or [])) if p]
        pdfs = [p['pdf_url'] for p in places if p.get('is_oa') and _link(p.get('pdf_url'))]
        number = of_arxiv(w.get('doi'), *(p.get('landing_page_url') for p in places))
        first = w.get('primary_location') or {}
        words = sorted((n, word) for word, ns in (w.get('abstract_inverted_index') or {}).items() for n in ns)
        works.append(Work(text(w.get('title')), [text(a.get('raw_author_name') or (a.get('author') or {}).get('display_name')) for a in w.get('authorships') or []], w.get('publication_year'),
                          text((first.get('source') or {}).get('display_name') or first.get('raw_source_name')) or None, ALEX_KINDS.get(w.get('type'), 'other'), _doi(w.get('doi')), number,
                          next((_link(p.get('landing_page_url')) for p in places if _link(p.get('landing_page_url'))), None), list(dict.fromkeys(pdfs)), _abstract(' '.join(word for _, word in words)), w.get('cited_by_count')))
    return found['meta']['count'], works


# ---------------------------------------------------------------- Crossref

CROSSREF = 'DOI,title,subtitle,author,container-title,event,issued,published-print,type,publisher,abstract,link,license,is-referenced-by-count'
CROSSREF_KINDS = {'book': 'book', 'monograph': 'book', 'edited-book': 'book', 'reference-book': 'book', 'dissertation': 'thesis', 'journal-article': 'article', 'proceedings-article': 'article',
                  'book-chapter': 'article', 'posted-content': 'article', 'report': 'other'}


def _crossref(q, first):
    if q.arxiv:
        return None
    if q.doi:
        return _query('/works', filter=f'doi:{q.doi}', select=CROSSREF)
    a, b = q.span()
    given = {'query.bibliographic': q.plain(None, 'title'), 'query.author': q.plain('authors'), 'query.container-title': q.plain('venue'),
             'filter': ','.join(filter(None, (f'from-pub-date:{a}' if a else '', f'until-pub-date:{b}' if b else ''))), 'select': CROSSREF, 'rows': EACH, 'offset': first}
    return _query('/works', **given)


def _read_crossref(body):
    found, works = json.loads(body)['message'], []
    for w in found['items']:
        if w.get('type') in ('component', 'journal', 'journal-issue', 'grant', 'peer-review'):
            continue
        year = next((parts[0][0] for parts in ((w.get(name) or {}).get('date-parts') for name in ('published-print', 'issued')) if parts and parts[0] and parts[0][0]), None)
        free = any('creativecommons.org' in (li.get('URL') or '') for li in w.get('license') or [])
        pdfs = [li['URL'] for li in w.get('link') or [] if free and li.get('content-type') == 'application/pdf' and _link(li.get('URL'))]
        people = [text(p.get('name')) or f'{text(p.get("given"))} {text(p.get("family"))}'.strip() for p in w.get('author') or []]
        holder = text(w.get('container-title')) or text((w.get('event') or {}).get('name')) or (text(w.get('publisher')) if w.get('type') in ('monograph', 'book', 'edited-book', 'dissertation') else '')
        title = ': '.join(filter(None, (text(w.get('title')), text(w.get('subtitle')))))
        works.append(Work(title, [p for p in people if p], year, holder or None, CROSSREF_KINDS.get(w.get('type'), 'other'), _doi(w.get('DOI')), of_arxiv(w.get('DOI')), None, pdfs, _abstract(w.get('abstract')), w.get('is-referenced-by-count')))
    return found['total-results'], works


# ---------------------------------------------------------------- HAL

HAL = 'halId_s,title_s,subTitle_s,authFullName_s,producedDateY_i,doiId_s,arxivId_s,journalTitle_s,conferenceTitle_s,bookTitle_s,authorityInstitution_s,docType_s,fileMain_s,uri_s,abstract_s'


def _hal(q, first):
    if q.doi or q.arxiv:
        asked = f'doiId_s:"{q.doi}"' if q.doi else f'arxivId_s:"{q.arxiv}"'
    else:
        asked = q.lucene({None: '', 'authors': 'authFullName_t', 'title': 'title_t', 'venue': ['journalTitle_t', 'conferenceTitle_t']}, lambda a, b: f'producedDateY_i:[{a} TO {b}]')
    return _query('/search/', q=asked, rows=EACH, start=first, wt='json', fl=HAL)


def _read_hal(body):
    found, works = json.loads(body)['response'], []
    for w in found['docs']:
        kind = {'THESE': 'thesis', 'HDR': 'thesis', 'OUV': 'book', 'DOUV': 'book', 'ART': 'article', 'COMM': 'article', 'COUV': 'article', 'PREPRINT': 'article', 'UNDEFINED': 'article', 'LECTURE': 'other'}.get(w.get('docType_s'), 'other')
        venue = w.get('journalTitle_s') or w.get('conferenceTitle_s') or w.get('bookTitle_s') or (w.get('authorityInstitution_s') if kind == 'thesis' else None)
        file = _link(w.get('fileMain_s'))
        works.append(Work(text(w.get('title_s')), [text(a) for a in w.get('authFullName_s') or []], w.get('producedDateY_i'), text(venue) or 'HAL', kind, _doi(w.get('doiId_s')), w.get('arxivId_s') or None,
                          _link(w.get('uri_s')), [file] if file else [], _abstract(w.get('abstract_s'))))
    return found['numFound'], works


# ---------------------------------------------------------------- DOAJ

def _doaj(q, first):
    if q.arxiv:
        return None
    asked = f'doi:"{q.doi}"' if q.doi else q.lucene({None: ['bibjson.title', 'bibjson.abstract', 'bibjson.keywords'], 'authors': 'bibjson.author.name', 'title': 'bibjson.title', 'venue': 'bibjson.journal.title'},
                                                    lambda a, b: f'bibjson.year:[{a} TO {b}]')
    return _query('/api/search/articles/' + urllib.parse.quote(asked, safe=''), pageSize=EACH, page=first // EACH + 1)


def _read_doaj(body):
    found, works = json.loads(body), []
    for w in found['results']:
        w = w['bibjson']
        links = [_link(li.get('url')) for li in w.get('link') or [] if _link(li.get('url'))]
        doi = next((_doi(i.get('id')) for i in w.get('identifier') or [] if (i.get('type') or '').lower() == 'doi'), None)
        works.append(Work(text(w.get('title')), [text(a.get('name')) for a in w.get('author') or []], _year(w.get('year')), text((w.get('journal') or {}).get('title')) or None, 'article', doi, None,
                          links[0] if links else None, [li for li in links if re.search(r'\.pdf$|/pdf\b', li, re.I)], _abstract(w.get('abstract'))))
    return found['total'], works


# ---------------------------------------------------------------- theses.fr

def _theses(q, first):
    if q.doi or q.arxiv:
        return None
    words = q.plain(None, 'title', 'authors')
    return _query('/api/v1/theses/recherche/', q=words, debut=first, nombre=EACH) if words else None


def _read_theses(body):
    found, works = json.loads(body), []
    for w in found['theses']:
        if w.get('status') == 'soutenue':
            works.append(Work(text(w.get('titrePrincipal')), [f'{text(a.get("prenom"))} {text(a.get("nom"))}'.strip() for a in w.get('auteurs') or []], _year(w.get('dateSoutenance')),
                              text(w.get('etabSoutenanceN')) or None, 'thesis', _doi(w.get('doi')), None, f'https://theses.fr/{urllib.parse.quote(str(w["id"]), safe="")}'))
    return found['totalHits'], works


SOURCES = {
    'openalex': Source('OpenAlex', 'api.openalex.org', _openalex, _read_openalex, 0.2),
    'crossref': Source('Crossref', 'api.crossref.org', _crossref, _read_crossref, 1.0),
    'arxiv': Source('arXiv', 'export.arxiv.org', _arxiv, _read_arxiv, 3.0, 'application/atom+xml'),
    'hal': Source('HAL', 'api.archives-ouvertes.fr', _hal, _read_hal, 0.5),
    'doaj': Source('DOAJ', 'doaj.org', _doaj, _read_doaj, 0.5),
    'theses': Source('theses.fr', 'theses.fr', _theses, _read_theses, 1.0),
}
