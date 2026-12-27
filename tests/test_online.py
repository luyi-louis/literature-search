"""The papers that are not here: one question in six languages, six answers in one list, a PDF fetched. Everything here is made up; no test leaves the computer."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socket
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request

import pytest

from library.index import Index
from online import gather, net, sources
from online.gather import Online, Refused
from online.sources import SOURCES, Question
import services
from services import Services, alex, atom, crossref
import tinypdf

ALL = list(SOURCES)
TITLE = 'Gain of a made-up fibre amplifier'


def found(online, text, names=ALL, **more):
    online.ask(text, names, **more)
    limit, seen = time.monotonic() + 10, 0
    while time.monotonic() < limit:
        now = online.told(text, names, seen, 5)
        if not now['busy']:
            return now
        seen = now['version']
    raise AssertionError(now)


# ---------------------------------------------------------------- the question

def test_one_question_in_each_language(monkeypatch):
    played = Services(monkeypatch)
    found(Online(), 'raman "optical gain" -silica author:agrawal title:fibre venue:optics year:2002-2010')
    assert played.hosts() == {s.host for s in SOURCES.values()}
    arxiv = played.given('arxiv.org')['search_query']
    assert arxiv == 'all:raman AND all:"optical gain" AND au:agrawal AND (ti:fibre OR ti:fiber) AND jr:optics ANDNOT all:silica AND submittedDate:[200201010000 TO 201012312359]'
    assert played.given('openalex')['filter'] == 'title_and_abstract.search:raman AND "optical gain" NOT silica,raw_author_name.search:agrawal,title.search:(fibre OR fiber),publication_year:2002-2010'
    given = played.given('crossref')
    assert (given['query.bibliographic'], given['query.author'], given['query.container-title'], given['filter']) == ('raman optical gain fibre', 'agrawal', 'optics', 'from-pub-date:2002,until-pub-date:2010')
    assert played.given('ouvertes')['q'] == 'raman AND "optical gain" AND authFullName_t:agrawal AND (title_t:fibre OR title_t:fiber) AND (journalTitle_t:optics OR conferenceTitle_t:optics) NOT silica AND producedDateY_i:[2002 TO 2010]'
    assert '(bibjson.title:raman OR bibjson.abstract:raman OR bibjson.keywords:raman)' in played.given('doaj')['path'] and played.given('theses')['q'] == 'raman optical gain agrawal fibre'


@pytest.mark.parametrize('text, arxiv, openalex, others', [
    ('10.1109/JLT.2018.1234567', 'search_query=doi', 'filter=doi%3A10.1109%2Fjlt.2018.1234567', {'crossref', 'ouvertes', 'doaj'}),
    ('https://doi.org/10.1109/JLT.2018.1234567.', 'search_query=doi', 'filter=doi%3A10.1109%2Fjlt.2018.1234567', {'crossref', 'ouvertes', 'doaj'}),
    ('arXiv:1804.03226v2', 'id_list=1804.03226', 'filter=doi%3A10.48550%2Farxiv.1804.03226', {'ouvertes'}),
    ('https://arxiv.org/abs/1804.03226', 'id_list=1804.03226', 'arxiv.1804.03226', {'ouvertes'}),
    ('10.48550/arXiv.1804.03226', 'id_list=1804.03226', 'arxiv.1804.03226', {'ouvertes'})])
def test_a_number_is_asked_as_a_number(monkeypatch, text, arxiv, openalex, others):
    played = Services(monkeypatch)
    found(Online(), text)
    asked = {next(p for p in ('arxiv.org', 'openalex', 'crossref', 'ouvertes', 'doaj', 'theses') if p in u.split('?')[0]): u for u in played.asked}
    assert arxiv in asked.pop('arxiv.org') and openalex in asked.pop('openalex') and set(asked) == others


@pytest.mark.parametrize('text', ['', '   ', '-silica', 'year:2002', '"', '()', '***', '+ - && ||'])
def test_no_word_is_no_question(monkeypatch, text):
    played = Services(monkeypatch)
    with pytest.raises(Refused):
        Online().ask(text, ALL)
    assert played.asked == []


@pytest.mark.parametrize('text', ['AND', 'a) OR (b', 'x:y [1 TO 2] {3}', 'back-propagation', 'éàü œuvre', 'a"b"c', '\\', "l'onde", 'title:', '日本 光', 'x' * 500, 'a ' * 200, 'year:20 raman', '\x00raman\ud800'])
def test_whatever_is_typed_breaks_no_language(monkeypatch, text):
    played = Services(monkeypatch)
    try:
        now = found(Online(), text)
    except Refused:
        return
    assert not [s for s in now['sources'].values() if s['state'] != 'answered'], now['sources']
    for url in played.asked:
        given = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        asked = given.get('search_query') or given.get('q') or given.get('filter') or ''
        assert asked.count('(') == asked.count(')') and asked.count('"') % 2 == 0 and not set(asked) & set('{}\\^~*?!&|')


# ---------------------------------------------------------------- one list

def test_a_paper_told_by_all_is_one(monkeypatch):
    doi = '10.1000/made.up'
    Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [alex(TITLE, doi=doi, pdf='https://free.example.org/a.pdf', cited=40, words='The gain is flat.')]},
             crossref={'message': {'total-results': 1, 'items': [crossref(TITLE.upper(), doi.upper())]}},
             arxiv=atom(('1804.03226', TITLE.replace('-', ' '), 2017, 'A. B. Martin', 'Abstract: The gain is flat in a longer text than elsewhere.', '')),
             archives={'response': {'numFound': 1, 'docs': [{'title_s': [TITLE], 'authFullName_s': ['Anne Martin'], 'producedDateY_i': 2018, 'docType_s': 'ART', 'journalTitle_s': 'J. Lightwave Technol.',
                                                            'uri_s': 'https://hal.science/hal-1', 'fileMain_s': 'https://hal.science/hal-1/document'}]}})
    now = found(Online(lambda d, t, y: 'abcdefabcdef' if d == doi.upper() or d == doi else None), 'gain fibre')
    (p,) = now['papers']
    assert (p['title'], p['year'], p['venue'], p['doi'].lower(), p['arxiv'], p['pdf'], p['cited'], p['held']) == (TITLE.upper(), 2018, 'Journal of Lightwave Technology', doi, '1804.03226', True, 40, 'abcdefabcdef')
    assert p['authors'] == ['Anne B. Martin', 'Paul Durand'] and p['abstract'] == 'The gain is flat in a longer text than elsewhere.' and set(p['sources']) == {'openalex', 'crossref', 'arxiv', 'hal'}
    assert p['page'].lower() == f'https://doi.org/{doi}'


def test_two_papers_of_one_title_stay_two(monkeypatch):
    same = 'Raman amplifiers for telecommunications'
    Services(monkeypatch, openalex={'meta': {'count': 4}, 'results': [alex(same, doi='10.1000/a', year=2004), alex(same, doi='10.1000/b', year=2004), alex(same, year=1990), alex(same, authors=('Zoe Tarn',), year=2004)]},
             arxiv=atom(('1804.03226', same, 2004, 'Paul Durand', '', '')))
    papers = found(Online(), 'raman amplifiers')['papers']
    assert len(papers) == 4 and sorted(len(p['sources']) for p in papers) == [1, 1, 1, 2]


def test_the_best_come_first_and_the_loose_ones_leave(monkeypatch):
    Services(monkeypatch, crossref={'message': {'total-results': 9, 'items': [crossref('Concrete with steel fibre', '10.1000/c'), crossref('Raman gain of a fibre', '10.1000/r')]}},
             openalex={'meta': {'count': 2}, 'results': [alex('A colour of the sky', words='raman gain fibre'), alex('Raman gain in a fiber', doi='10.1000/s')]})
    titles = [p['title'] for p in found(Online(), 'raman gain fibre')['papers']]
    assert titles == ['Raman gain in a fiber', 'Raman gain of a fibre', 'A colour of the sky']


def test_what_a_service_cannot_be_asked_is_looked_at_here(monkeypatch):
    works = [crossref('Raman gain in silica', '10.1000/1'), crossref('Raman gain in glass', '10.1000/2', year=1999), crossref('Raman gain in tellurite', '10.1000/3', family='Bo'),
             crossref('Raman gain in water', '10.1000/4', holder='Optics Letters'), crossref('Raman gain in a fibre', '10.1000/5')]
    Services(monkeypatch, crossref={'message': {'total-results': 5, 'items': works}})
    assert [p['doi'] for p in found(Online(), 'raman gain -silica author:martin venue:JLT year:2015-')['papers']] == ['10.1000/5']


def test_a_service_that_fails_does_not_stop_the_others(monkeypatch, capsys):
    Services(monkeypatch, openalex=net.Failed('asked too often: later'), crossref=b'<html>', arxiv=b'<!DOCTYPE a [<!ENTITY x "y">]><feed/>', theses={'theses': 3}, doaj=lambda url: 1 / 0,
             archives={'response': {'numFound': 1, 'docs': [{'title_s': [TITLE], 'docType_s': 'THESE'}]}})
    online = Online()
    now = found(online, 'gain fibre')
    states = {name: (s['state'], s['why']) for name, s in now['sources'].items()}
    odd = ('failed', 'answered something not understood')
    assert states == {'openalex': ('failed', 'asked too often: later'), 'crossref': odd, 'arxiv': odd, 'theses': odd, 'doaj': ('failed', 'an error of the program (ZeroDivisionError)'), 'hal': ('answered', None)}
    assert [p['kind'] for p in now['papers']] == ['thesis'] and 'ZeroDivisionError' in capsys.readouterr().err
    played = Services(monkeypatch)
    assert all(s['state'] == 'answered' for s in found(online, 'gain fibre')['sources'].values()) and len(played.asked) == 5       # those that failed, not the other


def test_an_answer_that_would_take_the_memory_or_the_time(monkeypatch):
    many = b'<!DOCTYPE e [<!ATTLIST e x CDATA "' + b'a' * 9000 + b'">]>'
    for body in (b'<!--' + b' ' * 3000 + b'-->' + many + b'<e/>', '<feed/>'.encode('utf-16'), b'<?xml version="1.0" encoding="cp037"?><feed/>', b'plain'):
        with pytest.raises(ValueError):
            sources._read_arxiv(body)
    commas, long = ',' * 60000, 'x' * 10 ** 6
    Services(monkeypatch, openalex={'meta': {'count': 3}, 'results': [alex(TITLE, authors=(commas, 'Anne B. Martin')), alex(TITLE, authors=(';', '', long)), alex('<a ' * 10 ** 5 + 'gain', venue=long, doi='10.1000/' + long)]})
    begun = time.monotonic()
    papers = found(Online(), 'gain')['papers']
    assert time.monotonic() - begun < 2 and papers and all(len(p['title']) <= 500 and len(p['venue']) <= 500 and all(re.search(r'\w', a) for a in p['authors']) for p in papers)
    for p in papers:
        gather.file_name(p)
    assert gather.file_name({'year': 2018, 'authors': [';'], 'venue': 'OE', 'title': 'Gain'}) == '(2018, s.a., OE) Gain.pdf'


@pytest.mark.parametrize('answer, state', [({'meta': {'count': None}, 'results': []}, 'failed'), ({'meta': {'count': -1}, 'results': []}, 'failed'), ({'meta': {'count': 1}, 'results': [alex(TITLE, cited=-3, year='2018')]}, 'answered'),
                                           (b'{"meta": {"count": 1}, "results": [{"title": "Gain", "cited_by_count": 1e999, "publication_year": 1e999}]}', 'answered'), (b'[' * 10 ** 5, 'failed')])
def test_odd_numbers_harm_one_service_only(monkeypatch, answer, state):
    Services(monkeypatch, openalex=answer, crossref={'message': {'total-results': 1, 'items': [crossref('Gain of a rod', '10.1000/b')]}})
    now = found(Online(), 'gain')
    assert now['sources']['openalex']['state'] == state and not now['busy'] and '10.1000/b' in {p['doi'] for p in now['papers']} and json.dumps(now, allow_nan=False)


def test_two_papers_of_one_title_have_each_their_pdf(monkeypatch):
    """A conference paper, and the article made of it."""
    conference, article = crossref(TITLE, '10.1000/conf', year=2016, holder='OFC'), alex(TITLE, doi='10.1000/journal', year=2017, pdf='https://free.example.org/journal.pdf')
    alone = {'title_s': [TITLE], 'docType_s': 'COMM', 'producedDateY_i': 1990}
    Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [article]}, crossref={'message': {'total-results': 1, 'items': [conference]}}, archives={'response': {'numFound': 1, 'docs': [alone]}})
    online = Online()
    for names in (ALL, ['crossref'], ALL, ['openalex'], ['crossref', 'openalex'], ALL):
        papers = found(online, 'gain fibre', names)['papers']
        ids = {p['doi'] or p['year']: p['id'] for p in papers}
        assert len(set(ids.values())) == len(papers) == {6: 3, 1: 1, 2: 2}[len(names)] and all(online.paper(i)['doi'] in (doi, None) for doi, i in ids.items())
        first = ids if names == ALL and 'first' not in locals() else first
        assert ids.items() <= first.items(), 'the same from one list to the next'


def test_a_service_put_back_gives_its_pdf_again(monkeypatch, tmp_path):
    played = Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [alex(TITLE, doi='10.1000/a', pdf='https://free.example.org/a.pdf')]}, crossref={'message': {'total-results': 1, 'items': [crossref(TITLE, '10.1000/a')]}})
    played.files['https://free.example.org/a.pdf'] = services.FREE
    online = Online()
    for names, free in ((ALL, True), (['crossref'], False), (ALL, True)):
        (p,) = found(online, 'gain', names)['papers']
        assert p['pdf'] is free
    online.fetch(p['id'], tmp_path)
    online.stop('x' * 12, 5)
    assert online.coming()[p['id']]['state'] == 'here'


def test_asking_and_telling_at_once_never_block(monkeypatch):
    Services(monkeypatch, openalex=lambda url: {'meta': {'count': 1000}, 'results': [alex(f'Gain {n}', doi=f'10.1000/{n}') for n in range(25)]})
    online, end = Online(), time.monotonic() + 1.5
    online.ask('gain', ALL)

    def turn(do):
        while time.monotonic() < end:
            do()
    threads = [threading.Thread(target=turn, args=(do,), daemon=True) for do in (lambda: online.ask('gain', ALL, more=True), lambda: online.told('gain', ALL, 0, 0), lambda: online.told('gain', ALL[:2], 0, 0)) * 2]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not any(t.is_alive() for t in threads)


def test_asked_once_then_more(monkeypatch):
    def pages(url):
        page = int(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)).get('page', 1))
        return {'meta': {'count': 60}, 'results': [alex(f'Gain of the fibre number {n:03}', doi=f'10.1000/{n}') for n in range((page - 1) * 25, min(60, page * 25))]}
    played, online = Services(monkeypatch, openalex=pages), Online()
    assert len(found(online, 'gain  fibre ', ['openalex'])['papers']) == 25 and len(found(online, 'gain fibre', ['openalex'])['papers']) == 25 and len(played.asked) == 1
    first = [p['id'] for p in online.told('gain fibre', ['openalex'])['papers']]
    assert len(found(online, 'gain fibre', ['openalex'], more=True)['papers']) == 50
    now = found(online, 'gain fibre', ['openalex'], more=True)
    assert len(now['papers']) == 60 and not now['sources']['openalex']['more'] and set(first) <= {p['id'] for p in now['papers']}
    found(online, 'gain fibre', ['openalex'], more=True)
    assert len(played.asked) == 3 and online.told('gain', ['openalex']) is None
    for n in range(gather.KEPT):
        found(online, f'gain {n}', ['openalex'])
    assert online.told('gain fibre', ['openalex']) is None, 'the oldest is forgotten'


def test_a_service_taken_off_or_put_back_asks_nothing_twice(monkeypatch):
    played = Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [alex('Gain in a fibre', doi='10.1000/a')]}, crossref={'message': {'total-results': 1, 'items': [crossref('Gain of a rod', '10.1000/b')]}})
    online = Online()
    assert len(found(online, 'gain', ['openalex'])['papers']) == 1 and played.hosts() == {'api.openalex.org'}
    assert len(found(online, 'gain', ['openalex', 'crossref'])['papers']) == 2 and len(played.asked) == 2
    now = online.told('gain', ['crossref'])
    assert [p['doi'] for p in now['papers']] == ['10.1000/b'] and list(now['sources']) == ['crossref'] and online.told('gain', ['hal']) is None and online.told('gain', []) is None


def test_what_has_come_is_told_before_the_slowest(monkeypatch):
    gate = threading.Event()
    Services(monkeypatch, arxiv=lambda url: gate.wait(10) and None, archives={'response': {'numFound': 1, 'docs': [{'title_s': [TITLE], 'docType_s': 'ART'}]}})
    online = Online()
    online.ask('gain fibre', ['arxiv', 'hal'])
    now = online.told('gain fibre', ['arxiv', 'hal'], 0, 5)
    assert now['busy'] and len(now['papers']) == 1 and now['sources']['arxiv']['state'] == 'waiting'
    begun = time.monotonic()
    assert online.told('gain fibre', ['arxiv', 'hal'], now['version'], 0.2)['version'] == now['version'] and time.monotonic() - begun < 2
    gate.set()
    assert not online.told('gain fibre', ['arxiv', 'hal'], now['version'], 5)['busy']


def test_one_service_is_asked_one_question_at_a_time(monkeypatch):
    clock, waited = [100.0], []
    monkeypatch.setattr(sources.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(sources.time, 'sleep', lambda s: (waited.append(round(s, 1)), clock.__setitem__(0, clock[0] + s)))
    monkeypatch.setattr(net, 'page', lambda url, accept: services.NOTHING['arxiv'])
    source = sources.Source('arXiv', 'export.arxiv.org', SOURCES['arxiv'].address, SOURCES['arxiv'].read, 3.0)
    for _ in range(3):
        source.ask(Question('gain'))
    assert waited == [0.0, 3.0, 3.0] and SOURCES['arxiv'].pause == 3.0 and SOURCES['crossref'].pause >= 1


def test_the_signs_of_a_page_are_taken_out(monkeypatch):
    Services(monkeypatch, crossref={'message': {'total-results': 1, 'items': [crossref('Gain in H<sub>2</sub>O &amp; <i>others</i>\n where a < b', '10.1000/x', abstract='<jats:title>Abstract</jats:title><jats:p>We measure.</jats:p>')]}})
    (p,) = found(Online(), 'gain')['papers']
    assert p['title'] == 'Gain in H2O & others where a < b' and p['abstract'] == 'We measure.'


# ---------------------------------------------------------------- is it here already

def test_a_paper_of_the_library_is_known(tmp_path):
    tinypdf.write(tmp_path / 'library/(2018, Martin, JLT) Gain of a made-up fibre amplifier.pdf', ['doi: 10.1000/Made.Up'])
    tinypdf.write(tmp_path / 'library/(1990, Bo, JLT) Notes.pdf', ['Words'])
    index = Index(tmp_path / 'private', tmp_path / 'library')
    assert index.held('10.1000/made.up', TITLE) is None
    index.update()
    (d,) = index.search('gain').documents
    assert index.held('10.1000/made.up', 'x') == index.held(None, 'Gain of a Made-Up Fibre: Amplifier', 2019) == index.held('10.1000/other', TITLE, None) == d['id']
    assert index.held(None, TITLE, 2010) is None and index.held(None, 'Notes', 1990) is None and index.held(None, None) is None


# ---------------------------------------------------------------- the PDF

@pytest.fixture
def one(monkeypatch):
    """A paper of the list, with two places for its PDF."""
    played = Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [alex('Gain: of a made-up <i>fibre</i>?', doi='10.1000/x', pdf='https://first.example.org/a.pdf')]},
                      archives={'response': {'numFound': 1, 'docs': [{'title_s': ['Gain: of a made-up fibre?'], 'authFullName_s': ['Anne Martin'], 'doiId_s': '10.1000/x', 'docType_s': 'ART', 'fileMain_s': 'https://hal.science/hal-1/document'}]}})
    online = Online()
    (paper,) = found(online, 'gain')['papers']
    return types.SimpleNamespace(played=played, online=online, id=paper['id'])


def ended(one, state='here'):
    limit = time.monotonic() + 10
    while (now := one.online.coming()[one.id])['state'] == 'coming' and time.monotonic() < limit:
        time.sleep(0.01)
    assert now['state'] == state, now
    return now


def test_a_pdf_is_fetched_from_the_first_place_that_gives_it(one, tmp_path):
    one.played.files['https://first.example.org/a.pdf'] = services.FREE
    came = []
    one.online.fetch(one.id, tmp_path / 'Papers', lambda path, sha: came.append((path, sha)))
    now = ended(one)
    path = tmp_path / 'Papers/(2018, Martin, JLT) Gain - of a made-up fibre.pdf'
    assert path.read_bytes() == services.FREE and came == [(path, hashlib.sha256(services.FREE).digest())] and now['path'] == str(path)
    assert one.played.asked[-2:] == ['https://hal.science/hal-1/document', 'https://first.example.org/a.pdf'], 'the archive first, then the other'
    index = Index(tmp_path / 'private', tmp_path / 'Papers')
    index.update()
    assert index.search('zoetrope').documents[0]['id'] == now['document']
    one.online.fetch(one.id, tmp_path / 'Papers')               # again: the same file, not a second one
    ended(one)
    assert [p.name for p in (tmp_path / 'Papers').iterdir()] == [path.name]


def test_another_file_of_that_name_is_never_written_over(one, tmp_path):
    one.played.files['https://hal.science/hal-1/document'] = services.FREE
    (tmp_path / '(2018, Martin, JLT) Gain - of a made-up fibre.pdf').write_bytes(b'mine')
    one.online.fetch(one.id, tmp_path)
    assert Path(ended(one)['path']).name == '(2018, Martin, JLT) Gain - of a made-up fibre (2).pdf' and (tmp_path / '(2018, Martin, JLT) Gain - of a made-up fibre.pdf').read_bytes() == b'mine'


def test_a_disk_without_links(one, tmp_path, monkeypatch):
    def no(*_):
        raise PermissionError
    monkeypatch.setattr(gather.os, 'link', no)
    one.played.files['https://hal.science/hal-1/document'] = services.FREE
    one.online.fetch(one.id, tmp_path)
    assert Path(ended(one)['path']).read_bytes() == services.FREE and len(list(tmp_path.iterdir())) == 1


def test_a_disk_that_fills_up_keeps_no_half_of_a_pdf(one, tmp_path, monkeypatch):
    def no(*_):
        raise PermissionError
    monkeypatch.setattr(gather.os, 'link', no)
    real = open

    class Full(io.FileIO):
        def write(self, piece):
            super().write(piece[:100])
            raise OSError(28, 'No space left on device')
    monkeypatch.setattr(gather, 'open', lambda path, mode: Full(path, 'x') if mode == 'xb' else real(path, mode), raising=False)
    one.played.files['https://hal.science/hal-1/document'] = services.FREE
    one.online.fetch(one.id, tmp_path)
    assert 'No space left' in ended(one, 'failed')['why']
    one.online.stop(seconds=5)
    assert list(tmp_path.iterdir()) == []


def test_what_a_killed_program_left_is_swept(one, tmp_path):
    old, new, other = tmp_path / '.0123456789ab.part', tmp_path / '.ba9876543210.part', tmp_path / '.mine.part'
    for file in (old, new, other):
        file.write_bytes(b'%PDF-')
    os.utime(old, (0, 0))
    os.utime(other, (0, 0))
    one.online.fetch(one.id, tmp_path)
    ended(one, 'failed')
    one.online.stop(seconds=5)
    assert {p.name for p in tmp_path.iterdir()} == {new.name, other.name}


def test_no_place_gives_it(one, tmp_path):
    one.online.fetch(one.id, tmp_path)
    assert ended(one, 'failed')['why'] == 'a page, not a PDF' and list(tmp_path.iterdir()) == []


def test_a_fetch_is_stopped(one, tmp_path):
    begun = threading.Event()

    def slow(file, told, stop):
        file.write(b'%PDF-')
        begun.set()
        while not stop():
            time.sleep(0.01)
        return net.Cancelled()
    one.played.files['https://hal.science/hal-1/document'] = slow
    one.online.fetch(one.id, tmp_path)
    begun.wait(5)
    one.online.fetch(one.id, tmp_path)                          # asked twice: one
    one.online.stop(one.id)
    assert ended(one, 'failed')['why'] == 'stopped' and list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name == 'nt' or os.geteuid() == 0, reason='rights of Linux')
def test_a_folder_that_takes_nothing(one, tmp_path):
    (tmp_path / 'closed').mkdir(mode=0o500)
    one.online.fetch(one.id, tmp_path / 'closed')
    assert 'Permission denied' in ended(one, 'failed')['why']


def test_a_paper_unknown_or_without_a_pdf(one, monkeypatch, tmp_path):
    for wrong in ('0' * 12, None, 3, '../x', "title gain"):
        with pytest.raises(Refused):
            one.online.fetch(wrong, tmp_path)
    Services(monkeypatch, openalex={'meta': {'count': 1}, 'results': [alex('Closed gain')]})
    (paper,) = found(one.online, 'closed gain')['papers']
    with pytest.raises(Refused):
        one.online.fetch(paper['id'], tmp_path)


@pytest.mark.parametrize('paper, name', [
    ({'year': None, 'authors': [], 'venue': None, 'title': '...'}, '(s.d., s.a., s.i.) Untitled.pdf'),
    ({'year': 2018, 'authors': ['Ludwig van Beethoven'], 'venue': 'Optics Express', 'title': 'A/B: "C" <D> | E? *'}, '(2018, van Beethoven, OE) A B - C D E.pdf'),
    ({'year': 2018, 'authors': ['{The (Big), Team}'], 'venue': 'Annals of a place, with (much) to say about nothing', 'title': 'T\x00\n t.'}, None),
    ({'year': 2018, 'authors': ['Bo'], 'venue': 'arXiv', 'title': 'é' * 400}, None)])
def test_the_name_of_a_file(paper, name):
    made = gather.file_name(paper)
    assert (name is None or made == name) and len(made.encode()) <= 204 and not set(made) & set('<>:"/\\|?*\n\x00') and made.count(')') == 1


# ---------------------------------------------------------------- its reference

def test_the_reference_of_a_paper(monkeypatch):
    Services(monkeypatch, arxiv=atom(('1804.03226', TITLE, 2018, 'Anne B. Martin', '', '')), theses={'totalHits': 1, 'theses': [
        {'id': '2020ABC', 'titrePrincipal': 'Gain et fibre', 'dateSoutenance': '01/02/2020', 'status': 'soutenue', 'etabSoutenanceN': 'Somewhere', 'auteurs': [{'nom': 'Bo', 'prenom': 'Li'}]}]})
    online = Online()
    papers = {p['kind']: online.paper(p['id']) for p in found(online, 'gain')['papers']}
    (kind, key, f), notes = online.reference(papers['article'])
    assert (kind, key, f['eprint'], f['eprinttype']) == ('misc', 'AB-Martin2018', '1804.03226', 'arxiv') and notes == [] and 'doi' not in f
    (kind, key, f), _ = online.reference(papers['thesis'])
    assert (kind, key, f['school'], f['url']) == ('phdthesis', 'L-Bo2020', 'Somewhere', 'https://theses.fr/2020ABC')


# ---------------------------------------------------------------- the network itself, played too

class Reply(io.BytesIO):
    def __init__(self, body, **headers):
        super().__init__(body)
        self.headers = headers


@pytest.mark.parametrize('url', ['ftp://a.org/x', 'file:///etc/passwd', 'http://localhost/x', 'https://127.0.0.1/x', 'https://10.0.0.1/x', 'https://[::1]/x', 'https://a.org:8080/x', 'https://me@a.org/x', 'https://', '', 'x', 'https://2130706433/', 'javascript:alert(1)', 'http://[x'])
def test_an_address_that_is_not_one_of_the_internet(url):
    with pytest.raises(net.Failed):
        net.checked(url)


def test_an_address_in_order():
    assert net.checked('http://a.org/p a/é.pdf?x=1 2#here') == 'https://a.org/p%20a/%C3%A9.pdf?x=1%202' and net.checked('https://a.org') == 'https://a.org/' and net.checked('https://a.org/a%20b') == 'https://a.org/a%20b'
    with pytest.raises(net.Failed):
        net.checked('https://b.org/x', 'a.org')


@pytest.mark.parametrize('url', ['https://127。0.0.1/x', 'https://192.168.1。1/reboot', 'https://0xc0.0xa8.1.1/', 'https://localhost./', 'https://exa"mple.org/', 'https://a..example.org/x.pdf', 'https://router.local/x', 'https://１２７.0.0.1/'])
def test_a_number_dressed_as_a_name(url):
    with pytest.raises(net.Failed, match='not an address'):
        net.checked(url)


@pytest.mark.parametrize('address, taken', [('127.0.0.1', False), ('192.168.1.1', False), ('10.1.2.3', False), ('169.254.1.1', False), ('::1', False), ('fe80::1%eth0', False), ('fd00::1', False), ('0.0.0.0', False), ('151.101.1.1', True)])
def test_a_name_that_leads_to_this_computer(monkeypatch, address, taken):
    reached = []
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))])
    monkeypatch.setattr(socket, 'create_connection', lambda place, *more: reached.append(place) or socket.socket())
    connection = net._Connection('a.org', timeout=2)
    if taken:
        with connection._reach(('a.org', 443), 2, None):
            assert reached == [(address, 443)]
    else:
        with pytest.raises(net.Failed, match='not on the Internet'):
            connection.connect()
        assert not reached                                      # not even a greeting


class Site:
    """A site of the Internet, played on this computer without the cipher: each connection is answered by the pieces of `says`, one every `pause` seconds."""

    def __init__(self, monkeypatch, says, pause=0.0):
        monkeypatch.undo()
        self.server, self.sent = socket.create_server(('127.0.0.1', 0)), 0
        here = self.server.getsockname()
        monkeypatch.setattr(net, '_public', lambda address: True)
        monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', here)])
        monkeypatch.setattr(net._Connection, 'connect', net.http.client.HTTPConnection.connect)
        self.says, self.pause = says, pause
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                line, _ = self.server.accept()
            except OSError:
                return
            with line:
                asked = line.recv(1 << 16).split()[1].decode()
                try:
                    for piece in self.says(asked):
                        line.sendall(piece)
                        self.sent += len(piece)
                        time.sleep(self.pause)
                except OSError:
                    pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.server.close()


def drops(asked):
    yield b'HTTP/1.1 200 OK\r\nContent-Type: application/pdf\r\n\r\n%PDF-1.4 ' + b' ' * 2000
    while True:
        yield b'.'


def test_what_comes_drop_by_drop_has_an_end(monkeypatch):
    with Site(monkeypatch, drops, 0.05):
        monkeypatch.setattr(net, 'LONGEST', 0.5)
        monkeypatch.setattr(net, 'LONGEST_PAGE', 0.5)
        for ask in (lambda: net.pdf('https://a.org/x', io.BytesIO()), lambda: net.page('https://a.org/x')):
            begun = time.monotonic()
            with pytest.raises(net.Failed, match='too long'):
                ask()
            assert time.monotonic() - begun < 2


def test_stop_ends_a_slow_pdf(monkeypatch):
    with Site(monkeypatch, drops, 0.05):
        begun = time.monotonic()
        with pytest.raises(net.Cancelled):
            net.pdf('https://a.org/x', io.BytesIO(), stop=lambda: time.monotonic() - begun > 0.3)
        assert time.monotonic() - begun < 2


def test_the_body_of_a_redirection_is_left(monkeypatch):
    def says(asked):
        if asked == '/x':
            yield b'HTTP/1.1 302 Found\r\nLocation: https://b.org/y\r\n\r\n'
            for _ in range(400):
                yield b' ' * (1 << 17)                         # 52 MB
        else:
            yield b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % len(services.FREE) + services.FREE
    with Site(monkeypatch, says) as site:
        file = io.BytesIO()
        net.pdf('https://a.org/x', file)
        assert file.getvalue() == services.FREE and site.sent < 1 << 24


def test_a_length_that_is_no_number(monkeypatch):
    monkeypatch.setattr(net, '_opened', lambda *a, **k: Reply(services.FREE, **{'Content-Length': '9' * 5000}))
    file = io.BytesIO()
    net.pdf('https://a.org/x', file)
    assert file.getvalue() == services.FREE


def test_nothing_is_said_of_the_user(monkeypatch):
    monkeypatch.undo()
    sent = []
    monkeypatch.setattr(urllib.request.OpenerDirector, 'open', lambda self, request, timeout: sent.append((self, request)) or Reply(b'{}'))
    assert net.page('https://api.crossref.org/works?query=a') == b'{}'
    (opener, request), = sent
    assert dict(request.header_items()) == {'User-agent': 'literature-search/1', 'Accept': 'application/json'} and request.data is None
    assert not {'http', 'ftp', 'file', 'data'} & set(opener.handle_open)
    with pytest.raises(net.Failed):                             # sent elsewhere by the service: refused
        net._Redirect('api.crossref.org').redirect_request(request, io.BytesIO(), 302, '', {}, 'https://other.example.org/')
    assert net._Redirect().redirect_request(request, io.BytesIO(), 302, '', {}, 'http://other.example.org/x').full_url == 'https://other.example.org/x'


@pytest.mark.parametrize('body, headers, why', [
    (b'<html>Sign in</html>', {}, 'a page, not a PDF'), (services.FREE[:600], {'Content-Length': str(len(services.FREE))}, 'cut on the way'), (b'', {}, 'a page, not a PDF')])
def test_what_comes_is_no_whole_pdf(monkeypatch, body, headers, why):
    monkeypatch.setattr(net, '_opened', lambda *a, **k: Reply(body, **headers))
    with pytest.raises(net.Failed, match=why):
        net.pdf('https://a.org/x', io.BytesIO())


def test_a_pdf_comes_whole(monkeypatch):
    monkeypatch.setattr(net, '_opened', lambda *a, **k: Reply(services.FREE, **{'Content-Length': str(len(services.FREE))}))
    file, told = io.BytesIO(), []
    assert net.pdf('https://a.org/x', file, lambda n, total: told.append((n, total))) == hashlib.sha256(services.FREE).digest() and file.getvalue() == services.FREE
    assert told[-1] == (len(services.FREE), len(services.FREE))
    monkeypatch.setattr(net, 'MOST_PDF', 700)
    with pytest.raises(net.Failed, match='too long'):
        net.pdf('https://a.org/x', io.BytesIO())


@pytest.mark.parametrize('fault, why', [
    (urllib.error.HTTPError('', 403, '', {}, io.BytesIO()), 'refused to a program'), (urllib.error.HTTPError('', 429, '', {}, io.BytesIO()), 'too often'), (urllib.error.HTTPError('', 500, '', {}, io.BytesIO()), 'error 500'),
    (urllib.error.URLError(TimeoutError()), 'in time'), (urllib.error.URLError(ConnectionRefusedError()), 'reached'), (TimeoutError(), 'in time')])
def test_the_other_side_says_no(monkeypatch, fault, why):
    monkeypatch.undo()

    def no(*_, **__):
        raise fault
    monkeypatch.setattr(urllib.request.OpenerDirector, 'open', no)
    with pytest.raises(net.Failed, match=why):
        net.page('https://api.crossref.org/works')


def test_a_whole_answer_or_none(monkeypatch):
    monkeypatch.setattr(net, '_opened', lambda *a, **k: Reply(b'x' * 11))
    monkeypatch.setattr(net, 'MOST_PAGE', 10)
    with pytest.raises(net.Failed, match='too long'):
        net.page('https://a.org/x')


assert json and urllib.request
