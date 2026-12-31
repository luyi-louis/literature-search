# Contract

A search engine over a person's documents, and over the papers that are not there yet. The least text on the page.

Made on a library of 2,275 PDF, 13 GB, in some 20 top folders; most are named « (2018, Zhang, ACP) Title.pdf », some « ( ENSSAT, NAME ) Title », « (Name, 2020) Title »,
or anything. Languages: English and French. Some are scans without text.

## `src/library/` : no page, no network

`names.py`: `suggest(relative_path) -> Suggestion(year, authors, venue, title, kind)`; every field may be None, nothing invented; a name of an author typed without a capital gets them. Kinds: article, book, course,
thesis, other; from the folder's name (`…_Articles`, `…_Books`, `…_Courses`, `…_Thesis`), whichever top folder; else `index.py` calls article what has a DOI and 60 pages at most.
Also « Zhang et al. - 2018 - Title » (Zotero, Mendeley). `telling(name)`: whether a name says something of its document (« 1-s2.0-S0030…-main », « document(3) » do not): when not, the title, the
authors and the year shown are those that the document prints.

`naming.py`: the name of the library, « (2018, Zhang, ACP) Title.pdf »; « s.d. », « s.a. », « s.i. » for a year, an author, a venue that nobody knows; a month may follow the year (2018-10). `follows(name)`;
`file_name(fields)`: signs that Windows refuses taken off, 240 bytes at most; `propose(path, place)`: what the PDF says (its data, the largest letters of its first page, its DOI, its heading, the line under the
title read in two ways) beside what its former name says. `sure` when two witnesses agree for each part and none says otherwise, else `check` with what is to be looked at. Nothing is written here, nothing asked of a service.

`index.py`: `Index(private_dir, library_dir, left_out, others)`, a SQLite file `private/index.sqlite3` (WAL).
- `update(progress=None, stop=None) -> Report(added, changed, removed, moved, unreadable, no_text, seconds, stopped)`. Compares path, size, mtime with what is known; only what
  changed is read. A file moved, renamed or copied (its SHA-256 says so) keeps its text and its identifier; so does one whose date alone changed, and one changed where it is keeps
  its identifier. Texts by `pdftotext` page by page (form feeds), two processes,
  low priority, a time limit per file (of work; of the clock on Windows, where neither has been run yet); an unreadable, encrypted or empty PDF is a line in the index with its reason, never an error. Killed halfway, it starts again where it was.
  A file that leaves or changes while it is read is left to the next update. When it is Poppler that fails (killed for want of memory, a library missing), nothing is said of the document: it is tried
  again at each update. What cannot be looked at (a folder closed) loses nothing. An index that no longer holds together is made again.
  Left out: names starting with `._` or `.`, any folder named `private`, `sandbox` (or `sandbox-…`, `sandbox_…`), `to-be-processed-later`, `node_modules`, `.git`, a link that leads out of the library, and the folder of the index itself.
- Full text in FTS5, contentless (the texts are kept once, compressed), `unicode61 remove_diacritics 2`: one row a page, and one row a document for title, authors, venue, year, path. Ligatures (ﬁ) and words cut at a line's end are
  mended before being indexed.
- The same content in several places (SHA-256, taken when a file is read) is one result with its places. Two documents of other bytes are *perhaps the same* (`duplicates.py`) with one DOI, with half of their
  first 30 pages in common, or with one title of 20 letters or more, one first author and a tenth of the text, at a year's distance at most; a scan has no text to compare, its title and what is known of its author must do. Each is a result, that names the
  other; nothing is joined.
- DOI: read in the first two pages or the PDF's own data; a wrong one is worse than none (kept only when its form is right and it stands near the top of the first page, at the foot of the first two,
  or in the metadata).
- What the PDF's data say of title and authors serves the search only when the first two pages say it too (« untitled », « user » are left aside). The title and the first author shown stay those of
  the file's name. A year of publication printed on the first page, or in the DOI, and later than the one of the name is told on the card: a paper is on line before its volume, never after.
