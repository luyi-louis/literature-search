"""The files that have not the name of the library, in the page: python3 -B tests/run.py --only tests/test_page_names.py  (how: driven.py)"""
import pathlib
import sys

from driven import STEPS, drive, step, steps_of
import tinypdf

LIBRARY = None
TREATISE = 'B___Physics/B___P_Photonics/B___P_P_Books/(Bexfield, 2004) A treatise on amplifiers.pdf'
COPY = 'C_Archives/Kept/the same treatise.pdf'


def former(p):
    p.settled()
    return p.find('.twice .hit .meta').all_text_contents()


def all_read(p):
    p.page.wait_for_function("() => !document.querySelector('.total').textContent.includes('to read')")
    p.settled()


def followed(p):
    """The page knows that the update is over."""
    p.settled()
    p.find('.work button:text-is("↻")').wait_for()
    p.settled()


@step
def those_without_their_name(p):
    p.home()
    p.view('names')
    p.find('.twice .hit').first.wait_for()
    all_read(p)
    assert sorted(former(p)) == ['( ENSSAT, CARROW ) Lectures on series.pdf', '(Bexfield, 2004) A treatise on amplifiers.pdf', 'the same treatise.pdf'] and p.total() == '3 files'
    assert p.page.title() == 'Names · Literature Search' and p.focused() == 'q' and 'view=names' in p.page.url
    p.find('.twice .card .paper img').wait_for()


def chosen(p, name):
    p.find('.twice .hit', has_text=name).click()
    p.settled()


@step
def the_name_follows_what_is_typed(p):
    chosen(p, 'the same treatise.pdf')
    for part, text in (('year', '2004'), ('author', 'Bexfield'), ('venue', ''), ('title', 'A treatise: on amplifiers')):
        p.page.fill(f'.naming .{part} :is(input, textarea)', text)
    p.find('.made', has_text='(2004, Bexfield, s.i.) A treatise - on amplifiers.pdf').wait_for()
    p.page.fill('.naming .year input', '04')
    p.find('.made.warn', has_text='A year has four figures').wait_for()
    p.page.fill('.naming .year input', '2004')
    p.find('.made:not(.warn)').wait_for()


@step
def enter_renames_and_undo_gives_back(p):
    old, new = LIBRARY / COPY, LIBRARY / 'C_Archives/Kept/(2004, Bexfield, s.i.) A treatise - on amplifiers.pdf'
    content = old.read_bytes()
    p.page.focus('.naming .title textarea')
    p.keys.press('Enter')
    p.find('.toast', has_text=new.name).wait_for()
    assert new.read_bytes() == content and not old.exists() and p.total() == '2 files' and 'the same treatise.pdf' not in former(p)
    assert p.page.evaluate("() => document.activeElement.closest('label').className").startswith('title'), 'the next one, in the same field'
    followed(p)
    assert p.find('.toast .chip').text_content() == 'Undo', 'what the update found is known already'
    p.find('.toast .chip').click()
    p.find('.toast', has_text='Its former name again').wait_for()
    assert old.read_bytes() == content and not new.exists()
    p.find('.twice .hit', has_text='the same treatise.pdf').wait_for()
    followed(p)


@step
def what_is_typed_stays_while_the_index_moves(p):
    chosen(p, '(Bexfield, 2004)')
    p.page.fill('.naming .venue input', 'Kestrel Press')
    p.find('.work button').click()
    p.find('.toast', has_text='Nothing new').wait_for()
    p.settled()
    assert p.page.input_value('.naming .venue input') == 'Kestrel Press'
    p.keys.press('Escape')


@step
def all_the_sure_ones_at_once(p):
    papers = [LIBRARY / f'C_Archives/download {n}.pdf' for n in range(3)]
    for n, path in enumerate(papers):
        title = f'Quiet lines for the slow river number {n}'
        tinypdf.write(path, [f'{title}\nMira Oldenbrook\nNowhere'], title=title, subject='2023 Conference;10.1109/OECC00000.2023.1000000%d' % n)
    try:
        p.find('.work button').click()
        p.find('.toast', has_text='3 new').wait_for()
        all_read(p)
        assert former(p)[0].startswith('download'), 'the last arrived first'
        assert p.count('Sure', '.twice') == '3' and p.find('.twice .chip.strong:has-text("Rename the")').count() == 0, 'only what is shown'
        p.chip('Sure', '.twice').click()
        p.find('.twice button:text-is("Rename the 3")').click()
        p.find('.toast', has_text='3 renamed').wait_for()
        assert len(list((LIBRARY / 'C_Archives').glob('(2023, Oldenbrook, OECC) Quiet lines for the slow river number ?.pdf'))) == 3
        p.find('.twice .middle', has_text='Nothing found').wait_for()
        followed(p)
        p.find('.toast .chip').click()
        p.find('.toast', has_text='Their former names again').wait_for()
        assert all(path.exists() for path in papers)
        followed(p)
        p.keys.press('Escape')
        p.settled()
        p.find('.twice .first img').wait_for()                  # its first page is asked for a moment later: the file is not taken away under it
    finally:
        for path in LIBRARY.glob('C_Archives/*.pdf'):
            path.unlink()
        p.find('.work button').click()
        p.find('.toast', has_text='3 gone').wait_for()
    assert len(former(p)) == 3


@step
def the_pen_of_any_document(p):
    note = LIBRARY / 'B___Signal_Processing/B___S_Articles/(1960, Everleigh, JLT) Note 0 on filters.pdf'
    p.home()
    p.type('title:"note 0"')
    p.find('.card .way .pen').click()
    p.find('dialog .naming').wait_for()
    assert p.find('dialog .former').text_content() == note.name and p.page.input_value('dialog .author input') == 'Everleigh'
    p.page.fill('dialog .title textarea', 'Note nought on filters')
    p.keys.press('Enter')
    p.find('.toast', has_text='(1960, Everleigh, JLT) Note nought on filters.pdf').wait_for()
    assert not note.exists()
    p.find('.toast .chip').click()
    p.find('.toast', has_text='Its former name again').wait_for()
    assert note.exists()
    p.until_read()
    p.settled()
    p.find('.card .way .pen').click()
    p.find('dialog button:text-is("Cancel")').click()
    p.find('dialog').wait_for(state='detached')
    assert note.exists()


@step
def the_keys(p):
    p.home()
    p.view('names')
    all_read(p)
    p.page.focus('#q')
    p.keys.press('ArrowDown')
    assert p.find('.twice .hit.on').get_attribute('id') == 'names-1'
    p.find('.twice .list').focus()
    p.keys.press('ArrowRight')
    assert p.page.evaluate("() => document.activeElement.tagName") == 'TEXTAREA'
    p.keys.press('Escape')
    assert p.focused() == 'names'
    p.keys.press('Enter')
    p.find('#reader').wait_for()
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    p.type('nobody says this')
    p.find('.twice .middle', has_text='Nothing found').wait_for()
    p.home()


if __name__ == '__main__':
    LIBRARY = pathlib.Path(sys.argv[2])
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
