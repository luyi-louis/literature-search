"""One word, several writings: number, compound, letters, spelling; a DOI, a reference pasted; what a document says of itself; two files of one paper."""
import pytest

from library import search
from library.index import Index
from library.letters import folded, indexed, pattern
from library.pdf import doi_in, owned, years_in
from library.search import numbers, parse, spellings
import tinypdf

FILL = 'Several lines about the propagation of light and what is seen at the far end of the line.\n'
LONG = '\n'.join(' '.join(f'{a}{b}ing' for b in 'river mountain garden window letter'.split()) for a in 'bright narrow silent golden heavy simple gentle rapid frozen distant sudden modest wooden secret'.split())
FILES = {                                           # key: (name between brackets and title, pages, data of the PDF)
    'joined': ('(2010, Ip, JLT) Digital backpropagation', ['Backpropagation and a multicore line.'], {}),
    'hyphen': ('(2011, Mateo, OE) Digital back-propagation', ['Back-propagation again. A multi-core line, back-to-back.'], {}),
    'hyphen2': ('(2012, Rafique, OE) Notes', ['The back-propagation of errors, in a multi-core line.'], {}),
    'apart': ('(2013, Secondini, ECOC) Digital back propagation', ['We go back. The propagation is slow. Back propagation.'], {}),
    'glued': ('(2014, Poole, PTL) Lines', ['An erbiumdoped line.'], {}),
    'doped': ('(2015, Desurvire, PTL) Amplifiers', ['An erbium-doped line.'], {}),
    'doped2': ('(2016, Desurvire, PTL) More amplifiers', ['The erbium-doped line. Theory of the cavities.'], {}),
    'qam': ('(2017, Winzer, JLT) Transmission of 16-QAM', ['At 1550 nm the 16-QAM signal.'], {}),
    'qam2': ('(2018, Winzer, JLT) Transmission of 64QAM', ['At 1550nm the 64QAM signal and the 16QAM one.'], {}),
    'pam': ('(2019, Pamelova, PTL) A clock', [FILL], {}),
    'pam2': ('(2019, Szczerba, PTL) Links', ['A link with PAM and four levels.'], {}),
    'cavity': ('(2003, Vahala, Nature) Optical cavity', ['One cavity, one spectrum, one loss, one matrix.'], {}),
    'cavities': ('(2004, Vahala, Nature) Optical cavities', ['Cavities, spectra, losses, matrices.'], {}),
    'french': ('( ENSSAT, CARROW ) Réseaux et canaux', ['Le réseau, le canal. Le cœur de la fibre, le cristal.'], {}),
    'nordic': ('(2005, Jørgensen, OE) Schrödinger and Weiß', ['The equation of Schr\xf6dinger.'], {}),
    'own': ('(2006, Leuthold, OE) short name', ['A saturable absorber made of quantum wells\nJuerg Leuthold1, Barbara Obermann2\nWe show it.'],
            {'title': 'A saturable absorber made of quantum wells', 'author': 'J. Leuthold, B. Obermann', 'subject': '10.1364/OE.14.001234'}),
    'cites': ('(2020, Yaman, OE) Other', ['We follow [1]. And Obermann.', 'References\n[1] doi 10.1364/OE.14.001234'], {}),
    'false': ('(2007, Koch, OE) False name', ['Nothing of its data is said here.'], {'title': 'Microsoft Word - report of the zebras', 'author': 'Zebulon'}),
    'later': ('(2008, Harrowgate, PRL) Later', ['PHYSICAL REVIEW X 12, 034567 (2017)\nA later paper.'], {}),
    'earlier': ('(2021, Liang, JLT) Earlier', ['An earlier paper.\n© 2019 IEEE'], {}),
    'pellegrane': ('(2012, Pellegrane, JLT) The slow model of non-linear diffusion in unattended wooden lantern systems', ['JOURNAL OF LIGHTWAVE TECHNOLOGY, VOL. 30\nThe slow model.'], {}),
    'follows': ('(2014, Carena, OE) EGN', ['J. Lightwave Technology\nThe slow model of non-linear diffusion in unattended wooden lantern systems, by Pellegrane, December 2012.'], {}),
    'typo': ('(2009, Smith, OE) Slip', ['The dispresion is here.'], {}),
    **{f'many{n}': (f'(1999, Bo, OE) Many {n}', [f'{FILL}The dispersion is here, number {n}. The loop too.'] * 9) + ({},) for n in range(3)},
    'loup': ('(1998, Bo, OE) Magnifiers', ['A loup is here.'], {}),
    'onset': ('(1997, Bo, OE) Thresholds', ['The onset.'] * 450, {}),
    'onset2': ('(1996, Bo, OE) Slips', ['The on-set.'], {}),
    'onset3': ('(1995, Bo, OE) More slips', ['The on-set again.'], {}),
    'on set': ('(1994, Bo, OE) Tables', ['Put on set tables.'], {}),
    'midway': ('(1993, Bo, OE) Middle', ['The mid-way point.'], {}),
    'mid way': ('(1992, Bo, OE) Halves', ['Its mid way, halved.'], {}),
    'folder': ('Saturable absorber made of quantum wells/(1991, Bo, OE) Zones', ['A saturable absorber made of quantum wells\nWe show it.'], {}),
    'twin': ('(2001, Agrell, JLT) A capacity', [LONG], {}),
    'twin2': ('(2001, Agrell, Lightwave) Capacity of a line', [LONG + ' Downloaded yesterday.'], {}),
    'other': ('(2001, Agrell, JLT) Another capacity', [LONG[::-1]], {}),
}


