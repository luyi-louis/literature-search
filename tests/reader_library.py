"""Made-up documents for the reader: contents and links, a page across, a page turned, words cut and accents apart, a heavy file, a hurtful one.

    write(path, pages, outline=[(title, page, [children])], hurt='script')      a page: text, or {text, size, turn, links: [(rect, page | address)], tail: bytes}
"""
import small_library as small
import tinypdf

PLACE = small.ARTICLES
PAPER = f'{PLACE}/(2019, Farnley, JLT) Notes on the zirconium trellis.pdf'
HEAVY = f'{small.BOOKS}/(Hexley, 2011) A heavy volume.pdf'
HURTFUL = f'{PLACE}/(2021, Ivybridge, OE) A hurtful font.pdf'
DAMAGED = f'{PLACE}/(2003, Jarrow, OL) A damaged paper.pdf'
SHORT = f'{PLACE}/(2007, Kelso, OL) A short letter.pdf'
LONG = f'{PLACE}/(2012, Lorne, OE) A title that goes on and on about the numbat, its habits, its burrow, its neighbours and the many other things that a title need not say but says all the same.pdf'
FILLING = '\n'.join(f'Line {n} of a page like any other.' for n in range(1, 40))
HURT = r"1\); globalThis.hurt=\(globalThis.hurt||0\)+1; //"
JUNK, HEAVY_PAGES = 200_000, 40


def make(place):
    small.make(place)
    write(place / PAPER, [
        'Notes on the zirconium trellis\nThe trellis is made of zirconium. A disper-\nsion of the light, and a real-\ntime trace.',
        {'text': 'See page five, or the site.\n' + FILLING, 'links': [([60, 770, 200, 792], 5), ([220, 770, 330, 792], 'https://library.example/paper'), ([400, 770, 500, 792], 'javascript:hurt=1')]},
        f'The first zirconium of the page.\n{FILLING}\nThe second zirconium trellis stands at the foot.',
        {'text': 'A wide table, laid across.', 'size': (842, 595)},
        {'text': 'The fifth page.\n' + FILLING},
        {'text': 'Turned in the file: zirconium.', 'turn': 90},
        'Un ph\xe9nom\xe8ne observ\xe9, et sa diff\xb4erence.\nThe end of the zirconium.',
    ], outline=[('First part', 1, [('The table', 4, [])]), ('Second part', 5, [])], title='Notes on the zirconium trellis')
    # Its bytes cannot be packed: a reader that takes the whole file is seen.
    write(place / HEAVY, [{'text': f'Volume page {n}\nThe weight of the quince {n}.', 'tail': _noise(n)} for n in range(1, HEAVY_PAGES + 1)])
    write(place / HURTFUL, ['The hurtful wombat.'], hurt=HURT)
    write(place / LONG, ['The numbat, at last.'])
    write(place / SHORT, ['A short letter on the wombat.'])
    (place / DAMAGED).write_bytes(b'%PDF-1.5\n' + b'nothing of a document ' * 400)
    return place


def _noise(n):
    out, x = bytearray(), 12345 + n
    while len(out) < JUNK:
        x = x * 6364136223846793005 + 1442695040888963407 & (1 << 64) - 1
        out += x.to_bytes(8, 'little')
    return bytes(out)


