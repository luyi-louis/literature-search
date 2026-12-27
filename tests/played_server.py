"""The application's server, as it is, but the open services are played (services.py): what the tests of the page start. Same options as src/interface/server.py.

The words typed choose the play: « nobody » is known by no service, « broken » fails at all of them, « slow » waits for the last one.
"""
import json
import pathlib
import sys
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'lib'), str(ROOT / 'tests')]
from interface import crossref, documents, server  # noqa: E402
from online import net, sources  # noqa: E402
import services  # noqa: E402

TITLES = [f'Gain of the made-up fibre number {n}' for n in range(1, 61)]


def page(url, accept=''):
    at = urllib.parse.urlsplit(url)
    words, given = urllib.parse.unquote_plus(at.query + at.path).lower(), dict(urllib.parse.parse_qsl(at.query))
    if 'broken' in words:
        raise net.Failed('could not be reached')
    if 'openalex' in at.hostname and 'nobody' not in words:
        first = (int(given['page']) - 1) * 25
        papers = [services.alex(t, doi=f'10.1000/gain.{n}', year=1990 + n % 30, cited=100 - n, pdf=f'https://free.example.org/{n}.pdf' if n % 3 == 0 else None,
                                words='We measure the gain of a fibre that nobody made , and we find it flat over the whole band . ' * 6) for n, t in enumerate(TITLES)]
        return json.dumps({'meta': {'count': 60}, 'results': papers[first:first + 25]}).encode()
    if 'crossref' in at.hostname and 'nobody' not in words:
        return json.dumps({'message': {'total-results': 1, 'items': [services.crossref('Noise in stages of a gain', '10.1000/noise', year=2001, family='Kestrel', holder='Optics Letters')]}}).encode()
    if 'arxiv' in at.hostname:
        time.sleep(1.5 if 'slow' in words else 0)
        return services.atom(('1804.03226', 'A late paper on slow gain', 2018, 'Zoe Tarn', 'Slowly.', '')) if 'slow' in words else services.atom()
    return next(body if isinstance(body, bytes) else json.dumps(body).encode() for part, body in services.NOTHING.items() if part in at.hostname)


def pdf(url, file, told=lambda *a: None, stop=lambda: False):
    if url.endswith('/3.pdf'):
        raise net.Failed('refused to a program')
    size = len(services.FREE)
    for n in range(0, size, 200):
        if stop():
            raise net.Cancelled()
        file.write(services.FREE[n:n + 200])
        told(min(size, n + 200), size)
        time.sleep(0.1 if url.endswith(('/6.pdf', '/9.pdf')) else 0.01)
    import hashlib
    return hashlib.sha256(services.FREE).digest()


def fetch(doi):
    return json.dumps({'message': {'type': 'journal-article', 'title': [TITLES[0]], 'container-title': ['Optics Express'], 'volume': '3', 'page': '1-2', 'issued': {'date-parts': [[1990]]},
                                   'author': [{'given': 'Anne', 'family': 'Martin'}]}}).encode()


net.page, net.pdf, crossref.fetch = page, pdf, fetch
documents.browse = lambda url: None
for source in sources.SOURCES.values():
    source.pause = 0

if __name__ == '__main__':
    sys.exit(server.main())
