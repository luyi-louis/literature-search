"""The filters, the table, the place in the list, driven as a user would: python3 -B tests/run.py --only tests/test_page_filters.py  (how: driven.py)"""
import sys

from driven import NOTES, OPEN, STEPS, drive, step, steps_of


@step
def the_facets_filter_and_the_address_keeps_them(p):
    p.home()
    p.type('of')
    before = p.total()
    p.chip('1990s').click()
    p.page.wait_for_timeout(250)
    assert p.total() == '20 documents' and 'from=1990&to=1999' in p.page.url and p.chip('1990s').get_attribute('aria-pressed') == 'true'
    assert p.count('before 1990') == '60', 'the other decades keep their count'
    p.page.go_back()
    p.page.wait_for_timeout(300)
    assert p.total() == before and 'from' not in p.page.url and p.page.input_value('#q') == 'of'
    p.page.go_forward()
    p.page.wait_for_timeout(300)
    assert p.total() == '20 documents'
    p.page.reload()
    p.find('.list .hit').first.wait_for()
    assert p.total() == '20 documents' and p.page.input_value('#q') == 'of'
    p.chip('1990s').click()
    p.page.wait_for_timeout(250)
    assert p.total() == before
    p.page.go_back()
    p.page.go_back()
    p.page.wait_for_timeout(300)
    assert p.page.input_value('#q') == 'of' and 'from' not in p.page.url
    p.page.go_back()
    p.page.wait_for_timeout(300)
    assert p.page.input_value('#q') == '', 'a word is one step, not one a letter'


@step
def every_document_in_one_table(p):
    p.home()
    p.view('library')
    p.find('.list .entry').first.wait_for()
    assert p.find('#found').get_attribute('aria-rowcount') == str(NOTES + 5) and p.find('.list .entry').count() < 45, 'only the rows in view are in the page'
    assert not p.find('.card').is_visible()
    assert 'Signal Processing › Articles' in p.find('.list .entry .dim:last-child').all_text_contents()
    years = [int(t) for t in p.find('.list .entry .number:nth-child(5)').all_text_contents() if t]
    assert years[0] == 2024 and years == sorted(years, reverse=True)
    p.find('.heads button[title="Year"]').click()
    p.page.wait_for_timeout(250)
    assert p.find('.list .entry .number:nth-child(5)').first.text_content() == '1960' and p.find('.heads button[title="Year"]').get_attribute('aria-sort') == 'ascending'
    p.find('.heads button[title="Year"]').click()
    p.page.wait_for_timeout(250)
    assert p.find('.list .entry .number:nth-child(5)').first.text_content() == '2024' and p.find('.heads button[title="Year"]').get_attribute('aria-sort') == 'descending'
    p.page.evaluate("() => { const l = document.getElementById('found'); l.scrollTop = l.scrollHeight; }")
    p.page.wait_for_timeout(400)
    assert p.find(f'#row-{NOTES + 4} .title').text_content() and p.find('.list .waiting').count() == 0
    for part in (0, .3, .6, .9):
        p.page.evaluate("part => { const l = document.getElementById('found'); l.scrollTop = part * l.scrollHeight; }", part)
        p.page.wait_for_timeout(60)
    assert p.find('.list .entry').count() < 45, 'those out of view have left it'
    p.page.evaluate("() => { const l = document.getElementById('found'); l.scrollTop = l.scrollHeight; }")
    p.find(f'#row-{NOTES + 4} .dim').last.click()
    assert p.find('.card h2').is_visible()


@step
def the_lists_that_need_an_eye(p):
    p.home()
    p.view('library')
    for name, tag in (('No text', 'no text'), ('Unreadable', 'encrypted')):
        assert p.count(name) == '1'
        p.chip(name).click()
        p.page.wait_for_timeout(250)
        assert p.find('.list .entry').count() == 1 and p.find('.list .tag').all_text_contents() == [tag], name
        p.chip(name).click()
        p.page.wait_for_timeout(250)


@step
def a_star_kept(p):
    p.home()
    p.type('zoetrope')
    p.find('.card .star').click()
    p.find('.card .star.on').wait_for()
    assert p.find('.list .lit-star').count() == 1
    p.keys.press('Escape')
    p.view('library')
    p.page.reload()
    p.chip_star().click()
    p.page.wait_for_timeout(250)
    assert p.titles() == ['Dispersion of hollow fibres'] and p.chip_star().get_attribute('aria-pressed') == 'true'
    p.find('#row-0 .dim').first.click()
    p.find('.card .star.on').click()
    p.find('.middle', has_text='Nothing found').wait_for()
    p.home()
    p.view('library')
    assert p.chip_star().count() == 0
    p.home()


