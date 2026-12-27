"""The page driven as a user would, on the real server with made-up documents: python3 -B tests/run.py --only tests/test_page.py  (how: driven.py)"""
import json
import pathlib
import re
import sys
import urllib.request

from driven import NOTES, STEPS, drive, step, steps_of
import tinypdf

LIBRARY = None


SEEN = """() => [...document.querySelectorAll('body *')].filter(n => n.checkVisibility({opacityProperty: true}) && !n.children.length && (n.textContent.trim() || n.matches('input, img, progress'))).map(n => n.id || n.textContent)"""


@step
def the_front_page_is_the_field_beside_the_column(p):
    p.at_home()
    assert p.focused() == 'q', 'the field has the focus at the start'
    assert [t for t in p.page.evaluate(SEEN) if len(t) > 1] == [] and 'q' in p.page.evaluate(SEEN) and p.find('#q').get_attribute('placeholder') == 'Search', 'signs, not a word'
    side, box = p.find('#side').bounding_box(), p.find('#stage .field').bounding_box()
    assert side['x'] == 0 and side['width'] == 48 and side['height'] == 768 and abs(box['x'] + box['width'] / 2 - (48 + 1366) / 2) < 2 and 200 < box['y'] < 360
    for entry in ('search', 'library', 'duplicates', 'online'):
        assert p.find(f'[data-suite-id={entry}] svg').is_visible() and p.find(f'[data-suite-id={entry}]').get_attribute('title'), entry
    p.keys.type('d')
    p.find('.hit').first.wait_for()
    assert p.focused() == 'q' and p.find('#side').bounding_box() == side and p.find('#stage .field').bounding_box()['y'] < 40
    p.keys.press('Escape')
    p.at_home()


@step
def the_column_folds_and_never_goes_away(p):
    p.page.click('.suite-fold')
    assert p.find('#side').bounding_box()['width'] > 200 and 'Settings' in p.page.evaluate(SEEN)
    p.page.reload()
    p.at_home()
    assert p.find('#side').bounding_box()['width'] > 200, 'as it was left'
    p.page.click('.suite-fold')
    for view in ('library', 'duplicates', 'online', 'search'):
        p.view(view)
        assert p.find('#side').bounding_box()['width'] == 48 and p.find(f'[data-suite-id={view}]').is_visible(), view
    p.page.reload()
    p.at_home()
    assert p.find('#side').bounding_box()['width'] == 48


@step
def the_front_page_after_a_dialog(p):
    p.at_home()
    for entry in ('[data-suite=help]', '[data-suite=settings]'):
        p.side(entry)
        p.find('dialog').wait_for()
        p.keys.press('Escape')
        p.find('dialog').wait_for(state='detached')
        assert p.focused() == 'q', entry


@step
def results_as_typed(p):
    p.type('disper')
    assert p.titles() == ['Dispersion of hollow fibres'] and p.total() == '1 document'
    assert [m.lower() for m in p.find('.list mark').all_text_contents()] == ['dispersion'] * len(p.find('.list mark').all()) and p.find('.list .at').count() == 2 and p.find('.list .text').count() == 0
    assert p.find('.card h2').text_content() == 'Dispersion of hollow fibres' and p.find('.card .by').text_content() == 'Aldermoor'
    p.find('.card .paper img').wait_for()
    assert '#q=disper' in p.page.url


@step
def the_first_page_comes_after_a_change_of_mind(p):
    """The card left before its picture is asked for, then shown again: the picture still comes."""
    p.home()
    p.page.fill('#q', 'treatise')
    p.find('.card h2').wait_for()
    p.page.fill('#q', '')
    p.at_home()
    p.page.wait_for_timeout(300)
    p.page.fill('#q', 'treatise')
    p.find('.card .paper img').wait_for()
    p.home()


