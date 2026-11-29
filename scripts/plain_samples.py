"""Before/after samples: re-render live @Pahal_investment posts with the current composer.

Reads the public preview page (https://t.me/s/pahal_investment) or a saved copy,
takes each filing post's headline and bullets as published, runs the bullets through
composer.filing_bullets, and prints the live text next to the new text.

    python scripts/plain_samples.py [saved.html ...] > docs/plain_samples.md
"""
import html
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.composer import filing_bullets  # noqa: E402
from src.plain_words import plain  # noqa: E402
from src.scheduler import Pending  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
URL = "https://t.me/s/pahal_investment"
NUMBER = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")
# Deal and earnings-call posts have their own templates and never pass through filing_bullets.
OWN_TEMPLATE = re.compile(r"– (?:BLOCK DEAL|BULK DEAL|EARNINGS CALL)", re.I)
POST = re.compile(r'data-post="([^"]+)".*?<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>.*?'
                  r'<time datetime="([^"]+)"', re.S)


def text_of(fragment):
    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def main():
    page = "".join(Path(f).read_text() for f in sys.argv[1:]) if len(sys.argv) > 1 else \
        urllib.request.urlopen(URL, timeout=20).read().decode()
    print("# Live posts re-rendered with the current composer\n")
    print(f"Source page: {URL}. Times are IST. Before is the live text, after is the same bullets "
          "run through `composer.filing_bullets` and `Pending.text`.\n")
    for post_id, body, ts in POST.findall(page):
        lines = [l.strip() for l in text_of(body).split("\n") if l.strip()]
        bullets = [l[1:].strip() for l in lines[1:] if l.startswith("•")]
        if not bullets or OWN_TEMPLATE.search(lines[0]):
            continue
        new = filing_bullets(bullets)
        after = Pending(post_id, "", "", lines[0], new, datetime.now(IST)).text() if new else "(withheld)"
        when = datetime.fromisoformat(ts).astimezone(IST).strftime("%d %b %H:%M IST")
        print(f"## [{post_id}](https://t.me/{post_id}), {when}\n")
        print("Before:\n```\n" + "\n".join(lines) + "\n```\n")
        print("After:\n```\n" + html.unescape(after) + "\n```\n")
        # A full rupee amount shown in crore counts as carried over.
        lost = NUMBER.findall(" ".join(bullets))
        lost = [n for n in lost if not ("," in n and plain(f"₹{n}") in " ".join(new))]
        for n in NUMBER.findall(" ".join(new)):
            if n in lost:
                lost.remove(n)
        if new and lost:
            print(f"Numbers not carried over (legal citations, datelines or repeated bullets): {', '.join(lost)}\n")


if __name__ == "__main__":
    main()