- `search(query, *, kind=None, folder=None, years=None, sort='relevance', limit=50, offset=0) -> Results(total, documents, facets, milliseconds)`.
  Query: words, all wanted, accents and case ignored, the last one may be unfinished (`disper` finds dispersion); `"exact phrase"`; `-word`; `author:`, `title:`, `venue:`, `year:2002`, `year:2002-2010`.
  Except in quotes, a word is found in its other writings, the typed one first: British or American (fibre fiber, equaliser equalizer, modelling modeling); singular or plural, English and French, regular
  forms (cavity cavities, matrix matrices, réseau réseaux); a compound in one word, with its hyphen or in two (backpropagation, back-propagation, back propagation; 16QAM, 16-QAM, 16 QAM), as the library
  itself writes it with a hyphen. Letters without their accent: cœur coeur, Jørgensen Jorgensen. One letter being typed is looked for on the cards only.
  A word typed alone: the documents that hold it come before those of the longer words that it begins (PAM, then Pamela).
  A DOI may be pasted as a link. In a reference pasted whole (it holds two of « vol. 3 », « no. 2 », « pp. 1 »), volume, issue, pages and initials are not wanted, and a word cut by a full stop may go on (Lightw.).
  Any other sign is a plain character: no query is a syntax error. No result, or a word that five documents at most hold and no card: the nearest word of the index, far more common, is offered
  (`did_you_mean`) if it finds more; the results stay.
  Order: a word in the title counts far more than in the authors, the venue, then in the path, then in the text; all the words on one page count more than spread over a book; a
  long book does not beat a paper by its length. Each document gives its best pages, three at most, with a snippet and the ranges to light.
  Facets: how many results by kind, by folder, by decade, by state, and how many starred, for the query.
- `document(id)`: everything known, all the pages that match a query when one is given, the other places.
- `reference(id)`: `((kind, key, fields), notes)` in the one form (`bibtex.py`, its head shows it); `bibtex(id)`: the same as text. In this order: the user's own .bib files (same DOI or same
  title; their key is kept), what the first two pages print (journal, volume, number, pages), the authors in the file's properties when the list is sure, the name of the file. Nothing invented: a
  note says what is missing or what disagrees.
- `overview()`: counts by kind, folder, year, without text, unreadable, in several places; date of the last update.

`listing.py`: every file of a folder, whatever its kind, and what a disk holds that is not among them. Both are only read; hidden files, those of a system and links are left aside.
- `whole(folders) -> (root, parts)`: the folder that holds all those of the library, with what stands beside them; these alone when it is the home folder or above.
- `make(root, parts, before, told, stop, sizes)`: `{schema: "literature-search/list/1", made, folder, parts, files, size, folders: [{path, files, size}], closed: [{path, why}], list: [{path, size, modified, sha256 | why}]}`; paths from `folder`,
  with `/`; `modified` in UTC, to the microsecond. What `before` has with the same size and date is not read again. A part that is not there is refused: its files would be missing without a word. With `sizes`, only the files of one of these sizes are read, one at a time.
- `compare(list, disk, told, stop)`: one inside the other is refused (`distinct`); each file of the disk is `same` (its SHA-256 is in the list, `at`), `twice` (that of another file of the disk, which is new), `name` (a file of this name, 20 letters or more, with another content), `new`, `empty` or
  `unread`. Only a file with the size of another one is read, one at a time. `folders`: the fewest lines that say it all; a folder whose files are all there, or all new, is one line.
- `tree`, `told`: these two as a text; `packed`: as JSON, one file a line; `write`, `kept`: a file written whole, or read.

`wanted.py`: the papers to download later, `private/wanted.json`: `{schema: "literature-search/wanted/1", papers: [PAPER]}`, PAPER: `{id, key, doi, link, title, authors ("Low, D.; Tarn, C."), year, venue, kind, why, said, projects, first, since, opened, got}`; `why`: `closed`,
`refused` (free, but not to a program), `silent` (no answer) or `""`; `said`: the words of the site or of the file; `got`: said by the user. That the library holds it is not written there: `here` is looked at each time (`held`). One paper once: same DOI, same link, or same title when
neither the DOIs nor the years disagree; one that is there takes what was missing and keeps the rest. `read(text)`: a `.bib`, a `.tsv` whose first line names its columns, in any order (`key doi link title authors year venue kind why said project order state since`; also `why it is not here`),
or DOIs and links pasted; `joined(rows, others)`: a table completed by the references beside it; `write_table`, `write_bib`: read back the same. A file that cannot be read is set aside, never written over.

