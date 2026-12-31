"""The library asked from a terminal or by another program, the window open or not:

    ./literature-search.sh search "raman gain" [--json] [--kind article] [--folder …] [--limit 10]     the documents, and the pages where the words stand
    ./literature-search.sh bibtex <which> …                                                            their references, in the one form
    ./literature-search.sh open <which> [--page 12]                                                    the PDF in the computer's viewer
    ./literature-search.sh duplicates ["raman gain"] [--json]                                          what is there more than once
    ./literature-search.sh names ["raman gain"] [--json]                                               the files that have not the name of the library, and the one proposed
    ./literature-search.sh rename <which> [--year …] [--author …] [--venue …] [--title …] [--place …]  that name given to the file, in its folder; what is not said is what is proposed
    ./literature-search.sh export [folder] [--to folder]                                               the list of the whole library, every kind of file: its tree in .txt, with the SHA-256 in .json
    ./literature-search.sh compare <disk> [folder] [--json]                                            what a disk, or a folder, holds that the library, or this other folder, has not
    ./literature-search.sh read <which> …                                                              scans read by the program that `reader` names: their words are then found
    ./literature-search.sh reader [command …]                                                          that program, or another one from now on (library/scans.py)
    ./literature-search.sh wanted [--json]                                                             the papers to download later, those that are here now apart
    ./literature-search.sh wanted add <DOI | link | list.tsv | list.bib> … [--project …] [--first]     more of them; several files of one list complete each other
    ./literature-search.sh wanted got | drop <which> … ; wanted export <list.tsv | list.bib>           one said to be here, or taken off; the list in a file, never over another
    ./literature-search.sh file <which> | show <which> [query] | overview | update

<which>: the identifier a search gives, or a DOI. search, duplicates and compare with --json, show and overview answer in JSON (shapes: ../CONTRACT.md); what is not found is said on the
error output, and the code is then 1. Nothing is written but by update, rename (kept in private/renamed.jsonl), read (private/scans/), reader, wanted (private/wanted.json),
export and compare (private/list.json), nothing goes to the network but a scan to the program named to read it. Without the script: PYTHONPATH=src python3 -B -m library …

The library and the folders left out are those chosen in the application (private/settings.json); BIB_PRIVATE moves the index, BIB_LIBRARY the library before one is chosen.
"""
import argparse
import dataclasses
import json
from pathlib import Path
import sys

from interface import crossref, documents, listings, places, renaming, scanning, wanting
from interface.settings import Settings, library_folder, private_folder

from . import bibtex, listing, scans
from . import wanted as wants
from .index import Busy, Damaged, Index, NoLibrary, NoPoppler


def asked():
    parser = argparse.ArgumentParser(prog='literature-search.sh', description='The library asked from a terminal or by another program.')
    actions = parser.add_subparsers(dest='action', required=True)
    search = actions.add_parser('search', help='the documents that hold these words, and their pages')
    search.add_argument('query')
    search.add_argument('--kind', choices=('article', 'book', 'course', 'thesis', 'other'))
    search.add_argument('--folder')
    search.add_argument('--limit', type=int, default=10)
    search.add_argument('--json', action='store_true')
    for name, said in (('bibtex', 'their references'), ('read', 'scans read by the program named for it'), ('open', 'the PDF in the computer\'s viewer'), ('file', 'the place of the PDF'), ('show', 'all that is known of a document')):
        one = actions.add_parser(name, help=said)
        one.add_argument('which', nargs='+' if name in ('bibtex', 'read') else None, help='an identifier or a DOI')
        if name == 'open':
            one.add_argument('--page', type=int, default=1)
        if name == 'show':
            one.add_argument('query', nargs='?', default='')
    twice = actions.add_parser('duplicates', help='what is there more than once')
    twice.add_argument('query', nargs='?', default='')
    twice.add_argument('--json', action='store_true')
    unnamed = actions.add_parser('names', help='the files that have not the name of the library')
    unnamed.add_argument('query', nargs='?', default='')
    unnamed.add_argument('--json', action='store_true')
    named = actions.add_parser('rename', help='the name of the library given to a file')
    named.add_argument('which', help='an identifier or a DOI')
    for part in ('year', 'author', 'venue', 'title', 'place'):
        named.add_argument(f'--{part}')
    whole = actions.add_parser('export', help='the list of the whole library: its tree, the size and the SHA-256 of each file')
    whole.add_argument('folder', nargs='?', type=Path)
    whole.add_argument('--to', type=Path, help='the Downloads, if not said')
    beside = actions.add_parser('compare', help='what a disk, or a folder, holds that the library, or another folder, has not')
    beside.add_argument('disk', type=Path)
    beside.add_argument('folder', nargs='?', type=Path, help='the whole library, if not said')
    beside.add_argument('--json', action='store_true')
    program = actions.add_parser('reader', help='the program that reads the scans, or another one from now on')
    program.add_argument('command', nargs=argparse.REMAINDER, help='its command; nothing: which one it is, and whether it can read now')
    later = actions.add_parser('wanted', help='the papers to download later')
    later.add_argument('do', nargs='?', choices=('list', 'add', 'got', 'drop', 'export'), default='list')
    later.add_argument('what', nargs='*', help='DOIs, links or files (add); identifiers, DOIs or keys (got, drop); a file (export)')
    later.add_argument('--project', default='', help='which project asks for them')
    later.add_argument('--first', action='store_true', help='before the others')
    later.add_argument('--json', action='store_true')
    actions.add_parser('overview', help='the counts')
    actions.add_parser('update', help='read what is new')
    return parser.parse_args()