@pytest.fixture(scope='module')
def index(tmp_path_factory):
    place = tmp_path_factory.mktemp('words')
    for title, pages, data in FILES.values():
        tinypdf.write(place / f'library/{title}.pdf', pages, **data)
    index = Index(place / 'private', place / 'library')
    index.update()
    yield index
    index.close()


KEY = {f'{title}.pdf': key for key, (title, _, _) in FILES.items()}


def keys(index, query, **more):
    return [KEY[d['path']] for d in index.search(query, **more).documents]


def test_a_compound_is_one_word_however_it_is_written(index):
    whole = {'joined', 'hyphen', 'hyphen2', 'apart'}
    for query in ('backpropagation ', 'back-propagation ', 'back propagation ', 'backpropagat', 'back-propagat', 'back propagat', 'digital backpropagation', 'digital back-propagation'):
        assert set(keys(index, query)) == whole - ({'hyphen2'} if 'digital' in query else set()), query
    assert keys(index, 'back-propagation ')[0] in ('hyphen', 'apart') and keys(index, 'backpropagation ')[0] == 'joined' and keys(index, 'digital back propagation')[0] == 'apart'
    assert set(keys(index, 'multicore line')) == set(keys(index, 'multi-core line')) == set(keys(index, 'multi core line')) == {'joined', 'hyphen', 'hyphen2'}
    assert set(keys(index, 'erbium doped line')) == set(keys(index, 'erbium-doped ')) == {'glued', 'doped', 'doped2'}
    assert keys(index, '"back propagation"') and 'joined' not in keys(index, '"back propagation"') and keys(index, '"backpropagation"') == ['joined']
    assert keys(index, 'onset ') == ['onset'], 'cut in two by two documents, for 450 pages: a slip'
    assert set(keys(index, 'midway ')) == {'midway', 'mid way'}, 'nobody writes it in one word: one document with a hyphen is enough'
    assert keys(index, 'digital -backpropagation') == [] and keys(index, 'light back') == []
    for d in index.search('back-propagation ').documents:
        assert d['passages'][0]['lit'], d['path']


def test_a_number_and_its_unit(index):
    for query in ('16QAM ', '16-QAM ', '16 QAM ', '1550nm ', '1550 nm ', '1550-nm '):
        assert set(keys(index, query)) == {'qam', 'qam2'}, query
    assert keys(index, '16-qam')[0] == 'qam' and keys(index, '64 qa')[0] == 'qam2'


@pytest.mark.parametrize('one, other', [('wave', 'waves'), ('loss', 'losses'), ('cavity', 'cavities'), ('matrix', 'matrices'), ('index', 'indices'), ('spectrum', 'spectra'), ('radius', 'radii'),
                                        ('analysis', 'analyses'), ('axis', 'axes'), ('switch', 'switches'), ('flux', 'fluxes'), ('fibre', 'fibres'), ('réseau', 'réseaux'), ('canal', 'canaux'),
                                        ('phenomenon', 'phenomena'), ('formula', 'formulae'), ('mode', 'modes'), ('array', 'arrays')])
def test_numbers(one, other):
    assert other in numbers(one) and one in numbers(other)


def test_words_without_another_number():
    assert numbers('gas') == ['gases'] and numbers('16') == numbers('4f') == [] and 'los' not in numbers('loss') and 'thi' not in numbers('this')


def test_singular_and_plural_are_one_word_the_typed_one_first(index):
    for query, first in (('cavity', 'cavity'), ('cavities', 'cavities'), ('optical cavity', 'cavity'), ('optical cavities', 'cavities'), ('cavity optical', 'cavity')):
        assert keys(index, query)[:2] == [first, {'cavity': 'cavities', 'cavities': 'cavity'}[first]], query
    for query in ('losses spectra', 'loss spectrum', 'matrices loss '):
        assert set(keys(index, query)) == {'cavity', 'cavities'}, query
    assert keys(index, '"optical cavity"') == ['cavity'] and keys(index, 'title:cavities ') == ['cavities', 'cavity'] and keys(index, 'réseaux canal') == ['french'] == keys(index, 'reseau canaux')
    (d, _) = index.search('cavities spectra').documents
    assert [d['title'][a:b] for a, b in d['title_lit']] == ['cavities']


