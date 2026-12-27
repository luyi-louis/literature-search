"""The papers online, driven as a user would; the services are played: python3 -B tests/run.py --only tests/test_page_online.py  (how: driven.py)"""
import sys

from driven import STEPS, drive, step, steps_of


class Asked:
    """The questions that leave the page for the services; those about what is known already do not count."""

    def __init__(self, page):
        self.page, self.told = page, []

    def __enter__(self):
        self.page.on('request', self.see)
        return self.told

    def __exit__(self, *_):
        self.page.remove_listener('request', self.see)

    def see(self, request):
        if request.url.endswith('/api/online') and request.method == 'POST' and not request.post_data_json.get('known'):
            self.told.append(request.post_data_json)


def online(p, words):
    p.view('online')
    p.page.fill('#q', words)
    p.keys.press('Enter')
    p.page.wait_for_function("() => document.querySelector('.online').dataset.busy === 'false' && document.querySelector('.total').textContent")
    p.settled()


def service(p, name):
    return p.find(f'.services [data-id={name}]')


@step
def nothing_is_sent_before_enter(p):
    p.home()
    p.type('gain')
    with Asked(p.page) as asked:
        p.view('online')
        assert p.page.input_value('#q') == 'gain' and p.find('.online .middle').text_content() == 'Enter searches these servicesOnly your words are sent to them'
        p.keys.type(' fibre')
        p.page.wait_for_timeout(500)
        assert asked == [] and p.focused() == 'q' and p.find('.online .hit').count() == 0
        p.keys.press('Enter')
        p.find('.online .hit').first.wait_for()
        p.settled()
        assert asked == [{'q': 'gain fibre'}] and p.total() == '26 papers' and 'view=online' in p.page.url and 'q=gain+fibre' in p.page.url
        assert [service(p, n).locator('.n').text_content() for n in ('openalex', 'crossref', 'arxiv')] == ['25', '1', '0']
        p.page.reload()
        p.find('.online .hit').first.wait_for()
        p.view('search')
        p.view('online')
        p.page.go_back()
        p.page.go_forward()
        p.settled()
        assert p.find('.online .hit').first.is_visible() and len(asked) == 1, 'what is known is not asked twice'


@step
def from_the_library_to_the_services_in_one_press(p):
    p.home()
    p.type('filter')
    with Asked(p.page) as asked:
        p.find('.line button', has_text='Online').click()
        p.find('.online .hit').first.wait_for()
        p.home()
        p.type('nobody')
        p.find('.middle button', has_text='Search online').click()
        p.find('.online .middle', has_text='Nothing found').wait_for()
        assert asked == [{'q': 'filter'}, {'q': 'nobody'}]
    p.home()


@step
def services_put_off_and_on_again(p):
    online(p, 'gain stages')
    noise = p.find('.online .title', has_text='Noise in stages')
    assert p.total() == '26 papers'
    service(p, 'crossref').click()
    p.settled()
    assert p.total() == '25 papers' and noise.count() == 0 and service(p, 'crossref').get_attribute('aria-pressed') == 'false'
    p.page.reload()
    p.find('.online .hit').first.wait_for()
    assert service(p, 'crossref').get_attribute('aria-pressed') == 'false', 'it is kept'
    service(p, 'crossref').click()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '26 papers'")


@step
def the_list_the_card_and_the_orders(p):
    online(p, 'gain fibre')
    first = p.find('.online .title').first.text_content()
    assert p.find('.online .card h2').text_content() == first and p.find('.online .hit.on').get_attribute('id') == 'far-0'
    p.keys.press('ArrowDown')
    assert p.find('.online .card h2').text_content() != first and p.focused() == 'q' and p.page.get_attribute('#q', 'aria-activedescendant') == 'far-1'
    service(p, 'newest').click()
    years = [int(t.rsplit(' ', 1)[1]) for t in p.find('.online .hit .meta').all_text_contents()]
    assert years == sorted(years, reverse=True) and years[0] > years[-1]
    service(p, 'pdf').click()
    assert p.total() == '9 papers' and all('PDF' in t for t in p.find('.online .hit .head').all_text_contents())
    service(p, 'newest').click()
    service(p, 'pdf').click()
    p.find('.online .list').evaluate('n => { n.scrollTop = n.scrollHeight; }')
    p.find('.online .further button').click()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '51 papers'")
    assert p.find('.online .list').evaluate('n => n.scrollTop') > 100, 'the list stays where it was'


@step
def a_pdf_comes_and_opens(p):
    online(p, 'gain fibre')
    def pick(n):
        p.find('.online .list').evaluate('n => { n.scrollTop = 0; }')
        for _ in range(60):
            if p.find('.online .card h2').text_content() == f'Gain of the made-up fibre number {n}':
                return
            p.keys.press('ArrowDown')
        raise AssertionError(n)
    main, why = p.find('.online [data-id=main]'), p.find('.online .card > .why')
    pick(4)
    main.click()
    p.page.wait_for_function("() => /refused to a program/.test(document.querySelector('.online .card > .why').textContent)")
    online(p, 'gain fibre')
    pick(7)
    main.click()
    p.find('.online .work-on').click()                      # stopped on the way
    p.page.wait_for_function("() => document.querySelector('.online .card > .why').textContent === 'Stopped'")
    assert main.text_content() == 'Download'
    main.click()
    p.find('.toast', has_text='Downloaded: (1996, Martin, JLT) Gain of the made-up fibre number 7.pdf').wait_for()
    p.page.wait_for_function("() => document.querySelector('.online [data-id=main]').textContent === 'Open'")
    assert p.find('.online .hit.on .here').text_content() == 'in my library' and why.text_content() == ''
    title = p.find('.online .card h2').text_content()
    main.click()
    p.find('#reader .sheet').first.wait_for()
    p.keys.press('Escape')
    p.find('#reader').wait_for(state='hidden')
    assert p.find('.online .card h2').text_content() == title and p.find('.online .hit.on').is_visible()
    p.view('search')
    p.type('zoetrope amplifiers')
    assert len(p.titles()) == 1


