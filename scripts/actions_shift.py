"""One GitHub Actions shift of the market wire.

Each run is a 50-minute chunk that chains the next one, around the clock. Inside
07:00–23:30 IST a chunk posts; outside it the chunk only idles, and the last idle
chunk ends at 07:00 IST, so the morning start does not depend on GitHub cron. State lives in data/ and
state/, which the workflow restores from and saves to the Actions cache, so a later
shift never reposts what an earlier one sent. Quiet hours are enforced here (no shift
starts outside the window) and in the daemon outbox.

    python scripts/actions_shift.py --dry-run
"""
import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

IST = timezone(timedelta(hours=5, minutes=30))
SLOTS = (7, 13, 19)          # shift starts, IST
WINDOW_END = (23, 30)        # last post time, IST
MAX_SHIFT = 50 * 60          # short chunks: save state, chain the next, survive runner drops


def in_posting_window(now: datetime) -> bool:
    """True from 07:00 IST inclusive to 23:30 IST exclusive."""
    now = now.astimezone(IST)
    start = now.replace(hour=SLOTS[0], minute=0, second=0, microsecond=0)
    close = now.replace(hour=WINDOW_END[0], minute=WINDOW_END[1], second=0, microsecond=0)
    return start <= now < close


def shift_seconds(now: datetime) -> int:
    """Seconds this chunk should run, or 0 outside 07:00–23:30 IST.

    Chunks are capped at MAX_SHIFT and may cross the 13:00/19:00 cron slots.
    The previous handoff (stop 2 minutes before those slots) left a dead zone
    where chain_shift and a new job both saw 0 seconds and posting stopped.
    """
    now = now.astimezone(IST)
    if not in_posting_window(now):
        return 0
    close = now.replace(hour=WINDOW_END[0], minute=WINDOW_END[1], second=0, microsecond=0)
    return max(0, min(int((close - now).total_seconds()), MAX_SHIFT))


def idle_seconds(now: datetime) -> int:
    """Seconds an out-of-window chunk waits before chaining, or 0 inside the window.

    The chain idles overnight in chunks of at most MAX_SHIFT, and the last chunk
    ends at 07:00 IST, so the morning shift needs no cron. GitHub cron on this
    repo fires 6-10 hours late.
    """
    now = now.astimezone(IST)
    if in_posting_window(now):
        return 0
    opens = now.replace(hour=SLOTS[0], minute=0, second=0, microsecond=0)
    if opens <= now:
        opens += timedelta(days=1)
    return min(int((opens - now).total_seconds()), MAX_SHIFT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-minutes", type=int, default=0, help="cap this shift (manual test runs)")
    a = ap.parse_args()
    secs = shift_seconds(datetime.now(IST))
    if a.max_minutes:
        secs = min(secs, a.max_minutes * 60)
    if secs <= 0:
        idle = 0 if a.max_minutes else idle_seconds(datetime.now(IST))
        logging.info("Outside 07:00–23:30 IST; idling %s s before chaining.", idle)
        time.sleep(idle)
        return
    _log_bot_role()
    from src.daemon import RealtimeDaemon
    logging.info("Shift of %s s, poll %s s, dry_run=%s", secs, os.getenv("POLL_INTERVAL", "15"), a.dry_run)
    RealtimeDaemon(dry_run=a.dry_run, shift_seconds=secs).run_daemon()


def _log_bot_role():
    """Log whether the bot can post, without printing the token or request URLs."""
    import json, urllib.parse, urllib.request
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or ""
    chat = os.environ.get("TELEGRAM_CHANNEL_ID") or ""
    if not token or not chat:
        logging.warning("Telegram secrets are not set; live posts will fail")
        return
    try:
        def api(method, **params):
            body = urllib.parse.urlencode(params).encode() if params else None
            req = urllib.request.Request(
                "https://api.telegram.org/bot%s/%s" % (token, method), data=body, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.load(resp)
        me = api("getMe")["result"]
        status = api("getChatMember", chat_id=chat, user_id=me["id"])["result"]["status"]
        logging.info("Bot @%s channel role: %s", me.get("username"), status)
        if status not in ("administrator", "creator"):
            logging.error("Bot is not a channel admin; posts will be rejected")
    except Exception as exc:
        # Never log the exception body: urllib errors can include the request URL.
        logging.error("Could not verify bot channel role (%s)", type(exc).__name__)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