def test_letters_that_have_no_accent_to_lose(index):
    assert keys(index, 'coeur') == keys(index, 'cœur') == keys(index, 'COEUR') == ['french'] and keys(index, 'jorgensen') == keys(index, 'Jørgensen') == ['nordic']
    assert keys(index, 'author:jorg') == keys(index, 'weiss') == keys(index, 'schrodinger') == ['nordic']
    (d,) = index.search('coeur').documents
    assert [d['passages'][0]['text'][a:b] for a, b in d['passages'][0]['lit']] == ['cœur']
    assert indexed('Œuvre \u2206λ ﬁbre Łódź') == 'OEuvre Δλ fibre Lodz'.replace('o', 'ó').replace('dz', 'dź') and folded('\u2206\u0394') == 'δδ'
    assert len(folded('Œuvre ß ø đ İ')) == len('Œuvre ß ø đ İ') and pattern('coeur') == 'c(?:oe|œ)ur'


@pytest.mark.parametrize('british, american', [('grey', 'gray'), ('greyscale', 'grayscale'), ('aluminium', 'aluminum'), ('disc', 'disk'), ('microdisc', 'microdisk'), ('programme', 'program'),
                                               ('caesium', 'cesium'), ('sulphur', 'sulfur'), ('defence', 'defense'), ('licence', 'license'), ('tuneable', 'tunable'), ('cancellation', 'cancelation'),
                                               ('focussing', 'focusing'), ('artefact', 'artifact')])
def test_british_and_american(british, american):
    assert american in spellings(british) and british in spellings(american)


def test_no_more_than_sixteen_forms_are_ever_made(monkeypatch):
    made = []
    monkeypatch.setattr(search, 'product', lambda *lists: made.append([len(l) for l in lists]) or __import__('itertools').product(*lists))
    (clause,) = parse('fibre-' * 24 + 'colour')[0]
    typed, other, _ = clause.forms()
    assert len(typed) <= search.MOST_FORMS and typed[0][0][:2] == ('fibre', 'fibre') and max(search.math.prod(m) for m in made) <= search.MOST_FORMS


def test_a_doi_as_it_is_copied(index):
    for query in ('10.1364/OE.14.001234', 'https://doi.org/10.1364/OE.14.001234', 'http://dx.doi.org/10.1364/oe.14.001234', 'doi:10.1364/OE.14.001234', 'DOI: 10.1364/OE.14.001234', 'doi.org/10.1364/OE.14.001234 '):
        assert keys(index, query) == ['own', 'cites'], query


def test_a_reference_as_it_is_copied(index):
    paper = 'The slow model of non-linear diffusion in unattended wooden lantern systems'
    for query in (f'P. Pellegrane, “{paper},” J. Lightw. Technol., vol. 30, no. 24, pp. 1234–1256, Dec. 2012.',
                  f'[1] P. Pellegrane et al., "{paper}," J. Lightw. Technol., vol. 30, pp. 1234-1256, 2012, doi: 10.1109/JLT.2012.7654321.'):
        assert keys(index, query)[0] == 'pellegrane', query
    assert [c.words for c in parse('J.-P. Bo, Opt. Express, vol. 3, p. e12, Dec. 15, 2012')[0]] == [('bo',), ('opt',), ('express',), ('2012',)]
    assert [c.words for c in parse('Optics vol. 2')[0]] == [('optics',), ('vol',), ('2',)]
    assert [c.words for c in parse('vol 3 of J. Bo')[0]] == [('vol',), ('3',), ('of',), ('j',), ('bo',)]                      # words, not a reference


def test_a_word_typed_alone_comes_before_those_it_begins(index):
    assert keys(index, 'pam') == ['pam2', 'pam'] and keys(index, 'pame') == ['pam'] and keys(index, 'pam ') == ['pam2']


def test_the_letter_at_the_end_does_not_go_on_in_the_texts(index):
    (clause,) = parse('Gb/s')[0]
    assert clause.in_pages() == '("gb s")' and '"gb s" *' in clause.match()


