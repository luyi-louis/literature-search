"""Tiny PDFs in pure Python, for the tests: pages of text, a scan without text, a locked file, metadata.

    write(path, ['First page\nsecond line', 'Next page'], title='…')
WinAnsi characters, and the ligatures fi and fl, which are drawn as one glyph and extracted as one character.
"""
import hashlib
import zlib

LIGATURES = {'\ufb01': 0x01, '\ufb02': 0x02}


def _string(text):
    raw = bytes(LIGATURES[c] if c in LIGATURES else c.encode('cp1252')[0] for c in text)
    return b'(' + b''.join(b'\\%03o' % b if b < 32 or b > 126 or b in b'()\\' else bytes([b]) for b in raw) + b')'


def _utf16(text):
    return b'<' + (b'\xfe\xff' + text.encode('utf-16-be')).hex().encode() + b'>'


def _page(text, size):
    lines = b' T* '.join(_string(line) + b' Tj' for line in text.split('\n'))
    return b'BT /F1 %d Tf %d TL 60 780 Td %s ET' % (size, size + 4, lines)


def build(pages, *, title=None, author=None, subject=None, xmp=None, password=None, size=11, compress=False):
    """The bytes of a PDF. A page of None is a picture without a letter; a password locks the file (RC4, 40 bits)."""
    objects = [None, None, None]                                    # catalogue, pages, font: filled below

    def add(body, stream=None):
        objects.append((body, stream))
        return len(objects)

    kids = []
    for page in pages:
        stream = b'0.3 g 60 60 400 700 re f' if page is None else _page(page, size)
        packed = zlib.compress(stream) if compress else stream
        content = add(b'<< /Length %d%s >>' % (len(packed), b' /Filter /FlateDecode' if compress else b''), packed)
        kids.append(add(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % content))
    catalogue = b'<< /Type /Catalog /Pages 2 0 R'
    if xmp:
        raw = xmp.encode()
        catalogue += b' /Metadata %d 0 R' % add(b'<< /Type /Metadata /Subtype /XML /Length %d >>' % len(raw), raw)
    objects[0] = (catalogue + b' >>', None)
    objects[1] = (b'<< /Type /Pages /Count %d /Kids [%s] >>' % (len(kids), b' '.join(b'%d 0 R' % k for k in kids)), None)
    objects[2] = (b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding '
                  b'/Differences [1 /fi /fl] >> >>', None)
    trailer = b'/Root 1 0 R'
    entries = [(b'Title', title), (b'Author', author), (b'Subject', subject)]
    if any(value for _, value in entries) and not password:
        trailer += b' /Info %d 0 R' % add(b'<< ' + b' '.join(b'/%s %s' % (k, _utf16(v)) for k, v in entries if v) + b' >>')
    key = None
    if password:
        name = hashlib.md5(repr(pages).encode()).digest()
        owner = _rc4(hashlib.md5(_pad(password)).digest()[:5], _pad(password))
        key = hashlib.md5(_pad(password) + owner + b'\xfc\xff\xff\xff' + name).digest()[:5]
        user = _rc4(key, _pad(''))
        lock = add(b'<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -4 >>' % (owner.hex().encode(), user.hex().encode()))
        trailer += b' /Encrypt %d 0 R /ID [<%s> <%s>]' % (lock, name.hex().encode(), name.hex().encode())
    out, places = bytearray(b'%PDF-1.5\n%\xe2\xe3\xcf\xd3\n'), []
    for number, (body, stream) in enumerate(objects, 1):
        places.append(len(out))
        out += b'%d 0 obj\n%s\n' % (number, body)
        if stream is not None:
            if key:
                stream = _rc4(hashlib.md5(key + number.to_bytes(3, 'little') + b'\0\0').digest()[:10], stream)
            out += b'stream\n' + stream + b'\nendstream\n'
        out += b'endobj\n'
    start = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1) + b''.join(b'%010d 00000 n \n' % p for p in places)
    return bytes(out + b'trailer\n<< /Size %d %s >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, trailer, start))


def write(path, pages, **more):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build(pages, **more))
    return path


def _pad(password):
    filling = bytes.fromhex('28bf4e5e4e758a4164004e56fffa01082e2e00b6d0683e802f0ca9fe6453697a')
    return (password.encode('latin-1') + filling)[:32]


def _rc4(key, data):
    state, j = list(range(256)), 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) % 256
        state[i], state[j] = state[j], state[i]
    i, j, out = 0, 0, bytearray()
    for byte in data:
        i = (i + 1) % 256
        j = (j + state[i]) % 256
        state[i], state[j] = state[j], state[i]
        out.append(byte ^ state[(state[i] + state[j]) % 256])
    return bytes(out)