@step
def an_older_answer_never_replaces_a_newer_one(p):
    p.page.evaluate("""() => { window.asked = window.fetch;
        window.fetch = async (path, o) => { const r = await window.asked(path, o); if (/q=(z|zo|zoe)&/.test(path)) await new Promise(done => setTimeout(done, 900)); return r; }; }""")
    p.page.fill('#q', '')
    p.keys.type('zoe', delay=40)
    p.page.wait_for_timeout(100)
    p.page.fill('#q', 'treatise')
    p.page.wait_for_timeout(700)
    seen = []
    for _ in range(15):
        seen.append(tuple(p.titles()))
        p.page.wait_for_timeout(100)
    p.page.evaluate('() => { window.fetch = window.asked; }')
    assert seen[-1] == ('A treatise on amplifiers',), seen
    first = seen.index(seen[-1])
    assert set(seen[first:]) == {seen[-1]}, seen


@step
def enter_waits_for_the_answer_to_what_is_typed(p):
    p.type('treatise')
    p.page.evaluate("() => { window.asked = window.fetch; window.fetch = async (path, o) => { if (/q=zoetrope/.test(path)) await new Promise(done => setTimeout(done, 600)); return window.asked(path, o); }; }")
    p.page.fill('#q', 'zoetrope')
    paper = p.opened(lambda: p.keys.press('Enter'))
    p.page.evaluate('() => { window.fetch = window.asked; }')
    assert paper[1] == 3 and p.titles() == ['Dispersion of hollow fibres']


@step
def a_click_opens_the_document_at_the_page(p):
    p.type('hollow OR dispersion')
    p.type('dispersion')
    links = p.find('.list .at')
    assert links.all_text_contents() == ['1', '3'] and p.find('.list .where').text_content() == 'p. 13'        # their space is the style's
    ident, page = p.opened(lambda: links.nth(1).click())
    assert re.fullmatch('[0-9a-f]{12}', ident) and page == 3
    assert p.opened(lambda: p.find('.card .strong').click())[0] == ident
    assert p.opened(lambda: p.find('.card .first').click()) == (ident, 1)


@step
def as_many_pages_as_the_line_holds_and_the_best_one(p):
    p.type('amplifier')
    shown, of = p.find('.hit .at').all_text_contents(), p.page.evaluate("() => fetch('/api/search?q=amplifier').then(r => r.json()).then(r => r.documents[0].found)")
    more = p.find('.hit .rest').text_content() if p.find('.hit .rest').count() else '+ 0'
    assert len(shown) + int(more.removeprefix('+ ')) == len(of) > len(shown) > 5 and [int(n) for n in shown] == sorted(int(n) for n in shown) and set(map(int, shown)) <= set(of)
    assert p.find('.hit .best').count() == 1 and p.page.evaluate("() => [...document.querySelectorAll('.hit .under')].every(n => n.scrollWidth <= n.clientWidth)")
    p.page.set_viewport_size({'width': 900, 'height': 768})
    p.page.wait_for_timeout(200)
    assert 0 < p.find('.hit .at').count() < len(shown)              # drawn again for the new width
    p.page.set_viewport_size({'width': 1366, 'height': 768})
    p.page.wait_for_timeout(200)


@step
def the_computer_s_viewer_and_the_folder(p):
    p.type('dispersion')
    row = p.find('.card .found').filter(has_text='p. 3')
    row.hover()
    assert p.posted('/api/open', lambda: row.locator('.away').click())['page'] == 3
    p.page.focus('#q')
    assert p.posted('/api/open', lambda: p.keys.press('Control+Enter'))['page'] in (1, 3)
    assert set(p.posted('/api/reveal', lambda: p.find('.card button[title="Open folder"]').click())) == {'id'}


