"""Block 3: log in to Gmail (read-only) and read emails.

Never print or log the two login files or what's inside them.
"""

import re
from base64 import urlsafe_b64decode
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from pydantic import BaseModel

from core import config

# The only permission we ask for. With it, Google itself refuses to send, change or
# delete anything, whatever this program does.
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
# Google allows only so many requests per minute. When it says "too many", its library
# waits and tries again by itself: up to 1 s, then 2 s, 4 s, ... 128 s.
RETRIES = 8
LOGIN_TIMEOUT_SECONDS = 300  # stop waiting if I don't finish logging in


class Email(BaseModel):
    """The parts of one email the tracker needs."""

    id: str  # Gmail's message ID
    sender: str
    subject: str
    received: date
    body: str


def connect(
    credentials_path: Path = config.GMAIL_CREDENTIALS_FILE,
    token_path: Path = config.GMAIL_TOKEN_FILE,
):
    """Return a connection to Gmail, logging in through the browser only if needed."""
    login = _saved_login(token_path)
    if login is None:
        # Opens Google's own login page. My password goes to Google, never to JobBot.
        flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
        # port=0 means "any free port"; Google sends the answer back to this laptop
        print("Log in to Google in the browser window that opens...")
        login = flow.run_local_server(
            port=0,
            timeout_seconds=LOGIN_TIMEOUT_SECONDS,
            # Google's own message would print a link with the app's ID from
            # credentials.json in it
            authorization_prompt_message=None,
        )
    token_path.write_text(login.to_json(), encoding="utf-8")
    # cache_discovery=False turns off an old cache that only prints warnings
    return build("gmail", "v1", credentials=login, cache_discovery=False)


def _saved_login(token_path: Path) -> Credentials | None:
    """Return the saved login if it still works, or None if I must log in again."""
    if not token_path.exists():
        return None
    try:
        login = Credentials.from_authorized_user_file(token_path, SCOPES)
        if not login.valid:
            # The access part lasts about an hour; this asks Google for a new one
            login.refresh(Request())
    except (ValueError, RefreshError):
        # ValueError: the file is damaged. RefreshError: the login expired (after
        # 7 days while the Google app is in "Testing") or I revoked it.
        return None
    return login


def search(gmail, since: date) -> list[str]:
    """Return the IDs of all emails I received since this date, newest first.

    The search is broad on purpose: matching by company or job title comes later.
    Gmail leaves out spam and trash by itself.
    """
    query = f"after:{since:%Y/%m/%d} -from:me"
    ids = []
    page = None
    while True:
        # Gmail gives the results in pages; pageToken asks for the next one
        answer = (
            gmail.users()
            .messages()
            .list(userId="me", q=query, maxResults=500, pageToken=page)
            .execute(num_retries=RETRIES)
        )
        ids += [message["id"] for message in answer.get("messages", [])]
        page = answer.get("nextPageToken")
        if page is None:
            return ids


def read_email(gmail, message_id: str) -> Email:
    """Download one email. This doesn't mark it as read."""
    request = gmail.users().messages().get(userId="me", id=message_id)
    message = request.execute(num_retries=RETRIES)
    payload = message["payload"]
    # Header names can be written "Subject" or "SUBJECT", so compare in lowercase
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    return Email(
        id=message_id,
        sender=headers.get("from", ""),
        subject=headers.get("subject", ""),
        # Gmail gives the time in milliseconds since 1970; Python wants seconds
        received=datetime.fromtimestamp(int(message["internalDate"]) / 1000).date(),
        body=_body_text(payload),
    )


def read_sender(gmail, message_id: str) -> str:
    """Download only the "From" line of one email, not its text."""
    request = gmail.users().messages().get(
        userId="me", id=message_id, format="metadata", metadataHeaders=["From"]
    )
    headers = request.execute(num_retries=RETRIES)["payload"].get("headers", [])
    return headers[0]["value"] if headers else ""


def address_of(sender: str) -> str:
    """'Acme Jobs <Jobs@acme.example>' -> 'jobs@acme.example'"""
    # The address is inside the last <...>; some senders have only an address, without <>.
    # (Python's own parseaddr() fails on names with a comma, like "Acme, Inc. <...>".)
    found = re.search(r"<([^<>]+)>\s*$", sender)
    return (found.group(1) if found else sender).strip().lower()


def _body_text(payload: dict) -> str:
    """Return the email's plain text; if it only has HTML, the text inside the HTML.

    Web links are removed: they can be very long and would use up the space the AI gets.
    """
    plain = _find_text(payload, "text/plain").strip()
    text = plain or html_to_text(_find_text(payload, "text/html"))
    # [^\s>]+ means "everything up to a space or >", so <https://...> works too
    return re.sub(r"https?://[^\s>]+", "", text).strip()


def _find_text(part: dict, mime_type: str) -> str:
    """Collect the text of this type from a part and the parts inside it.

    An email is often a tree: one part holds the plain text, another the same text as
    HTML, others hold attachments. This function calls itself for each inner part.
    """
    if part.get("filename"):
        return ""  # an attachment, not the email's own text
    text = ""
    if part.get("mimeType") == mime_type:
        data = part.get("body", {}).get("data", "")
        # Gmail sends text as base64 (letters and digits only). Characters that can't
        # be read are replaced with a placeholder instead of stopping the program.
        text = urlsafe_b64decode(data).decode("utf-8", errors="replace")
    return text + "".join(_find_text(inner, mime_type) for inner in part.get("parts", []))


class _TextCollector(HTMLParser):
    """Python's HTML reader calls these methods for each piece; we keep only the text."""

    HIDDEN = ("style", "script", "title")  # their content is not text for the reader
    NEW_LINE = ("p", "br", "div", "tr", "td", "li", "h1", "h2", "h3")

    def __init__(self):
        super().__init__()
        self.pieces = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden = True
        if tag in self.NEW_LINE:
            self.pieces.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN:
            self.hidden = False
        if tag in self.NEW_LINE:
            self.pieces.append("\n")  # so text after </p> isn't glued to the last word

    def handle_data(self, data):
        if not self.hidden:
            self.pieces.append(data)


def html_to_text(html: str) -> str:
    """Return the text of an HTML email, without tags, extra spaces or empty lines."""
    collector = _TextCollector()
    collector.feed(html)
    collector.close()  # also hands over any text left at the very end
    lines = [" ".join(line.split()) for line in "".join(collector.pieces).split("\n")]
    return "\n".join(line for line in lines if line)