`scans.py`: the scans, read by another program of this computer; this one reads no picture itself. That program is a command (`reader` in `private/settings.json`, `BIB_READER` before it) to which two words are added, the PDF and
the file where its text goes, a form feed after each page; code 0 when it is there. On its output, one JSON a line: `{"now": "waits"}`, `{"now": "works"}`, or `{"refused": "why"}`; it may be terminated. With the only word `--look`:
`{"name", "here", "ready", "why", "page_s"}`. The text is kept in `private/scans/`, one file a document under its SHA-256, and the next update takes it in: the document is then `ok`, with the reason `scan`, and is never read again, even
when the index is made again. A text with another number of pages, or with hardly a word, is refused. For the search only: no DOI, no year and no reference are taken from it, a digit misread would be another paper.

`apart.py`: the same `Index`, whose `update` runs in a process of its own, for the server: Python runs one thread at a time, and in the server's process a long book being mended
held a search back for seconds. It stops with the program that started it, even killed.

### For other programs

`./literature-search.sh search "…" --json | duplicates ["…"] --json | names ["…"] --json | rename <which> [--year --author --venue --title --place] | bibtex <which> … | read <which> … | reader [command …] | open <which> --page n | wanted [list | add … | got … | drop … | export file] | file <which> | show <which> | overview | update` (`src/library/__main__.py`): on the library and the
folders chosen in the application, the window open or not. `<which>`: an identifier or a DOI. JSON on the output, a sentence on the error output and code 1 when nothing is found.
It writes nothing but `update`, `wanted` (`private/wanted.json`), `read` (`private/scans/`, then an update), `reader` (`settings.json`), and `rename`: the file under its new name, in its folder, and the line of `renamed.jsonl` that keeps the former one. The addresses of the server below serve its own page; they answer a program too while the window is open, never another site.
These names and these shapes stay: another program may count on them; what is added is added beside.

Speed wanted on the real library, on this machine: a search under 150 ms, during an update too; an update with nothing new under 2 s. A word begun by one or two letters among other
very common ones (« in th ») may take 300 ms.

### Exact shapes

`from library.index import Index`; `Index(private_dir, library_dir, left_out=(), others=())`. `library_dir`, the first folder (None: none is chosen); `others`, the other ones, none inside another. The path of a
document is relative to the first folder; in another one it is that folder, then `//`: `/another/folder//sub/name.pdf`; its top folder is `/another/folder`, and
what stands above it is neither searched nor read as a name. A folder that is away loses nothing; one taken off the list leaves the index at the next update, even when nothing else can be read. The index
knows which first folder its paths begin at (`about`, line `first`): when it is another, the paths are written again and no PDF is. `leaving(folders)`: how many documents leave when these alone are kept. `held(doi, title, year)`: the identifier of the document that is this paper, or None. `left_out`, the top folders of the first one not read (at the next update their documents leave every answer; their texts stay in the
index as long as the folder is there, and come back at once with it). `library`, `left_out` and `others` may be changed. Making an `Index` writes nothing; without a file yet, `search` and `overview` answer with zeros. One `Index` serves every thread; one update at a time
(a second one raises `Busy`); searches go on during an update. A library that is not there, or without a single PDF (a disk not mounted), raises `NoLibrary`, and nothing is taken out of the index;
without Poppler, `NoPoppler`. A question to an index that no longer holds together raises `Damaged`; the next update makes it again.

`update(progress, stop)`: `progress({"stage": "look" | "read", "done": 12, "total": 2298})`, called in the update's own thread; `stop()` returns true to stop (the `is_set` of
an `Event`). `Report` is a dataclass: `added, changed, removed, moved, unreadable, no_text, seconds, stopped`; the first four count files of this update, `unreadable` and `no_text`
documents of the whole index.

`search(query, *, kind=None, folder=None, years=None, state=None, ids=None, starred=(), sort='relevance', limit=50, offset=0)`: `folder` is a relative path, its subfolders included, `''` the files
in no folder; `years` is `(from, to)`, either may be None, or `'none'`, the documents without a year; `state` is `ok`, `no_text`, `unreadable`, `several` (places) or `twins` (perhaps the same as another);
`ids` keeps only these documents (the starred ones); `starred`, those to be counted; `limit=None` gives all.
`sort`: `relevance`, `title`, `authors`, `venue`, `year`, `pages`, `folder`, with `-` in front for the reverse; a missing value is always last. An empty query is every
document, `relevance` being then the newest first. The address `/api/search` takes `state` and `limit` too.

`Results` is a dataclass, `dataclasses.asdict` gives:

```
{"total": 37, "milliseconds": 41.3,
 "did_you_mean": null,                       a whole query ready for the field, that finds more
 "facets": {"kind":   [{"value": "article", "count": 30}, …],          the most numerous first
            "folder": [{"value": "Top_folder", "count": 21}, …],       top folders; a document counts in each that holds it
            "decade": [{"value": 2010, "count": 12}, …, {"value": null, "count": 3}],       the latest first, null last
            "state":  [{"value": "no_text", "count": 2}, …],           no_text, unreadable, several, twins; those that are not there are absent
            "starred": [{"value": true, "count": 4}]},                 [] when there is none
 "documents": [DOCUMENT, …]}
```

Each facet is counted with the other filters applied and its own left aside, so that its other values stay visible.

DOCUMENT, in `search`:

```
{"id": "3f9a0c12be47",                       12 hexadecimal digits, from the content: the same after the index is made again
 "title": "…",                               never null: the file's name when no title is read in it
 "authors": "Zhang" | null, "venue": "ACP" | null, "year": 2018 | null,
 "kind": "article" | "book" | "course" | "thesis" | "other",
 "path": "Top_folder/…/name.pdf",            relative to the first folder, or "/another/folder//…/name.pdf"; the first of places
 "places": ["Top_folder/…/name.pdf", …],
 "folder": "Top_folder",                     "" for a file at the root
 "pages": 12 | null, "size": 1234567,
 "state": "ok" | "no_text" | "unreadable", "reason": null | "scan" (ok: its words were read on its pictures) | "encrypted" | "damaged" | "no word in its letters" | …,
 "twins": ["8c1d…", …],                      the documents that are perhaps the same
 "title_lit": [[0, 9], …],
 "found": [3, 7, 12],                        every page that holds all the words, in order; else those of passages; [] without words in the query
 "passages": [{"page": 3, "text": "… a snippet …", "lit": [[2, 12], …]}, …]}      three at most, the best first; [] without words in the query
```

`lit`: `[start, end[` in the text beside it. The texts hold no character above U+FFFF: Python and JavaScript count alike. `page` counts from 1, as `#page=`.

`duplicates(query='', which=None, kept=())`: what is there more than once, what takes the most room first; `which`: `file`, `paper` or `kept`; `kept`: the marks of the groups that the user leaves as they are.

```
{"total": 309, "files": 322, "free": 1146395616, "counts": {"file": 245, "paper": 68, "kept": 0},      files: those more than needed; free: their bytes, the largest of each group apart
 "groups": [{"mark": "3f2a…*2 8c1d…*1", "kinds": ["file", "paper"], "files": 2, "free": 1234567, "documents": [
   {"id", "title", "authors", "venue", "year", "kind", "path", "places", "folder", "pages", "size", "state", "reason", "doi", "modified",
    "tie": null | {"to": 0, "doi": true, "text": 0.93 | null, "title": true}}, …]}, …]}                    what makes it the same as document `to` of the group
```

`mark`: the documents of the group and in how many places; a group that is kept is told again when a document or a place comes to it, one that comes after another left included.
`places` are here the files that are there now: a link is the file it leads to, and what is on a disk that is away, or was deleted since the last update, is no copy.

`unnamed(query='')`: `[(identifier, place, kind, file)]`, the files whose name is not that of `naming.py`, the last arrived first. Left aside: what is below a folder that has a bracket itself, « (Bexfield, 2004) A treatise »,
whose name it completes, and below a folder that holds a `.tex` file, which calls its figures by their names.

`document(id, query='')`: the same keys, `passages` being every page that matches, in page order, and besides:
`"doi": "10.1109/…" | null, "pdf_title": … | null, "pdf_authors": … | null` (the PDF's own data), `"modified": "2024-05-02"`; what the first pages confirm: `"own_title"` (null when the title shown says
as much), `"own_authors"`, `"own_year"` (null unless it contradicts the year shown); `"same": [{"id", "title", "authors", "venue", "year", "path"}, …]`, the documents perhaps the same. None when the
identifier is unknown.
`light(query, text) -> {"lit": [[4, 20], …], "best": 0 | null}`: where the words of a query are in a page as its lines are printed (`light.py`), by the search's own rules: accents,
spellings, words cut at a line's end, accents that an old LaTeX sets apart (« r ´eseau »). Words side by side are one place; `best`: the first place where they stand closest together. A
way of writing that the search learns must reach `light` too, or the page found stays dark: `tests/test_light.py` says so.
`bibtex(id)`: a string, None when unknown. `file(id, place=None) -> Path | None`: the first place that can be opened, or this one of `places`, absolute; the only way from an identifier to a path.

`overview()`:

