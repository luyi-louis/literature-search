import os
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'lib'), str(ROOT / 'tests')]
for name in ('BIB_PRIVATE', 'BIB_LIBRARY', 'BIB_TICKETS', 'BIB_READER'):       # nor what is set for the application
    os.environ.pop(name, None)
os.environ['BIB_DOWNLOADS'] = '/nowhere/Papers'         # never the folder of the person who runs them
os.environ['XDG_DATA_HOME'] = '/nowhere/share'          # nor their trash


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test leaves the computer: what would is answered by the test, or fails."""
    from interface import crossref
    from online import net

    def refused(*given, **more):
        raise AssertionError(f'a test went to the network: {given}')
    monkeypatch.setattr(net, '_opened', refused)
    monkeypatch.setattr(crossref, 'fetch', refused)