@step
def the_keyboard_is_enough(p):
    p.home()
    p.keys.press('Tab')
    p.keys.press('/')
    assert p.focused() == 'q'
    p.type('filter')
    first, second = p.titles()[:2]
    assert p.find('.card h2').text_content() == first
    p.keys.press('ArrowDown')
    assert p.find('.card h2').text_content() == second and p.focused() == 'q'
    assert p.page.get_attribute('#q', 'aria-activedescendant') == 'row-1' and p.find('#row-1').get_attribute('aria-selected') == 'true'
    for _ in range(30):
        p.keys.press('ArrowDown')
    p.page.wait_for_timeout(300)
    box, frame = p.find('.list .on').bounding_box(), p.find('.list').bounding_box()
    assert frame['y'] - 1 <= box['y'] and box['y'] + box['height'] <= frame['y'] + frame['height'] + 1, 'the one chosen is in view'
    p.keys.press('PageUp')
    p.page.wait_for_timeout(100)
    assert int(p.page.get_attribute('#q', 'aria-activedescendant').removeprefix('row-')) < 31
    p.keys.press('Escape')
    p.at_home()
    assert p.page.input_value('#q') == ''
    p.type('zoetrope')
    for _ in range(40):                                     # Tab reaches the card, and its button star
        p.keys.press('Tab')
        if p.focused() == 'Star':
            break
    assert p.focused() == 'Star'


@step
def the_text_of_a_document_stays_text(p):
    p.type('injections')
    assert p.titles() == ['<img src=x onerror="hurt=1"> on injections']
    assert '<script>hurt=1</script>' in p.find('.card .text').first.text_content()
    p.view('library')
    p.page.wait_for_timeout(300)
    assert p.page.evaluate("() => window.hurt === undefined && !document.querySelector('#stage script, #stage img[src=x], #stage b')")
    p.home()


@step
def crossref_is_asked_at_a_press_only(p):
    p.home()
    asked = []
    p.page.route('**/api/bibtex*', lambda route: route.fulfill(json={'ok': True, 'text': '@misc{a}', 'notes': ['only the first author is known'], 'crossref': True}))
    p.page.route('**/api/crossref', lambda route: (asked.append(route.request.post_data_json), route.fulfill(json={'ok': True, 'text': '@misc{a,\n    year         = {2018}\n}', 'notes': [], 'crossref': False})))
    p.type('dispersion')
    p.find('.card button:has-text("BibTeX")').click()
    ask = p.find('.reference .chip')
    ask.wait_for()
    assert asked == [] and 'and nothing else' in ask.get_attribute('title')
    ask.click()
    p.find('.reference pre', has_text='2018').wait_for()
    assert [list(a) for a in asked] == [['id']] and ask.count() == 0 and p.find('.reference .why').count() == 0
    p.page.unroute('**/api/bibtex*')
    p.page.unroute('**/api/crossref')


@step
def the_places_and_the_reference(p):
    p.home()
    p.type('treatise')
    p.page.wait_for_timeout(300)
    assert p.find('.places .way').count() == 2 and p.find('.card h3', has_text='2 places').count() == 1
    p.find('.card button[title="Copy the reference in BibTeX"]').click()
    p.find('.copied').wait_for()
    copied = p.page.evaluate('() => navigator.clipboard.readText()')
    assert copied.startswith('@') and 'A treatise on amplifiers' in copied
    p.find('.places button', has_text='Kept').click()
    p.page.wait_for_timeout(250)
    assert p.total() == '1 document' and p.chip('Kept').get_attribute('aria-pressed') == 'true' and 'folder=C_Archives%2FKept' in p.page.url


@step
def the_reference_stays_when_the_card_is_complete(p):
    """The card is drawn at once with what the list knows, then again once the document has come: a reference asked in between stays."""
    p.home()
    p.page.evaluate("() => { window.asked = window.fetch; window.fetch = async (path, o) => { if (/api\\/document/.test(path)) await new Promise(done => setTimeout(done, 700)); return window.asked(path, o); }; }")
    p.type('filters')
    p.keys.press('ArrowDown')
    p.find('.card button[title="Copy the reference in BibTeX"]').click()
    p.find('.reference').wait_for()
    p.page.evaluate("() => { document.querySelector('.card .acts').dataset.first = 1; }")
    p.page.wait_for_function("() => !document.querySelector('.card .acts').dataset.first")
    assert p.find('.reference').count() == 1
    p.page.evaluate('() => { window.fetch = window.asked; }')
    p.keys.press('ArrowUp')
    assert p.find('.reference').count() == 0, 'it is of the document before'


