"""The reader driven as a user would, on the real server with made-up documents: python3 -B tests/run.py --only tests/test_reader.py

The same two halves as test_page.py: pytest starts the server; this file, run by the interpreter that has Playwright, drives Brave and
says what happened, step by step. Each step is one test here. Without that interpreter or that browser everything is skipped, and says why.
"""
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

from tools_of_tests import browser, interpreter

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRIVER, BROWSER = interpreter('playwright', 'BIB_TEST_DRIVER'), browser()
PAPER, HEAVY, HURTFUL, DAMAGED, LOCKED, SHORT, SCAN, BOOK = 'Notes on the zirconium trellis', 'A heavy volume', 'A hurtful font', 'A damaged paper', 'A locked report', 'A short letter', 'Lectures on series', 'A treatise on amplifiers'
HEAVY_PAGES, BYTES = 40, 8_000_000
STEPS, LIBRARY = {}, None
# Thrown inside PDF.js's own worker when a document is closed while it opens: the page knows nothing of it, and the received copy is not edited.
NOISE = 'page: Worker was terminated'


def step(function):
    STEPS[function.__name__] = function
    return function


class Page:
    """Short words for the gestures of a user."""

    def __init__(self, page):
        self.page, self.keys, self.find = page, page.keyboard, page.locator
        self.home = page.url.split('#')[0].rstrip('/') + '/'

    def ask(self, words):
        """The words typed in the search, from the results."""
        for _ in range(2):
            if self.find('#reader').is_visible():
                self.keys.press('Escape')
                self.page.wait_for_timeout(120)
        self.page.fill('#q', words)
        self.page.wait_for_function('n => document.getElementById("q").value === n', arg=words)
        self.page.wait_for_load_state('networkidle')
        self.page.wait_for_timeout(200)

    def row(self, title):
        return self.find('.list [role=row]').filter(has=self.page.locator('.title').filter(has_text=re.compile(f'^{title}$')))

    def read(self, words, title, page=None):
        """The document opened from the results by its title, or from its card by one of the pages found."""
        self.ask(words)
        if not page:
            self.row(title).locator('.title').click()
            return None
        self.row(title).locator('.kind').click()
        self.find('.card .found').filter(has=self.page.locator(f'.page:text-is("p. {page}")')).locator('.passage').click()
        return self.seen(page)

    def seen(self, n):
        """The page n, once drawn, its words lit."""
        sheet = self.find(f'.sheet[data-page="{n}"]')
        sheet.locator('canvas').wait_for()
        self.page.wait_for_timeout(250)
        return sheet

    def number(self):
        return int(self.page.input_value('.reader-bar .number'))

    def on(self):
        """The place pointed at: (its page, its words), and whether it is in view."""
        return self.page.evaluate("""() => { const all = [...document.querySelectorAll('.sheet mark.on')], v = document.querySelector('.sheets').getBoundingClientRect();
            if (!all.length) return null;
            const r = all[0].getBoundingClientRect();
            return [Number(all[0].closest('.sheet').dataset.page), all.map(m => m.textContent).join(''), r.top >= v.top && r.bottom <= v.bottom]; }""")

    def view(self):
        return self.page.evaluate("() => { const v = document.querySelector('.sheets'); return {top: v.scrollTop, width: v.clientWidth, height: v.clientHeight}; }")

    def box(self, selector):
        return self.page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; }", selector)

    def posted(self, address, act):
        with self.page.expect_request(lambda r: r.url.endswith(address)) as told:
            act()
        return told.value.post_data_json


# ---- the steps, in order, on one page ------------------------------------------------------------------------------------

@step
def it_opens_at_the_page_with_the_words_lit(p):
    sheet = p.read('zirconium trellis', PAPER, 3)
    assert not p.find('.list').is_visible() or p.page.evaluate("() => document.getElementById('stage').inert"), 'the results are behind'
    assert p.number() == 3 and p.find('.reader-bar').text_content().count('/ 7') == 1
    assert [m.lower() for m in sheet.locator('mark').all_text_contents()] == ['zirconium', 'zirconium trellis'], 'words side by side are one place'
    assert p.on() == [3, 'zirconium trellis', True], 'where the words stand together, at the foot of the page, is in view'
    assert p.page.evaluate("() => document.activeElement.className") == 'sheets', 'the keys go to the pages'
    assert p.find('.reader-name b').text_content() == PAPER and p.page.title() == f'{PAPER} · Literature Search'


@step
def from_one_place_to_the_next(p):
    p.read('zirconium', PAPER, 3)
    assert p.on() == [3, 'zirconium', True]
    seen = []
    for _ in range(5):
        p.keys.press('F3')
        p.page.wait_for_timeout(350)
        seen.append(p.on())
    assert [s[0] for s in seen] == [3, 6, 7, 1, 1] and all(s[2] for s in seen), seen
    p.keys.press('Shift+F3')
    p.keys.press('Shift+F3')
    p.page.wait_for_timeout(350)
    assert p.on()[0] == 7, 'back over the first page, to the last'
    p.find('[title^="Next place"]').click()
    p.page.wait_for_timeout(350)
    assert p.on()[0] == 1


