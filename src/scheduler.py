"""When posts may go out: active window, freshness, pacing and same-company merge."""
import time as _time
from collections import OrderedDict
from dataclasses import dataclass, field
import re
from datetime import datetime, time, timedelta, timezone
from typing import Callable, List, Optional

IST = timezone(timedelta(hours=5, minutes=30))
ACTIVE_START = time(7, 0)
ACTIVE_END = time(23, 30)
MAX_AGE = timedelta(minutes=30)
MAX_AGE_SLOW = timedelta(hours=3)        # results and concall transcripts
SLOW_EVENTS = {"RESULTS", "EARNINGS CALL"}
MIN_GAP_SECONDS = 20
MERGE_WINDOW = timedelta(minutes=30)


def ist(dt: datetime) -> datetime:
    return (dt if dt.tzinfo else dt.replace(tzinfo=IST)).astimezone(IST)


def _bnorm(text) -> str:
    """Bullet identity across exchanges: BSE and NSE copies of one filing differ in quotes,
    spacing, escaping and truncation."""
    import html as _h
    return re.sub(r"[^a-z0-9.\-]+", " ", _h.unescape(str(text)).casefold()).strip()


def _known(bullet, sent_norms) -> bool:
    n = _bnorm(bullet)
    return any(n == s or (min(len(n), len(s)) >= 40 and (n in s or s in n)) for s in sent_norms)


def in_active_window(now: datetime) -> bool:
    t = ist(now).time()
    return ACTIVE_START <= t < ACTIVE_END


def fresh_enough(published: Optional[datetime], discovered: datetime, event_label: str) -> bool:
    if published is None:
        return False
    limit = MAX_AGE_SLOW if event_label in SLOW_EVENTS else MAX_AGE
    return ist(discovered) - ist(published) <= limit


@dataclass
class Pending:
    key: str
    company: str
    event: str
    header: str
    bullets: List[str]
    discovered: datetime
    published: Optional[datetime] = None
    ids: List[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)       # delivery bookkeeping per source item
    any_hour: bool = False                         # a central-bank decision may go out in quiet hours

    def text(self):
        from src.polish import polish
        return polish(self.header, self.bullets)


class Outbox:
    """FIFO queue that releases at most one post every MIN_GAP_SECONDS.

    A filing from a company that already has a queued post of the same event
    type, or that had one sent within MERGE_WINDOW, is folded into it (queued)
    or dropped when it adds no new bullet (sent). Different event types post
    separately.
    """

    def __init__(self, min_gap=MIN_GAP_SECONDS, max_bullets=6):
        self.min_gap = min_gap
        self.max_bullets = max_bullets
        self.queue: "OrderedDict[str, Pending]" = OrderedDict()
        self.recent = {}               # (company, event) -> (sent_at, bullets)
        self.last_sent = None

    @staticmethod
    def merge_key(company, event):
        return f"{company.casefold().strip()}|{event}"

    def put(self, p: Pending) -> str:
        k = self.merge_key(p.company, p.event)
        p.ids = p.ids or [p.key]
        if k in self.queue:
            q = self.queue[k]
            for b in p.bullets:
                if b.casefold() not in {x.casefold() for x in q.bullets} and len(q.bullets) < self.max_bullets:
                    q.bullets.append(b)
            q.ids.extend(p.ids)
            q.meta.update(p.meta)
            q.any_hour = q.any_hour or p.any_hour     # a decision folded into a queued outlook line still goes out at night
            return "MERGED_QUEUED"
        sent = self.recent.get(k)
        if sent and p.discovered - sent[0] <= MERGE_WINDOW:
            new = [b for b in p.bullets if not _known(b, sent[1])]
            if not new:
                return "MERGED_ALREADY_SENT"
            # Same event within the window: only the new facts, once.
            p.bullets = new
        self.queue[k] = p
        return "QUEUED"

    def has(self, item_id) -> bool:
        return any(item_id in p.ids for p in self.queue.values())

    def due(self, now: datetime) -> Optional[Pending]:
        """Pop the oldest post if pacing and the active window allow it."""
        if not self.queue:
            return None
        if self.last_sent and (now - self.last_sent).total_seconds() < self.min_gap:
            return None
        if in_active_window(now):
            k, p = next(iter(self.queue.items()))
        else:
            k, p = next(((k, p) for k, p in self.queue.items() if p.any_hour), (None, None))
            if p is None:
                return None
        del self.queue[k]
        self.last_sent = now
        self.recent[k] = (now, {_bnorm(b) for b in p.bullets})
        return p

    def drop_overnight(self, now: datetime) -> List[Pending]:
        """At the end of the active window stale queued items are discarded."""
        if in_active_window(now):
            return []
        stale = [p for p in self.queue.values() if not fresh_enough(p.published, now, p.event)]
        for p in stale:
            self.queue.pop(self.merge_key(p.company, p.event), None)
        return stale


def parse_time(value) -> Optional[datetime]:
    """Best-effort parse of the timestamps the sources emit; naive values are IST."""
    from email.utils import parsedate_to_datetime
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip()
        dt = None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d %b %Y %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                try:
                    dt = datetime.strptime(s, fmt)
                    break
                except ValueError:
                    pass
            if dt is None:
                try:
                    dt = parsedate_to_datetime(s)
                except (TypeError, ValueError):
                    return None
    return dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)
