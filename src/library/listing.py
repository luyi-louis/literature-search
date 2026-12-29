"""Everything that a folder holds, in one list: its tree, and each file with its size, its date and its SHA-256. And what another folder, or a disk, holds that is not in it.

Both are only read, whatever the kind of file. The first list reads every byte; the next ones only what has another size or another date. Two files are the same when their SHA-256 are,
whatever their names. Hidden files, those of a system (`Thumbs.db`…) and links are left aside.
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import unicodedata

SCHEMA = 'literature-search/list/1'
ASIDE = re.compile(r'\.|~\$|(?:thumbs\.db|desktop\.ini|\$recycle\.bin|system volume information|lost\+found|__pycache__)$', re.I)
PIECE = 1 << 20                         # bytes read at once
READERS = 4                             # files of the library read at once; one alone elsewhere: a turning disk loses its time between two
TELLING = 20                            # letters of a name: a shorter one is that of many (« chapter 1.pdf »)
STATES = {'same': 'Already there', 'twice': 'Twice', 'name': 'Same name, other content', 'new': 'New', 'empty': 'Empty', 'unread': 'Cannot be read'}
KINDS = {'same': 'there', 'twice': 'there', 'empty': 'there', 'name': 'look', 'unread': 'look', 'new': 'new'}


class Stopped(Exception):
    pass


class Missing(Exception):
    """Why there is nothing to list, in one sentence for the page."""


def size(n):
    unit = min(4, (len(str(n)) - 1) // 3)
    return f'{n / 1000 ** unit:.2f} {("B", "kB", "MB", "GB", "TB")[unit]}' if unit else f'{n} B'


def many(n, one):
    return f'{n:,} {one}' + 's' * (n != 1)


def whole(folders):
    """(the folder that holds all these, what is listed of it): the whole of it, with what stands beside them; these alone when it is the home folder or above."""
    root = Path(os.path.commonpath(folders))
    return root, folders if Path.home().is_relative_to(root) else [root]


# ---------------------------------------------------------------- what is there

def _found(root, parts, stop):
    """([(path from the root, with /, its size, its date)], [every folder], [(what could not be looked at, why)]), for these parts of the root."""
    files, folders, closed = [], {}, []

    def inside(path):
        path = Path(path).relative_to(root).as_posix()
        return '' if path == '.' else path

    def shut(error):
        closed.append((inside(error.filename), error.strerror))
    for part in parts:                  # a disk away is not a library without its files
        if not part.is_dir():
            raise Missing(f'{part} is not there')
        folders.update(dict.fromkeys(_above(inside(part))))
    for here, below, names in (step for part in parts for step in os.walk(part, onerror=shut)):
        if stop():
            raise Stopped
        below[:] = sorted((n for n in below if not ASIDE.match(n)), key=str.casefold)
        folders[inside(here)] = None
        for name in sorted((n for n in names if not ASIDE.match(n)), key=str.casefold):
            path = os.path.join(here, name)
            try:
                facts = os.lstat(path)
            except OSError as error:
                closed.append((inside(path), error.strerror))
                continue
            if stat.S_ISREG(facts.st_mode):
                date = datetime.fromtimestamp(facts.st_mtime_ns // 1000 / 1e6, timezone.utc)
                files.append((inside(path), facts.st_size, date.isoformat(timespec='microseconds').replace('+00:00', 'Z')))
    if not files:
        raise Missing(f'{parts[0]} holds no file')
    return files, folders, closed


def _sums(folder, files, told, stop, readers):
    """{path: its SHA-256, or the OSError that says why there is none}, for these (path, size)."""
    lock, done, total = threading.Lock(), 0, sum(n for _, n in files)
    told('read', 0, total)

    def one(path):
        nonlocal done
        digest = hashlib.sha256()
        try:
            with open(folder / path, 'rb', buffering=0) as f:
                while not stop() and (piece := f.read(PIECE)):
                    digest.update(piece)
                    with lock:
                        done += len(piece)
                        told('read', done, total)
        except OSError as error:
            return error
        if stop():
            raise Stopped
        return digest.hexdigest()
    with ThreadPoolExecutor(readers) as pool:
        return dict(zip((path for path, _ in files), pool.map(one, (path for path, _ in files))))


def make(root, parts=None, before=None, told=lambda stage, done, total: None, stop=lambda: False, sizes=None):
    """The list of this folder, or of these parts of it. `sizes`: only the files of one of these are read, the others have no SHA-256. `before`: the last one, whose SHA-256 are kept for the files that have not changed. `told`(stage, done, total): `look`, then `read`, in bytes."""
    root = Path(os.path.abspath(root))
    parts = [Path(os.path.abspath(p)) for p in parts or [root]]
    told('look', 0, 0)
    files, folders, closed = _found(root, parts, stop)
    known = {(f"{before['folder']}/{f['path']}", f['size'], f['modified']): f['sha256'] for f in before['list'] if 'sha256' in f} if before else {}
    known = {f: sha for f in files if (sha := known.get((f'{root}/{f[0]}', *f[1:])))}
    read = _sums(root, [f[:2] for f in files if f not in known and (sizes is None or f[1] in sizes)], told, stop, READERS if sizes is None else 1)
    under = {path: [0, 0] for path in folders}
    rows = []
    for path, n, date in files:
        sha = known.get((path, n, date)) or read.get(path)      # a hash, the error that says why there is none, or None: not read
        rows.append({'path': path, 'size': n, 'modified': date, **({'why': sha.strerror} if isinstance(sha, OSError) else {'sha256': sha} if sha else {})})
        for above in _above(path):
            under[above][0] += 1
            under[above][1] += n
    return {'schema': SCHEMA, 'made': datetime.now().astimezone().isoformat(timespec='seconds'), 'folder': str(root), 'parts': [str(p) for p in parts], 'files': len(rows), 'size': sum(f['size'] for f in rows),
            'folders': [{'path': path, 'files': count, 'size': n} for path, (count, n) in under.items()], 'closed': [{'path': path, 'why': why} for path, why in closed], 'list': rows}


def _above(path):
    """The folders that hold this one, from the first: « », « a », « a/b » for « a/b/c.pdf »."""
    parts = path.split('/')[:-1]
    return ['/'.join(parts[:n]) for n in range(len(parts) + 1)]


# ---------------------------------------------------------------- a disk beside it

def _name(path):
    return unicodedata.normalize('NFC', path.rsplit('/', 1)[-1]).casefold()


def distinct(disk, parts):
    """Refused when one of the two is inside the other: everything would be there."""
    for part in parts:
        if (a := Path(disk).resolve()).is_relative_to(b := Path(part).resolve()) or b.is_relative_to(a):
            raise Missing(f'{disk} and {part}: one is inside the other')


def sizes(disk, stop=lambda: False):
    """Those of its files: what has another size cannot be one of them."""
    return {n for _, n, _ in _found(Path(os.path.abspath(disk)), [Path(os.path.abspath(disk))], stop)[0]}


def compare(library, disk, told=lambda stage, done, total: None, stop=lambda: False):
    """Each file of the disk beside this list: `same` (`at`: where it is there), `twice` (`at`: the first one, on the disk), `name` (a file of this name is there with another content), `new`,
    `empty`, `unread`. Only what has the size of another file is read."""
    disk = Path(os.path.abspath(disk))
    distinct(disk, library['parts'])
    told('look', 0, 0)
    files, _, closed = _found(disk, [disk], stop)
    there, names, held = {}, {}, Counter(n for _, n, _ in files)
    for f in library['list']:
        there.setdefault(f.get('sha256'), f['path'])
        names.setdefault(_name(f['path']), f['path'])
    held.update({f['size'] for f in library['list']})
    read, met, rows = _sums(disk, [(path, n) for path, n, _ in files if n and held[n] > 1], told, stop, 1), {}, []
    for path, n, date in files:
        sha, name = read.get(path), _name(path)
        if not n:
            state = {'state': 'empty'}
        elif isinstance(sha, OSError):
            state = {'state': 'unread', 'why': sha.strerror}
        elif sha in there and sha:
            state = {'state': 'same', 'at': there[sha]}
        elif sha in met and sha:
            state = {'state': 'twice', 'at': met[sha]}
        else:
            met[sha] = path
            state = {'state': 'name', 'at': names[name]} if name in names and len(name.rsplit('.', 1)[0]) >= TELLING else {'state': 'new'}
        rows.append({'path': path, 'size': n, 'modified': date, **state})
    rows += [{'path': path, 'size': 0, 'state': 'unread', 'why': why} for path, why in closed]
    counts = {state: {'files': 0, 'size': 0} for state in STATES}
    for f in rows:
        counts[f['state']]['files'] += 1
        counts[f['state']]['size'] += f['size']
    return {'schema': SCHEMA.replace('list', 'comparison'), 'made': datetime.now().astimezone().isoformat(timespec='seconds'), 'disk': str(disk), 'folder': library['folder'], 'counts': counts, 'folders': _folders(rows), 'list': rows}


def _folders(rows):
    """The fewest lines that say it all: a folder whose files are all there, or all new, is one line; the others are opened. [{path, own, there, look, new, size}], `size` of what is not there;
    `own`: its files alone, without its folders."""
    under, own, below = defaultdict(Counter), defaultdict(Counter), defaultdict(dict)
    for f in rows:
        kind, above = KINDS[f['state']], _above(f['path'])
        for tally in [own[above[-1]], *(under[path] for path in above)]:
            tally[kind] += 1
            tally['size'] += 0 if kind == 'there' else f['size']
        for outer, inner in zip(above, above[1:]):
            below[outer][inner] = True

    def line(path, tally, alone):
        return {'path': path, 'own': alone, **{k: tally[k] for k in ('there', 'look', 'new', 'size')}}
    lines, left = [], ['']
    while left:
        path = left.pop()
        if sum(bool(under[path][k]) for k in ('there', 'look', 'new')) < 2 or not below[path]:
            lines.append(line(path, under[path], False))
            continue
        if path in own:
            lines.append(line(path, own[path], True))
        left += reversed(below[path])
    return lines


# ---------------------------------------------------------------- the files written

def tree(listing):
    """The list as a person reads it: each folder with what it holds, its files under it."""
    lines = [f"{listing['folder']}: {many(listing['files'], 'file')}, {many(len(listing['folders']), 'folder')}, {size(listing['size'])}. {listing['made'][:16].replace('T', ' ')}"]
    files = defaultdict(list)
    for f in listing['list']:
        files[f['path'].rpartition('/')[0]].append(f)
    for d in listing['folders']:
        deep = d['path'].count('/') + 1 if d['path'] else 0
        if deep:
            lines.append('    ' * (deep - 1) + f"{d['path'].rpartition('/')[2]}/  {many(d['files'], 'file')}, {size(d['size'])}")
        lines += ['    ' * deep + f"{f['path'].rpartition('/')[2]}  {size(f['size'])}" for f in files[d['path']]]
    return '\n'.join(lines) + '\n'


def told(compared, every=True):
    """What a comparison says: the counts, the folders, then `every` file that is not there already."""
    lines = [f"Files of {compared['disk']} not in {compared['folder']}. {compared['made'][:16].replace('T', ' ')}", '']
    lines += [f"{name:<26}{c['files']:>9,}{size(c['size']):>14}" for state, name in STATES.items() if (c := compared['counts'][state])['files']]
    lines += ['', f"{'There':>9}{'To look at':>12}{'New':>9}{'To take':>14}  Folder"]
    lines += [f"{d['there'] or '':>9}{d['look'] or '':>12}{d['new'] or '':>9}{size(d['size']) if d['size'] else '':>14}  {d['path'] or '.'}{'/ (its files alone)' * d['own']}" for d in compared['folders']]
    for state in ('new', 'name', 'twice', 'unread') if every else ():
        rows = [f for f in compared['list'] if f['state'] == state]
        lines += ['', f'{STATES[state]}: {len(rows):,}'] * bool(rows) + [f"    {f['path']}" + (f"  =  {f['at']}" if 'at' in f else f"  ({f['why']})" if 'why' in f else '') for f in rows]
    return '\n'.join(lines) + '\n'


def packed(listing):
    """The JSON of a list or of a comparison, one file a line."""
    def text(value):
        try:
            (said := json.dumps(value, ensure_ascii=False)).encode('utf-8')
            return said
        except UnicodeEncodeError:      # a name that is no text
            return json.dumps(value)
    parts = [f'"{key}": ' + ('[\n' + ',\n'.join(map(text, value)) + '\n]' if isinstance(value, list) and value else text(value)) for key, value in listing.items()]
    return '{\n' + ',\n'.join(parts) + '\n}\n'


def write(text, file, over=False):
    """Whole, or not at all; `over`: in the place of the one before."""
    file = Path(file)
    beside = file.with_name(f'.{file.name}.{secrets.token_hex(4)}')
    try:
        with open(beside, 'x', encoding='utf-8', errors='surrogateescape', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if not over and file.exists():
            raise FileExistsError(errno.EEXIST, 'a file has this name', str(file))
        os.replace(beside, file)
    except OSError as error:
        raise OSError(error.errno, error.strerror, str(file.parent)) from None
    finally:
        beside.unlink(missing_ok=True)


def kept(file):
    """The list written there, None when there is none that can be read."""
    try:
        found = json.loads(Path(file).read_text('utf-8'))
        return found if found.get('schema') == SCHEMA else None
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