@step
def the_pages_found_in_a_list(p):
    p.read('zirconium', PAPER, 1)
    rows = p.find('.found-page')
    assert rows.locator('.page').all_text_contents() == ['p. 1', 'p. 3', 'p. 6', 'p. 7'] and p.find('.tally').text_content() == '4 pages'
    assert p.find('.found-page.on .page').text_content() == 'p. 1'
    rows.filter(has_text='p. 7').click()
    p.seen(7)
    assert p.number() == 7 and p.find('.found-page.on .page').text_content() == 'p. 7' and p.on()[0] == 7
    p.find('[title^="Pages found"]').click()
    assert not p.find('.reader-side').is_visible()
    p.find('[title^="Pages found"]').click()
    assert p.find('.reader-side').is_visible()


@step
def the_results_are_as_they_were_left(p):
    p.ask('filter')
    p.page.evaluate("() => { document.getElementById('found').scrollTop = 1400; }")
    p.page.wait_for_timeout(300)
    row = p.page.evaluate("() => { const l = document.getElementById('found').getBoundingClientRect(); return [...document.querySelectorAll('#found .hit')].find(n => n.getBoundingClientRect().top > l.top + 80).id; }")
    title, top, address = p.find(f'#{row} .title').text_content(), p.page.evaluate("() => document.getElementById('found').scrollTop"), p.page.url
    p.find(f'#{row} .title').click()
    p.seen(1)
    assert p.find('.reader-name b').text_content() == title and 'read=' in p.page.url and 'q=filter' in p.page.url
    asked = []
    p.page.on('request', lambda r: asked.append(r.url) if '/api/search' in r.url else None)
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    p.page.wait_for_timeout(300)
    assert p.page.url == address and p.page.evaluate("() => document.getElementById('found').scrollTop") == top and asked == []
    assert p.find('.list .on').get_attribute('id') == row and p.find('.card h2').text_content() == title, 'the one read is the one chosen'
    assert p.page.evaluate("() => !document.getElementById('stage').inert && document.activeElement !== document.body") and p.page.title() == 'Search · Literature Search'
    before = p.find('.card h2').text_content()
    p.keys.press('ArrowDown')
    p.page.wait_for_timeout(200)
    assert p.find('.card h2').text_content() != before, 'the keys are the list\'s again'


@step
def the_address_comes_back_to_the_page(p):
    p.read('zirconium', PAPER, 3)
    p.keys.press('ArrowRight')
    p.keys.press('ArrowRight')
    p.page.wait_for_timeout(500)
    assert p.number() == 5 and 'page=5' in p.page.url
    address = p.page.url
    p.page.reload()
    p.seen(5)
    assert p.number() == 5 and p.page.url == address
    p.keys.press('Escape')
    p.row(PAPER).wait_for()
    assert 'read=' not in p.page.url and p.page.input_value('#q') == 'zirconium'
    p.page.go_forward()
    p.seen(5)
    p.page.go_back()
    p.find('#reader').wait_for(state='hidden')
    other = p.page.context.new_page()                       # by the address alone: the results are behind all the same
    other.goto(address)
    other.locator('.sheet[data-page="5"] canvas').wait_for()
    other.keyboard.press('Escape')
    other.locator('.list .hit').first.wait_for()
    assert 'read=' not in other.url and other.locator('#reader').is_hidden()
    other.close()


@step
def the_place_in_the_list_and_the_document_do_not_mix(p):
    """Both are kept in the browser's history: the list's under its own address, the page read under the document's."""
    state = lambda: p.page.evaluate('() => history.state')
    p.ask('zirconium')
    p.page.evaluate("() => { window.wrote = []; const kept = history.replaceState; history.replaceState = function (s, ...rest) { if (location.hash.includes('read=')) window.wrote.push(Object.keys(s || {})); return kept.call(this, s, ...rest); }; }")
    p.row(PAPER).locator('.at').last.click()
    p.find('#reader').wait_for()
    p.page.wait_for_timeout(400)                            # the list writes its place 200 ms after a choice
    wrote = p.page.evaluate('() => { delete history.replaceState; return window.wrote; }')
    assert state()['depth'] == 1 and wrote and not any('place' in keys for keys in wrote), wrote
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    p.page.wait_for_timeout(400)
    chosen = p.find('.list .hit.on .title').get_attribute('href')
    assert state()['place']['id'] in chosen and p.find('.list .hit.on .title').text_content() == PAPER


