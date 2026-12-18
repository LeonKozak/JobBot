from blocks.email_tracker import gmail, senders


def test_top_senders_counts_by_address(monkeypatch, capsys):
    inbox = {
        "1": "Acme <hr@acme.example>",
        "2": "JobRadar <alerts@jobradar.example>",
        "3": "JobRadar Alerts <Alerts@jobradar.example>",
    }
    monkeypatch.setattr(gmail, "connect", lambda: "connection")
    monkeypatch.setattr(gmail, "search", lambda connection, since: list(inbox))
    monkeypatch.setattr(gmail, "read_sender", lambda connection, id: inbox[id])

    senders.top_senders()

    assert capsys.readouterr().out.splitlines()[1:] == [
        "   2  JobRadar <alerts@jobradar.example>",
        "   1  Acme <hr@acme.example>",
    ]
