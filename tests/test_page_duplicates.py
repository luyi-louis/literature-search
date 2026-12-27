"""What is there more than once, in the page: python3 -B tests/run.py --only tests/test_page_duplicates.py  (how: driven.py)"""
import pathlib
import shutil
import sys

from driven import STEPS, drive, step, steps_of
import tinypdf

LIBRARY = None
BOOK = 'A treatise on amplifiers'
TEXT = [' '.join(f'{a} {b}' for b in 'river mountain garden window letter morning candle shadow'.split()) for a in 'quincunx prism lantern quarter glass beam number loss'.split()]


def groups(p):
    p.settled()
    return p.find('.twice .hit .title').all_text_contents()


def read(p, act, said):
    """The library is looked at again: what the page says of it."""
    act()
    p.find('.toast', has_text=said).wait_for()
    p.settled()


@step
def one_file_in_two_folders(p):
    p.home()
    p.view('duplicates')
    p.find('.twice .hit').wait_for()
    assert groups(p) == [BOOK] and p.find('.twice .hit .tag').all_text_contents() == ['× 2'] and p.total().startswith('1 duplicate · ') and p.total().split(' · ')[1] == p.find('.twice .spare').text_content()
    assert p.count('Same file', '.twice') == '1' and p.count('Same paper', '.twice') == '0' and p.chip('Kept', '.twice').count() == 0 and 'view=duplicates' in p.page.url
    assert p.find('.twice .copy').count() == 1 and p.find('.twice .way').all_text_contents() == ['Physics › Photonics › Books › (Bexfield, 2004) A treatise on amplifiers.pdf', 'Archives › Kept › the same treatise.pdf']
    p.find('.twice .copy .paper img').wait_for()
    assert p.page.title() == 'Duplicates · Literature Search' and p.focused() == 'q'


@step
def each_copy_shows_its_folder(p):
    for n, place in enumerate(('B___Physics/B___P_Photonics/B___P_P_Books/(Bexfield, 2004) A treatise on amplifiers.pdf', 'C_Archives/Kept/the same treatise.pdf')):
        said = p.posted('/api/reveal', lambda n=n: p.find('.twice .places button:not(.bin)').nth(n).click())
        assert said['place'] == place and len(said['id']) == 12


@step
def back_from_the_folder_the_copy_deleted_leaves_the_list(p):
    copy = LIBRARY / 'C_Archives/Kept/the same treatise.pdf'
    aside = copy.read_bytes()
    p.find('.twice .places button:not(.bin)').nth(1).click()
    p.settled()
    p.page.evaluate("() => window.dispatchEvent(new Event('focus'))")          # only to compare: he will go there again
    p.settled()
    try:
        copy.unlink()
        read(p, lambda: p.page.evaluate("() => window.dispatchEvent(new Event('focus'))"), '1 gone')
        p.find('.twice .middle', has_text='No duplicate').wait_for()
        assert p.total() == '0 duplicates' and p.find('.twice .chip').count() == 0 or not p.find('.twice .chip').first.is_visible()
    finally:
        copy.write_bytes(aside)
    read(p, lambda: p.find('.work button').click(), '1 new · 1 there twice')
    assert groups(p) == [BOOK]


