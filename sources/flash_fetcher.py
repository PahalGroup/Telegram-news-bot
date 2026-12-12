"""Market-moving one-line flashes from free public feeds.

* FinancialJuice's public Telegram preview (t.me/s/financialjuice): RBI, Fed and other
  central-bank decisions as they are read out, US officials, Trump remarks, US data prints.
  On 4 Dec 2026 it had "RBI chief: MPC raises key repo rate by 50 basis points" at 10:03:31
  IST, six seconds before the reference channel.
* trumpstruth.org/feed: an RSS archive of Donald Trump's Truth Social posts.

Both are read without login or API keys. Only lines that match a strict topic rule are
kept (about 10% of FinancialJuice's ~230 lines a day); everything else is dropped here.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional

FJ_URL = "https://t.me/s/financialjuice"
TRUTH_URL = "https://trumpstruth.org/feed"

_MARKET = (r"tariff|trade|deal|china|india|fed\b|federal reserve|interest rate|rates?\b|inflation|economy|"
           r"stock|market|dollar|oil|opec|iran|russia|ukraine|ceasefire|sanction|chip|nvidia|tax|"
           r"treasury|bond|recession|jobs|g20|xi\b|putin|hormuz|israel")
_DECIDE = r"rais|hike|cut|lower|hold|keep|leave|maintain|unchanged|stance|basis points?|bps|\d+(?:\.\d+)?%"

# (topic, label shown in the post, pattern). First match wins; order matters.
RULES = [
    ("RBI", "🏦 RBI", re.compile(
        r"^(?:RBI|Reserve Bank of India|India(?:n)? central bank)(?: chief| governor| gov)?\b.*?(?:"
        r"repo|reverse repo|standing (?:deposit|facility)|marginal standing|crr\b|slr\b|stance|mpc|"
        r"gdp|cpi|inflation (?:forecast|outlook|projection|to|seen|likely)|growth (?:forecast|projected)|"
        r"liquidity|forex reserves|voted|members back|rupee|exchange rate|policy statement)"
        r"|^India(?:'s)? (?:repo|policy|benchmark) rate", re.I)),
    ("FED", "🇺🇸 FED", re.compile(
        r"^(?:The )?(?:Fed\b|FOMC|Federal Reserve|Fed Chair|Warsh|Powell|US INTEREST RATE DECISION)(?!'s (?:Barr|Bowman|Cook|Jefferson|Kugler|Musalem|Schmid|Hammack|"
        r"Logan|Kashkari|Goolsbee|Bostic|Daly|Harker|Barkin|Collins|Williams|Waller|Paulson|Miran)).*?(?:" + _DECIDE +
        r"|dot plot|projection|balance sheet|statement)", re.I)),
    ("CENTRAL_BANK", "🏛️ CENTRAL BANK", re.compile(
        r"^(?:ECB|BoJ|Bank of Japan|BoE|Bank of England|PBoC|People's Bank of China|SNB|BoC|Bank of Canada|RBA)\b"
        r"(?! (?:minutes|survey|bulletin))[^|]*?\b(?:raises|hikes|cuts|lowers|holds|keeps|leaves|maintains)\b"
        r"[^|]*?(?:rate|bps|basis points?|%)", re.I)),
    ("TRUMP", "🇺🇸 TRUMP", re.compile(r"^(?:US President |President )?(?:Donald )?Trump\b[^|]*?\b(?:" + _MARKET + r")", re.I)),
    ("US_OFFICIALS", "🇺🇸 US", re.compile(
        r"^(?:US (?:Treasury Secretary|Commerce Secretary|Secretary of State|Trade Representative|Vice President) )?"
        r"(?:Bessent|Lutnick|Greer|USTR|Rubio|Vance|White House)\b[^|]*?\b(?:" + _MARKET + r")", re.I)),
    ("INDIA_GOVT", "🇮🇳 INDIA", re.compile(
        r"^(?:India(?:n)? (?:Finance|Commerce|Trade) Minister|Sitharaman|Goyal|PM Modi|Modi)\b[^|]*?\b(?:" + _MARKET +
        r"|gst|budget|fta)", re.I)),
    ("US_DATA", "📊 US DATA", re.compile(
        r"^US (?:CPI|Core CPI|PPI|Non-?Farm Payrolls|NFP|Unemployment Rate|GDP|Core PCE|PCE|Retail Sales)\b"
        r"[^|]*?\bActual\b", re.I)),
]
# Decisions worth posting even in quiet hours (the Fed decides at 00:30 IST).
POLICY = {"RBI", "FED", "CENTRAL_BANK"}
DECISION_LINE = re.compile(r"\b(?:rate decision|raises|hikes|cuts|lowers|holds|keeps|leaves|unchanged)\b", re.I)
SPEAKER = re.compile(r"^([A-Z][^:]{1,60}?):\s+(?=\S)")


def any_hour(topic: str, text: str) -> bool:
    return topic in POLICY and bool(DECISION_LINE.search(text))


def split_speaker(text: str) -> tuple:
    """'RBI chief: MPC raises key repo rate' -> ('RBI chief', 'MPC raises key repo rate')."""
    m = SPEAKER.match(text)
    return (m.group(1).strip(), text[m.end():].strip()) if m else ("", text)
# Trump's endorsements of candidates in US elections (Congress, Senate, Governor, primaries).
US_CAMPAIGN = re.compile(
    r"\b(?:endorse[sd]?|endorsement|congressional district|running (?:to represent|for (?:congress|senate|governor|re-?election))|"
    r"state (?:representative|senator)|maga warrior|america first patriot|vote (?:for|today)|"
    r"(?:midterm|primary|runoff|general) election)\b", re.I)
NOISE = re.compile(r"\b(?:poll|survey|preview|expected to|expects?|eyes|sources? say|reportedly|futures)\b", re.I)


def clean(text: str) -> str:
    # Paragraph and line breaks become spaces: "District!</p><p>A Highly" must not turn into "District!A".
    text = re.sub(r"<br\s*/?>|</?p\b[^>]*>", " ", text or "", flags=re.I)
    text = html.unescape(html.unescape(re.sub(r"<[^>]+>", "", text)))   # twice: a feed can carry &amp;#x27;
    text = re.sub(r"\s*\|\s*FJ\s*$", "", text.strip())
    text = re.sub(r"^[^\w$]+", "", text)                        # "‼ BREAKING:", "❗"
    text = re.sub(r"^(?:BREAKING|JUST IN)\s*:\s*", "", text, flags=re.I)
    text = re.sub(r"\s*\$(?:[A-Z]{1,6}|MACRO)\b", "", text)
    return re.sub(r"\s+", " ", text).strip()


def classify(text: str, kind: str = "fj") -> Optional[tuple]:
    """(topic, label) when the line is market-moving, else None."""
    if kind == "truth":
        if US_CAMPAIGN.search(text):
            return None              # domestic US election endorsements list "Economy" and "Tax" promises
        # A long post mentions "dollars" in passing; two distinct market topics make it market news.
        topics = {m.group(0).casefold() for m in re.finditer(_MARKET, text, re.I)}
        if text.startswith("RT") or len(text) < 25 or len(topics) < 2:
            return None
        return ("TRUMP", "🇺🇸 TRUMP")
    for topic, label, pattern in RULES:
        if pattern.search(text):
            if topic in ("TRUMP", "US_OFFICIALS", "INDIA_GOVT") and NOISE.search(text):
                return None
            if topic in POLICY and not (re.search(r"\d", text) or DECISION_LINE.search(text)):
                return None          # "RBI chief: external sector signals improvement" is colour, not news
            return topic, label
    return None


def parse_telegram(page: str) -> List[Dict[str, str]]:
    out = []
    for block in page.split('class="tgme_widget_message_wrap')[1:]:
        post = re.search(r'data-post="([^"/]+)/(\d+)"', block)
        when = re.search(r'datetime="([^"]+)"', block)
        body = re.search(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', block, re.S)
        if post and when and body:
            out.append({"id": f"FJ_{post.group(2)}", "kind": "fj", "text": clean(body.group(1)),
                        "published_at": when.group(1), "link": f"https://t.me/{post.group(1)}/{post.group(2)}"})
    return out


def parse_truth(xml: str) -> List[Dict[str, str]]:
    out = []
    for item in ET.fromstring(xml.encode() if isinstance(xml, str) else xml).iter("item"):
        link = (item.findtext("link") or "").strip()
        text = clean(item.findtext("description") or item.findtext("title") or "")
        pub = item.findtext("pubDate")
        if not link or not text or not pub:
            continue
        out.append({"id": "TRUTH_" + link.rstrip("/").rsplit("/", 1)[-1], "kind": "truth", "text": text,
                    "published_at": parsedate_to_datetime(pub).isoformat(), "link": link})
    return out


class FlashFetcher:
    def __init__(self, session=None):
        self._session = session

    @property
    def session(self):
        if self._session is None:
            from curl_cffi import requests
            self._session = requests.Session(impersonate="chrome120")
        return self._session

    def fetch(self) -> List[Dict[str, str]]:
        items = []
        r = self.session.get(FJ_URL, timeout=12)
        if r.status_code != 200 or "tgme_widget_message" not in r.text:
            raise RuntimeError(f"FinancialJuice preview HTTP {r.status_code}")
        items += parse_telegram(r.text)
        try:
            t = self.session.get(TRUTH_URL, timeout=12)
            if t.status_code == 200:
                items += parse_truth(t.text)
        except Exception:
            pass           # one feed failing must not hide the other
        out = []
        for it in items:
            hit = classify(it["text"], it["kind"])
            if hit:
                it["topic"], it["label"] = hit
                out.append(it)
        return drop_contradicted(out)


MOVED = re.compile(r"\b(?:raise[sd]?|hike[sd]?|cut[s]?|lower(?:s|ed)?|reduce[sd]?|revised|increase[sd]?)\b", re.I)
HELD = re.compile(r"\b(?:stays?|unchanged|maintain(?:s|ed)?|holds?|kept|steady)\b", re.I)


def drop_contradicted(items: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """4 Dec: 11 s after 'MPC raises key repo rate by 50 basis points' the wire also printed
    'India repo rate stays at 6.00%' (a calendar template). Once a page shows a rate moving,
    a 'stays' line on the same topic is wrong, not news."""
    moved = {it["topic"] for it in items if MOVED.search(it["text"]) and not HELD.search(it["text"])}
    return [it for it in items if not (it["topic"] in moved and HELD.search(it["text"]) and not MOVED.search(it["text"]))]
