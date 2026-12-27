"""The open services, played by the tests: made-up papers in the very shapes of their answers. No test asks the real ones."""
import json
import re
import urllib.parse

import tinypdf
from online import net

FREE = tinypdf.build(['Gain of a made-up fibre\nZoetrope amplifiers in a line.', 'The end.'], title='Gain of a made-up fibre')


def alex(title, *, doi=None, year=2018, authors=('Anne B. Martin', 'Paul Durand'), venue='Journal of Lightwave Technology', pdf=None, cited=5, words='', landing=None):
    place = {'is_oa': bool(pdf), 'landing_page_url': landing, 'pdf_url': pdf, 'source': {'display_name': venue}}
    return {'id': 'https://openalex.org/W1', 'doi': doi and f'https://doi.org/{doi}', 'title': title, 'publication_year': year, 'type': 'article', 'cited_by_count': cited,
            'authorships': [{'raw_author_name': a, 'author': {'display_name': a}} for a in authors], 'primary_location': place, 'best_oa_location': place if pdf else None, 'locations': [place],
            'abstract_inverted_index': {w: [n] for n, w in enumerate(words.split())}}


def crossref(title, doi, *, year=2018, family='Martin', holder='Journal of Lightwave Technology', kind='journal-article', **more):
    return {'DOI': doi, 'title': [title], 'type': kind, 'container-title': [holder], 'issued': {'date-parts': [[year, 3]]}, 'author': [{'given': 'Anne B.', 'family': family}], **more}


def atom(*entries):
    return ('<?xml version="1.0"?><feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/" xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">'
            f'<opensearch:totalResults>{len(entries)}</opensearch:totalResults>' + ''.join(
                f'<entry><id>http://arxiv.org/abs/{number}v2</id><title>{title}</title><published>{year}-05-01T00:00:00Z</published><summary>{words}</summary><author><name>{author}</name></author>{more}</entry>'
                for number, title, year, author, words, more in entries) + '</feed>').encode()


class Services:
    """answers: {part of a host: bytes, an object for JSON, a Failed to raise, or a function of the address}. asked: the addresses, in order."""

    def __init__(self, monkeypatch, **answers):
        self.answers, self.asked, self.files = answers, [], {}
        monkeypatch.setattr(net, 'page', self.page)
        monkeypatch.setattr(net, 'pdf', self.pdf)
        from online import sources
        for source in sources.SOURCES.values():
            monkeypatch.setattr(source, 'pause', 0)

    def page(self, url, accept=''):
        self.asked.append(url)
        host = urllib.parse.urlsplit(url).hostname
        answer = next((a for part, a in self.answers.items() if part in host.replace('-', '')), None)
        answer = answer(url) if callable(answer) else answer
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            answer = NOTHING[next(part for part in NOTHING if part in host)]
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()

    def pdf(self, url, file, told=lambda *a: None, stop=lambda: False):
        import hashlib
        self.asked.append(url)
        body = self.files.get(url, net.Failed('a page, not a PDF'))
        body = body(file, told, stop) if callable(body) else body
        if isinstance(body, Exception):
            raise body
        file.write(body)
        told(len(body), len(body))
        return hashlib.sha256(body).digest()

    def hosts(self):
        return {urllib.parse.urlsplit(url).hostname for url in self.asked}

    def given(self, part):
        """What was asked of this host, taken apart."""
        url = next(u for u in reversed(self.asked) if part in u)
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)) | {'path': urllib.parse.unquote(urllib.parse.urlsplit(url).path)}


NOTHING = {'openalex': {'meta': {'count': 0}, 'results': []}, 'crossref': {'message': {'total-results': 0, 'items': []}}, 'arxiv': atom(), 'archives-ouvertes': {'response': {'numFound': 0, 'docs': []}},
           'doaj': {'total': 0, 'results': []}, 'theses': {'totalHits': 0, 'theses': []}}
assert re.match(rb'<\?xml', NOTHING['arxiv'])