```
{"documents": 2211, "files": 2298, "pages": 100000, "size": 13000000000,
 "kinds": [{"value", "count"}, …], "folders": [{"value", "count"}, …],         the most numerous first
 "years": [{"value": 2026, "count": 3}, …, {"value": null, "count": 40}],      the latest first
 "no_text": 90, "unreadable": 4, "several": 60, "twins": 116, "spare": 322,    documents, and the files more than needed; the lists: search('', state=…)
 "updated": "2026-12-27T09:12:33" | null,                                      the end of the last whole update, null when none
 "library": "/…"}
```

## `src/online/`: the papers that are not here

No key, no account, nothing of the user but the words typed and what is pressed: `User-Agent: literature-search/1`, no referrer; the cookies of a site live in memory, for the time of one download.

`net.py`: the only door. `page(url)`: an answer of a service, 8 MB at most, from the host asked. `pdf(url, file, told, stop)`: a PDF whole, or `Failed` with the reason in a few words. Only `https` on
its own port, on a public address (looked at once connected; again at each redirection).

`sources.py`: `Question(text)`, the query with the forms of the library's search; `SOURCES`, one entry a service: its address, how the question is put to it, how its answer is read into `Work(title, authors,
year, venue, kind, doi, arxiv, page, pdfs, abstract, cited)`, and the pause that it wants between two questions (arXiv 3 s; Crossref 1 s, one at a time). What a service cannot be asked (`-word`, a year…) is
looked at here in what it answers. A DOI or an arXiv number is asked as such.

| | Gives | Without a key |
|---|---|---|
| OpenAlex | nearly everything, citations, free PDFs | 100 searches a day for one connection |
| Crossref | what the publishers register: IEEE, Optica, Elsevier, Springer, SPIE… | 1 a second |
| arXiv | preprints, all PDFs | 1 in 3 s |
| HAL, theses.fr | French laboratories and theses | |
| DOAJ | open journals | |

Not asked: Google Scholar and the publishers' sites refuse programs (they open in the user's browser, with the same words); Semantic Scholar refuses most questions without a key.

`gather.py`: `Online(held, holds)`. `ask(text, names, more)` sends to those not asked yet, or that failed; `told(text, names, seen, wait)`: the list so far, as soon as there is more than `seen`. One paper told by several is
one: same DOI, same arXiv number, or same title with years and first authors that agree. Order: the rank each service gives (weighted: OpenAlex first; HAL and theses.fr count once), times how much of the question the title
and the abstract hold, a little more for the papers most cited. Answers stay in memory: a dozen questions, never on the disk. `fetch(id, folder, done)`: the first PDF of the paper that comes, the archives before the publishers,
under « (2018, Zhang, JLT) Title.pdf », never over another file.

## `src/interface/server.py`: standard library, `127.0.0.1:8772`, `APP`, `VERSION`

Host checked, POST only from the page itself, strict content policy, one instance, closes a while after the page is gone. Tickets by `lib/ticketing`; without that folder there is no `Report`, and nothing else changes.

| Address | Gives |
|---|---|
| `GET /api/start` | version, overview, starred identifiers, `private` folder, whether tickets open, notes to say; and what `/api/progress` gives |
| `GET /api/search?q=&kind=&folder=&from=&to=&state=&starred=&sort=&limit=&offset=` | Results; `limit` 500 at most; `folder=/`, the files in no folder; `from=none`, the documents without a year |
| `GET /api/document?id=&q=` | `{document}`: the card |
| `GET /file?id=` | the PDF itself, byte ranges, for the reader and for the browser's viewer (`#page=`); by identifier, never by path; a link that leads out of the library is refused |
| `GET /thumb?id=&page=` | the page as a small picture, made when asked, kept in `private/thumbs` with the date of its document; made again when that changes |
| `POST /api/open` `{id, page}` | the PDF in the system's viewer (at the page with Evince, Okular, Xreader, Atril) |
| `POST /api/reveal` `{id, place}` | its folder in the file manager; `place`: one of its `places`, as they are given; anything else is refused |
| `GET /api/duplicates?q=&which=`; `POST /api/duplicates` `{mark, keep}` | what is there more than once; a group left as it is, or told again |
| `GET /api/names?q=&state=` → `{files: [{id, place, kind, proposal}], counts: {sure, check}, left}` | the files that have not their name; `state`: `sure`, `check`; `proposal`: `{state, year, author, venue, title, why, doi, name}`, with `refused` when that name cannot be had; null until the PDF is read, `left` of them: asked again |
| `GET /api/name?id=&place=` → `{file, proposal}` | the same for any file |
| `POST /api/rename` `{files: [{id, place, year, author, venue, title}], look}` → `{undo, done, name, refused: [{place, why}]}`; `POST /api/unname` `{undo}` | each file under the name that its parts make, in its own folder, and back during the same session. Refused, and the file stays, when its content is no longer the one of the index or when another file has that name; the others are done. `look`: the name of the first one, nothing done. Each change is a line of `private/renamed.jsonl`: `{when, was, now}` |
| `POST /api/trash` `{id, place}` → `{undo}`; `POST /api/restore` `{undo}` | a duplicate, this one of its `places`, to the trash of the computer, and back during the same session. Refused, and the file stays, unless its content is still the one of the index and another file of its group is there now (read again, both). `trash` in `/api/start`: this computer has one known here (Linux so far) |
| `GET /api/listing` → `{now: {running, what, stage, done, total, report, error}, folder, to}`; `POST /api/listing` `{folder}` or `{disk, folder}`; `/api/listing/stop` | the list of the whole library (or of `folder`) written in the Downloads, two files; or what `disk` holds that the whole library, listed again first, or `folder` has not; one at a time, in bytes. The last list of the whole library is kept in `private/list.json` |
| `POST /api/listing/save` → `{written}`, `/api/listing/reveal` | the last comparison in two files, in the Downloads; the folder of what was written last |
| `POST /api/light` `{q, text}` | `{lit, best}`: the words of the query in the text of a page; 256 kB at most |
| `GET /web/pdf.min.js`, `pdf.worker.min.js`, `FoxitSymbol.pfb`, `FoxitDingbats.pfb` | the received copies of `lib/pdfjs`, with the content policy: a worker's is that of its own answer |
| `GET /api/scans?look=` → `{scans: {id: {state, why, seconds}}, reader}`; `POST /api/scan` `{id}`, `/api/scan/stop` `{id}` | a scan given to the program that reads them (`scanning.py`), one at a time in the order of asking. `state`: `queued`, `waits` (that program is busy), `works`, `filed`, `done` (told once), `failed`. With `look`, `reader`: what that program says of itself, null when there is none here |
| `POST /api/star` `{id, on}` | the starred identifiers |
| `POST /api/update`, `/api/stop`, `/api/alive`; `GET /api/progress` | the index brought up to date in the background; also by itself at the start. `/api/alive`: the page is still there |
| `GET /api/bibtex?id=` | `{text, notes, crossref}`: the reference, what is to be looked at, and whether Crossref may still complete it |
| `POST /api/crossref` `{id}` | the same, once Crossref has been asked: the DOI of this document goes to `api.crossref.org`, nothing else; the answer is kept in `private/crossref/` |
| `GET, POST /api/references` `{files}` or `{standard: path}` | the user's .bib files (`settings.json`, read, never written); one of them in the one form: `{text, entries, to_see}` |
| `GET, POST /api/settings` `{folders, left_out, downloads, not_asked}` | `folders`: `[{path, here}]`, the first one first; `tops`: `[{value, count, shut}]`, its folders, their counts, and why one is never read; `left_out`; `downloads`: `{path, here}`; `services`: `[{id, name, on}]`. Folders changed: the index is brought up to date. With `look`, nothing is changed: `{leaves}`, the documents that these folders take out of the index. Another first folder: nothing is left out of it. The folder of the downloads holds none of the library's, nor one of them inside it |
| `GET /api/folders?path=` | `{path, parent, folders, pdfs, places}`: what a folder of this computer holds, to choose one; names only |
| `POST /api/online` `{q, more, known}` | the words sent to the services that are on, and what `GET` gives. `known`: nothing is sent, `{asked: false}` when they were not asked |
| `GET /api/online?q=&seen=` | `{asked, version, busy, sources: {id: {state, count, total, why, more}}, papers}`; with `seen`, once there is more, 10 s at most |
| `POST /api/fetch` `{id}`, `/api/fetch/stop` `{id}`; `GET /api/fetched` | the free PDF of a paper of the list into the folder of the downloads, then read with the others; `{fetches: {id: {state, done, total, why, path, document}}}` |
| `GET /api/wanted` → `{papers: [PAPER + here], left, looking, taken: [{id, name}], incoming, coming}` | the papers to download later; `left`: those neither here nor got, also `wanted` in `/api/start`; `taken`: what the browser brought since the start; what follows answers the same, and more |
| `POST /api/wanted` `{text, project}` or `{id}` → `{added, known, unread}` | DOIs, links, a table or references; or a paper of the list online, with why its PDF did not come. A paper of `/api/online` says `wanted`: its identifier here, or null |
| `POST /api/wanted/change` `{id, first, got}`, `/api/wanted/drop` `{ids}` → `{undo, gone}`, `/api/wanted/back` `{undo}` | |
| `POST /api/wanted/open` `{id, site}` | its page in the computer's own browser, or its title at a site that no program may ask; `opened` keeps the day |
| `POST /api/wanted/complete` `{id}` | its title, authors and year; its DOI goes to Crossref |
| `POST /api/wanted/look` | the PDFs that came in the user's Downloads since the oldest paper wanted are compared with the list (`wanting.py`): the DOI of the document, else its title whole at the head of the first page; the one that is wanted is copied into the folder of the fetched PDFs, under its name, and the index follows |
| `GET /api/wanted/file?form=tsv` or `bib` → `{text}` | the list as a file |
| `POST /api/online/bibtex` `{id}` | `{text, notes}`; its DOI goes to Crossref |
| `POST /api/online/open` `{id}` or `{site, q}` | in the computer's own browser, where the user's accounts are: the page of the paper, or these words at Google Scholar, IEEE Xplore, Optica |