@step
def the_help_is_seen_whole_and_the_table_keeps_its_own_style(p):
    p.home()
    p.side('[data-suite=help]')
    p.find('dialog[open]').wait_for()
    assert p.page.evaluate("() => [...document.querySelectorAll('dialog[open], dialog[open] *')].every(n => n.scrollHeight - n.clientHeight < 3 || getComputedStyle(n).overflowY === 'visible')")
    p.keys.press('Escape')
    p.side('[data-suite-id=library]')
    p.find('.list .number').first.wait_for()
    assert p.page.evaluate("() => getComputedStyle(document.querySelector('.list .number')).borderTopWidth") == '0px'


@step
def nothing_found_offers_the_nearest_words(p):
    p.type('amplifeir')
    p.find('.middle').wait_for()
    assert p.find('.middle p').first.text_content() == 'Nothing found' and not p.find('.facets').is_visible()
    p.find('.middle .strong').click()
    p.page.wait_for_timeout(300)
    assert p.page.input_value('#q') == 'amplifier' and p.titles() == ['A treatise on amplifiers']
    p.chip('Articles').click()
    p.find('.middle').wait_for()
    assert p.chip('Articles').get_attribute('aria-pressed') == 'true', 'the filter that hides everything is in view'
    p.find('.middle .chip:has-text("Filters")').click()
    p.page.wait_for_timeout(300)
    assert p.titles() == ['A treatise on amplifiers']


@step
def a_long_book_gives_its_pages_by_pieces(p):
    p.home()
    p.type('amplifier')
    p.find('.card .more').wait_for()
    assert p.find('.card .found').count() == 100
    p.find('.card .more').click()
    assert p.find('.card .found').count() == 150 and p.find('.card .more').count() == 0


@step
def a_folder_left_out_then_read_again(p):
    p.home()
    box = p.find('.kept label', has_text='Mathematics').locator('input')
    for wanted in (str(NOTES + 4), str(NOTES + 5)):
        p.side('[data-suite=settings]')
        box.click()
        for _ in range(200):
            now = p.page.evaluate("() => fetch('/api/start').then(r => r.json())")
            if not now['progress']['running'] and str(now['overview']['documents']) == wanted:
                break
            p.page.wait_for_timeout(200)
        p.keys.press('Escape')
        p.view('library')
        p.page.wait_for_function("n => document.querySelector('.total').textContent === n + ' documents'", arg=wanted)
        p.view('search')


@step
def a_folder_that_is_not_one_is_refused(p):
    p.side('[data-suite=settings]')
    p.find('dialog button', has_text='+ Folder').click()
    p.page.fill('.chooser input', '/no/such/folder')
    p.keys.press('Enter')
    p.find('.chooser .why:has-text("No such folder")').wait_for()
    p.find('.chooser button', has_text='Choose this folder').click()
    p.find('.settings .why:has-text("No such folder")').wait_for()
    p.keys.press('Escape')
    p.find('dialog').wait_for(state='detached')


@step
def a_library_that_goes_away_and_comes_back(p):
    p.home()
    away = LIBRARY.with_name('away')
    LIBRARY.rename(away)
    try:
        p.view('library')
        p.find('.work button').click()
        p.find('.note').wait_for()
        assert str(LIBRARY) in p.find('.note').text_content()
        p.find('.note button[title="Look again"]').click()
        p.find('.toast', has_text='Still not there').wait_for()
        p.type('zoetrope')
        assert p.titles() == ['Dispersion of hollow fibres'], 'what is known can still be searched'
    finally:
        away.rename(LIBRARY)
    p.find('.note button').first.click()
    p.find('.note').wait_for(state='detached')
    p.home()


