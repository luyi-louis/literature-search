"""The papers to download later, driven as a user would: python3 -B tests/run.py --only tests/test_page_wanted.py  (how: driven.py)"""
import sys

from driven import STEPS, drive, step, steps_of

LIST = 'doi\ttitle\tauthors\tyear\tvenue\twhy\tproject\torder\n' + '\n'.join(
    f'10.1000/w.{n}\tHeat in a cylinder of the kind {n}\tKestrel, A.\t{1950 + n}\tMade-up Heat\t{("closed", "refused to a program", "too long")[n % 3]}\t{"splices" if n % 2 else "lasers"}\t{"first" if n == 5 else "then"}' for n in range(1, 41))


def chip(p, name):
    return p.find(f'.services [data-id="{name}"]')


@step
def nothing_then_a_list(p):
    p.view('wanted')
    assert p.find('.middle p').text_content() == 'No paper to download' and p.find('[data-suite-id=wanted] .suite-badge').count() == 0
    p.find('.middle .strong').click()
    p.page.fill('.wanting textarea', LIST)
    p.find('.wanting .strong').click()
    p.find('.toast', has_text='40 added').wait_for()
    p.settled()
    assert p.total() == '40 papers' and p.find('[data-suite-id=wanted] .suite-badge').text_content() == '40'
    assert p.find('.online .title').first.text_content() == 'Heat in a cylinder of the kind 5', 'the first ones first'
    assert [chip(p, k).locator('.n').text_content() for k in ('closed', 'refused', 'silent', 'here')] == ['13', '14', '13', '0']


@step
def the_front_page_says_so(p):
    p.home()
    p.find('.reminder button', has_text='40 papers to download').click()
    p.settled()
    assert 'view=wanted' in p.page.url and p.total() == '40 papers'
    p.home()
    p.type('filter')
    assert not p.find('.reminder').is_visible()


@step
def words_reasons_and_projects(p):
    p.view('wanted')
    p.page.fill('#q', 'kind 12')
    p.settled()
    assert p.find('.online .title').all_text_contents() == ['Heat in a cylinder of the kind 12'] and p.total() == '1 paper of 40'
    p.keys.press('Escape')
    chip(p, 'closed').click()
    chip(p, 'project splices').click()
    assert p.total() == '7 papers of 40' and chip(p, 'closed').get_attribute('aria-pressed') == 'true'
    p.view('wanted')
    p.settled()
    assert p.total() == '40 papers', 'its name in the column takes everything off'


@step
def one_page_at_a_time(p):
    p.view('wanted')
    asked = []
    p.page.route('**/api/wanted/open', lambda route: (asked.append(route.request.post_data_json), route.continue_()))
    p.keys.press('ArrowDown')
    p.keys.press('Enter')
    p.page.wait_for_function("() => document.querySelector('.online .hit.on .tag')")
    p.settled()
    assert len(asked) == 1 and p.find('.online .hit.on .tag').text_content() == 'opened' and p.find('.online .card h2').text_content() == p.find('.online .hit.on .title').text_content()
    p.find('.card [data-id=scholar]').click()
    p.settled()
    assert asked[1]['site'] == 'scholar' and p.focused() == 'q'
    p.page.unroute('**/api/wanted/open')


@step
def first_got_and_taken_off(p):
    p.view('wanted')
    p.find('.online .title', has_text='kind 40').click() if p.find('.online .title', has_text='kind 40').count() else p.page.fill('#q', 'kind 40')
    p.settled()
    p.find('.card [data-id=first]').click()
    p.settled()
    p.page.fill('#q', '')
    p.settled()
    assert p.find('.online .title').all_text_contents()[:2] == ['Heat in a cylinder of the kind 5', 'Heat in a cylinder of the kind 40']
    p.find('.online .hit').first.click()
    p.find('.card [data-id=got]').click()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '39 papers'")
    p.find('.card [data-id=drop]').click()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '38 papers'")
    p.find('.toast button', has_text='Undo').click()
    p.page.wait_for_function("() => document.querySelector('.total').textContent === '39 papers'")
    chip(p, 'here').click()
    assert p.total() == '1 paper here' and p.find('.card [data-id=got]').text_content() == '↶ To download'
    p.view('wanted')


@step
def the_list_in_a_file(p):
    p.view('wanted')
    for form in ('tsv', 'bib'):
        with p.page.expect_download() as told:
            chip(p, form).click()
        assert told.value.suggested_filename == f'to-download.{form}'


@step
def from_the_papers_online(p):
    p.view('online')
    p.page.fill('#q', 'gain fibre')
    p.keys.press('Enter')
    p.page.wait_for_function("() => document.querySelector('.online').dataset.busy === 'false' && document.querySelector('.total').textContent === '26 papers'")
    button = p.find('.online [data-id=later]')
    assert button.text_content() == 'Later'
    button.click()
    p.page.wait_for_function("() => document.querySelector('.online [data-id=later]').textContent === 'To download'")
    assert p.find('[data-suite-id=wanted] .suite-badge').text_content() == '40'
    title = p.find('.online .card h2').text_content()
    p.view('wanted')
    p.page.fill('#q', title)
    p.settled()
    assert p.find('.online .title').all_text_contents() == [title]
    p.page.go_back()
    p.view('online')
    p.settled()
    button.click()
    p.page.wait_for_function("() => document.querySelector('.online [data-id=later]').textContent === 'Later'")
    p.home()


if __name__ == '__main__':
    drive(sys.argv[1], sys.argv[3:] or STEPS)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