def update(index):
    def progress(state):
        if sys.stderr.isatty():
            print(f"\r{state['stage']} {state['done']} / {state['total']} ", end='', file=sys.stderr, flush=True)
    try:
        print('\n' + str(index.update(progress)))
    except (Busy, NoLibrary, NoPoppler) as error:
        sys.exit(str(error))


def search(index, options):
    results = index.search(options.query, kind=options.kind, folder=options.folder, limit=max(1, options.limit))
    if options.json:
        print(json.dumps(dataclasses.asdict(results), ensure_ascii=False, indent=1))
        return
    print(f'{results.total} documents' + (f' — did you mean: {results.did_you_mean}' if results.did_you_mean else ''))
    for d in results.documents:
        print(f"\n{d['id']}  {d['title']}\n              {', '.join(str(d[k]) for k in ('authors', 'venue', 'year') if d[k])}  [{d['kind']}]")
        if d['found']:
            print('              p. ' + ', '.join(map(str, d['found'][:20])) + (f" + {len(d['found']) - 20}" if len(d['found']) > 20 else ''))


def duplicates(index, options, kept):
    told = index.duplicates(options.query, kept=kept)
    if options.json:
        print(json.dumps(told, ensure_ascii=False, indent=1))
        return
    print(f"{told['total']} duplicates: {told['files']} files, {told['free'] / 1e6:.2f} MB")
    for group in told['groups']:
        print()
        for d in group['documents']:
            print(f"{d['id']}  {d['title']}")
            for place in d['places']:
                print(f"              {place.replace('//', '/')}")


def names(index, options):
    readings, files, told = renaming.Readings(), index.unnamed(options.query), []
    for ident, place, kind, path in files:
        readings.told(path, place)                          # all asked, two read at a time
    for ident, place, kind, path in files:
        told.append({'id': ident, 'place': place, 'kind': kind, 'proposal': readings.now(path, place)})
    if options.json:
        print(json.dumps(told, ensure_ascii=False, indent=1))
        return
    print(f"{len(told)} files: {sum(f['proposal']['state'] == 'sure' for f in told)} sure")
    for f in told:
        row = f['proposal']
        print(f"\n{f['id']}  {f['place'].replace('//', '/')}\n   {'sure ' if row['state'] == 'sure' else 'check'}      {row['name']}" + (f"\n              {row['why']}" if row['why'] else ''))


def rename(index, options, which):
    path = index.file(which, options.place) or sys.exit('This document is no longer in its place')
    given = {k: getattr(options, k) for k in ('year', 'author', 'venue', 'title')}
    try:
        if None in given.values():
            given = renaming.Readings().now(path, options.place or path.name) | {k: v for k, v in given.items() if v is not None}
        new = renaming.new_name(path, given)
        renaming.move(path, new, index.place)
    except renaming.Unnamed as reason:
        sys.exit(str(reason))
    print(new)
    update(index)


def read(index, words, idents):
    """The scans, one after the other, then the index takes in what was read."""
    done, failed = 0, 0
    for ident in idents:
        known = index.document(ident)
        try:
            if known['state'] != 'no_text':
                raise scans.Unread('it has its text')
            scanning.read(index.place, words, index.file(ident), ident, known['pages'], lambda state: print(f'{ident}  {state}', file=sys.stderr, flush=True))
            done += 1
            print(f'{ident}  read')
        except scans.Unread as why:
            failed += 1
            print(f'{ident}  not read: {why}', file=sys.stderr)
    if done:
        update(index)
    return 1 if failed else 0


def reader(chosen, words):
    if words:
        chosen.change(reader=words)
    now = scans.command(chosen.reader)
    print(json.dumps({'command': now, 'reader': scans.look(now)}, ensure_ascii=False, indent=1))


def listed(options, folders):
    """export and compare: the same as in the page, done here."""
    def progress(stage, done, total):
        if sys.stderr.isatty() and stage.endswith('read') and (done == total or done - progress.said > 1 << 27):
            progress.said = done
            print(f'\r{listing.size(done)} / {listing.size(total)}   ', end='\n' * (done == total), file=sys.stderr, flush=True)
    progress.said = 0
    lists = listings.Listings(private_folder(), lambda: folders)
    try:
        if options.action == 'compare':
            lists.compare(options.disk, options.folder, progress)
            print(listing.packed(lists.compared) if options.json else listing.told(lists.compared, every=False), end='')
        else:
            made = lists.export(options.folder, progress, options.to)
            print(f"{made['folder']}: {listing.many(made['files'], 'file')}, {listing.many(made['folders'], 'folder')}, {listing.size(made['size'])}" + f", {made['unread']} not read" * bool(made['unread']), *made['written'], sep='\n')
    except listing.Missing as reason:
        sys.exit(str(reason))
    except OSError as error:
        sys.exit(f'{error.filename} cannot be written ({error.strerror})')


