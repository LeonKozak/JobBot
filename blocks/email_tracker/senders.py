"""Block 3: list who emails me most, to find job-alert senders for core/config.py."""

from collections import Counter
from datetime import date, timedelta

from blocks.email_tracker import gmail
from core.text import printable

DAYS = 30
HOW_MANY = 30


def top_senders() -> None:
    """Print my most frequent senders. Nothing is saved, and no email text is read."""
    connection = gmail.connect()
    ids = gmail.search(connection, date.today() - timedelta(days=DAYS))
    print(f"Reading the senders of {len(ids)} emails (this can take a few minutes)...")

    counts = Counter()  # {address: how many emails}
    names = {}  # {address: the sender as written, e.g. "Acme Jobs <jobs@acme.example>"}
    for message_id in ids:
        sender = gmail.read_sender(connection, message_id)
        address = gmail.address_of(sender)
        counts[address] += 1
        names.setdefault(address, sender)  # keeps the first (newest) name
    for address, count in counts.most_common(HOW_MANY):
        # :>4 pads the number to 4 characters, so the lines are aligned
        print(f"{count:>4}  {printable(names[address])}")
