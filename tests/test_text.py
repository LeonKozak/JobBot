from core.text import contains_word, printable


def test_contains_word_only_matches_whole_words():
    assert contains_word("Thanks for applying to  Kraków Data!", "krakow data")
    assert contains_word("From: hr@acme.example", "Acme")
    assert not contains_word("Acmesoft", "Acme")


def test_printable_removes_terminal_codes():
    # \x1b starts a terminal command, e.g. "clear the screen"
    assert printable("Hi\x1b[2J\r\n Zoë") == "Hi[2J Zoë"