@step
def the_words_typed_never_go_in_a_ticket(p):
    if not p.find('[data-suite=report]').count():            # the public copy has no tickets
        return
    p.type('zoetrope')
    p.side('[data-suite=report]')
    p.find('textarea').first.wait_for()
    window = p.find('.tr-panel').first.text_content()
    assert 'view: search' in window and 'zoetrope' not in window and 'Dispersion' not in window
    p.side('[data-suite=report]')
    p.home()


@step
def the_first_reading_is_followed(p):
    page, state = p.page.context.new_page(), {'done': 40}
    real = json.loads(urllib.request.urlopen(p.page.url.split('#')[0] + 'api/start').read())

    def told(route):
        progress = {'running': True, 'stage': 'read', 'done': state['done'], 'total': 400, 'report': None, 'error': None, 'ended': 0}
        empty = {**real['overview'], 'documents': 0, 'years': [], 'updated': None}
        route.fulfill(json={**real, 'overview': empty, 'progress': progress})
    page.route('**/api/start', told)
    page.route('**/api/alive', told)
    page.goto(p.page.url.split('#')[0])
    page.locator('.middle progress').wait_for()
    assert page.locator('.middle').text_content() == 'First reading40 / 400'
    state['done'] = 80
    page.locator('.middle:has-text("80 / 400")').wait_for()
    page.close()


@step
def a_server_that_does_not_answer_is_said_at_once(p):
    p.page.evaluate("() => { window.asked = window.fetch; window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); }")
    p.page.fill('#q', 'zoetrope')
    p.find('.gone').wait_for(timeout=2000)
    p.page.evaluate('() => { window.fetch = window.asked; }')
    p.type('treatise')
    assert p.find('.gone').count() == 0 and p.titles() == ['A treatise on amplifiers']


@step
def a_reading_stopped_halfway_says_so(p):
    page = p.page.context.new_page()
    real = json.loads(urllib.request.urlopen(p.page.url.split('#')[0] + 'api/start').read())
    page.route('**/api/start', lambda route: route.fulfill(json={**real, 'overview': {**real['overview'], 'updated': None}}))
    page.goto(p.page.url.split('#')[0])
    page.keyboard.type('of')                                # the fault is said on the front page too
    page.locator('.note:has-text("not read yet")').wait_for()
    with page.expect_request('**/api/update'):
        page.locator('.note button').click()
    page.close()


@step
def the_other_pages_by_the_keyboard(p):
    p.type('dispersion')
    p.keys.press('ArrowRight')
    first = p.page.evaluate('() => document.activeElement.textContent')
    assert first.startswith('p. 1') and p.find('.card .passage').first.evaluate('n => n === document.activeElement')
    p.keys.press('ArrowDown')
    assert p.opened(lambda: p.keys.press('Enter'))[1] == 3
    p.keys.press('ArrowUp')
    p.keys.press('ArrowUp')
    assert p.page.evaluate('() => document.activeElement.textContent') == first
    p.keys.press('ArrowLeft')
    assert p.focused() == 'q'
    p.type('filter')
    p.keys.press('ArrowLeft')
    p.keys.press('ArrowRight')
    assert p.focused() == 'q', 'inside the words the arrow moves in the words'
    p.home()


@step
def the_nearest_words_are_explained(p):
    p.type('amplifeir')
    p.find('.middle').wait_for()
    assert 'Did you mean' in p.find('.middle').text_content()
    p.keys.press('Enter')
    p.page.wait_for_timeout(300)
    assert p.page.input_value('#q') == 'amplifier' and p.titles() == ['A treatise on amplifiers']
    p.home()