@step
def the_name_of_the_view_leaves_the_document_and_nothing_else(p):
    p.read('zirconium', PAPER, 3)
    asked = []
    p.page.on('request', lambda r: asked.append(r.url) if '/api/search' in r.url else None)
    p.find('.suite-side').get_by_text('Search', exact=True).first.click()
    p.find('#reader').wait_for(state='hidden')
    p.page.wait_for_timeout(200)
    assert p.page.input_value('#q') == 'zirconium' and 'read=' not in p.page.url and p.row(PAPER).is_visible() and not asked


@step
def another_tab_and_the_other_viewers(p):
    p.ask('zirconium')
    link = p.row(PAPER).locator('.at').last
    page = int(link.text_content())
    with p.page.context.expect_page() as told:
        link.click(modifiers=['Control'])
    told.value.locator(f'.sheet[data-page="{page}"] canvas').wait_for()
    assert page > 1 and p.find('#reader').is_hidden() and 'q=zirconium&read=' in told.value.url and int(told.value.input_value('.reader-bar .number')) == page
    told.value.close()
    p.read('zirconium', PAPER, 3)
    assert p.posted('/api/open', lambda: p.find('.reader-bar [title*="computer\'s viewer"]').click())['page'] == 3
    p.keys.press('ArrowRight')
    assert p.posted('/api/open', lambda: p.keys.press('Control+Enter'))['page'] == 4
    for act in (lambda: p.find('.reader-bar [title*="browser\'s viewer"]').click(), lambda: p.keys.press('Control+p')):
        with p.page.context.expect_page() as told:
            act()
        assert '/file?id=' in told.value.url and told.value.url.endswith('#page=4')
        told.value.close()


@step
def a_page_long_to_draw_is_seen_meanwhile(p):
    p.ask('zirconium')
    p.page.evaluate("""async id => { const d = await pdfjsLib.getDocument({url: '/file?id=' + id, isEvalSupported: false}).promise, proto = (await d.getPage(1)).constructor.prototype, real = proto.render;
        proto.render = function (o) { const t = real.call(this, o); return {promise: t.promise.then(() => new Promise(done => setTimeout(done, 1800))), cancel: () => t.cancel()}; };
        window.quick = () => { proto.render = real; }; await d.destroy(); }""", re.search(r'read=(\w+)', p.row(PAPER).locator('.title').get_attribute('href'))[1])
    p.row(PAPER).locator('.at').first.click()
    p.find('.sheet[data-page="1"] .still').wait_for()
    p.page.wait_for_function("() => { const i = document.querySelector('.sheet .still'); return i && i.naturalWidth > 300; }")
    assert p.find('.sheet[data-page="1"] canvas').count() == 0
    p.page.evaluate('() => window.quick()')
    p.seen(1)
    assert p.find('.sheet[data-page="1"] .still').count() == 0


@step
def pages_by_number_by_keys_and_by_scroll(p):
    p.read('treatise', BOOK)
    p.seen(1)
    assert p.find('.tools .dim').first.text_content() == '/ 150'
    p.page.click('.reader-bar .number')
    p.keys.type('120')
    p.keys.press('Enter')
    p.seen(120)
    assert p.number() == 120 and abs(p.box('.sheet[data-page="120"]')['y'] - p.box('.sheets')['y'] - 10) < 2, 'its top is at the top'
    p.keys.press('ArrowLeft')
    p.page.wait_for_timeout(60)
    assert p.number() == 119
    p.keys.press('End')
    p.seen(150)
    assert p.number() == 150
    p.keys.press('Home')
    p.seen(1)
    p.keys.press('PageDown')
    p.keys.press('PageDown')
    p.page.wait_for_timeout(500)
    assert p.view()['top'] > 900 and p.number() == 2
    box = p.box('.sheets')
    p.page.mouse.move(box['x'] + 300, box['y'] + 300)
    for _ in range(4):
        p.page.mouse.wheel(0, 1000)
        p.page.wait_for_timeout(80)
    p.page.wait_for_timeout(300)
    assert p.number() == 4 and p.view()['top'] > 4900
    p.page.click('.reader-bar .number')
    p.keys.type('9999')
    p.keys.press('Enter')
    p.page.wait_for_timeout(300)
    assert p.number() == 150
    address = p.page.url
    p.page.goto('about:blank')
    p.page.goto(address.replace('page=150', 'page=9999'))          # an address may say anything
    p.seen(150)
    assert p.number() == 150
    p.page.click('.reader-bar .number')
    p.keys.type('x')
    p.keys.press('Escape')
    assert p.number() == 150 and p.find('#reader').is_visible(), 'Escape leaves the field first'


