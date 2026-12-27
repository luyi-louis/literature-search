"""The words of a query lit in a page as its lines are printed, for the reader: the finders of the search, on the letters that the index was given."""
import re
import unicodedata

from .pdf import CUT
from .search import folded

BESIDE = frozenset('`´¨ˆ˜¸ˇ˘˙˚¯\u00ad')   # an accent that LaTeX prints beside its letter, a hyphen that is not seen
# « r ´eseau » is one word; « réseau `a » is two.
ASIDE = re.compile(r'(?<=[^\W\d_]) (?=[`´¨ˆ˜¸][^\W\d_])(?!`a(?![^\W\d_]))')
APART = 3                                  # signs, at most, between two words that make one place
NEAR = 180                                 # characters: the words that stand together (search._passage)


def places(clauses, text):
    """{lit: [[start, end], …], best: the one where most of the words stand together, None without any}."""
    finders, hits = [c.finder() for c in clauses if not c.unwanted and c.in_texts], set()
    # A word cut at a line's end is whole (« disper-/sion »), and has its hyphen (« real-/time »); an accent begins a word, and does not.
    for joined in (True, False) if CUT.search(text) or ASIDE.search(text) else (False,):
        letters, where = _letters(text, joined)
        for i, find in enumerate(finders):
            hits.update((where[start], where[end - 1] + 1, i) for start, end in find(letters))
    hits, lit, best, most = sorted(hits), [], None, 0
    for n, (start, end, _) in enumerate(hits):
        if lit and (start <= lit[-1][1] or start - lit[-1][1] <= APART and not re.search(r'[^\W_]', text[lit[-1][1]:start])):
            lit[-1][1] = max(end, lit[-1][1])
        else:
            lit.append([start, end])
        together = len({i for other, _, i in hits[n:n + 12] if other <= start + NEAR})
        if together > most:
            best, most = len(lit) - 1, together
    return {'lit': lit, 'best': best}


def _letters(text, joined):
    """(the letters as the index has them, folded; the place of each in the text)."""
    gone = {place for m in CUT.finditer(text) for place in (m.end() - 2, m.end() - 1)} | {m.start() for m in ASIDE.finditer(text)} if joined else ()
    letters, where = [], []
    for place, c in enumerate(text):
        if place in gone or c in BESIDE:
            continue
        for letter in c if c < '\x80' else unicodedata.normalize('NFKC', c):
            if not unicodedata.combining(letter):
                letters.append(letter)
                where.append(place)
    return folded(''.join(letters)), where
