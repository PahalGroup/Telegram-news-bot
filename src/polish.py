"""Last touch before a post goes out: a category emoji on the header, key figures in bold."""
import re

FIGURE = re.compile(r"(?<![\w<])((?:₹|\$|USD\s?|INR\s?)?-?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|bps|basis points?|crore|[Cc]r\b|lakh|million|billion|bn\b|mn\b))?"
                    r"(?:\s?[-–]\s?\d[\d,]*(?:\.\d+)?%?)?)")


def bold_figures(escaped: str) -> str:
    """Bold the figures a reader scans for ('50 basis points', '6.00%', '₹1,407 crore')."""
    return FIGURE.sub(lambda m: f"<b>{m.group(1)}</b>" if re.search(r"%|bps|basis|crore|[Cc]r\b|lakh|million|billion|bn|mn|₹|\$|USD|INR", m.group(1)) else m.group(1), escaped)


# First match wins; the event label is the part of the header after " – ".
EMOJI = [
    (r"EARNINGS CALL|CONCALL|INVESTOR MEET|ANALYST", "🎙️"),
    (r"RESULTS|EARNINGS", "📊"),
    (r"BLOCK DEAL|BULK DEAL", "🔁"),
    (r"TAX DEMAND|PENALTY|LITIGATION|REGULATORY|DEFAULT|FRAUD|SUSPEN|INSOLVENCY|SEARCH|RAID", "⚠️"),
    (r"ORDER|AGREEMENT|MOU|CONTRACT|LOA\b", "📝"),
    (r"DIVIDEND|BONUS|SPLIT|BUYBACK|CORPORATE ACTION|RECORD DATE", "💰"),
    (r"MANAGEMENT|RESIGN|APPOINT|CEO|CFO|DIRECTOR|KMP", "👤"),
    (r"RATING", "⭐"),
    (r"ACQUI|MERGER|AMALGAMATION|STAKE|INVESTMENT|JOINT VENTURE|SUBSIDIARY", "🤝"),
    (r"IPO|LISTING", "🚀"),
    (r"CAPACITY|PLANT|EXPANSION|COMMISSION|LAUNCH", "🏭"),
    (r"PREFERENTIAL|QIP|FUND ?RAIS|RIGHTS|NCD|WARRANT", "💵"),
    (r"PRICE UPDATE|CRUDE|GOLD|SILVER|COMMODIT", "💹"),
]
_EMOJI = [(re.compile(rx), e) for rx, e in EMOJI]
SOURCE_EMOJI = {"RBI": "🏦", "PIB": "🏛️", "SEBI": "🏛️"}


def header_emoji(header: str) -> str:
    """'<b>Lupin Ltd – ORDER WIN</b>' -> '📝 <b>Lupin Ltd – ORDER WIN</b>'. A header that
    already opens with a symbol (flashes, deals, scheduled posts) is left alone."""
    m = re.match(r"<b>([^<]*)</b>$", header)
    if not m or not m.group(1)[:1].isalnum():
        return header
    left, _, label = m.group(1).partition(" – ")
    if left in SOURCE_EMOJI:
        return f"{SOURCE_EMOJI[left]} {header}"
    if not label:
        return f"📰 {header}"
    for rx, e in _EMOJI:
        if rx.search(label):
            return f"{e} {header}"
    return f"📢 {header}"


def polish(header: str, bullets) -> str:
    """The text a post is sent with."""
    body = [b if "<b>" in b else bold_figures(b) for b in bullets]
    return "\n".join([header_emoji(header)] + [f"• {b}" for b in body])