@step
def nothing_is_wider_than_the_screen(p):
    for size in ((1920, 1080), (1366, 768), (911, 512)):     # the last: 1366 x 768 at 150 %
        p.page.set_viewport_size({'width': size[0], 'height': size[1]})
        for view in ('search', 'library'):
            p.view(view)
            p.type('filter')
            assert p.page.evaluate("() => [document.documentElement, ...document.querySelectorAll('#stage, .list, .card, .facets')].every(n => n.scrollWidth <= n.clientWidth)"), (size, view)
            assert p.find('.list').bounding_box()['height'] > 200, (size, view)
        p.home()
    p.page.set_viewport_size({'width': 1366, 'height': 768})


@step
def the_arrows_and_enter_go_to_the_documents_after_any_click(p):
    p.home()
    p.type('filter')
    p.chip('Articles').click()
    p.page.wait_for_timeout(250)
    for _ in range(2):
        p.keys.press('ArrowDown')
    second = p.find('.list .on .title').text_content()
    assert p.opened(lambda: p.keys.press('Enter'))[0] and p.find('.card h2').text_content() == second
    assert p.chip('Articles').get_attribute('aria-pressed') == 'true' and p.find('#row-2.on').count() == 1, 'Enter is for the document'
    p.chip('Articles').click()
    p.page.wait_for_timeout(250)
    p.keys.type('s of')
    p.page.wait_for_timeout(300)
    assert p.page.input_value('#q') == 'filters of', 'a letter typed after a click goes in the field'
    p.find('#row-1 .meta').click()
    p.keys.type('x')
    assert p.page.input_value('#q') == 'filters ofx', 'and after a click in the list'
    p.type('filter')
    p.find('#row-1 .meta').click()
    p.find('.card .star').click()
    p.find('.card .star.on').wait_for()
    p.opened(lambda: p.keys.press('Enter'))
    assert p.find('#row-1.on').count() == 1 and p.find('.card .star.on').count() == 1, 'Enter at once after the star is for the document too'
    p.keys.press('ArrowDown')
    p.opened(lambda: p.keys.press('Enter'))
    assert p.find('#row-2.on').count() == 1 and p.find('#row-1 .lit-star').count() == 1, 'the star stays'
    p.keys.press('ArrowUp')
    p.find('.card .star.on').click()
    p.find('.list .lit-star').wait_for(state='detached')
    p.view('library')
    p.find('.heads button[title="Title"]').click()
    p.page.wait_for_timeout(250)
    for key in ('ArrowDown', 'ArrowDown'):
        p.keys.press(key)
    p.opened(lambda: p.keys.press('Enter'))
    assert 'sort=title' in p.page.url and p.find('#row-1.on').count() == 1
    p.chip('Articles').focus()                              # by the keyboard alone: Tab, Enter, then the arrows
    p.keys.press('Enter')
    p.page.wait_for_timeout(250)
    assert p.focused() == 'Articles' and 'kind=article' in p.page.url
    p.keys.press('ArrowDown')
    p.opened(lambda: p.keys.press('Enter'))
    assert p.focused() == 'found' and 'kind=article' in p.page.url and p.find('#row-0.on').count() == 1
    p.home()


@step
def the_folder_in_force_is_always_in_view(p):
    p.home()
    p.page.set_viewport_size({'width': 800, 'height': 640})
    def seen(name):
        row, box = p.find('.clipped').bounding_box(), p.chip(name).bounding_box()
        return row['y'] - 1 <= box['y'] and box['y'] + box['height'] <= row['y'] + row['height'] + 1
    try:
        p.view('library')
        assert not seen('Mathematics'), 'the row is folded'
        for width in (1920, 1366):                          # the years on one line, whatever the window becomes
            p.page.set_viewport_size({'width': width, 'height': 640})
            p.page.wait_for_timeout(150)
            assert p.find('.facets .group').first.bounding_box()['height'] < 40, width
        assert p.chip('before 1990').is_visible() and not p.chip('1980s').is_visible()
        p.page.set_viewport_size({'width': 800, 'height': 640})
        p.page.wait_for_timeout(150)
        p.find('.facets .more').click()
        p.chip('Mathematics').click()
        p.page.wait_for_timeout(250)
        p.find('.facets .more').click()
        assert seen('Mathematics') and p.chip('Mathematics').get_attribute('aria-pressed') == 'true'
        p.page.reload()
        p.find('.list .entry').first.wait_for()
        assert seen('Mathematics')
        place = p.chip('Mathematics').bounding_box()
        for pressed in ('false', 'true'):
            p.page.mouse.click(place['x'] + place['width'] / 2, place['y'] + place['height'] / 2)
            p.page.wait_for_timeout(250)
            assert p.chip('Mathematics').get_attribute('aria-pressed') == pressed, 'it stays under the mouse'
        p.page.keyboard.press('Escape')
        p.page.wait_for_timeout(250)
        p.chip('Physics').focus()
        last = p.find('.clipped .chip').last
        last.focus()
        p.page.focus('#q')
        assert p.find('.clipped').evaluate('n => n.scrollTop') == 0, 'the folded row comes back to its first line'
    finally:
        p.page.set_viewport_size({'width': 1366, 'height': 768})
    p.home()