@step
def only_the_pages_near_the_view_are_drawn(p):
    p.read('treatise', BOOK)
    p.seen(1)
    for n in (30, 60, 90, 120):
        p.page.click('.reader-bar .number')
        p.keys.type(str(n))
        p.keys.press('Enter')
        p.seen(n)
    p.page.wait_for_timeout(600)
    drawn = [int(n) for n in p.page.evaluate("() => [...document.querySelectorAll('.sheet')].map(s => s.dataset.page)")]
    assert set(drawn) >= {119, 120, 121} and len(drawn) < 8 and all(abs(n - 120) < 5 for n in drawn), drawn
    assert p.find('.sheet canvas').count() == len(drawn), 'and those near it wait drawn'


@step
def the_zoom(p):
    p.read('treatise', BOOK)
    p.seen(1)

    def widths():
        p.page.wait_for_timeout(450)
        return p.page.evaluate("() => { const s = document.querySelector('.sheet'), c = s.querySelector('canvas'); return [s.getBoundingClientRect().width, c.width / devicePixelRatio, document.querySelector('.share').textContent]; }")
    width, canvas, share = widths()
    view = p.view()
    assert abs(width - (view['width'] - 24)) < 2 and abs(canvas - width) < 2, 'the width, at first'
    p.keys.press('Control++')
    wider = widths()
    assert wider[0] > width and abs(wider[1] - wider[0]) < 2 and wider[2] != share, 'drawn again, as finely'
    p.find('[title^="Smaller"]').click()
    assert widths()[0] < wider[0]
    p.find('[title="Fit the page"]').click()
    assert widths()[0] < width
    sheet = p.box('.sheet')
    assert sheet['h'] <= view['height'] - 18 and sheet['h'] > view['height'] - 24, 'the whole page'
    p.keys.press('Control+0')
    assert abs(widths()[0] - width) < 2
    # Ctrl and the wheel: what is under the pointer stays under it, and the window does not grow
    box, ratio = p.box('.sheets'), p.page.evaluate('() => [devicePixelRatio, innerWidth]')
    x, y = box['x'] + 200, box['y'] + 400
    place = "([x, y]) => { const s = document.elementsFromPoint(x, y).find(n => n.classList.contains('sheet')), r = s.getBoundingClientRect(); return [Number(s.dataset.page), (x - r.x) / r.width, (y - r.y) / r.height]; }"
    before = p.page.evaluate(place, [x, y])
    p.page.mouse.move(x, y)
    p.keys.down('Control')
    for _ in range(3):
        p.page.mouse.wheel(0, -100)
        p.page.wait_for_timeout(40)
    p.keys.up('Control')
    larger, after = widths(), p.page.evaluate(place, [x, y])
    assert larger[0] > width * 1.2 and p.page.evaluate('() => [devicePixelRatio, innerWidth]') == ratio
    assert before[0] == after[0] and abs(before[1] - after[1]) < .01 and abs(before[2] - after[2]) < .01, (before, after)
    p.keys.press('Control+0')


@step
def the_text_is_chosen_and_copied(p):
    sheet = p.read('zirconium', PAPER, 3)
    line = sheet.locator('.letters span', has_text='Line 2 of a page').first.bounding_box()
    p.page.mouse.move(line['x'] + 1, line['y'] + 4)
    p.page.mouse.down()
    p.page.mouse.move(line['x'] + line['width'] - 1, line['y'] + line['height'] * 1.9, steps=6)
    p.page.mouse.up()
    p.keys.press('Control+c')
    copied = p.page.evaluate('() => navigator.clipboard.readText()').splitlines()
    assert copied[:2] == ['Line 2 of a page like any other.', 'Line 3 of a page like any other.'], copied


@step
def words_cut_and_accents(p):
    lit = {}
    p.read('zirconium', PAPER, 1)
    for words in ('dispersion', 'real-time', '"trellis is made"', 'phenomene', 'différence'):
        if words == 'phenomene':
            p.keys.press('End')
            p.seen(7)
        p.keys.press('Control+f')
        p.keys.type(words)
        p.page.wait_for_timeout(700)
        lit[words] = p.find('.sheet mark').all_text_contents()
        p.keys.press('Escape')
    assert lit == {'dispersion': ['disper-', 'sion'], 'real-time': ['real-', 'time'], 'phenomene': ['phénomène'], 'différence': ['diff´erence'], '"trellis is made"': ['trellis is made']}


@step
def words_in_this_document(p):
    p.read('zirconium', PAPER, 1)
    p.keys.press('Control+f')
    assert p.page.evaluate('() => document.activeElement.value') == 'zirconium', 'those of the search, at first'
    p.keys.type('like any')
    p.page.wait_for_function("() => document.querySelector('.tally').textContent === '3 pages'")
    p.seen(2)
    assert p.on() == [2, 'like any', True] and p.find('.found-page').count() == 3 and 'find=like+any' in p.page.url
    p.keys.press('Enter')
    p.page.wait_for_timeout(300)
    assert p.on()[0] == 2
    p.keys.press('Control+a')
    p.keys.type('quince')
    p.page.wait_for_function("() => document.querySelector('.tally').textContent === '0 pages'")
    p.page.wait_for_function("() => !document.querySelector('.sheet mark') && document.querySelector('.tally.warn')")
    p.keys.press('Escape')
    assert p.find('#reader').is_visible() and p.page.evaluate("() => document.activeElement.className") == 'sheets'
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    assert p.page.input_value('#q') == 'zirconium' and 'find' not in p.page.url


