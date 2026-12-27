"""The network: a page asked of one service, a PDF fetched from wherever it is. https only, never an address of this computer or of its own network, nothing said of the user.

    page('https://export.arxiv.org/api/query?…') -> bytes          pdf('https://…/paper.pdf', file, told) -> SHA-256
"""
import hashlib
import http.client
import http.cookiejar
import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

AGENT = 'literature-search/1'             # no name, no address of the user
SECONDS = 20                                # without a word from the other side
MOST_PAGE, MOST_PDF = 1 << 23, 1 << 29      # bytes: 8 MB, 537 MB
LONGEST_PAGE, LONGEST = 60, 1200            # seconds, from the question to the last byte
NAME = re.compile(r'([a-z0-9_-]+\.)+(?!(?:local|localhost|internal|intranet|lan|home|corp|arpa)$)[a-z][a-z0-9-]*')       # of a site of the Internet


class Failed(Exception):
    """Why nothing came, in a few words for the page."""


class Cancelled(Exception):
    """The user does not want it any more."""


def _public(address):
    return ipaddress.ip_address(address.partition('%')[0]).is_global


class _Watch:
    """Cuts the line after so many seconds: what comes drop by drop is never SECONDS without a word."""

    def __init__(self, seconds):
        self.sock, self.over, self.clock = None, False, threading.Timer(seconds, self._cut)
        self.clock.daemon = True

    def __enter__(self):
        self.clock.start()
        return self

    def __exit__(self, kind, error, trace):
        self.clock.cancel()
        if self.over and not isinstance(error, Cancelled):
            raise Failed('too long') from None

    def _cut(self):
        self.over, sock = True, self.sock
        try:
            socket.socket.shutdown(sock, socket.SHUT_RDWR) if sock else None
        except OSError:
            pass


class _Connection(http.client.HTTPSConnection):
    """Where a name leads is looked at before anything is sent there: it may be this computer, or a machine of its network."""

    def __init__(self, *given, watch=None, **more):
        super().__init__(*given, **more)
        self.watch, self._create_connection = watch, self._reach

    def _reach(self, address, timeout, source):
        places = [address] if self._tunnel_host else [found[4][:2] for found in socket.getaddrinfo(*address, type=socket.SOCK_STREAM)]
        if not self._tunnel_host and not all(_public(place[0]) for place in places):
            raise Failed('an address that is not on the Internet')
        for left, place in enumerate(places, 1 - len(places)):
            if self.watch and self.watch.over:
                raise TimeoutError
            try:
                sock = socket.create_connection(place, timeout, source)
                break
            except OSError:
                if not left:
                    raise
        if self.watch:
            self.watch.sock = sock
        return sock


class _Https(urllib.request.HTTPSHandler):
    def __init__(self, watch):
        super().__init__()
        self.watch = watch

    def https_open(self, request):
        return self.do_open(_Connection, request, context=ssl.create_default_context(), watch=self.watch)


class _Redirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 8

    def __init__(self, host=None):
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, checked(newurl, self.host))
        fp.close()                          # its body would be read whole, however long
        return new


def checked(url, host=None):
    """The address, in https; Failed for any other kind, for a number in the place of a name, for another host than the one wanted. The name is looked at as it will be
    asked: « 192。168.1.1 » is 192.168.1.1."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
        name = (parts.hostname or '').encode('idna').decode().lower().rstrip('.')
        port = parts.port
    except ValueError:                      # UnicodeError is one
        raise Failed('not an address') from None
    if parts.scheme not in ('http', 'https') or parts.username or port not in (None, 80, 443) or not NAME.fullmatch(name):
        raise Failed('not an address')
    if host and name != host:
        raise Failed('sent to another site')
    path = urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=~-._")
    query = urllib.parse.quote(parts.query, safe="/%:@!$&'()*+,;=~-._?")
    return urllib.parse.urlunsplit(('https', name, path or '/', query, ''))


def _opened(url, watch, host=None, accept='*/*'):
    handlers = [_Https(watch), _Redirect(host), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
    opener = urllib.request.build_opener(*handlers)
    opener.handlers = [h for h in opener.handlers if not isinstance(h, (urllib.request.HTTPHandler, urllib.request.FTPHandler, urllib.request.FileHandler, urllib.request.DataHandler))]
    for kind in ('http', 'ftp', 'file', 'data'):
        opener.handle_open.pop(kind, None)
    request = urllib.request.Request(checked(url, host), headers={'User-Agent': AGENT, 'Accept': accept})
    try:
        return opener.open(request, timeout=SECONDS)
    except urllib.error.HTTPError as error:
        error.close()
        raise Failed({401: 'an account is needed', 402: 'an account is needed', 403: 'refused to a program', 404: 'not there', 429: 'asked too often: later'}.get(error.code, f'error {error.code}')) from None
    except (OSError, http.client.HTTPException, UnicodeError) as error:
        raise Failed(_said(error)) from None


def _said(error):
    reason = getattr(error, 'reason', error)
    return ('no answer in time' if isinstance(reason, (TimeoutError, socket.timeout)) else 'cannot be reached' if isinstance(reason, (socket.gaierror, ConnectionError, ssl.SSLError))
            else str(reason) if isinstance(reason, Failed) else 'cannot be reached')


def page(url, accept='application/json'):
    """What a service answers at this address; it does not send elsewhere."""
    host = urllib.parse.urlsplit(url).hostname
    try:
        with _Watch(LONGEST_PAGE) as watch, _opened(url, watch, host, accept) as reply:
            body = reply.read(MOST_PAGE + 1)
    except (OSError, http.client.HTTPException) as error:
        raise Failed(_said(error)) from None
    if len(body) > MOST_PAGE:
        raise Failed('too long an answer')
    return body


def pdf(url, file, told=lambda done, total: None, stop=lambda: False):
    """The PDF at this address, written in the open `file`; its SHA-256. Failed when what comes is no PDF: the page of a publisher, most often."""
    sha, done = hashlib.sha256(), 0
    try:
        with _Watch(LONGEST) as watch, _opened(url, watch, accept='application/pdf,*/*;q=0.5') as reply:
            size = reply.headers.get('Content-Length', '')
            total = int(size) if size.isascii() and size.isdigit() and len(size) < 16 else None
            first = b''
            while len(first) < 1024 and (piece := reply.read1(1024 - len(first))):        # read1: what has come, without waiting for the rest
                first += piece
                if stop():
                    raise Cancelled
            if b'%PDF-' not in first:
                raise Failed('a page, not a PDF')
            piece = first
            while piece:
                if stop():
                    raise Cancelled
                done += len(piece)
                if done > MOST_PDF:
                    raise Failed('too long')
                file.write(piece)
                sha.update(piece)
                told(done, total)
                piece = reply.read1(1 << 16)
    except http.client.HTTPException:
        raise Failed('cut on the way') from None
    except (TimeoutError, ConnectionError, ssl.SSLError) as error:
        raise Failed(_said(error)) from None
    if total is not None and done < total:
        raise Failed('cut on the way')
    return sha.digest()