@step
def what_opens_elsewhere(p):
    online(p, 'gain & fibre')
    p.page.route('**/api/online/open', lambda route: route.fulfill(json={'ok': True}))
    assert p.posted('/api/online/open', lambda: service(p, 'scholar').click()) == {'site': 'scholar', 'q': 'gain & fibre'}
    assert set(p.posted('/api/online/open', lambda: p.find('.online [data-id=page]').click())) == {'id'}
    p.page.unroute('**/api/online/open')
    p.find('.online [data-id=bibtex]').click()
    p.find('.online .reference').wait_for()
    assert p.page.evaluate('() => navigator.clipboard.readText()').startswith('@article{') and p.find('.online .reference pre').text_content().startswith('@article{')


@step
def what_comes_late_goes_under_what_is_looked_at(p):
    p.view('online')
    p.page.fill('#q', 'slow gain')
    p.keys.press('Enter')
    p.find('.online .hit').first.wait_for()
    assert p.total().endswith('…') and service(p, 'arxiv').locator('.n').text_content() == '…'
    p.keys.press('ArrowDown')
    chosen = p.find('.online .card h2').text_content()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '27 papers'")
    assert p.find('.online .card h2').text_content() == chosen and p.find('#far-1.on').count() == 1
    p.find('.online .list').evaluate('n => { n.scrollTop = n.scrollHeight; }')
    p.page.wait_for_timeout(100)
    assert p.find('#far-26 .title').text_content() == 'A late paper on slow gain'


@step
def what_comes_late_leaves_the_card_that_is_read(p):
    online(p, 'gain & fibre')
    p.page.fill('#q', 'slow gain of late')
    p.keys.press('Enter')
    p.page.wait_for_function("() => /^2[0-9] papers …$/.test(document.querySelector('.total').textContent)")
    p.find('.online .card h2').click()                      # the card is read; the list was not touched
    first = p.find('.online .title').first.text_content()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '27 papers'")
    assert p.find('.online .title').first.text_content() == first == p.find('.online .card h2').text_content()


@step
def a_question_lets_go_of_the_one_before(p):
    p.view('online')
    dropped = []
    p.page.on('requestfailed', lambda request: dropped.append(request.url) if '/api/online?' in request.url else None)
    for n in range(4):
        p.page.fill('#q', f'slow gain {n}')
        p.keys.press('Enter')
        p.page.wait_for_function("() => / papers …$/.test(document.querySelector('.total').textContent)")
        p.page.wait_for_timeout(60)
    p.page.wait_for_function("() => / papers$/.test(document.querySelector('.total').textContent)")
    assert p.find('.online .title', has_text='A late paper').count() == 1
    assert len(dropped) == 3 and p.find('.gone').count() == 0, dropped


@step
def two_presses_do_not_stop_what_one_began(p):
    online(p, 'gain fibre')
    p.keys.press('ArrowDown')
    while p.find('.online .card h2').text_content() != 'Gain of the made-up fibre number 10':
        p.keys.press('ArrowDown')
    p.find('.online [data-id=main]').dblclick()
    stop = p.find('.online [data-id=stop]')
    stop.evaluate('n => { window.first = n; }')
    p.keys.press('Enter')
    p.page.wait_for_function("() => document.querySelector('.online [data-id=stop] progress').value > 400")
    assert stop.evaluate('n => n === window.first'), 'the button is not another at each step: it can be pressed'
    p.find('.toast', has_text='number 10.pdf').wait_for()
    p.page.wait_for_function("() => document.querySelector('.online [data-id=main]').textContent === 'Open'")


@step
def the_reference_gives_the_keyboard_back(p):
    online(p, 'gain fibre')
    p.find('.online [data-id=bibtex]').focus()
    p.keys.press('Enter')
    p.find('.online .reference').wait_for()
    p.page.wait_for_function("() => document.activeElement.dataset.id === 'bibtex'")


@step
def services_that_do_not_answer(p):
    online(p, 'broken')
    assert 'No service answeredcould not be reached' in p.find('.online .middle').text_content() and service(p, 'hal').get_attribute('title') == 'HAL: could not be reached'
    with Asked(p.page) as asked:
        p.find('.online .middle button').click()
        p.settled()
        assert asked == [{'q': 'broken'}]
    p.keys.press('Escape')
    assert p.page.input_value('#q') == '' and 'Enter searches' in p.find('.online .middle').text_content()
    p.page.go_back()
    p.page.wait_for_function("() => /No service answered/.test(document.querySelector('.online .middle').textContent)")
    p.home()


if __name__ == '__main__':
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
