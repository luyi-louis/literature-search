"""The list of the library written, and a disk beside it, in the page: python3 -B tests/run.py --only tests/test_page_listing.py  (how: driven.py)"""
import json
import pathlib
import shutil
import sys

from driven import STEPS, drive, step, steps_of

LIBRARY = None
BOOK = 'B___Physics/B___P_Photonics/B___P_P_Books/(Bexfield, 2004) A treatise on amplifiers.pdf'


def choose(p, n, folder):
    """The first folder of the two, or the second."""
    p.find('.two button').nth(n).click()
    p.find('.chooser .choose input').fill(str(folder))
    p.find('.chooser .answers button', has_text='Choose this folder').click()
    p.find('.chooser').wait_for(state='hidden')


def told(p, part):
    """The window of the result is there, and that of the progress, closed, has left the page."""
    p.find(f'dialog[open] {part}').wait_for()
    p.find('dialog:not([open])').wait_for(state='detached')


def pairs(p):
    return dict(zip(p.find('dialog .pairs dt').all_text_contents(), p.find('dialog .pairs dd').all_text_contents()))


@step
def the_list_is_offered_beside_the_table_only(p):
    p.home()
    assert not p.find('.line .chip', has_text='Export').is_visible()
    p.view('library')
    p.find('.line .chip', has_text='Export').wait_for()
    p.view('duplicates')
    assert not p.find('.line .chip', has_text='Export').is_visible()


@step
def the_whole_library_in_two_files(p):
    p.view('library')
    p.find('.line .chip', has_text='Export').click()
    assert p.find('dialog .name').get_attribute('title') == str(LIBRARY)
    p.find('dialog .answers button', has_text='Export').click()
    told(p, '.pairs')
    said, there = pairs(p), [f for f in LIBRARY.rglob('*') if f.is_file()]
    assert p.find('dialog h2').text_content() == LIBRARY.name and int(said['Files']) == len(there)
    listed = json.loads(pathlib.Path(said['For a program']).read_text('utf-8'))
    assert sorted(f['path'] for f in listed['list']) == sorted(f.relative_to(LIBRARY).as_posix() for f in there)
    assert pathlib.Path(said['To read']).parent == LIBRARY.parent and BOOK.rsplit('/', 1)[1] in pathlib.Path(said['To read']).read_text('utf-8')
    p.posted('/api/listing/reveal', lambda: p.find('dialog .answers button', has_text='Open folder').click())
    assert p.find('dialog').count() == 0


@step
def a_disk_beside_it(p):
    disk = LIBRARY.parent / 'Disk'
    (disk / 'old').mkdir(parents=True)
    (disk / 'late').mkdir()
    shutil.copyfile(LIBRARY / BOOK, disk / 'old/a book.pdf')
    (disk / 'late/<b>news<b>.pdf').write_text('not there yet')
    p.find('.line .chip', has_text='Compare').click()
    go = p.find('dialog.listing .answers button', has_text='Compare')
    assert go.is_disabled() and p.find('.two .name').last.get_attribute('title') == str(LIBRARY), 'the library is proposed, the other is to be chosen'
    choose(p, 0, disk)
    go.click()
    told(p, '.beside')
    assert p.find('dialog h2').text_content() == f'Files of Disk not in {LIBRARY.name}'
    assert {k: v.split(' · ')[0] for k, v in pairs(p).items()} == {'Already there': '1', 'New': '1'}
    rows = p.find('dialog .beside .row').all_inner_texts()
    assert [' '.join(r.split()) for r in rows] == ['There To look at New To take Folder', '1 13 B late', '1 old'], rows
    p.find('dialog .answers button', has_text='Save').click()
    p.find('.toast', has_text='Saved: comparison-').wait_for()
    (text,) = LIBRARY.parent.glob('comparison-*.txt')
    assert 'New: 1\n    late/<b>news<b>.pdf\n' in text.read_text('utf-8') and len(list(LIBRARY.parent.glob('comparison-*.json'))) == 1


@step
def the_other_way_round_then_two_other_folders(p):
    p.find('.line .chip', has_text='Compare').click()
    names, go = p.find('.two .name'), p.find('dialog.listing .answers button', has_text='Compare')
    paths = lambda: [names.nth(n).get_attribute('title') for n in (0, 1)]
    assert paths() == [str(LIBRARY.parent / 'Disk'), str(LIBRARY)], 'as they were'
    p.find('dialog .two + .chip').click()
    assert paths() == [str(LIBRARY), str(LIBRARY.parent / 'Disk')]
    p.find('dialog .two + .chip').click()
    assert paths() == [str(LIBRARY.parent / 'Disk'), str(LIBRARY)]
    choose(p, 0, LIBRARY / 'C_Archives')
    choose(p, 1, LIBRARY / 'B___Physics')
    go.click()
    told(p, '.beside')
    assert p.find('dialog h2').text_content() == 'Files of C_Archives not in B___Physics' and pairs(p)['Already there'].startswith('1 · ') and 'New' not in pairs(p)
    p.keys.press('Escape')


@step
def a_folder_that_cannot_be_compared_says_why(p):
    p.find('.line .chip', has_text='Compare').click()
    choose(p, 1, LIBRARY)
    p.find('dialog.listing .answers button', has_text='Compare').click()
    p.find('.toast', has_text='one is inside the other').wait_for()
    p.find('dialog').wait_for(state='detached')


if __name__ == '__main__':
    LIBRARY = pathlib.Path(sys.argv[2])
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    said, test_step, test_the_server_never_failed = steps_of(__file__)