def later(index, options, coming):
    """The papers to download later: told, added, said to be here, taken off, or written in a file."""
    kept = wanting.Wanting(index.place, index.held, places.exports, lambda: coming)
    try:
        if options.do == 'add':
            files = [Path(w) for w in options.what if w.lower().endswith(('.tsv', '.bib')) and '://' not in w]
            rows = (wants.joined(*(wants.read(f.read_text('utf-8')) for f in files)) if files else []) + wants.read('\n'.join(w for w in options.what if Path(w) not in files))
            if not rows:
                sys.exit('No DOI, no link and no line of a list there')
            told = kept.list.add(rows, project=options.project, first=options.first)
            print(f"{len(told['added'])} added, {len(told['known'])} in the list before" + f", {told['unread']} lines say no paper" * bool(told['unread']))
        elif options.do in ('got', 'drop'):
            by = {k: p['id'] for p in kept.list.papers() for k in (p['id'], p['doi'], p['key']) if k}
            idents = [by.get(wants.doi_of(w) or w) or sys.exit(f'Not in the list: {w}') for w in options.what]
            for ident in idents:
                kept.list.drop([ident]) if options.do == 'drop' else kept.list.change(ident, got=True)
            print(f'{len(idents)} {"taken off" if options.do == "drop" else "said to be here"}')
        elif options.do == 'export':
            to = Path(options.what[0]) if len(options.what) == 1 else sys.exit('Which file?')
            write = {'.tsv': wants.write_table, '.bib': wants.write_bib}.get(to.suffix.lower()) or sys.exit('A .tsv or a .bib')
            with open(to, 'x', encoding='utf-8') as f:
                f.write(write(kept.papers()))
            print(to)
        elif options.json:
            print(json.dumps([p for p in kept.papers() if not options.project or options.project in p['projects']], ensure_ascii=False, indent=1))
        else:
            papers = [p for p in kept.papers() if not options.project or options.project in p['projects']]
            left = [p for p in papers if not (p['here'] or p['got'])]
            print(f'{len(left)} to download, {len(papers) - len(left)} here')
            for p in left:
                print(f"\n{p['id']}  {'* ' * p['first']}{p['title'] or p['key'] or p['doi'] or p['link']}\n              " + ', '.join(str(t) for t in (p['authors'].split(';')[0], p['venue'], p['year'], wants.WHY[p['why']], *p['projects']) if t) + f"\n              {wants.address(p) or p['said']}")
    except wants.Unwanted as reason:
        sys.exit(str(reason))
    except OSError as error:
        sys.exit(f'{error.filename}: {error.strerror}')


def main():
    options = asked()
    chosen = Settings(private_folder(), library_folder())
    if options.action in ('export', 'compare'):
        return listed(options, chosen.folders())
    if options.action == 'reader':
        return reader(chosen, options.command)
    index = Index(private_folder(), chosen.library, chosen.left_out, chosen.others + places.besides(chosen.folders(), chosen.downloads))
    index.own.paths, index.registered = [Path(p) for p in chosen.references], crossref.Crossref(private_folder() / 'crossref').known

    def called(which):
        return index.called(which) or sys.exit(f'Unknown document: {which}')
    if options.action == 'update':
        update(index)
    elif options.action == 'search':
        search(index, options)
    elif options.action == 'read':
        sys.exit(read(index, scans.command(chosen.reader), [called(which) for which in options.which]))
    elif options.action == 'duplicates':
        duplicates(index, options, chosen.kept)
    elif options.action == 'names':
        names(index, options)
    elif options.action == 'rename':
        rename(index, options, called(options.which))
    elif options.action == 'wanted':
        later(index, options, chosen.downloads or places.downloads())
    elif options.action == 'overview':
        print(json.dumps(index.overview(), ensure_ascii=False, indent=1))
    elif options.action == 'show':
        print(json.dumps(index.document(called(options.which), options.query), ensure_ascii=False, indent=1))
    elif options.action == 'bibtex':
        for n, which in enumerate(options.which):
            entry, notes = index.reference(called(which))
            print('\n' * bool(n) + bibtex.write(entry), end='')
            if notes:
                print(f'{entry[1]}: ' + ' · '.join(notes), file=sys.stderr)
    else:
        path = index.file(called(options.which)) or sys.exit('This document is no longer in its place')
        if options.action == 'open':
            documents.show(path, max(1, options.page))
        else:
            print(path)


if __name__ == '__main__':
    try:
        main()
    except Damaged as error:
        sys.exit(f'{error} The next update does it.')