@step
def the_contents_and_the_way_back(p):
    p.read('zirconium', PAPER, 3)
    p.find('.reader-side button:text-is("Contents")').click()
    assert p.find('.leaf').all_text_contents() == ['First part', 'The table', 'Second part']
    back = p.find('[title^="Back to where"]')
    top = p.view()['top']
    assert not back.is_visible()
    p.find('.leaf:text-is("The table")').click()
    p.seen(4)
    assert p.number() == 4 and back.is_visible()
    back.click()
    p.page.wait_for_timeout(400)
    assert p.number() == 3 and abs(p.view()['top'] - top) < 2 and not back.is_visible(), 'to the very place'
    p.find('.leaf:text-is("Second part")').click()
    p.page.wait_for_timeout(200)
    p.keys.press('Alt+ArrowLeft')
    p.page.wait_for_timeout(400)
    assert p.number() == 3
    p.find('.leaf:text-is("The table")').click()
    p.find('.leaf:text-is("Second part")').click()
    p.page.wait_for_timeout(300)
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    assert p.find('.list').is_visible() and p.page.input_value('#q') == 'zirconium', 'one Escape, however many links'


@step
def links(p):
    p.read('zirconium', PAPER, 1)
    p.keys.press('ArrowRight')
    sheet = p.seen(2)
    inside, outside = sheet.locator('.links button'), sheet.locator('.links a')
    assert inside.count() == 1 and outside.count() == 1, 'a link that would run something is not one'
    assert outside.get_attribute('href') == outside.get_attribute('title') == 'https://library.example/paper' and 'noopener' in outside.get_attribute('rel') and outside.get_attribute('target') == '_blank'
    inside.hover()
    p.page.wait_for_function("() => document.querySelector('.links button').title === 'Page 5'")
    inside.click()
    p.seen(5)
    sheet, view = p.box('.sheet[data-page="5"]'), p.box('.sheets')
    assert p.number() == 5 and abs((view['y'] + 10 - sheet['y']) / sheet['h'] - (842 - 400) / 842) < .01, 'at the height that the link says'


@step
def pages_of_other_shapes(p):
    p.read('zirconium', PAPER, 3)
    p.keys.press('ArrowRight')
    p.seen(4)
    p.keys.press('ArrowRight')
    p.keys.press('ArrowRight')
    turned = p.seen(6)
    across, up = p.box('.sheet[data-page="4"]') if p.find('.sheet[data-page="4"]').count() else None, p.box('.sheet[data-page="6"]')
    assert p.number() == 6 and up['w'] > up['h'] and (across is None or across['w'] > across['h'])
    mark = turned.locator('mark').bounding_box()
    assert mark['height'] > 3 * mark['width'], 'the letters turn with the page'
    ink = p.page.evaluate("""() => { const s = document.querySelector('.sheet[data-page="6"]'), c = s.querySelector('canvas'), a = s.getBoundingClientRect(), m = s.querySelector('mark').getBoundingClientRect(), k = c.width / a.width;
        const d = c.getContext('2d').getImageData((m.x - a.x) * k, (m.y - a.y) * k, m.width * k, m.height * k).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] < 128) n++; return n / (d.length / 4); }""")
    assert ink > .05, 'and are over their picture'
    p.keys.press('Home')
    p.seen(1)
    p.find('[title="Turn the pages"]').click()
    p.seen(1)
    first = p.box('.sheet[data-page="1"]')
    assert first['w'] > first['h'] and p.find('.sheet[data-page="1"] mark').first.bounding_box()['height'] > 20


@step
def a_heavy_file_is_read_by_parts(p):
    p.page.evaluate('() => { performance.setResourceTimingBufferSize(2000); performance.clearResourceTimings(); }')
    p.read('quince', HEAVY)
    p.find('.sheet canvas').first.wait_for()
    p.page.click('.reader-bar .number')
    p.keys.type('30')
    p.keys.press('Enter')
    sheet = p.seen(30)
    p.page.wait_for_timeout(500)
    assert 'quince 30' in sheet.locator('.letters').text_content()
    read = p.page.evaluate("() => performance.getEntriesByType('resource').filter(r => r.name.includes('/file?')).reduce((a, r) => a + r.encodedBodySize, 0)")
    assert 0 < read < BYTES / 2, read


