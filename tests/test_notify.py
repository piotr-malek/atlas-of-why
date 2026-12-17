import apprise

from atlas import notify


def test_send_puts_the_link_in_ntfy_click_and_in_the_body_elsewhere(monkeypatch):
    sent = []

    class Fake:
        def add(self, url):
            self.url = url

        def notify(self, title, body):
            sent.append((self.url, body))
            return True

    monkeypatch.setattr(apprise, "Apprise", Fake)
    monkeypatch.setenv("APPRISE_URLS", "https://hooks.slack.com/services/A/B/C")
    monkeypatch.setenv("NTFY_TOPIC", "topic")
    assert notify.send("Run failed", "Run: x", "https://github.com/issue/1")
    assert sent == [
        ("https://hooks.slack.com/services/A/B/C", "Run: x\nhttps://github.com/issue/1"),
        ("ntfys://topic?click=https://github.com/issue/1", "Run: x"),
    ]


def test_send_does_nothing_without_targets(monkeypatch):
    monkeypatch.delenv("APPRISE_URLS", raising=False)
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    assert notify.send("t", "b") is False