def test_what_a_document_says_of_itself(index):
    (d,) = index.search('title:"saturable absorber"').documents
    own = index.document(d['id'])
    assert d['title'] == 'short name' and own['own_title'] == 'A saturable absorber made of quantum wells' and own['own_authors'] == 'J. Leuthold, B. Obermann'
    assert keys(index, 'obermann') == ['own', 'cites'] and keys(index, 'author:obermann') == ['own'] and keys(index, 'zebras') == keys(index, 'zebulon') == []
    (false,) = index.search('title:"false name"').documents
    assert [index.document(false['id'])[k] for k in ('own_title', 'own_authors', 'pdf_title')] == [None, None, 'Microsoft Word - report of the zebras']


def test_a_title_in_the_data_is_worth_more_than_a_folder(index):
    assert keys(index, 'saturable absorber made of quantum wells') == ['own', 'folder']


def test_only_what_the_page_says_too():
    page = ['Dispersion of a hollow line\nAnna Lind1, Carl Berg2 and Eva Holm']
    assert owned('Dispersion of a Hollow Line', 'Lind, Anna; Berg, Carl', page) == ('Dispersion of a Hollow Line', 'Lind, Anna; Berg, Carl')
    assert owned('untitled', 'user', page) == owned('Microsoft Word - v7.docx', 'Optical Society', page) == owned(None, None, page) == (None, None)
    assert owned('hollow line', 'berg', page) == (None, None)                               # two words say little; a name has a capital


def test_the_year_that_contradicts_the_name(index):
    def said(key):
        (d,) = [d for d in index.search('', limit=None).documents if KEY[d['path']] == key]
        return index.document(d['id'])['own_year']
    assert [said(k) for k in ('later', 'earlier', 'cavity')] == [2017, None, None]
    assert years_in(['Physical Review X 12, 034567 (2017)\nWe follow Smith (1998).' + ' word' * 100 + ' (1997)'], None) == (2017, 1998)
    assert years_in(['Received: 12 January 2016\nPublished: 21 February 2017\n© 2018 The Authors'], '10.1109/JLT.2019.1234') == (2019, 2017, 2018)
    assert years_in(['This was published in the thirties. It has 2017 lines.'], None) == ()


@pytest.mark.parametrize('sheets, data, doi', [
    (['Outline\nReferences ........\n45\nDOI: 10.1016/B978-0-99.00002-8'], '10.1016/B978-0-99.00003-X', None),            # a line of an outline is not the list of references
    (['References\n[1] Bo, doi 10.1000/other.1\nText | DOI:10.1364/OE.99.012345 | page 1', 'More | DOI:10.1364/OE.99.012345 | page 2'], '', '10.1364/OE.99.012345'),
    (['References\n[1] Bo, doi 10.1000/other.1', 'Nothing'], '', None),
    (['A title\nhttps://doi.org/10.1126/science.abc1234\nText'], '10.1000/a.1 10.1000/b.2 10.1000/c.3', '10.1126/science.abc1234'),
    (['Text ' * 90 + '\n\ufffd10.1140/epjx/e2099-12345-6\ufffd. \ufffdhal-01234567\ufffd'], '', '10.1140/epjx/e2099-12345-6'),
    (['#DOI: 10.1119/1.1234567$\nText'], '', '10.1119/1.1234567')])
def test_doi(sheets, data, doi):
    assert doi_in(sheets, data) == doi


def test_a_rare_word_may_be_a_slip(index):
    results = index.search('dispresion')
    assert [KEY[d['path']] for d in results.documents] == ['typo'] and results.did_you_mean == 'dispersion'
    assert index.search('dispersion').did_you_mean is None and index.search('Szczerba').did_you_mean is None and index.search('"dispresion"').did_you_mean is None
    assert index.search('despersoin').did_you_mean == 'dispersion' and index.search('lignes').did_you_mean in (None, 'lines') and index.search('zkght').did_you_mean is None
    assert keys(index, 'loup') == ['loup'] and index.search('loup').did_you_mean is None, 'four letters: a word as good as another'
    assert index.search('numbar').did_you_mean == 'number' and index.search('nambar').did_you_mean is None, 'two letters out of six'


def test_two_files_of_one_paper(index):
    by = {KEY[d['path']]: d for d in index.search('', limit=None).documents}
    assert by['twin']['twins'] == [by['twin2']['id']] and by['twin2']['twins'] == [by['twin']['id']] and by['other']['twins'] == by['own']['twins'] == []
    assert set(keys(index, '', state='twins')) == {'twin', 'twin2'} and {'value': 'twins', 'count': 2} in index.search('').facets['state'] and index.overview()['twins'] == 2
    assert index.search('', state='several').facets['state'] == index.search('', state='twins').facets['state'] == index.search('').facets['state']
    assert index.document(by['twin']['id'])['same'] == [{k: by['twin2'][k] for k in ('id', 'title', 'authors', 'venue', 'year', 'path')}]
