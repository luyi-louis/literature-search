# Literature Search

One search field over all your PDFs: the results come as you type, each with the pages where the words stand, and open there. When a
paper is not here, the same words go to six open services, and the PDFs that are free come into your library.

![A search: each document with the pages where the words stand](docs/screenshots/search.png)

- **Your documents**: one folder or several, as untidy as they are. Titles, authors and years are read in the names of the files and in the
  documents. Nothing in your folders is written, moved or renamed, but for a duplicate that you put in the trash and a file that you
  rename.
- **Search**: accents, plurals, British or American spelling, compounds with or without hyphen make no difference. `"exact phrase"`, `-without`,
  `author:`, `title:`, `venue:`, `year:2002-2010`, a DOI or a reference pasted whole.
- **Reader**: the page found, its words lit, the others at the left.
- **Duplicates**: one file in several folders; several files of one paper, told by their DOI, their text or their title, with what they take. The folder of
  each opens; the one you choose goes to the computer's trash (Linux so far), never the last, and `Undo` brings it back.
- **Names**: the files not named « (2018, Zhang, ACP) Title.pdf » yet, with the name read in each PDF, sure or to be checked; you correct it, a press renames, `Undo` gives
  the former name back.
- **Export, Compare** (in `Library`): the list of every file of the library, its tree and the SHA-256 of each; and what a disk or a folder holds that the library, or any other folder, has
  not, whatever the names.
- **References**: BibTeX in one form, from the document, your own `.bib` files, or Crossref.
- **Online**: OpenAlex, Crossref, arXiv, HAL, DOAJ and theses.fr in one list, each paper once. No account, no key. Google Scholar and the publishers'
  own sites open in your browser, with your accounts: they do not let programs ask.
- **To download**: the papers that you want and that no program may fetch, closed ones and free ones refused to a program, kept for the day when you have your accounts. One gesture from
  `Online`, or DOIs and links pasted, or a `.tsv` or `.bib` file. Their pages open in your browser, one at a time; the PDF that it saves in your Downloads is recognised, copied into the library under its name, and the
  paper leaves the list. How many are left is said on the front page.

| | |
|---|---|
| ![The reader](docs/screenshots/reader.png) | ![Every document in one table](docs/screenshots/library.png) |
| Reader: the words lit, the pages found at the left | Library: every document in one table |
| ![Duplicates](docs/screenshots/duplicates.png) | ![Papers online](docs/screenshots/online.png) |
| Duplicates: the same file, or the same paper | Online: six open services in one list |

The library of these pictures is made up: its titles, authors and texts are invented. The papers online are real.

## Start

```
git clone https://github.com/luyi-louis/literature-search && cd literature-search
```

Needs Python 3.11 or later with SQLite 3.43 or later, and Poppler (`poppler-utils`). No other package. Linux; Windows has never been tried.

```
./literature-search.sh            the window; closing it stops everything
./literature-search.sh --icon     an icon on the desktop
./literature-search.sh --no-window --port 8800     the server alone; its address, in a browser of yours
```

It asks for a folder, then reads it: some ten minutes for 2,000 documents, during which they can already be searched. At each later start only what is
new is read. A scan without text is found by its name only, unless you have a program that reads such pages (below).

## What stays here, what leaves

- Everything is made and kept on this computer, in `private/` (index, texts, pictures of first pages, settings, stars; `BIB_PRIVATE` moves it). The server
  listens to `127.0.0.1` only, without a password: while it runs, any program or person logged in on this computer can ask it for your documents, or to
  put a duplicate in the trash, or to rename a file. The former names are kept in `private/renamed.jsonl`.
- `Library` › `Export` writes two files in your Downloads, the list of every file of the library, whatever its kind: `library-….json` (tree, size, date, SHA-256, for a program) and `library-….txt`
  (the tree, to be read). `Compare` says what a folder or a disk holds that another has not (the library, unless you choose), by content, whatever the names; both are only read, nothing is copied. They name all your files.
- `Online`: the words you typed go to the services in blue, at Enter or at the press of a button, never while you type. Nothing else goes with them: no
  name, no address, no key.
- `BibTeX` of a paper online, and `Complete with Crossref`: the DOI goes to `api.crossref.org`.
- `Read`, on a scan: the PDF goes to the program that you named for it, and to nothing else. None is named at first, and the button is not there.
- `To download`: the list is in `private/wanted.json`, without any account or password. When you look at it, the PDFs that came in your Downloads since the list was begun are opened on this computer to see
  whether one of them is wanted; nothing is kept of the others, and none is moved. `Title`, for a paper known by its DOI alone: the DOI goes to `api.crossref.org`.
- `Download`: the PDF comes from the address that the service gives, into the folder of `Settings` › `Downloads`.

## For another program, or a terminal

The window need not be open.

```
./literature-search.sh search "raman gain" [--json] [--kind article] [--limit 10]     the documents, and the pages where the words stand
./literature-search.sh bibtex <which> …                                               their references; <which>: an identifier or a DOI
./literature-search.sh open <which> --page 12                                         the PDF, at the page
./literature-search.sh duplicates ["raman gain"] [--json]                             what is there more than once
./literature-search.sh names ["raman gain"] [--json]                                  the files without their name, and the one proposed
./literature-search.sh export [folder] [--to folder]                                  the list of the whole library, in two files
./literature-search.sh compare <disk> [folder] [--json]                               what a disk, or a folder, holds that the library, or this other folder, has not
./literature-search.sh rename <which> [--title "…"] [--year …] [--author …] [--venue …]  the file under that name, in its folder
./literature-search.sh reader [command …]                                             the program that reads the scans, or another one from now on
./literature-search.sh read <which> …                                                 scans read by it: their words are then found
./literature-search.sh wanted [--json]                                                the papers to download later
./literature-search.sh wanted add <DOI | link | list.tsv | list.bib> … [--project …]  more of them; also got, drop, export
./literature-search.sh file <which> | show <which> | overview | update
python3 -B tests/run.py                                                               the tests (pytest; Playwright and a browser for those of the page)
```

The program that reads the scans is yours: a command that is given a PDF and the file where its text goes, a form feed after each page (`src/library/scans.py` says the rest). For instance a small computer on your desk.

`BIB_LIBRARY`: the folder of documents before one is chosen; `BIB_PRIVATE`: where the index goes; `BIB_PYTHON`: another Python than `python3`.

How it works: `src/CONTRACT.md`.

## The rest of the set

Literature Search was put together with AI coding agents, following a method I wrote down as I went along: [*Conduite agentique*](https://github.com/luyi-louis/conduite-agentique), a free
book, in French. The same book served for my other projects, free as well: [the list is there](https://github.com/luyi-louis/conduite-agentique#ce-quil-a-servi-à-faire).

## Licence

Apache 2.0: `LICENSE`, `NOTICE`.