@step
def a_chip_clicked_twice_at_one_place_is_undone(p):
    p.home()
    every, chosen = ('() => [...document.querySelectorAll(".facets .chip%s")].map(b => b.title)' % k for k in (':not(.more)', '.on'))
    def go(asked):
        p.page.mouse.move(700, 600)
        p.page.evaluate('address => { location.hash = address; }', asked)
        p.settled()
    for asked in ('view=library', 'q=filter', 'q=of&from=1995&to=2003', 'q=of&folder=B___Physics%2FB___P_Photonics', 'q=of&state=unreadable'):
        go(asked)
        for title in p.page.evaluate(every if asked in ('view=library', 'q=filter') else chosen):
            go(asked)
            before, box = p.page.evaluate(chosen), p.find(f'.facets .chip[title="{title}"]').bounding_box()
            if box['y'] > p.find('.clipped').bounding_box()['y'] + 28:
                continue
            for _ in range(2):
                p.page.mouse.click(box['x'] + box['width'] - 5, box['y'] + box['height'] / 2)      # near its end: where a chip that shrinks is left
                p.settled()
            after = p.page.evaluate(chosen)
            assert set(after) <= set(before) and (title in after) == (title in before), (asked, title, after)
    p.home()


@step
def every_chip_counts_the_present_results(p):
    p.home()
    p.type('zoetrope')
    p.find('.card .star').click()
    p.find('.card .star.on').wait_for()
    p.view('library')
    for words in ('', 'treatise', 'zoetrope'):
        p.type(words)
        total = p.total()
        for name in p.find('.facets .chip:not(.more)').evaluate_all('all => all.map(b => b.title)'):
            chip = p.find(f'.facets .chip[title="{name}"]')
            n = chip.locator('.n').text_content()
            assert ('none' in chip.get_attribute('class').split()) == (n == '0'), (words, name)
            for expected in (n, total) if n != '0' else ():     # chosen, then taken off
                chip.click()
                p.settled()
                assert p.total().split()[0] == expected.split()[0], (words, name)
    p.home()


@step
def the_card_of_the_table_closes(p):
    p.home()
    p.view('library')
    p.type('of')
    p.chip('Physics').click()
    p.page.wait_for_timeout(250)
    total, folder = p.total(), p.find('.list .entry .dim:last-child').first
    assert folder.is_visible()
    for close in (lambda: p.keys.press('Escape'), lambda: p.find('.card [title^=Close]').click()):
        p.find('#row-1 .dim').first.click()
        p.find('.card h2').wait_for()
        assert not folder.is_visible()
        close()
        p.find('.card').wait_for(state='hidden')
        assert p.total() == total and p.page.input_value('#q') == 'of' and folder.is_visible() and p.chip('Physics').get_attribute('aria-pressed') == 'true'
    p.keys.press('ArrowDown')
    assert p.find('.card h2').is_visible() and p.find('#row-2.on').count() == 1, 'the arrows go on from there'
    p.view('search')
    p.find('.card h2').wait_for()
    assert p.find('.card [title^=Close]').count() == 0
    p.home()


