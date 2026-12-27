"""Letters: the same word written with other signs is the same word. What is kept to be shown, what is given to the index, and the places in a text."""
import re
import unicodedata

NOT_ASCII = re.compile(r'[^\x00-\x7f]')
# Letters that no table of Unicode takes apart, as they are typed without them.
ONE = str.maketrans('øđðłıħŧ', 'oddliht')
TWO = str.maketrans({'œ': 'oe', 'Œ': 'OE', 'æ': 'ae', 'Æ': 'AE', 'ß': 'ss', 'Ø': 'O', 'Đ': 'D', 'Ð': 'D', 'Ł': 'L', 'Ħ': 'H', 'Ŧ': 'T'} | dict(zip('øđðłıħŧ', 'oddliht')))


def plain(text):
    """Ligatures and mathematical letters as plain ones, composed accents; the increment sign is a delta."""
    return text if text.isascii() else unicodedata.normalize('NFKC', text).replace('\u2206', '\u0394')


def indexed(text):
    """What is given to the index, or looked for in it: cœur is coeur, Jørgensen is Jorgensen. The index itself ignores accents and capitals."""
    return text if text.isascii() else plain(text).translate(TWO)


class _Fold(dict):
    """A character without its accent nor its case: one for one, so that the places in the text stay true."""
    def __missing__(self, c):
        self[c] = kept = (unicodedata.normalize('NFKD', c).lower().translate(ONE) or ' ')[0]
        return kept


FOLD = _Fold({'\u2206': 'δ'})


def folded(text):
    return (text if text.isascii() else NOT_ASCII.sub(lambda m: FOLD[m[0]], text)).lower()


def pattern(word):
    """A word of the index, looked for in a folded text, where œ is still one letter."""
    return re.escape(folded(word)).replace('oe', '(?:oe|œ)').replace('ae', '(?:ae|æ)').replace('ss', '(?:ss|ß)')
