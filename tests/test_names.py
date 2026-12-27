"""What is read in a name; nothing is invented. The names are made up."""
import unicodedata

import pytest

from library.names import Suggestion, suggest

CASES = {
    # the first pattern, and its accidents
    'Top/X_Articles/(2018, Zhang, ACP) On a thing.pdf': (2018, 'Zhang', 'ACP', 'On a thing', 'article'),
    'Top/X_Articles/sub/(2020,Al Amin ,  JLT )On a thing.PDF': (2020, 'Al Amin', 'JLT', 'On a thing', 'article'),
    'X_Articles/(2023-09, Bo, ECOC) A_thing_seen.pdf': (2023, 'Bo', 'ECOC', 'A thing seen', 'article'),
    'X_Articles/(1898-06-04, Star) News.pdf': (1898, 'Star', None, 'News', 'article'),
    'X_Articles/(2007, Harun, ) A thing.pdf': (2007, 'Harun', None, 'A thing', 'article'),
    'X_Articles/(2024, Bo, JLT, notes) A thing.pdf': (2024, 'Bo', 'JLT', 'A thing', 'article'),
    'X_Articles/(2023, draft, Bo, ECOC ppt) A thing.pdf': (2023, 'Bo', 'ECOC', 'A thing', 'article'),
    'X_Articles/(2020, Bo, nat. Things seen in a name cut.pdf': (2020, 'Bo', 'nat.', 'Things seen in a name cut', 'article'),
    'X_Articles/(2020, Bo, OE) A title cut sho-.pdf': (2020, 'Bo', 'OE', 'A title cut sho…', 'article'),
    'X_Articles/(2020, Bo, OE) .pdf': (2020, 'Bo', 'OE', None, 'article'),
    # a name typed without a capital gets them; the venue stays as it is
    'X_Articles/(2006, dal forno, nat.) A thing.pdf': (2006, 'Dal Forno', 'nat.', 'A thing', 'article'),
    'X_Articles/(2010, grüner-nielsen, JLT) A thing.pdf': (2010, 'Grüner-Nielsen', 'JLT', 'A thing', 'article'),
    'X_Books/(2010, van Trees, Wiley) A thing.pdf': (2010, 'van Trees', 'Wiley', 'A thing', 'book'),
    'X_Courses/ENSSAT --- name/chapter 3.pdf': (None, 'Name', 'ENSSAT', None, 'course'),
    # no date, no author, no place
    'X_Courses/(s.d., Bo, ENS) A thing.pdf': (None, 'Bo', 'ENS', 'A thing', 'course'),
    'X_Courses/(s.d., s.a., s.i.) A thing.pdf': (None, None, None, 'A thing', 'course'),
    'X_Books/(2010, Bo, s.é.) A thing.pdf': (2010, 'Bo', None, 'A thing', 'book'),
    # the place first, the name first
    'X_Courses/( ENSSAT, NAME ) A thing.pdf': (None, 'NAME', 'ENSSAT', 'A thing', 'course'),
    'X_Courses/(NAME, ENSSAT) A thing.pdf': (None, 'NAME', 'ENSSAT', 'A thing', 'course'),
    'X_Courses/( Nowhere, NAME ) A thing.pdf': (None, 'NAME', 'Nowhere', 'A thing', 'course'),
    'X_Thesis/(Name, U-Somewhere, 2022) A thing.pdf': (2022, 'Name', 'U-Somewhere', 'A thing', 'thesis'),
    'X_Books/(Wiley, Name, 2002) A thing.pdf': (2002, 'Name', 'Wiley', 'A thing', 'book'),
    'X_Books/(Name, 2020) A thing.pdf': (2020, 'Name', None, 'A thing', 'book'),
    'X_Courses/(Name, TP, 202a) A thing.pdf': (None, 'Name', 'TP', 'A thing', 'course'),
    'X_Courses/(TP, Name, ABC931) A thing.pdf': (None, 'Name', 'TP', 'A thing', 'course'),
    'X_Courses/( ENSSAT ) A thing.pdf': (None, None, 'ENSSAT', 'A thing', 'course'),
    # as Zotero and Mendeley name a file; a dash in a title is not one of theirs
    'storage/AB12CD34/Zhang et al. - 2018 - On a thing - seen from afar.pdf': (2018, 'Zhang', None, 'On a thing - seen from afar', 'other'),
    'X_Books/Al Amin and Bo - 2020 - A_thing.pdf': (2020, 'Al Amin and Bo', None, 'A thing', 'book'),
    'storage/A thing - part 2 - its end.pdf': (None, None, None, None, 'other'),
    # nobody
    'Unknown - 2015 - No Title.pdf': (2015, None, None, None, 'other'),
    '(Final) Report on lamps.pdf': (None, None, None, 'Report on lamps', 'other'),
    '(copy) A thing.pdf': (None, None, None, 'A thing', 'other'),
    '(Bo) A thing.pdf': (None, 'Bo', None, 'A thing', 'other'),
    'Conference - 2019 - Somewhere/programme.pdf': (None, None, None, None, 'other'),
    # two words, neither known: which is the author is not said
    'X_Books/(One, Two) A thing.pdf': (None, None, None, 'A thing', 'book'),
    'X_Books/(One, TWO) A thing.pdf': (None, None, None, 'A thing', 'book'),
    # nothing in the name: the folder may say whose it is
    'X_Courses/ENSSAT --- NAME/chapter 3.pdf': (None, 'NAME', 'ENSSAT', None, 'course'),
    'X_Books/(2016, Name) A thing/7-chapter.pdf': (2016, 'Name', None, None, 'book'),
    'Top/chapter 3.pdf': (None, None, None, None, 'other'),
    'chapter 3.pdf': (None, None, None, None, 'other'),
    # the nearest folder names the kind; a year must be one
    'X_Books/Y_Articles/a.pdf': (None, None, None, None, 'article'),
    'X_Articles_old/a.pdf': (None, None, None, None, 'other'),
    'Books/a.pdf': (None, None, None, None, 'book'),
    'Thèses/papers from Bo/a.pdf': (None, None, None, None, 'thesis'),
    '(9999, Bo, OE) A thing.pdf': (None, 'Bo', 'OE', 'A thing', 'other'),
}


@pytest.mark.parametrize('path', CASES)
def test_names(path):
    assert suggest(path) == Suggestion(*CASES[path])


def test_decomposed_accents_are_read_like_composed_ones():
    path = 'X_Thesis/(2020, Müller, Université de Là) Étude.pdf'
    assert suggest(unicodedata.normalize('NFD', path)) == suggest(path) == Suggestion(2020, 'Müller', 'Université de Là', 'Étude', 'thesis')


@pytest.mark.parametrize('name', ['', '()', '( , )', '((', ')(', '(,,,,)', '(2020)', '(2020, )', 'a' * 5000, '(' * 300, '(2020, x, ' + 'y ' * 500, '\n', '.pdf', '(2020, A\nB, C) D\nE.pdf'])
def test_an_odd_name_is_no_error(name):
    s = suggest('X_Books/' + name)
    assert s.kind in ('book', 'other') and s.year in (None, 2020)