@step
def back_and_reload_keep_the_place(p):
    p.home()
    p.type('filter')
    p.find('#found').evaluate('n => { n.scrollTop = 6000; }')
    p.page.wait_for_timeout(300)
    row = p.find('.list .hit[id]').nth(5)
    row.locator('.meta').click()
    p.page.wait_for_timeout(400)
    def place():
        return p.find('.list .on').get_attribute('id'), p.find('.list .on .title').text_content(), p.find('.card h2').text_content(), round(p.find('.list .on').bounding_box()['y'])
    def back_there():
        p.find('.list .on').wait_for()
        p.page.wait_for_timeout(300)
        return place() == before
    before = place()
    assert int(before[0].removeprefix('row-')) > 50
    p.chip('1990s').click()
    p.page.wait_for_timeout(300)
    assert p.total() == '20 documents' and p.find('#row-0.on').count() == 1
    p.page.go_back()
    assert back_there(), (before, place())
    p.page.reload()
    assert back_there(), (before, place())
    p.view('library')
    p.page.wait_for_timeout(200)
    assert p.find('.list .on').count() == 0
    p.view('search')
    assert back_there(), (before, place())
    p.type('filters')
    p.page.wait_for_timeout(200)
    assert p.find('#row-0.on').count() == 1, 'other words, another list'
    p.home()


@step
def what_is_opened_from_the_list_is_the_one_chosen(p):
    p.home()
    p.type('filter')
    title = p.find('#row-3 .title').text_content()
    p.opened(lambda: p.find('#row-3 .title').click())
    assert p.find('#row-3.on').count() == 1 and p.find('.card h2').text_content() == title
    p.keys.press('ArrowDown')
    assert p.find('#row-4.on').count() == 1
    assert p.opened(lambda: p.find('#row-1 .at').first.click())[1] == 1 and p.find('#row-1.on').count() == 1
    tabs = len(p.page.context.pages)
    p.opened(lambda: p.find('#row-2 .title').dblclick())
    p.page.wait_for_timeout(400)
    assert len(p.page.context.pages) == tabs, 'a double click on a title opens it once'
    p.home()


@step
def those_without_a_year(p):
    p.home()
    p.view('library')
    assert p.count('No year') == '1'
    p.chip('No year').click()
    p.page.wait_for_timeout(250)
    assert p.titles() == ['Lectures on series'] and 'from=none' in p.page.url and p.chip('No year').get_attribute('aria-pressed') == 'true'
    p.chip('No year').click()
    p.type('filter')
    assert p.count('No year') == '0'
    p.home()


@step
def the_order_is_offered_where_there_is_one(p):
    p.home()
    p.view('library')
    p.chip('Books').click()
    p.view('search')
    assert not p.find('.sorts').is_visible(), 'without words there is the newest first only'
    p.type('of')
    assert p.find('.sorts').is_visible() and p.find('.sorts .on').text_content() == 'Relevance'
    p.view('library')
    assert p.find('.heads .way').all_text_contents() == [''] * 6
    p.home()
    p.view('library')
    p.page.wait_for_timeout(250)
    assert p.find('.heads button[title="Year"]').get_attribute('aria-sort') == 'descending', 'the order there is at first is said'
    p.home()


@step
def everything_taken_off_with_the_mouse(p):
    p.type('of')
    p.chip('Articles').click()
    p.chip('1990s').click()
    p.page.wait_for_timeout(250)
    p.find('.line button', has_text='Filters').click()
    p.page.wait_for_timeout(250)
    assert p.page.input_value('#q') == 'of' and 'kind' not in p.page.url and 'from' not in p.page.url and not p.find('.line button', has_text='Filters').is_visible()
    p.chip('Articles').click()
    p.page.wait_for_timeout(150)
    p.view('search')
    p.at_home()
    assert p.page.input_value('#q') == '' and p.focused() == 'q'
    p.page.go_back()
    p.page.wait_for_timeout(250)
    assert p.page.input_value('#q') == 'of' and 'kind=article' in p.page.url
    p.home()


@step
def an_address_with_unknown_values(p):
    p.page.goto(p.page.url.split('#')[0] + '#view=nowhere&kind=zebra&state=lost&from=abc&to=-4&sort=colour&q=treatise')
    p.page.reload()
    p.find('.list .hit').first.wait_for()
    assert p.titles() == ['A treatise on amplifiers'] and p.find('.toast').count() == 0
    p.home()


@step
def the_years_stay_on_one_line_in_a_narrow_window(p):
    p.home()
    p.type('filters')
    decades = lambda: p.page.evaluate("() => { const r = document.querySelector('.facets').firstElementChild; return [r.clientHeight < 40, r.children.length]; }")
    p.page.set_viewport_size({'width': 1280, 'height': 768})
    p.page.wait_for_timeout(400)
    narrow = decades()
    p.page.set_viewport_size({'width': 1366, 'height': 768})
    p.page.wait_for_timeout(400)
    wide = decades()
    assert narrow[0] and wide[0] and narrow[1] < wide[1], (narrow, wide)


if __name__ == '__main__':
    drive(sys.argv[1], sys.argv[3:] or STEPS, OPEN)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
