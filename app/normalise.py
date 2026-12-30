"""Turn what people type into one searchable form.

Example: "White Billu", "safed billi" and "billu white cat" all become words
that the search can match, because common Hindi/Marathi colour and animal words
are mapped to plain English and the word order is ignored.

Text typed in Devanagari is transliterated to Latin first, so "सफ़ेद बिल्ली"
becomes the same words as "safed billi". There is no Devanagari word list to
keep: one script is converted into the other, and the same map handles both.

Deliberately simple: a dictionary lookup and a transliteration, no AI. See
DECISIONS.md.
"""

import re

from indic_transliteration import sanscript

# Plain word -> the one word we store. Keep this small and readable.
SYNONYMS = {
    # colours
    "safed": "white", "safeed": "white", "safaid": "white", "white": "white",
    "kala": "black", "kaali": "black", "black": "black",
    "bhura": "brown", "bhoora": "brown", "brown": "brown",
    "lal": "red", "red": "red",
    "narangi": "orange", "orange": "orange",
    "pila": "yellow", "peela": "yellow", "yellow": "yellow",
    "hara": "green", "green": "green",
    "pandhra": "white", "pandhri": "white",
    "neela": "blue", "blue": "blue",
    # animals
    "billi": "cat", "billee": "cat", "bili": "cat", "kitty": "cat", "kitten": "cat", "cat": "cat",
    "manjar": "cat",
    "kutta": "dog", "kutra": "dog",
    "kutti": "dog", "kutri": "dog", "puppy": "dog", "pup": "dog", "dog": "dog",
    "khargosh": "rabbit", "rabbit": "rabbit",
    "tota": "parrot", "parrot": "parrot",
}

_WORD = re.compile(r"[a-z0-9]+")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_TRAILING_SCHWA = re.compile(r"([bcdfghjklmnpqrstvwxyz])a$")


def romanise(text: str) -> str:
    """Write Devanagari in Latin letters, so both scripts search the same words.

    ITRANS is the scheme, because it keeps the inherent "a" that English
    spelling of Hindi drops: "सफ़ेद" comes out "safeda". Two small folds bring
    that closer to what people actually type: an anusvara becomes "n"
    ("मांजर" -> "manjar"), and a word-final short "a" is dropped ("safeda" ->
    "safed"), which is the schwa deletion a Hindi speaker does when writing in
    Latin letters.

    Text that is already Latin comes back untouched, so there is one path per
    input and no second, hand-maintained Devanagari word list.
    """
    if not _DEVANAGARI.search(text):
        return text
    latin = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    latin = latin.replace("~N", "n").replace("M", "n")
    folded = " ".join(_TRAILING_SCHWA.sub(r"\1", word) for word in latin.split())
    return folded.lower()


def tokens(text: str) -> list[str]:
    """Split text into lower-case words and map known synonyms."""
    return [SYNONYMS.get(word, word) for word in _WORD.findall(romanise(text).lower())]


def normalise(text: str) -> str:
    """Return the unique, sorted, synonym-mapped words of a text.

    Sorting makes the order irrelevant: "billu white" and "white billu"
    give the same string.
    """
    return " ".join(sorted(set(tokens(text))))


def normalise_case(name: str, description: str, species: str) -> str:
    """Return derived text to store beside, not instead of, the user's original text.

    The species is included so that "cat" finds a case whose description
    only says "billu, white".
    """
    return normalise(f"{name} {description} {species}")


def query_terms(query: str) -> list[str]:
    """The search words for a user's query, after the same mapping."""
    return sorted(set(tokens(query)))