@step
def two_files_of_one_paper_and_what_says_so(p):
    one, other = LIBRARY / '(2018, Tarn, OE) Prisms and lanterns.pdf', LIBRARY / 'C_Archives/download.pdf'
    tinypdf.write(one, ['\n'.join(TEXT)])
    tinypdf.write(other, ['\n'.join([*TEXT, 'Downloaded yesterday from a site of prisms'])])
    try:
        read(p, lambda: p.find('.work button').click(), '2 new · 1 there twice')
        assert sorted(groups(p)) == [BOOK, 'Prisms and lanterns'] and groups(p)[0] == BOOK, 'what takes the most room first'
        p.chip('Same paper', '.twice').click()
        p.find('.twice .hit.on .title', has_text='Prisms and lanterns').wait_for()
        assert groups(p) == ['Prisms and lanterns'] and p.find('.twice .hit .tag').all_text_contents() == ['≈ 2'] and p.count('Same file', '.twice') == '1'
        assert p.find('.twice .copy').count() == 2 and p.find('.twice .tie').count() == 1 and p.find('.twice .tie').text_content().endswith('% of the text')
        assert p.find('.twice .tie').get_attribute('title') == 'Compared with: Prisms and lanterns'
        p.keys.press('Escape')
        p.settled()
        assert len(groups(p)) == 2, 'every kind again'
        p.chip('Same paper', '.twice').click()
        p.settled()
        p.view('duplicates')
        assert len(groups(p)) == 2
        p.page.fill('#q', 'lanterns')
        p.keys.press('Enter')                               # at once: for these words, not for the list of before
        p.find('#reader').wait_for()
        assert p.find('.reader-name b').text_content() == 'Prisms and lanterns'
        p.keys.press('Escape')
        p.find('#reader').wait_for(state='hidden')
        p.type('lanterns')
        assert groups(p) == ['Prisms and lanterns'] and 'q=lanterns' in p.page.url
        p.type('nobody says this')
        assert p.find('.twice .middle').text_content() == 'Nothing found'
        p.keys.press('Escape')
        p.settled()
        assert len(groups(p)) == 2
    finally:
        one.unlink()
        other.unlink()
        read(p, lambda: p.find('.work button').click(), '2 gone')
    assert groups(p) == [BOOK]


def followed(p):
    """The page knows that the update is over."""
    p.settled()
    p.find('.work button:text-is("↻")').wait_for()
    p.settled()


def bin_of(p, place):
    return p.find('.twice .copied-to', has_text=place).locator('.bin')


@step
def this_one_goes_to_the_trash_and_comes_back(p):
    kept, copy, trash = LIBRARY / 'B___Physics/B___P_Photonics/B___P_P_Books/(Bexfield, 2004) A treatise on amplifiers.pdf', LIBRARY / 'C_Archives/Kept/the same treatise.pdf', LIBRARY.parent / 'share/Trash'
    content = copy.read_bytes()
    assert p.find('.twice .bin').count() == 2
    bin_of(p, 'the same treatise.pdf').click()
    p.find('.toast', has_text='In the trash: the same treatise.pdf').wait_for()
    p.find('.twice .middle', has_text='No duplicate').wait_for()
    assert not copy.exists() and kept.read_bytes() == content == (trash / 'files/the same treatise.pdf').read_bytes()
    followed(p)
    assert p.find('.toast').count() == 1 and p.find('.toast .chip').text_content() == 'Undo', 'what the update found is known already'
    p.find('.toast .chip').click()
    p.find('.toast', has_text='Back in its folder').wait_for()
    p.find('.twice .hit').wait_for()                        # at the end of the update
    assert groups(p) == [BOOK] and copy.read_bytes() == content and list((trash / 'files').iterdir()) == [] == list((trash / 'info').iterdir())
    followed(p)
    bin_of(p, '(Bexfield, 2004)').focus()                    # the other one, by the keyboard
    p.keys.press('Enter')
    p.find('.toast', has_text='In the trash: (Bexfield, 2004)').wait_for()
    p.find('.twice .middle', has_text='No duplicate').wait_for()
    assert not kept.exists() and copy.exists() and p.focused() == 'q'
    p.find('.toast .chip').click()
    p.find('.toast', has_text='Back in its folder').wait_for()
    p.find('.twice .hit').wait_for()
    followed(p)
    assert groups(p) == [BOOK] and kept.read_bytes() == content


