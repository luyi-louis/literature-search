"""What Crossref, where the publishers register their DOIs, says of one document: its authors, its volume, its pages.

Asked only when the user presses the button, with the DOI of that document and nothing else (no title, no name, no address of the user). The answer is kept under private/crossref/, so that the same DOI is asked once.
"""
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

from library import bibtex

HOST = 'api.crossref.org'
SECONDS, MOST = 15, 1 << 23                 # the wait; bytes of an answer
SCHEMA = 'bibliography-crossref/1'


class Unanswered(Exception):
    """Why there is no answer, in one sentence for the page."""


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        there = urllib.parse.urlsplit(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl) if (there.scheme, there.hostname) == ('https', HOST) else None


def fetch(doi):
    asked = urllib.request.Request(f'https://{HOST}/works/{urllib.parse.quote(doi, safe="")}', headers={'User-Agent': 'reference-lookup/1', 'Accept': 'application/json'})
    with urllib.request.build_opener(_Stay).open(asked, timeout=SECONDS) as reply:
        return reply.read(MOST)


class Crossref:
    def __init__(self, place):
        self.place = Path(place)

    def _file(self, doi):
        return self.place / f'{hashlib.sha256(doi.lower().encode()).hexdigest()[:24]}.json'

    def known(self, doi):
        """(kind, fields) of what was answered before, or None. Never goes to the network."""
        try:
            kept = json.loads(self._file(doi).read_text('utf-8')) if doi else None
            return (kept['kind'], dict(kept['fields'])) if kept and kept['schema'] == SCHEMA else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def ask(self, doi):
        """Asks for this DOI and keeps the answer; Unanswered when there is none."""
        if not re.fullmatch(r'10\.\d{4,9}/\S{1,300}', doi or ''):
            raise Unanswered('This document has no DOI')
        try:
            entry = bibtex.registered(json.loads(fetch(doi))['message'])
        except urllib.error.HTTPError as error:
            raise Unanswered('Crossref does not know this DOI' if error.code == 404 else f'Crossref does not answer now ({error.code})') from None
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:         # no network, an answer cut or not understood
            raise Unanswered('Crossref cannot be reached: is the computer online?' if isinstance(error, OSError) else 'Crossref answered something not understood') from None
        path = self._file(doi)
        beside = path.with_name(f'.{path.name}.{secrets.token_hex(4)}')
        try:
            self.place.mkdir(parents=True, exist_ok=True)
            beside.write_text(json.dumps({'schema': SCHEMA, 'doi': doi, 'asked': date.today().isoformat(), 'kind': entry[0], 'fields': entry[1]}, ensure_ascii=False, indent=1), 'utf-8')
            os.replace(beside, path)
        except OSError as error:
            beside.unlink(missing_ok=True)
            raise Unanswered(f'The answer cannot be kept ({error.strerror})') from None
