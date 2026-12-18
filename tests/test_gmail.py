from base64 import urlsafe_b64encode
from datetime import date, datetime

import pytest
from google.auth.exceptions import RefreshError

from blocks.email_tracker import gmail


class FakeGmail:
    """Stands in for Google's connection: gmail.users().messages().list(...).execute()."""

    def __init__(self, pages=None, messages=None):
        self.pages = pages or {}  # {page token: answer}
        self.saved_messages = messages or {}  # {message ID: message}
        self.queries = []

    def users(self):
        return self

    def messages(self):
        return self

    def list(self, userId, q, maxResults, pageToken):
        self.queries.append(q)
        self.answer = self.pages[pageToken]
        return self

    def get(self, userId, id, **options):
        self.answer = self.saved_messages[id]
        return self

    def execute(self, num_retries):
        assert num_retries > 0  # without retries, Google's limit per minute stops the run
        return self.answer


def part(mime_type, text="", filename="", parts=()):
    """One made-up part of an email, in Gmail's format."""
    data = urlsafe_b64encode(text.encode("utf-8")).decode("ascii")
    return {
        "mimeType": mime_type, "filename": filename, "body": {"data": data},
        "parts": list(parts),
    }


def read(payload):
    """Read one made-up email with this content."""
    payload.setdefault("headers", [])
    received = int(datetime(2026, 12, 18, 12).timestamp() * 1000)
    message = {"internalDate": str(received), "payload": payload}
    return gmail.read_email(FakeGmail(messages={"id1": message}), "id1")


def test_only_the_read_only_permission_is_asked_for():
    assert gmail.SCOPES == ["https://www.googleapis.com/auth/gmail.readonly"]


def test_search_reads_every_page():
    fake = FakeGmail(pages={
        None: {"messages": [{"id": "a"}, {"id": "b"}], "nextPageToken": "page2"},
        "page2": {"messages": [{"id": "c"}]},
    })

    assert gmail.search(fake, date(2026, 8, 1)) == ["a", "b", "c"]
    assert fake.queries == ["after:2026/08/01 -from:me"] * 2


def test_search_with_no_results():
    assert gmail.search(FakeGmail(pages={None: {}}), date(2026, 8, 1)) == []


def test_read_email_fills_every_field():
    payload = part("text/plain", "Dziękujemy, Sam")
    payload["headers"] = [
        {"name": "From", "value": "Acme <hr@acme.example>"},
        {"name": "SUBJECT", "value": "Your application"},
    ]

    assert read(payload) == gmail.Email(
        id="id1", sender="Acme <hr@acme.example>", subject="Your application",
        received=date(2026, 12, 18), body="Dziękujemy, Sam",
    )


def test_plain_text_is_preferred_and_attachments_are_ignored():
    text = part("multipart/alternative", parts=[
        part("text/plain", "The plain text"), part("text/html", "<p>The HTML</p>"),
    ])
    attachment = part("text/plain", "From the attachment", filename="notes.txt")

    assert read(part("multipart/mixed", parts=[text, attachment])).body == "The plain text"


@pytest.mark.parametrize("plain", ["", "  \n "])
def test_html_is_used_when_there_is_no_plain_text(plain):
    payload = part("multipart/alternative", parts=[
        part("text/plain", plain), part("text/html", "<p>Only <b>HTML</b></p>"),
    ])

    assert read(payload).body == "Only HTML"


def test_email_without_text_or_headers_gives_empty_fields():
    email = read({"mimeType": "text/plain", "body": {}})

    assert (email.sender, email.subject, email.body) == ("", "", "")


def test_long_links_are_removed():
    body = "Book a slot: https://acme.example/a?b=c <http://acme.example/x> Thanks"

    assert read(part("text/plain", body)).body == "Book a slot:  <> Thanks"


def test_read_sender():
    message = {"payload": {"headers": [{"name": "From", "value": "Acme <hr@acme.example>"}]}}
    fake = FakeGmail(messages={"a": message, "b": {"payload": {}}})

    assert gmail.read_sender(fake, "a") == "Acme <hr@acme.example>"
    assert gmail.read_sender(fake, "b") == ""


@pytest.mark.parametrize(
    "sender", ["Acme, Inc. <HR@Acme.example>", '"Acme" <hr@acme.example>', "hr@acme.example"]
)
def test_address_of(sender):
    assert gmail.address_of(sender) == "hr@acme.example"


def test_html_to_text():
    html = """<html><head><title>T</title><style>p {color: red}</style></head><body>
    <p>Hi&nbsp;Sam,</p><div>We <b>regret</b> to
    say no.<br>Tom &amp; Ana</div><script>bad()</script></body></html>Bye"""

    assert gmail.html_to_text(html) == "Hi Sam,\nWe regret to\nsay no.\nTom & Ana\nBye"


class FakeLogin:
    def __init__(self, name, valid=True, refresh_error=None):
        self.name, self.valid, self.refresh_error = name, valid, refresh_error

    def refresh(self, request):
        if self.refresh_error:
            raise self.refresh_error
        self.name += " refreshed"

    def to_json(self):
        return self.name


def connect_with(monkeypatch, tmp_path, saved=None):
    """Run connect() without Google. Returns (what token.json holds, browser logins).

    saved is the login in token.json, an error raised while reading it, or None (no file).
    """
    token_path = tmp_path / "token.json"
    browser_logins = []

    def fake_load(path, scopes):
        if isinstance(saved, Exception):
            raise saved
        return saved

    class FakeFlow:
        def run_local_server(self, port, timeout_seconds, authorization_prompt_message):
            assert authorization_prompt_message is None  # it would print the app's ID
            browser_logins.append(1)
            return FakeLogin("new")

    if saved is not None:
        token_path.write_text("old", encoding="utf-8")
    monkeypatch.setattr(gmail.Credentials, "from_authorized_user_file", fake_load)
    monkeypatch.setattr(
        gmail.InstalledAppFlow, "from_client_secrets_file", lambda path, scopes: FakeFlow()
    )
    monkeypatch.setattr(gmail, "build", lambda *args, **options: "connection")

    assert gmail.connect(tmp_path / "credentials.json", token_path) == "connection"
    return token_path.read_text(encoding="utf-8"), len(browser_logins)


def test_first_login_uses_the_browser_and_is_saved(monkeypatch, tmp_path):
    assert connect_with(monkeypatch, tmp_path) == ("new", 1)


def test_a_valid_login_is_reused(monkeypatch, tmp_path):
    assert connect_with(monkeypatch, tmp_path, FakeLogin("saved")) == ("saved", 0)


def test_an_old_login_is_refreshed_without_the_browser(monkeypatch, tmp_path):
    saved = FakeLogin("saved", valid=False)

    assert connect_with(monkeypatch, tmp_path, saved) == ("saved refreshed", 0)


@pytest.mark.parametrize(
    "saved",
    [
        FakeLogin("saved", valid=False, refresh_error=RefreshError("expired")),
        ValueError("damaged file"),
    ],
)
def test_expired_or_damaged_login_asks_again(monkeypatch, tmp_path, saved):
    assert connect_with(monkeypatch, tmp_path, saved) == ("new", 1)
