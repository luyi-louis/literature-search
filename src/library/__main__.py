"""The library asked from a terminal or by another program, the window open or not:

    ./literature-search.sh search "raman gain" [--json] [--kind article] [--folder …] [--limit 10]     the documents, and the pages where the words stand
    ./literature-search.sh bibtex <which> …                                                            their references, in the one form
    ./literature-search.sh open <which> [--page 12]                                                    the PDF in the computer's viewer
    ./literature-search.sh duplicates ["raman gain"] [--json]                                          what is there more than once
    ./literature-search.sh file <which> | show <which> [query] | overview | update

<which>: the identifier a search gives, or a DOI. search --json, duplicates --json, show and overview answer in JSON (shapes: ../CONTRACT.md); what is not found is said on the
error output, and the code is then 1. Nothing is written but by update, nothing goes to the network. Without the script: PYTHONPATH=src python3 -B -m library …

The library and the folders left out are those chosen in the application (private/settings.json); BIB_PRIVATE moves the index, BIB_LIBRARY the library before one is chosen.
"""
import argparse
import dataclasses
import json
from pathlib import Path
import sys

from interface import crossref, documents, places
from interface.settings import Settings, library_folder, private_folder

from . import bibtex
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
    for name, said in (('bibtex', 'their references'), ('open', 'the PDF in the computer\'s viewer'), ('file', 'the place of the PDF'), ('show', 'all that is known of a document')):
        one = actions.add_parser(name, help=said)
        one.add_argument('which', nargs='+' if name == 'bibtex' else None, help='an identifier or a DOI')
        if name == 'open':
            one.add_argument('--page', type=int, default=1)
        if name == 'show':
            one.add_argument('query', nargs='?', default='')
    twice = actions.add_parser('duplicates', help='what is there more than once')
    twice.add_argument('query', nargs='?', default='')
    twice.add_argument('--json', action='store_true')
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


def main():
    options = asked()
    chosen = Settings(private_folder(), library_folder())
    index = Index(private_folder(), chosen.library, chosen.left_out, chosen.others + places.besides(chosen.folders(), chosen.downloads))
    index.own.paths, index.registered = [Path(p) for p in chosen.references], crossref.Crossref(private_folder() / 'crossref').known

    def called(which):
        return index.called(which) or sys.exit(f'Unknown document: {which}')
    if options.action == 'update':
        update(index)
    elif options.action == 'search':
        search(index, options)
    elif options.action == 'duplicates':
        duplicates(index, options, chosen.kept)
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