@step
def what_cannot_be_read_says_so(p):
    for title, words, said in ((DAMAGED, 'damaged', 'This document is damaged'), (LOCKED, 'locked', 'This document is protected by a password')):
        p.read(words, title)
        p.find('#reader .middle p').wait_for()
        assert p.find('#reader .middle p').text_content() == said and not p.find('.sheets').is_visible()
        assert set(p.posted('/api/open', lambda: p.find('#reader .middle .strong').click())) == {'id', 'page'}
        p.keys.press('Escape')
        p.find('#reader').wait_for(state='hidden')
    p.ask('wombat letter')
    file = next(LIBRARY.rglob('*short letter.pdf'))
    away = file.with_name('away')
    file.rename(away)
    try:
        p.row(SHORT).locator('.title').click()
        p.find('#reader .middle p:has-text("no longer in its place")').wait_for()
        assert p.find('#reader .middle .strong').count() == 0
        p.find('#reader .middle button').click()
        p.find('#reader').wait_for(state='hidden')
    finally:
        away.rename(file)
    p.row(SHORT).locator('.title').click()
    p.seen(1)
    p.ask('')
    p.page.evaluate("() => { location.hash = '#read=ffffffffffff&page=3'; }")
    p.find('#reader .middle p:has-text("no longer in its place")').wait_for()
    p.keys.press('Escape')
    p.find('#stage[data-view=home]').wait_for()


what_cannot_be_read_says_so.noise = 'Failed to load resource'                                       # the browser says each 404 itself


@step
def a_scan(p):
    p.read('lectures', SCAN)
    p.seen(1)
    assert p.find('.tally').text_content() == 'no text' and not p.find('.reader-side').is_visible() and p.find('.sheet mark').count() == 0


@step
def one_after_the_other_at_once(p):
    """Left before it is there, and another one opened: the last asked for is the one shown."""
    p.ask('treatise')
    p.row(BOOK).locator('.title').click()
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    p.ask('zirconium')
    p.row(PAPER).locator('.title').click()
    p.seen(1)
    p.page.wait_for_timeout(300)
    assert p.find('.reader-name b').text_content() == PAPER and p.find('.tools .dim').first.text_content() == '/ 7'
    # The older one is ready only once the newer one is on the screen: what the server knows of it was late.
    p.ask('')
    older, newer = p.page.evaluate("""names => Promise.all(names.map(async n => { const r = await (await fetch('/api/search?limit=200&q=')).json(); return (r.documents || r.results.documents).find(d => d.title === n).id; }))""", [HEAVY, PAPER])
    late = []

    def hold(route):
        late.append(route)
    p.page.route(f'**/api/document?id={older}*', hold)
    p.page.evaluate('a => { location.hash = a; }', f'#read={older}&page=30')
    p.page.wait_for_timeout(500)
    p.page.evaluate('a => { location.hash = a; }', f'#read={newer}&page=2')
    p.seen(2)
    assert late
    for route in late:
        route.continue_()
    p.page.wait_for_timeout(400)
    p.page.unroute(f'**/api/document?id={older}*', hold)
    assert p.find('.reader-name b').text_content() == PAPER and p.find('.tools .dim').first.text_content() == '/ 7' and p.number() == 2
    p.read('zirconium', PAPER)
    p.seen(1)
    steps = p.page.evaluate('() => history.length')
    # Two at once, as a key held down gives them: only the document is left.
    p.page.evaluate("() => { for (let n = 0; n < 2; n++) document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true, cancelable: true})); }")
    p.page.wait_for_timeout(400)
    assert p.page.url.startswith(p.home) and p.find('#reader').is_hidden() and p.page.input_value('#q') == 'zirconium' and p.page.evaluate('() => history.length') == steps


@step
def left_while_a_page_is_on_its_way(p):
    """The reading of its file stops, the next document is drawn, and the console stays silent whatever the moment."""
    p.read('quince', HEAVY)
    p.seen(1)
    p.page.wait_for_timeout(400)
    held, stopped = [], []
    p.page.on('requestfailed', lambda r: stopped.append(r.url) if '/file?' in r.url else None)

    def hold(route):                                       # from now on the file does not answer
        held.append(route)
    p.page.route('**/file?*', hold)
    p.page.click('.reader-bar .number')
    p.keys.type('30')
    p.keys.press('Enter')
    for _ in range(40):
        p.page.wait_for_timeout(50)
        if held:
            break
    assert held and p.find('.sheet[data-page="30"] canvas').count() == 0
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    p.page.wait_for_timeout(200)
    assert stopped, 'the file is no longer read'
    p.page.unroute('**/file?*', hold)
    p.read('zirconium', PAPER)
    p.seen(1)
    assert p.find('.sheet[data-page="1"] mark').count()
    p.ask('quince')
    asked = []
    p.page.on('request', lambda r: asked.append(r.url) if '/file?' in r.url else None)
    p.page.evaluate("() => { const id = document.querySelector('.list .title').href.match(/read=(\\w+)/)[1], home = location.href; BIB.read({id, title: '', passages: [], state: 'ok'}, 1); BIB.unread(); history.replaceState(null, '', home); }")
    p.page.wait_for_timeout(300)
    assert asked == [], 'left at once: its file is not asked for'
    p.page.evaluate("""async () => { const id = document.querySelector('.list .title').href.match(/read=(\\w+)/)[1], home = location.href, pause = t => new Promise(r => setTimeout(r, t));
        for (const page of [5, 30, 5, 30, 1, 1]) for (let wait = 0; wait < 100; wait += wait < 40 ? 4 : 12) {
          BIB.read({id, title: '', passages: [], state: 'ok'}, page); if (wait) await pause(wait); BIB.unread(); history.replaceState(null, '', home); await pause(40); } }""")