@step
def documents_come_and_go_while_the_page_is_open(p):
    p.home()
    p.view('library')
    p.find('.work button').click()
    p.find('.toast', has_text='Nothing new').wait_for()
    text = 'An account of noisy stages\nR. Fennimore, T. Oakhanger\nReceived 3 March 2007. Published 4 May 2008.\ndoi: 10.1234/stages.77'
    loose, other = LIBRARY / '(2007, Fennimore) Noisy stages.pdf', LIBRARY / 'C_Archives/noise in stages.pdf'
    tinypdf.write(loose, [text, 'The quince is ripe.'], title='An account of noisy stages', author='R. Fennimore, T. Oakhanger')
    tinypdf.write(other, [text, 'Another copy.'])
    try:
        p.find('.work button').click()
        p.find('.toast', has_text='2 new · 1 there twice').wait_for()
        p.type('')
        assert p.count('/') == '1'
        p.chip('/').click()
        p.page.wait_for_timeout(250)
        assert p.titles() == ['Noisy stages'] and 'folder=%2F' in p.page.url and p.chip('/').get_attribute('aria-pressed') == 'true'
        p.keys.press('Escape')
        p.page.wait_for_timeout(250)
        p.type('fennimore')
        assert sorted(p.titles()) == ['Noisy stages', 'noise in stages'] and p.find('.list .tag').all_text_contents() == ['≈ 2', '≈ 2']
        p.type('quince')
        p.find('#row-0 .dim').first.click()
        p.find('.card .same').wait_for()
        card = p.find('.card').text_content()
        assert 'An account of noisy stages' in card and 'T. Oakhanger' in card and '2008' in card
        assert p.find('.card .same').all_text_contents()[0].startswith('noise in stages')
        assert p.opened(lambda: p.find('.card .same a').first.click())[1] == 1
    finally:
        loose.unlink()
        other.unlink()
    p.home()
    p.view('library')
    p.find('.work button').click()
    p.find('.toast', has_text='2 gone').wait_for()
    p.home()


@step
def another_folder_then_the_first_taken_off(p):
    p.home()
    other = LIBRARY.with_name('other library')
    tinypdf.write(other / 'Shelf/(2003, Larkspur, PTL) A lone paper.pdf', ['A lone paper on lanterns.'])
    p.side('[data-suite=settings]')
    p.find('dialog button', has_text='+ Folder').click()
    p.page.fill('.chooser input', str(other.parent))
    p.keys.press('Enter')
    p.find('.folders button', has_text='other library').click()
    p.find('.folders button', has_text='Shelf').wait_for()
    assert p.find('.chooser input').input_value() == str(other) and '0 PDFs · 1 folder' in p.find('.chooser').text_content()
    p.find('.chooser button', has_text='Choose this folder').click()
    p.find('.settings .bib', has_text='other library').wait_for()
    names = lambda: [t.strip('\u200e') for t in p.find('.settings .bib .name').all_text_contents()][:-1]        # the last: the downloads
    assert names() == [str(LIBRARY), str(other)]
    p.until_read(NOTES + 6)
    p.keys.press('Escape')
    p.type('lanterns')
    p.settled()
    found = p.titles(), p.find('.places .way').text_content()
    assert found == (['A lone paper'], 'other library›Shelf›(2003, Larkspur, PTL) A lone paper.pdf'), found
    p.find('.places button', has_text='other library').click()
    p.settled()
    assert p.total() == '1 document' and p.chip('other library').get_attribute('aria-pressed') == 'true'
    p.opened(lambda: p.keys.press('Enter'))
    p.home()
    take_off = lambda name: (p.find('.settings .bib', has_text=name).locator('button').click(), p.find('dialog', has_text=re.compile(r'\d documents? leaves? the index')).last.wait_for())
    p.side('[data-suite=settings]')
    take_off('other library')
    p.find('dialog button', has_text='Keep').click()
    assert names() == [str(LIBRARY), str(other)]
    take_off(str(LIBRARY))
    p.find('dialog button', has_text='Take it off').click()
    p.until_read(1)
    p.find(f'.settings .name[title="{LIBRARY}"]').wait_for(state='detached')
    assert names() == [str(other)]
    p.page.wait_for_function("() => [...document.querySelectorAll('.kept .name')].map(n => n.textContent).join() === 'Shelf'")
    p.find('dialog button', has_text='+ Folder').click()
    p.page.fill('.chooser input', str(LIBRARY))
    p.find('.chooser button', has_text='Choose this folder').click()
    p.until_read(NOTES + 6)
    take_off('other library')
    p.find('dialog button', has_text='Take it off').click()
    p.page.wait_for_function('() => [...document.querySelectorAll(".kept .n")].filter(k => k.textContent).length === 4')
    names = sorted(p.find('.kept .name').all_text_contents())
    assert names == ['Archives', 'Mathematics', 'Physics', 'Signal Processing'], f'Settings follows the reading: {names}'
    p.keys.press('Escape')
    p.find('dialog').wait_for(state='detached')


