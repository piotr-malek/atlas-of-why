import json
from pathlib import Path

from PIL import Image

SITE = Path(__file__).parents[1] / "site"
MIN_WIDTH = 1000  # cards are about 340 px wide on a 2x screen, and the viewer shows them full size


def test_notice_photos_are_sharp_enough_for_the_cards():
    photos = json.loads((SITE / "src" / "photos.json").read_text())
    small = []
    for slug, entry in photos.items():
        for photo in entry.get("notice", {}).values():
            with Image.open(SITE / "public" / photo["src"]) as image:
                if image.width < MIN_WIDTH:
                    small.append((slug, photo["src"], image.width))
    assert small == []