An answer is `{"ok": true, …}` or `{"ok": false, "message": "one sentence"}`. Progress:
`{"progress": {"running", "stage", "done", "total", "report": Report | null, "error": null, "ended": 3}, "library": {"path", "here", "chosen"}}`; `ended` counts the updates over; `here` is false for a folder
that is not there, or that holds nothing (a disk not mounted).
A request that another site makes the browser send (`Sec-Fetch-Site`) is refused: these addresses give personal documents.

Settings, starred documents: `private/settings.json`, read again before it is written (another window may have written in it). Without `private/` it starts and asks for a folder. `BIB_LIBRARY` is the first folder before one is chosen.
The PDFs fetched go to `Papers` in the user's Downloads (`BIB_DOWNLOADS`) until another folder is chosen; it is read with the others when it is in none of them, and its documents stay when the disk of the folder chosen is away.

## The page (`src/interface/web/`)

At the start, one field beside the column, which is always there: a strip of signs, or unfolded, as it was left. At the first letter the field goes up and the results come. A fault is said under the field.
Column of the suite at the left (`lib/charte`): Search, Library, Duplicates, Names, Online, To download; Report, Help, Settings at the foot; its own search field hidden, the page's is the search. The field is focused at the start and by `/`; results as typed. Filters are the facets
themselves: chips with their counts. A result: a sign for its kind, the title, authors, venue, year; the numbers of the pages where the words stand, the best in bold: a click opens the reader there. Their text is in the card only.
Keys: ↑ ↓ among the results from anywhere in the page, Enter opens the one chosen (Ctrl+Enter in the system's viewer), → goes into its pages and ← comes back, a letter goes in the field; Escape closes the card
of the table, then empties the field, then takes the filters off. A button pressed with the mouse does not take the focus. What is opened from the list is the one chosen.
The address keeps the query and the filters (`#q=…`), and leaves out what it does not know; the place in the list and the document chosen go with it in the browser's history: Back, a reload and the other view
bring them back. The name of the view he is in takes everything off; `× Filters`, the filters.
Every chip gives its number among the present results, dimmed at 0, and keeps its width: a second click at the same place undoes the first. A filter in force is always in view, first in the folded row if need be.
`No year`, and `/` for the files in no folder, are chips like the others. The order is offered only with words: without them it is the newest first, and the table says so.
The words typed never go in a ticket.
Nothing found, or a rare word: `Did you mean`, and Enter takes it when nothing is found.
A document chosen: its card beside the list (first page, the other passages, places, Copy BibTeX, Open folder, ★; what its first page says and its name does not: title, authors, year; the documents perhaps the same).
`Library` is the overview: every document in one table, sorted and
filtered like the search, with counts, and the lists that need his eye (without text, unreadable); its card closes.
`↻` with nothing new says so. Settings follows the reading that it started; before a folder is taken off, it says how many documents leave the index. A browser gives no path: `folders.js` walks through the folders itself.
A line above the list says what stands in the way (library not there, a reading stopped halfway, a fault), with the button that mends it; what is known can still be searched.
Fast on 2,275 documents: only the rows in view are in the page. Both themes. 1366 × 768 without a horizontal scroll.

### Scans (`scans.js`)

In the card of a document without text, when a program that reads them is there: `Read`, with the time it takes; then how far it is, and `×`. Once read, the card says `scan`, and its words are found like the others. `Settings` › `Scans` says which program it is, and whether it is free.
A program that is not there: nothing is shown.

### The list, and two folders compared (`listing.js`)

In `Library` only: `Export` (the folder listed, how far it is, where the two files are) and `Compare`: the files of one folder that are not in another, both chosen, the library proposed for the second, `⇅` the other way round; counts, then one line a folder; `Save` writes it whole. Closing the window of the progress stops the work. Nothing is copied.

### Duplicates (`duplicates.js`)

The same field filters them. One line a group: `× 3`, one file in three places; `≈ 2`, two files of one paper, perhaps; what the copies take. At its side its documents, first page under first page, with what says that they are the same
and each place, whose folder opens. The bin at the end of a place puts this file in the computer's trash, and `Undo` brings it back; the last file of a group never goes (`trash.py`: a file is moved whole on its own disk, never deleted, copied or written over). When the window comes back from the file manager, the index is brought up to date, and what was deleted there leaves the list. `Keep all`: no longer told, but under `Kept`.
A reading that brings a document already there says so (`1 there twice`).

### Names (`names.js`)

The files that have not the name of the library: the name proposed above the one each has, a green tick or what is to be checked; at the side the four parts, the name they make as they are typed, and the first page.
`Rename`, or Enter in a part, renames and goes to the next one, in the same part; `Undo` gives the former name back. `Rename the n` is there under `Sure` only: what is renamed is what is shown. What is typed stays while the index moves.
The pen at the end of a place, in the card of any document, opens the same four parts in a dialog (`B.rename`). The file is moved in its own folder by one call of the system, never copied nor written over (`renaming.py`).

### Online (`online.js`)

The same field. Nothing is sent while typing: Enter, `Search`, or `Online` beside the results of the library. The services are chips, on or off, each with its number or `⚠` and the reason; `PDF`: the free ones; `Newest`. What comes late is
put in its place until the list is touched, then under it. A paper: its card, with `Download` (then `Open`), or `Open` when it is in the library, `Publisher's page`, `BibTeX`. Back, a reload, another view: the answers known, nothing asked again.

### To download (`wanted.js`)

The same field filters it, on the page. Chips: why it is not here, `Here`, the projects that ask; `+ Papers`, `.tsv`, `.bib`. Those marked ★ come first. Enter opens the page of the paper chosen in the user's browser, one at a time, and says `opened`. When the window comes back, what the browser
saved is looked for, and the paper that came leaves the list. How many are left: beside the name of the view, and on the front page. In `Online`, `Later` puts a paper there, or takes it off.

### The reader (`reader.js`, `reader.css`)

Over the results, which stay in the page as they were left (`#stage`, inert) and are there again at Escape.

- `B.read(document, page)` opens it, `B.unread()` leaves it. A plain click on a title, a passage or a card's button reads here; Ctrl+click or the middle button, in another tab.
- Address: `#q=…&read=ID&page=12`, with `&find=…` for words asked in the document. Moving replaces the address; a link, the contents or a page typed adds a step, so that Back returns to
  the very place. Escape leaves the document in one go, whatever the steps.
- PDF.js draws; the file comes by byte ranges, without reading ahead. Drawn: the pages within one height of the view and those beside the page read; taken away further off.
- Words lit: the text of each page drawn goes to `/api/light`; the pages found come from `/api/document?id=&q=`. No rule of the search is written again in JavaScript.
- Opened at a page found, it shows where the words stand together. F3 and Shift+F3, or the arrows: from one place to the next, over all the pages found. At the left: pages found, contents.
- Ctrl+F: other words, in this document. ← → PageUp PageDown Home End, the page typed, + − Ctrl+wheel Ctrl+0; fit the width (at first) or the page; turned by quarters.
- Text is chosen and copied. Links of the document: to its pages, and to `http`, `https`, `mailto` in another tab; nothing else is one.
- The browser's viewer (print, save, Ctrl+P) and the system's (Ctrl+Enter), at the page read. A document damaged, locked or gone says so in one sentence, with the system's viewer when
  there is a file.
- The sheet is white in both themes. The title of a document never goes in a ticket.
- Not drawn: Asian letters whose tables the document does not hold (PDF.js's `cmaps` are not copied).