@step
def the_names_of_folders(p):
    said = p.page.evaluate('names => names.map(BIB.folder)', ['B___P_Photonics', '3_Photonics', 'P_Photonics', 'C_Archives', '3D_materials', 'X_rays', '5G_networks', '/home/me/B___Papers', ''])
    assert said == ['Photonics', 'Photonics', 'Photonics', 'Archives', '3D materials', 'X rays', '5G networks', 'Papers', '/'], said
    assert p.page.evaluate("() => BIB.steps('/a//b//c/d.pdf')") == ['/a//b', '/a//b//c'] and p.page.evaluate("() => BIB.steps('c/d/e.pdf')") == ['c', 'c/d']


@step
def two_presses_on_a_folder_open_one(p):
    (LIBRARY.parent / 'nest/inside/deeper').mkdir(parents=True, exist_ok=True)
    p.home()
    p.side('[data-suite=settings]')
    p.find('dialog button', has_text='+ Folder').click()
    p.page.fill('.chooser input', str(LIBRARY.parent / 'nest'))
    p.keys.press('Enter')
    p.find('.folders button', has_text='inside').dblclick()
    p.find('.folders button', has_text='deeper').wait_for()
    p.page.wait_for_timeout(100)
    assert p.find('.chooser input').input_value() == str(LIBRARY.parent / 'nest/inside')
    p.find('.chooser button', has_text='Cancel').click()
    p.keys.press('Escape')
    p.find('dialog').first.wait_for(state='detached')


@step
def a_manager_of_references_makes_a_folder_a_document(p):
    def many(route):
        reply = route.fetch()
        told = reply.json()
        told['facets']['folder'] = [{'value': f'/me/Zotero//{n:04}', 'count': 1} for n in range(2300)]
        route.fulfill(response=reply, json=told)
    p.home()
    p.page.route('**/api/search?*', many)
    p.type('gain')
    p.find('.facets', has_text='and 2,240 folders: type their names').wait_for()
    assert p.find('.facets button').count() < 100
    p.page.unroute('**/api/search?*')
    p.home()


@step
def a_folder_that_is_not_read_says_why(p):
    def shut(route):
        told = route.fetch().json()
        told['tops'].append({'value': 'Linked', 'count': 0, 'shut': 'a link: add its folder'})
        route.fulfill(json=told)
    p.home()
    holds = p.page.evaluate("() => fetch('/api/start').then(r => r.json())")['overview']['documents']
    p.page.route('**/api/settings', shut)
    p.side('[data-suite=settings]')
    line = p.find('.kept label', has_text='Linked')
    assert line.locator('input').is_disabled() and not line.locator('input').is_checked() and 'not read, a link' in line.get_attribute('title')
    sent = p.posted('/api/settings', lambda: p.find('.kept input').first.click())
    assert 'Linked' not in sent['left_out'] and len(sent['left_out']) == 1
    p.posted('/api/settings', lambda: p.find('.kept input').first.click())
    p.keys.press('Escape')
    p.find('dialog').first.wait_for(state='detached')
    p.until_read(holds)
    p.page.unroute('**/api/settings')