@step
def the_column_while_reading(p):
    p.read('zirconium', PAPER, 3)
    p.page.click('[data-suite=help]')
    p.find('dialog').wait_for()
    assert 'In a document' in p.find('dialog').text_content()
    p.keys.press('Escape')
    p.find('dialog').wait_for(state='detached')
    assert p.find('#reader').is_visible()
    if p.find('[data-suite=report]').count():                # the public copy has no tickets
        p.page.click('[data-suite=report]')
        p.find('.tr-panel textarea').first.wait_for()
        ticket = p.find('.tr-panel').first.text_content()
        assert 'view: reader' in ticket and 'zirconium' not in ticket and PAPER not in ticket
        p.page.click('[data-suite=report]')
    p.page.click('[data-suite-id=library]')
    p.find('.list .entry').first.wait_for()
    assert p.find('#reader').is_hidden() and 'read=' not in p.page.url and 'view=library' in p.page.url
    p.page.go_back()
    p.seen(3)
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')


@step
def the_sheet_is_white_in_both_themes(p):
    for theme in ('light', 'dark'):
        p.page.emulate_media(color_scheme=theme)
        p.read('zirconium', PAPER, 3)
        paper = p.page.evaluate("""() => { const c = document.querySelector('.sheet[data-page="3"] canvas'), d = c.getContext('2d').getImageData(4, 4, 1, 1).data;
            return [[...d], getComputedStyle(document.querySelector('.sheet')).backgroundColor, getComputedStyle(document.querySelector('.reader-bar')).backgroundColor]; }""")
        # Brave moves each pixel that is read by one, so as not to be recognised.
        assert min(paper[0]) > 252 and paper[1] == 'rgb(255, 255, 255)' and paper[2] == {'light': 'rgb(255, 255, 255)', 'dark': 'rgb(27, 32, 41)'}[theme], (theme, paper)
    p.page.emulate_media(color_scheme='light')


@step
def nothing_is_wider_than_the_screen(p):
    for size in ((1920, 1080), (1366, 768), (911, 512)):
        p.page.set_viewport_size({'width': size[0], 'height': size[1]})
        p.read('zirconium', PAPER, 3)
        assert p.page.evaluate("() => [document.documentElement, ...document.querySelectorAll('#reader, .reader-bar, .sheets, .reader-side')].every(n => n.scrollWidth <= n.clientWidth)"), size
        view = p.view()
        assert abs(p.box('.sheet[data-page="3"]')['w'] - (view['width'] - 24)) < 2 and view['height'] == size[1] - 44, (size, 'the page has the whole height below the bar')
    p.page.set_viewport_size({'width': 1366, 'height': 768})
    p.page.wait_for_timeout(400)
    assert p.number() == 3 and p.on()[0] == 3, 'still at the same page'
    p.ask('numbat')
    p.find('.list .title').first.click()
    p.seen(1)
    bar, last = p.box('.reader-bar'), p.box('.reader-bar > :last-child')
    assert last['x'] + last['w'] <= bar['x'] + bar['w'] + 1 and p.find('.reader-name').evaluate('n => n.scrollWidth > n.clientWidth || [...n.children].some(c => c.scrollWidth > c.clientWidth)'), 'the long title is cut, not the signs'


@step
def a_font_that_hides_code(p):
    """CVE-2024-4367. The code runs when both guards are down: the document is truly hurtful. Each guard alone stops it."""
    ran = {}
    p.ask('hurtful wombat')
    address = p.home + '#q=hurtful+wombat&read=' + p.page.evaluate("() => document.querySelector('.list .title').href.match(/read=(\\w+)/)[1]")
    for name, options, policy in (('both down', True, True), ('policy alone', True, False), ('option alone', False, True), ('as it is', False, False)):
        context = p.page.context.browser.new_context()
        page = context.new_page()
        if options:
            def script(route):
                route.fulfill(body=route.fetch().text().replace('isEvalSupported: false', 'isEvalSupported: true'), content_type='text/javascript')
            page.route('**/web/reader.js', script)
        if policy:
            def document(route):
                reply = route.fetch()
                route.fulfill(response=reply, headers={**reply.headers, 'content-security-policy': reply.headers['content-security-policy'].replace("script-src 'self'", "script-src 'self' 'unsafe-eval'")})
            page.route(p.home, document)
        page.goto(address)
        page.locator('.sheet canvas').wait_for()
        page.wait_for_timeout(300)
        ran[name] = page.evaluate('() => Boolean(window.hurt)')
        context.close()
    assert ran == {'both down': True, 'policy alone': False, 'option alone': False, 'as it is': False}, ran


