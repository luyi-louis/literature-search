"""The words of a query in a page as its lines are printed (library.light): the same words as the search finds, at their right places."""
import pytest

import tinypdf
from library import light, search
from library.index import Index


def lit(query, text):
    found = light.places(search.parse(query)[0], text)
    return [text[a:b] for a, b in found['lit']], found['best']


@pytest.mark.parametrize('query, text, wanted', [
    ('dispersion', 'Chromatic disper-\nsion is dispersion.', ['disper-\nsion', 'dispersion']),
    ('real-time', 'in real-\ntime or real time', ['real-\ntime', 'real time']),
    ('reseau', 'le réseau, le re\u0301seau; un r ´eseau `a fibre, le r´eseau', ['réseau', 're\u0301seau', 'r ´eseau', 'r´eseau']),
    ('fibre', 'A Fiber; the fibres; prefibre', ['Fiber', 'fibres']),
    ('disper', 'dispersion and disperse', ['dispersion', 'disperse']),
    ('efficient', 'eﬃcient', ['eﬃcient']),
    ('raman gain', 'raman gain; the gain', ['raman gain', 'gain']),
    ('"raman gain"', 'raman; gain of raman gain', ['raman; gain', 'raman gain']),
    ('gain -raman author:gain', 'raman gain', ['gain']),
    ('gain x', 'x gain', ['gain']),                                          # one letter being typed is not looked for in the texts
    ('', 'gain', []), ('gain', '', []), ('author:gain', 'gain', []),
])
def test_what_is_lit(query, text, wanted):
    assert lit(query, text)[0] == wanted


def test_the_best_place_is_where_the_words_stand_together():
    far = ' and so on' * 30
    assert lit('raman gain', f'raman {far} gain {far} a gain of the raman kind {far} raman')[1] == 2
    assert lit('raman gain', f'raman {far} raman')[1] == 0


def test_every_page_found_has_a_place_lit(tmp_path):
    """The reader lights what the search finds: a writing that the one knows and the other does not would leave the page dark.
    When the search learns the compounds (search._compounds), Index.light must be given them too, or this fails."""
    pages = ['A back-propagation loop.', 'Digital backpropagation.', '16 QAM and 16QAM.', 'The waves of the matrix.', 'Matrices of a wave.', 'Équation du réseau.', 'œuvre sulfur aluminium', 'A two-\nstep loop, a two-step one, a two-step two.']
    for n in range(3):
        tinypdf.write(tmp_path / f'library/Top/Paper {n}.pdf', [f'{page}\nNumber{n} of its kind, with some more words.' for page in pages])
    index = Index(tmp_path / 'private', tmp_path / 'library')
    index.update()
    found = 0
    for query in ('backpropagation', 'back-propagation', '16qam', '16 qam', 'wave', 'waves', 'matrix', 'matrices', 'equation', 'reseau', 'réseaux', 'oeuvre', 'œuvre', 'sulphur', 'aluminum', 'two-step', 'twostep', 'loop'):
        for d in index.search(query).documents:
            for p in index.document(d['id'], query)['passages']:
                printed = pages[p['page'] - 1]
                assert index.light(query, printed)['lit'], (query, printed)
                found += 1
    assert found > 30
