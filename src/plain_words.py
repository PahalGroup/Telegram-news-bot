"""Rewrite exchange-letter wording into plain news wording.

Each rule is a (pattern, replacement) pair applied in order. The rules only
drop letter phrasing and legal citations, or swap a formal phrase for a plain
one. Figures are never changed, except that a full rupee amount of at least
one crore ("Rs. 3,73,88,00,520/-") is shown in crore ("₹373.88 crore").
"""
from __future__ import annotations

import re

# Letter openers. Applied repeatedly, since filings stack them
# ("In this connection, we further inform you that ...").
PREAMBLE = [re.compile(p, re.I) for p in (
    r"^(?:further(?:more)?|also|moreover|in this regard|in this connection|in continuation of [^,]{0,80}|"
    r"with reference to [^,]{0,80}|pursuant to [^,]{0,80}|in compliance with [^,]{0,80})\s*,\s*",
    r"^(?:we|the company)\s+(?:further\s+)?(?:would like to|wish to|hereby|are pleased to|is pleased to)\s+"
    r"(?:further\s+)?(?:inform|intimate|announce)(?:\s+(?:you|the exchanges?))?\s+that\s+",
    r"^(?:we|the company)\s+(?:further\s+)?(?:inform|intimate)(?:\s+(?:you|the exchanges?))?\s+that\s+",
    r"^(?:this is to (?:inform|intimate)(?: you)?|please (?:note|be informed)|kindly note)\s+that\s+",
    r"^kindly refer (?:to )?the (?:attached|attachment)[.,]?\s*",
)]

RULES = [(re.compile(p, re.I), r) for p, r in (
    # Wire dateline, a source tag: "New Delhi, Nov 29 (IANS) ".
    (r"^[A-Z][A-Za-z ]{2,20},\s+[A-Z][a-z]{2,8}\.?\s+\d{1,2}\s+\((?:IANS|PTI|ANI|Reuters)\)\s*", ""),
    # "I, Jasman Singh Chadha, hereby tender my resignation from the office of X" -> "Jasman Singh Chadha has resigned as X"
    (r"^I,\s*([^,]{3,60}),\s*hereby\s+tender\s+my\s+resignation\s+(?:from|as)\s+(?:the\s+)?(?:office|post|position)\s+of\s+",
     r"\1 has resigned as "),
    (r"\bhas\s+tendered\s+(?:his|her|their)\s+resignation\s+(?:from|as)\s+(?:the\s+)?(?:office|post|position)\s+of\b",
     "has resigned as"),
    (r"\bhas\s+tendered\s+(?:his|her|their)\s+resignation\b", "has resigned"),
    # "Heritage Foods Limited has intimated the resignation of Mr. X as Chief Executive Officer" -> "X has resigned as CEO"
    (r"^[A-Z][\w&.'’ -]{1,80}?\s+(?:Limited|Ltd\.?)\s+has\s+(?:intimated|informed(?:\s+the\s+exchanges?)?\s+(?:about|of))\s+"
     r"the\s+resignation\s+of\s+(?:(?:Mr|Mrs|Ms|Dr|Shri|Smt)\.?\s+)?([A-Z][^,()]{2,60}?)\s+as\s+(?:the\s+)?", r"\1 has resigned as "),
    (r"(?<=resigned as )(?:the\s+)?Chief\s+Executive\s+Officer\b", "CEO"),
    (r"(?<=resigned as )(?:the\s+)?Chief\s+Financial\s+Officer\b", "CFO"),
    (r"\btendering\s+(?:his|her|their)\s+resignation\s+from\s+the\s+(?:office|post|position)\s+of\b", "resigning as"),
    (r"\bHon[’'`]?ble\s+", ""),
    # Defined-term tags: (‘Order’), ("Company"), (“NCLT”).
    (r"\s*\(\s*[‘'\"“][^()]{1,60}[’'\"”]\s*\)", ""),
    # Amount spelled out in words after the figure.
    (r"\s*\(\s*(?:Rupees|Rs\.?|INR)\s+[A-Za-z][A-Za-z\s,-]*?\s+only\s*\)", ""),
    # Legal citations. A trailing one is dropped to the end of the sentence; one in the
    # middle only up to the word "Regulations", so the facts after it stay.
    (r",?\s+as\s+per\s+the\s+provisions\s+of\s+[^.;]*?(?=[.;]?$)", ""),
    (r",?\s+(?:in\s+terms\s+of|pursuant\s+to)\s+(?:the\s+)?(?:SEBI|Listing|Regulations?\s+\d)[^.;]{0,120}?"
     r"Regulations\b(?:,?\s*\d{4})?", ""),
    (r"\bvide\s+(its|their|his|her)\b", r"in \1"),
    (r"\bvide\b", "by"),
    (r"\bwith\s+effect\s+from\b|\bw\.e\.f\.?", "from"),
    (r"\binter[\s-]alia\b,?\s*", ""),
    (r"\bthe\s+said\b", "the"),
    (r"\b(?:Rs\.?|INR)\s?(?=\d)", "₹"),
    (r"(?<=\d)\s*/-", ""),
    (r"\bcrores\b", "crore"),
)]

# A whole-rupee amount of one crore or more in Indian grouping, not followed by a unit.
BIG_RUPEES = re.compile(r"₹(\d{1,3}(?:,\d{2})*,\d{2},\d{2},\d{3})(?:\.\d+)?(?!\s*(?:crore|cr\b|lakh|mn|million|bn|billion))",
                        re.I)
# "<lead>,.... <lead> <rest>": an exchange summary cut off, then the full text.
CUT_LEAD = re.compile(r"^(.{30,}?)[\s,;.]*\.{3,}\s*(.+)$", re.S)


def _crore(m: re.Match) -> str:
    rupees = int(m.group(1).replace(",", ""))
    return f"₹{rupees / 1e7:,.2f} crore"


def plain(point: str) -> str:
    text = re.sub(r"\s+", " ", str(point or "")).strip()
    cut = CUT_LEAD.match(text)
    if cut and cut.group(2).casefold().startswith(cut.group(1)[:30].casefold()):
        text = cut.group(2)
    before = None
    while before != text:
        before = text
        for p in PREAMBLE:
            text = p.sub("", text)
    for p, repl in RULES:
        text = p.sub(repl, text)
    text = BIG_RUPEES.sub(_crore, text)
    text = re.sub(r"\s+([,.;:)])", r"\1", text)
    text = re.sub(r",(?=[.,])", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;")
    return text[:1].upper() + text[1:]
