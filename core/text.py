"""Small text helpers, shared by the blocks and the evals. No AI here."""

import re
import unicodedata


def normalise(text: str) -> str:
    """Lowercase, remove accents and squeeze spaces, so " Kraków " equals "krakow"."""
    # NFKD splits a letter like "ó" into "o" plus a separate accent mark;
    # combining() is true for those marks, so we drop them.
    # Polish "ł" is its own letter, not "l" + a mark, so NFKD leaves it alone: replace it first.
    text = text.replace("ł", "l").replace("Ł", "L")
    split = unicodedata.normalize("NFKD", text)
    no_accents = "".join(char for char in split if not unicodedata.combining(char))
    # split() with no argument splits on any run of spaces/newlines; join puts one space back
    return " ".join(no_accents.lower().split())


def contains_word(text: str, word: str) -> bool:
    """True if word appears in text as a whole word (case, spaces, accents ignored).

    "CEO" is found in "Acting CEO" but not in "Ceosoft"; "Go" not in "Google".
    """
    # re.escape makes characters like "+" or "." literal, so "C++" works.
    # (?<!\w) means "no letter/digit just before", (?!\w) "none just after".
    pattern = rf"(?<!\w){re.escape(normalise(word))}(?!\w)"
    return re.search(pattern, normalise(text)) is not None


def printable(text: str) -> str:
    """Remove invisible control characters before showing text from a stranger.

    An email's subject could hold codes that move the cursor or clear the terminal, and
    so fake what I see before I type "y".
    """
    return "".join(char for char in text if char.isprintable())