def write(path, pages, *, outline=(), title=None, hurt=None):
    objects = [None, None, (b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>', None)]      # catalogue, pages, font

    def add(body, stream=None):
        objects.append((body, stream))
        return len(objects)
    font, given = 3, [p if isinstance(p, dict) else {'text': p} for p in pages]
    if hurt:
        program, lengths = _font()
        held = add(b'<< /Length %d /Length1 %d /Length2 %d /Length3 %d >>' % (len(program), *lengths), program)
        about = add(b'<< /Type /FontDescriptor /FontName /Hurt /Flags 32 /FontBBox [0 0 500 500] /ItalicAngle 0 /Ascent 500 /Descent 0 /CapHeight 500 /StemV 80 /FontFile %d 0 R >>' % held)
        font = add(b'<< /Type /Font /Subtype /Type1 /BaseFont /Hurt /FontDescriptor %d 0 R /FirstChar 65 /LastChar 65 /Widths [500] /Encoding /WinAnsiEncoding /FontMatrix [0.001 0 0 0.001 0 (%s)] >>' % (about, hurt.encode()))
    kids = [len(objects) + 1 + n for n in range(len(given))]                 # the pages first: they are named by the links and the contents
    objects += [None] * len(given)
    for n, page in enumerate(given):
        (w, h), notes = page.get('size', (595, 842)), []
        for rect, to in page.get('links', ()):
            act = b'/Dest [%d 0 R /XYZ 0 400 0]' % kids[to - 1] if isinstance(to, int) else b'/A << /S /URI /URI (%s) >>' % to.encode()
            notes.append(add(b'<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%d %d %d %d] %s >>' % (*rect, act)))
        lines = b' T* '.join(tinypdf._string(line) + b' Tj' for line in page['text'].split('\n'))
        stream = b'BT /F1 11 Tf 15 TL 60 %d Td %s ET' % (h - 62, lines)
        if hurt:                                                             # letters as a path to cut with: the way that builds a function from the font
            stream = b'q BT /F2 40 Tf 5 Tr 60 300 Td (A) Tj ET Q ' + stream
        body = add(b'<< /Length %d >>' % len(stream), stream)
        if page.get('tail'):
            add(b'<< /Length %d >>' % len(page['tail']), page['tail'])
        objects[kids[n] - 1] = (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Rotate %d /Resources << /Font << /F1 3 0 R /F2 %d 0 R >> >> /Contents %d 0 R /Annots [%s] >>' % (
            w, h, page.get('turn', 0), font, body, b' '.join(b'%d 0 R' % k for k in notes)), None)

    def branch(items, parent):
        """The numbers of the first and the last entry of a level."""
        numbers = [len(objects) + 1 + n for n in range(len(items))]
        objects.extend([None] * len(items))
        for n, (name, page, under) in enumerate(items):
            more = b' /First %d 0 R /Last %d 0 R /Count -%d' % (*branch(under, numbers[n]), len(under)) if under else b''
            beside = (b' /Prev %d 0 R' % numbers[n - 1] if n else b'') + (b' /Next %d 0 R' % numbers[n + 1] if n + 1 < len(items) else b'')
            objects[numbers[n] - 1] = (b'<< /Title %s /Parent %d 0 R /Dest [%d 0 R /Fit]%s%s >>' % (tinypdf._string(name), parent, kids[page - 1], beside, more), None)
        return numbers[0], numbers[-1]
    catalogue = b'<< /Type /Catalog /Pages 2 0 R'
    if outline:
        root = add(None)
        first, last = branch(outline, root)
        objects[root - 1] = (b'<< /Type /Outlines /First %d 0 R /Last %d 0 R /Count %d >>' % (first, last, len(outline)), None)
        catalogue += b' /Outlines %d 0 R' % root
    objects[0], objects[1] = (catalogue + b' >>', None), (b'<< /Type /Pages /Count %d /Kids [%s] >>' % (len(kids), b' '.join(b'%d 0 R' % k for k in kids)), None)
    out, places = bytearray(b'%PDF-1.5\n%\xe2\xe3\xcf\xd3\n'), []
    trailer = b' /Info %d 0 R' % add(b'<< /Title %s >>' % tinypdf._utf16(title)) if title else b''
    for number, (body, stream) in enumerate(objects, 1):
        places.append(len(out))
        out += b'%d 0 obj\n%s\n' % (number, body) + (b'stream\n' + stream + b'\nendstream\n' if stream is not None else b'') + b'endobj\n'
    start = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1) + b''.join(b'%010d 00000 n \n' % p for p in places)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out) + b'trailer\n<< /Size %d /Root 1 0 R%s >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, trailer, start))


def _locked(data, key):
    out = bytearray()
    for byte in bytes(4) + data:
        out.append(byte ^ key >> 8)
        key = (out[-1] + key) * 52845 + 22719 & 0xffff
    return bytes(out)


def _font():
    """A Type 1 font of one letter, a square, which says nothing of its own matrix: the reader takes the one of the document. (program, its three lengths)"""
    def number(v):
        size = abs(v) - 108
        return bytes([v + 139]) if size < 0 else bytes([(size >> 8) + (247 if v > 0 else 251), size & 255])
    nothing = number(0) + number(500) + bytes([13, 14])                      # hsbw, endchar
    square = number(0) + number(500) + bytes([13]) + number(500) + bytes([6]) + number(500) + bytes([7]) + number(-500) + bytes([6, 9, 14])
    letters = b''.join(b'/%s %d RD %s ND\n' % (name, len(code) + 4, _locked(code, 4330)) for name, code in ((b'.notdef', nothing), (b'A', square)))
    clear = b'%!PS-AdobeFont-1.0: Hurt\n/FontName /Hurt def\n/FontType 1 def\n/Encoding StandardEncoding def\ncurrentfile eexec\n'
    private = b'dup /Private 8 dict dup begin\n/lenIV 4 def\n/Subrs 0 array\n2 index /CharStrings 2 dict dup begin\n' + letters + b'end end\nmark currentfile closefile\n'
    end = b'0' * 64 + b'\ncleartomark\n'
    private = _locked(private, 55665)
    return clear + private + end, (len(clear), len(private), len(end))
