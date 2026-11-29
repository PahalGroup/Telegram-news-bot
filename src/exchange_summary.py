"""NSE's own plain-English summary of a filing (the voiceSummary field).

NSE writes one per announcement: the event first, then the key figures, then
compliance boilerplate. Only the boilerplate is removed here; every kept sentence
is NSE's text, so figures stay exactly as filed.
"""
import re

from src.quality import sentences

# Compliance and logistics sentences that carry no news for a reader.
BOILERPLATE = re.compile(
    r"\bRegulation\s+\d+|\bSEBI\s+(?:\(|Listing)|\bListing\s+(?:Obligations|Regulations)\b|"
    r"\btrading window\b|unpublished price sensitive|\bexigencies\b|publicly available information|"
    r"\bpromoter(?:s|\s+group)?\b.*\b(?:no|not)\b.*\binterest\b|\bno\b.*\bpromoter\b|"
    r"\b(?:has|have)\s+(?:enclosed|attached|submitted)\b|\benclos(?:ed|es|ing)\b|"
    r"\bavailable on (?:the|its) (?:company'?s? )?website\b|\bcopy of\b|"
    r"\b(?:This|The) (?:intimation|disclosure|announcement|information|filing|submission) (?:is|was|has been)\b|"
    r"\bhas (?:informed|intimated|notified) the (?:exchange|stock exchange)s?\b(?!.*\d)",
    re.I,
)
# Keep initials together: "Mr. S. R. Kumar" is one sentence.
_INITIAL = re.compile(r"\b([A-Z])\.(?=\s+[A-Z])")


def summary_points(text, limit=4):
    """The news sentences of an NSE summary, in NSE's order, boilerplate removed."""
    text = _INITIAL.sub(r"\1<i>", str(text or ""))
    out = []
    for sentence in sentences(text):
        sentence = sentence.replace("<i>", ".").strip()
        if len(sentence) < 20 or BOILERPLATE.search(sentence):
            continue
        out.append(sentence)
    return out[:limit]
