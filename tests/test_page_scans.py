"""A scan read from its card, driven as a user would, by a played program: python3 -B tests/run.py --only tests/test_page_scans.py  (how: driven.py)"""
import sys

from driven import NOTES, OPEN, STEPS, drive, step, steps_of


def card(p):
    p.home()
    p.type('Lectures')
    p.find('.card h2').wait_for()


@step
def the_settings_name_the_program(p):
    p.home()
    p.page.click('[data-suite=settings]')
    p.find('dialog.settings section:has(h2:text-is("Scans")) .bib').wait_for()
    assert 'Read by the made-up reader' in p.find('dialog.settings').text_content() and 'busy' in p.find('dialog.settings').text_content()
    p.keys.press('Escape')


@step
def a_scan_may_be_stopped(p):
    card(p)
    read = p.find('.card .scan .chip:has-text("Read")')
    read.wait_for()
    assert 'Sends this PDF to the made-up reader' in read.get_attribute('title') and 'it waits for its turn' in read.get_attribute('title') and 'a minute' in read.text_content()
    read.click()
    p.find('.card .scan .dim:text-is("Waits for the made-up reader")').wait_for()
    p.find('.card .scan .chip[title="Stop"]').click()
    read.wait_for()
    assert 'no text' in p.find('.card .facts').text_content()


@step
def a_scan_is_read_and_its_words_are_found(p):
    card(p)
    p.find('.card .scan .chip:has-text("Read")').click()
    p.find('.card .scan progress').wait_for()
    p.find('.card .facts span:text-is("scan")').wait_for(timeout=12000)
    assert p.find('.card .scan').count() == 0 and p.find('.list .tag:text-is("no text")').count() == 0
    p.type('converges')
    p.find('.card .passage').first.wait_for()
    assert p.total() == '1 document' and p.find('.card .passage').count() == 2
    p.find('.card .passage').nth(1).click()
    p.find('#reader').wait_for()
    p.page.wait_for_timeout(600)
    p.keys.press('Escape')
    p.view('library')
    p.find('.list .entry').first.wait_for()
    assert p.find('.facets .chip:has(.name:text-is("No text"))').count() == 0, 'none is left'


@step
def nothing_is_offered_for_the_others(p):
    p.home()
    p.type('dispersion')
    p.find('.card h2').wait_for()
    assert p.find('.card .scan').count() == 0


if __name__ == '__main__':
    drive(sys.argv[1], sys.argv[3:] or STEPS, OPEN)
else:
    told, test_step, test_the_server_never_failed = steps_of(__file__)
