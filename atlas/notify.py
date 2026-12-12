import os


def targets() -> list[str]:
    urls = [u for u in os.environ.get("APPRISE_URLS", "").split() if u]
    if topic := os.environ.get("NTFY_TOPIC"):
        urls.append(f"ntfys://{topic}")
    return urls


def send(title: str, body: str, click: str | None = None) -> bool:
    urls = targets()
    if not urls:
        return False
    import apprise

    sender = apprise.Apprise()
    for url in urls:
        sender.add(f"{url}{'&' if '?' in url else '?'}click={click}" if click and url.startswith("ntfy") else url)
    return bool(sender.notify(title=title, body=body))
