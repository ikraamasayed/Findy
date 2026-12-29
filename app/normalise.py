"""Turn what people type into one searchable form.

Example: "White Billu", "safed billi" and "billu white cat" all become
words that the search can match, because common Hindi/Marathi colour and
animal words are mapped to plain English and the word order is ignored.

Deliberately simple: a dictionary lookup, no AI. See DECISIONS.md.
"""

import re

# Plain word -> the one word we store. Keep this small and readable.
SYNONYMS = {
    # colours
    "safed": "white", "safaid": "white", "white": "white",
    "kala": "black", "kali": "black", "black": "black",
    "bhura": "brown", "bhoora": "brown", "brown": "brown",
    "lal": "red", "red": "red",
    "narangi": "orange", "orange": "orange",
    "pila": "yellow", "peela": "yellow", "yellow": "yellow",
    "hara": "green", "hari": "green", "green": "green",
    "neela": "blue", "blue": "blue",
    # animals
    "billi": "cat", "bili": "cat", "kitty": "cat", "kitten": "cat", "cat": "cat",
    "kutta": "dog", "kutti": "dog", "puppy": "dog", "pup": "dog", "dog": "dog",
    "khargosh": "rabbit", "rabbit": "rabbit",
    "tota": "parrot", "parrot": "parrot",
}

_WORD = re.compile(r"[a-z0-9\u0900-\u0963\u0966-\u097f]+")


def tokens(text: str) -> list[str]:
    """Split text into lower-case words and map known synonyms."""
    return [SYNONYMS.get(word, word) for word in _WORD.findall(text.lower())]


def normalise(text: str) -> str:
    """Return the unique, sorted, synonym-mapped words of a text.

    Sorting makes the order irrelevant: "billu white" and "white billu"
    give the same string.
    """
    return " ".join(sorted(set(tokens(text))))


def normalise_case(name: str, description: str, species: str) -> str:
    """The value stored in case.description_normalised.

    The species is included so that "cat" finds a case whose description
    only says "billu, white".
    """
    return normalise(f"{name} {description} {species}")


def query_terms(query: str) -> list[str]:
    """The search words for a user's query, after the same mapping."""
    return sorted(set(tokens(query)))
