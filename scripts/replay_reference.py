#!/usr/bin/env python3
"""Replay saved BSE/NSE filings through the live decision path, offline.

    python scripts/replay_reference.py filings.json out.json

filings.json is a list of {src, id, t (ISO), company, subj, text, pdf, sub, cat, raw}
as saved from the public exchange APIs. Each filing is turned into the same raw item
poll_all_sources builds, then run through prepare_items (PDF extraction) and
_compose on a clock set one minute after filing. Dry run: nothing is sent and the
production state is never opened. Output: one record per filing with the last
pipeline stage, its reason, and the composed post when queued.
"""
import json, logging, sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.disable(logging.WARNING)
from src.daemon import RealtimeDaemon, nse_item  # noqa: E402
from src.filter_engine import FilterEngine  # noqa: E402


class Recorder:
    def __init__(self):
        self.rows = []

    def record(self, stage, item, reason='', **details):
        self.rows.append((item.get('id'), stage, reason, details.get('formatted_post', '')))


def raw_item(f):
    r = f['raw']
    if f['src'] == 'BSE':
        raw_subj = r.get('NEWSSUB', '')
        subj = raw_subj.split(' - ')[-1].strip() if ' - ' in raw_subj else raw_subj
        att = r.get('ATTACHMENTNAME') or ''
        pdf = f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}" if att else None
        return {"id": f"BSE_{r['NEWSID']}", "source": "BSE", "company": r.get('SLONGNAME', ''),
                "title": subj or raw_subj, "description": f"{r.get('HEADLINE', '')} {r.get('MORE', '')}".strip(),
                "pdf_url": pdf, "raw_subject": raw_subj, "source_url": pdf, "published_at": r.get('NEWS_DT'),
                "subcat": r.get('SUBCATNAME', '') or ''}, (r.get('SLONGNAME', ''), subj, raw_subj, r.get('HEADLINE', ''))
    return nse_item(r), None


def replay(filings):
    d = RealtimeDaemon(dry_run=True)
    d._cutoff = None
    out = []
    for f in filings:
        it, pre = raw_item(f)
        rec = {"fid": it["id"], "src": f["src"], "company": it["company"], "t": f["t"]}
        if pre and FilterEngine.should_drop(" ".join(pre)):
            rec.update(stage="rejected", reason="BSE_FETCHER_PREDROP")
            out.append(rec)
            continue
        now = datetime.fromisoformat(f["t"]) + timedelta(minutes=1)
        d.clock = lambda now=now: now
        d.observer = obs = Recorder()
        try:
            for x in d.prepare_items([dict(it)], wait_pdfs=True):
                d._compose(x, now)
        except Exception as e:  # keep going; a crash is a finding
            obs.rows.append((it["id"], "crash", type(e).__name__, ""))
        last = [r for r in obs.rows if r[1] not in ("discovered", "pdf_queued", "pdf_extracted", "evaluated")] or obs.rows[-1:]
        stage, reason, post = (last[-1][1], last[-1][2], last[-1][3]) if last else ("none", "", "")
        if stage == "queued":
            post = next((p.text() for p in d.outbox.queue.values() if it["id"] in p.ids), post)
            d.outbox.queue.clear()  # one item at a time; merging is checked separately
        rec.update(stage=stage, reason=reason, post=post, trail=[r[1] + ":" + r[2] for r in obs.rows])
        out.append(rec)
    return out


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    res = replay(json.loads(Path(src).read_text()))
    Path(dst).write_text(json.dumps(res, ensure_ascii=False, indent=0))
    from collections import Counter
    print(Counter((r["stage"], r.get("reason", "")) for r in res).most_common())