@step
def documents_fetched_before_any_folder_is_chosen(p):
    page = p.page.context.new_page()
    real = json.loads(urllib.request.urlopen(p.page.url.split('#')[0] + 'api/start').read())
    for address in ('start', 'alive'):
        page.route(f'**/api/{address}', lambda route: route.fulfill(json={**real, 'library': {'path': '/me/Papers', 'here': True, 'chosen': False}}))
    page.goto(p.page.url.split('#')[0] + '#q=gain')
    page.locator('.note', has_text='Where are your documents?').locator('button', has_text='Choose a folder').click()
    page.locator('.chooser').wait_for()
    page.close()


@step
def the_first_start_asks_where_the_documents_are(p):
    page, posted = p.page.context.new_page(), []
    real = json.loads(urllib.request.urlopen(p.page.url.split('#')[0] + 'api/start').read())
    empty = {**real, 'overview': {**real['overview'], 'documents': 0, 'years': [], 'updated': None}, 'library': {'path': '', 'here': False, 'chosen': False}}
    page.route('**/api/start', lambda route: route.fulfill(json=empty))
    page.route('**/api/alive', lambda route: route.fulfill(json=empty))
    page.route('**/api/settings', lambda route: (posted.append(route.request.post_data_json), route.fulfill(json={'ok': True})))
    page.goto(p.page.url.split('#')[0])
    page.locator('.middle', has_text='Where are your documents?').wait_for()
    page.locator('.middle button').click()
    page.locator('.chooser input').fill(str(LIBRARY))
    page.locator('.chooser button', has_text='Choose this folder').click()
    page.wait_for_timeout(200)
    assert posted == [{'folders': [str(LIBRARY)]}]
    page.click('[data-suite-id=online]')                    # the services answer without any library
    page.locator('.middle', has_text='Enter searches these services').wait_for()
    page.close()


@step
def help_opens_at_its_top_and_its_bar_scrolls(p):
    p.page.set_viewport_size({'width': 1366, 'height': 480})
    try:
        p.side('[data-suite=help]')
        box = p.find('dialog').bounding_box()
        assert p.find('dialog').evaluate('n => [n.scrollTop, n.scrollHeight > n.clientHeight, n.offsetWidth - n.clientWidth > 5]') == [0, True, True]
        assert 'title:"raman gain"' in p.find('dialog').text_content()
        p.page.mouse.click(box['x'] + box['width'] - 6, box['y'] + box['height'] - 40)
        p.page.wait_for_timeout(150)
        assert p.find('dialog').count() == 1, 'its own bar does not close it'
        p.page.mouse.click(box['x'] - 20, box['y'] + 40)
        p.find('dialog').wait_for(state='detached')
    finally:
        p.page.set_viewport_size({'width': 1366, 'height': 768})
    p.home()
    p.keys.type('title:"on ampl')                           # the quotes not closed yet
    p.page.wait_for_timeout(300)
    assert p.titles() == ['A treatise on amplifiers'] and p.total() == '1 document'
    p.home()


@step
def theme_and_help(p):
    p.side('[data-suite=settings]')
    p.page.click('dialog button:has-text("Dark")')
    assert p.page.evaluate("() => document.documentElement.dataset.theme") == 'dark'
    p.page.click('dialog button:has-text("Computer")')
    p.keys.press('Escape')
    p.side('[data-suite=help]')
    assert 'author:' in p.find('dialog').text_content()
    p.keys.press('Escape')


if __name__ == '__main__':
    LIBRARY = pathlib.Path(sys.argv[2])
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
