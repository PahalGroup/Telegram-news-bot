"""Evidence-preserving quality checks; no model calls or invented financial facts."""
import hashlib
import html
import re

PLACEHOLDER = re.compile(
    r"please (?:refer|find)|self explanatory|verified from official|"
    r"press release$|^transaction details:?$|^board .* decisions:?$|"
    r"kindly take|enclos(?:ed|ing) (?:herewith|file)|dear sir|"
    r"has informed (?:bse|the exchange)|pursuant to regulation|"
    r"reason for change.*appointment|removal.*death|"
    r"monitoring agency report|dispatched via github|investorrelations@|"
    r"\b(?:Tel|Email)\s*:|\bDeputy General Manager \(Communications\)|"
    r"^CIN:|^name of the entity awarding|^significant terms and conditions|"
    r"^whether |^time period by which|^broad consideration or size", re.I
)
ACTION = re.compile(
    r"\b(?:approved|approves|awarded|award|received|receives|secured|secures|"
    r"acquir\w*|acquis\w*|resign\w*|appoint\w*|commission\w*|invest\w*|"
    r"revenue|net profit|net loss|profit after tax|ebitda|dividend|"
    r"assumed charge|change in (?:the )?designation|re-?designat\w*|(?:took|taken) over (?:the )?charge|loan|financ\w*|capacity|contract|agreement|order|rating|"
    r"inspection|Form 483|target entity|shares? (?:will be |are |is |to be )?transfer\w*|"
    r"repo|auction|policy|tariff|tax|duty|stake|merger|buyback|capital expenditure|capex|suspend\w*|licen[cs]e)\b", re.I
)

def clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))).strip()

def fingerprint(company, text):
    # Preserve decimals, negative signs and the full claim; no daily clock or category collision.
    value = clean(company + "\n" + text).casefold()
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def substantive(text):
    value = clean(text).lstrip("•-▪►* \ufe0f")
    if not 25 <= len(value) <= 700 or PLACEHOLDER.search(value):
        return False
    if re.search(r"^(?:that |of |from |and |or |/|t &|re-)", value, re.I):
        return False
    if re.search(r"(?:\b(?:and|or|with|from|for|to|of|the|its|their|other)|[,;:/(])\s*$", value, re.I):
        return False
    return bool(ACTION.search(value))

def clean_points(points, headline="", limit=6):
    result, seen = [], {clean(headline).casefold()}
    for point in points:
        value = clean(point).lstrip("•-▪►* \ufe0f")
        key = value.casefold().rstrip(".")
        if substantive(value) and key not in seen:
            result.append(value)
            seen.add(key)
    return result if limit is None else result[:limit]

def sentences(text):
    # Protect common abbreviations and decimals before identifying sentence boundaries.
    text = clean(text)
    # Strip only a recognized introductory clause; retain the factual body verbatim.
    # Common exchange letters put the fact after a Regulation 30 preface.
    # "We wish/hereby/would like to inform you that" must be stripped too,
    # or PLACEHOLDER still sees "pursuant to regulation" and drops the sentence.
    text = re.sub(
        r"^(?:\d+\.\s*)?(?:Pursuant to|In continuation (?:of|to)|With reference to).*?"
        r"(?:this is to inform you that|it is informed that|"
        r"we wish to inform you that|we hereby inform you that|"
        r"we would like to inform you that)\s+",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"\bM/s\.", "M/s<dot>", text, flags=re.I)
    protected = re.sub(r"\b(Mr|Mrs|Ms|Dr|Shri|Smt|Rs|Ltd|Pvt|Ref|No|vs)\.", r"\1<dot>", text, flags=re.I)
    return [part.replace("<dot>", ".").strip() for part in
            re.split(r"[•▪●✓\uf0b7\uf0a7]+|(?<=[.!?])\s+(?=[A-Z])", protected) if part.strip()]


def paragraph_sentences(text):
    # PDF blocks can contain an entire letter. Blank lines separate legal headings
    # and greetings from the factual paragraph; do not flatten them together.
    return [sentence for paragraph in re.split(r"\n\s*\n", str(text or ""))
            for sentence in sentences(paragraph)]