def drive(url, only):
    """Runs the steps whose name holds one of these words, every one without; one line of JSON for each: name, error or null."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(BROWSER), args=['--no-first-run'])
        context = browser.new_context(viewport={'width': 1366, 'height': 768}, permissions=['clipboard-read', 'clipboard-write'], color_scheme='light')
        context.add_init_script("try { localStorage.getItem('bibliography.suite-side') || localStorage.setItem('bibliography.suite-side', 'open'); } catch (e) { /* about:blank */ }")        # the column unfolded
        page = context.new_page()
        page.set_default_timeout(6000)
        said = []
        page.on('pageerror', lambda e: said.append(f'page: {e}'))
        page.on('console', lambda m: said.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)
        context.route('**/api/open', lambda route: route.fulfill(json={'ok': True}))
        page.goto(url)
        for name, act in STEPS.items():
            if only and not any(word in name for word in only):
                continue
            begun, error = time.monotonic(), None
            try:
                act(Page(page))
            except Exception as e:                          # AssertionError or Playwright's own: said, the next step goes on
                at = next(k for k in reversed(traceback.extract_tb(e.__traceback__)) if k.name == name)
                error = f'line {at.lineno}, {at.line} {type(e).__name__}: {e}'[:900]
                page.wait_for_timeout(400)                  # a page being left is left first
                page.goto('about:blank')
                page.goto(url)
            noise = getattr(act, 'noise', None)
            print(json.dumps({'step': name, 'error': error, 'console': [s for s in said if s != NOISE and (not noise or noise not in s)], 'seconds': round(time.monotonic() - begun, 2)}), flush=True)
            said.clear()
        browser.close()


# ---- pytest ------------------------------------------------------------------------------------------------------------------

if __name__ == '__main__':
    LIBRARY = pathlib.Path(sys.argv[2])
    drive(sys.argv[1], sys.argv[3:])
else:
    import pytest

    import reader_library

    def _free_port():
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            return s.getsockname()[1]

    @pytest.fixture(scope='module')
    def told(tmp_path_factory, request):
        """What the driver said of each step."""
        chosen = [i.callspec.params['name'] for i in request.session.items if i.path == request.path and hasattr(i, 'callspec')]      # with -k, these steps only
        for needed, what in ((DRIVER, 'a Python with Playwright, BIB_TEST_DRIVER'), (BROWSER, 'a browser, BIB_TEST_BROWSER')):
            if not needed or not os.path.lexists(needed):
                pytest.skip(f'not here: {what}')
        assert reader_library.HEAVY_PAGES == HEAVY_PAGES and reader_library.JUNK * HEAVY_PAGES == BYTES
        place, port = tmp_path_factory.mktemp('reader'), _free_port()
        library = reader_library.make(place / 'library')
        env = {**os.environ, 'BIB_PRIVATE': str(place / 'private'), 'BIB_TICKETS': str(place / 'tickets'), 'BIB_LIBRARY': str(library), 'PYTHONDONTWRITEBYTECODE': '1'}
        url = f'http://127.0.0.1:{port}/'
        server = subprocess.Popen([sys.executable, '-B', str(ROOT / 'src/interface/server.py'), '--port', str(port), '--no-window'],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(600):
                try:
                    with urllib.request.urlopen(f'{url}api/progress', timeout=5) as reply:
                        if json.loads(reply.read())['progress']['ended']:
                            break
                except OSError:
                    assert server.poll() is None, server.stderr.read()
                time.sleep(0.1)
            run = subprocess.run([str(DRIVER), '-B', __file__, url, str(library), *chosen], capture_output=True, text=True, timeout=300)
        finally:
            server.terminate()
            faults = server.communicate(timeout=30)[1]
        lines = {k['step']: k for k in map(json.loads, run.stdout.splitlines())}
        if not lines:
            pytest.skip('the browser does not start: ' + run.stderr.strip()[-400:])
        return {**lines, 'faults': faults, 'driver': run.stderr}

    @pytest.mark.parametrize('name', STEPS)
    def test_step(told, name):
        assert name in told, told['driver'][-600:]
        assert told[name]['error'] is None, told[name]['error']
        assert told[name]['console'] == [], 'the console stays silent'

    def test_the_server_never_failed(told):
        assert told['faults'] == ''