@step
def the_only_one_left_is_refused(p):
    copy = LIBRARY / 'C_Archives/Kept/the same treatise.pdf'
    aside = copy.read_bytes()
    copy.unlink()                                          # elsewhere, the page still shows it
    try:
        bin_of(p, '(Bexfield, 2004)').click()
        p.find('.toast', has_text='No other copy is there now: it stays').wait_for()
        assert list((LIBRARY / 'B___Physics/B___P_Photonics/B___P_P_Books').glob('(Bexfield*'))
        p.find('.twice .middle', has_text='No duplicate').wait_for()
        followed(p)
    finally:
        copy.write_bytes(aside)
    read(p, lambda: p.find('.work button').click(), '1 new · 1 there twice')
    assert groups(p) == [BOOK]


@step
def kept_and_no_longer(p):
    p.find('.twice .acts button', has_text='Keep all').focus()
    p.keys.press('Enter')
    p.find('.twice .middle', has_text='No duplicate').wait_for()
    p.settled()
    assert p.focused() == 'q'
    p.page.reload()
    p.chip('Kept', '.twice').wait_for()
    assert p.count('Kept', '.twice') == '1' and p.count('Same file', '.twice') == '0' and groups(p) == []
    p.chip('Kept', '.twice').click()
    p.find('.twice .hit').wait_for()
    p.find('.twice .acts button', has_text='No longer kept').click()
    p.find('.twice .middle').wait_for()
    p.chip('Kept', '.twice').click()
    p.find('.twice .hit').wait_for()
    assert groups(p) == [BOOK] and p.chip('Kept', '.twice').count() == 0


@step
def the_keys_and_the_reader(p):
    copies = [(LIBRARY / f'B___Signal_Processing/B___S_Articles/({1960 + n}, Everleigh, JLT) Note {2 * n} on filters.pdf', LIBRARY / f'C_Archives/note {n}.pdf') for n in range(30)]
    for note, copy in copies:
        shutil.copyfile(note, copy)
    try:
        read(p, lambda: p.find('.work button').click(), '30 new · 30 there twice')
        assert p.total().startswith('31 duplicates · ')
        p.page.focus('#q')
        for key, row in (('ArrowDown', 1), ('ArrowDown', 2), ('ArrowUp', 1)):
            p.keys.press(key)
            assert p.find('.twice .hit.on').get_attribute('id') == f'twice-{row}' and p.find('#q').get_attribute('aria-activedescendant') == f'twice-{row}'
        p.find('.twice .list').focus()
        p.keys.press('End')
        assert p.find('.twice .hit.on').get_attribute('id') == 'twice-30'
        shown, top = p.find('.twice .hit.on .title').text_content(), p.find('.twice .list').evaluate('n => n.scrollTop')
        p.keys.press('Enter')
        p.find('#reader').wait_for()
        assert p.find('.reader-name b').text_content() == shown
        p.keys.press('Escape')
        p.find('#reader').wait_for(state='hidden')
        p.settled()
        assert p.find('.twice .hit.on .title').text_content() == shown and abs(p.find('.twice .list').evaluate('n => n.scrollTop') - top) < 2, 'as it was left'
        p.view('library')
        p.view('duplicates')
        p.settled()
        assert p.find('.twice .hit.on .title').text_content() == shown and abs(p.find('.twice .list').evaluate('n => n.scrollTop') - top) < 2
    finally:
        for _, copy in copies:
            copy.unlink()
        read(p, lambda: p.find('.work button').click(), '30 gone')
    assert groups(p) == [BOOK] and p.find('.twice .hit.on').count() == 1


@step
def from_one_view_to_another(p):
    p.type('treatise')
    assert groups(p) == [BOOK]
    p.view('search')
    assert p.titles() == [BOOK] and p.find('.twice').count() == 0 and p.find('#q').get_attribute('aria-controls') == 'found'
    p.view('online')
    assert p.find('.online.twice').count() == 0 and p.find('.services').count() == 1
    p.page.go_back()
    p.page.go_back()
    p.find('.twice .hit').wait_for()
    assert groups(p) == [BOOK] and p.find('#q').input_value() == 'treatise'
    p.home()


if __name__ == '__main__':
    LIBRARY = pathlib.Path(sys.argv[2])
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
