"""Regressions from the 30 Nov - 12 Dec 2026 channel audit against the reference channel."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from src import editorial
from src.composer import compose_prebuilt
from src.daemon import RealtimeDaemon
from src.scheduler import IST
from src.state_store import StateStore
from sources.nse_fetcher import group_deals, large_deals
from datetime import datetime

NOW = datetime(2026, 12, 2, 18, 20, tzinfo=IST)


def meesho_rows():
    """Meesho block deals of 2 Dec 2026, as NSE lists them: one row per counterparty."""
    legs = [("Svf Ii Meerkat De Llc", "SELL", 73500000), ("Motilal Oswal Mutual Fund", "BUY", 15625000),
            ("Government Of Singapore", "BUY", 13129297), ("Sbi Mutual Fund", "BUY", 9765625),
            ("Hdfc Mutual Fund", "BUY", 7812500), ("Nomura India Investment Fund", "BUY", 5859375),
            ("Goldman Sachs Funds", "BUY", 3906250)]
    return [{"symbol": "MEESHO", "name": "Meesho Limited", "clientName": c, "buySell": s, "qty": str(q),
             "watp": "256", "date": "02-Dec-2026"} for c, s, q in legs]


class DealsArePostedOncePerStock(unittest.TestCase):
    def test_counterparties_of_one_stock_make_one_post(self):
        groups = group_deals(large_deals({"BLOCK_DEALS_DATA": meesho_rows()}))
        self.assertEqual(len(groups), 1)
        pending, why = compose_prebuilt({"id": "DEAL_BLOCK DEAL_MEESHO_02-Dec-2026", "company": "Meesho Limited",
                                         "_prebuilt": {"template": "E", "deals": groups[0]}}, NOW)
        self.assertEqual(why, "OK")
        text = pending.text()
        self.assertTrue(text.startswith("<b>Meesho Ltd – BLOCK DEAL</b>"))
        self.assertIn("Svf Ii Meerkat De Llc sold 7.35 crore shares at ₹256.00 | Value ₹1,881.60 Cr", text)
        self.assertIn("2 more deals worth", text)
        self.assertEqual(text.count("•"), 7)

    def test_block_and_bulk_of_one_stock_stay_separate_stories(self):
        rows = meesho_rows()[:2]
        bulk = [dict(r, qty=str(int(r["qty"]) + 5)) for r in rows]
        groups = group_deals(large_deals({"BLOCK_DEALS_DATA": rows, "BULK_DEALS_DATA": bulk}))
        self.assertEqual(sorted(g[0]["kind"] for g in groups), ["BLOCK DEAL", "BULK DEAL"])

    def test_daemon_gives_the_group_one_id_per_day(self):
        d = RealtimeDaemon.__new__(RealtimeDaemon)
        d.clock = lambda: NOW
        d.total_errors = 0
        fut = MagicMock()
        fut.result.return_value = large_deals({"BLOCK_DEALS_DATA": meesho_rows()})
        items = d._map_new_sources({"deals": fut}, {"deals"})
        self.assertEqual([i["id"] for i in items], ["DEAL_BLOCK DEAL_MEESHO_02-Dec-2026"])


class SameHeadlineIsOneStory(unittest.TestCase):
    """Lupin's Sitagliptin launch went out five times on 30 Nov: the wire re-published the
    story with a new price tick appended each time."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = self.daemon = RealtimeDaemon.__new__(RealtimeDaemon)
        self.now = datetime(2026, 11, 30, 8, 41, tzinfo=IST)
        d.clock = lambda: self.now
        d.state = StateStore(str(Path(tmp.name) / "w.db"), str(Path(tmp.name) / "s.json"))
        d.dry_run = False
        d.cycle_count = d.total_dispatched = d.total_errors = 0
        d.dispatcher = MagicMock()
        d.dispatcher.send_message.return_value = 123
        d.filter_engine = MagicMock()
        d.filter_engine.normalize_entity_name.return_value = ""
        d.filter_engine.evaluate_stage_1.return_value = (True, "", {"company": "", "category": "GENERAL_WIRE"})
        self.evaluation = {"publish": True, "materiality_score": 90, "category": "GENERAL_WIRE",
                           "headline": "Lupin launches Sitagliptin tablets in US after USFDA approval",
                           "summary_points": ["Sitagliptin tablets had estimated annual sales of $2,328.8 million in the US."]}
        d.filter_engine.evaluate_stage_2.return_value = self.evaluation
        d.check_fii_dii_routine = MagicMock()
        d.check_morning_pack = MagicMock()
        d.poll_all_sources = MagicMock()

    def cycle(self, n, tick):
        self.evaluation["summary_points"] = [self.evaluation["summary_points"][0] + f" Lupin was quoting at ₹{tick}."]
        self.daemon.poll_all_sources.return_value = [{
            "id": f"LIVE_{n}", "source": "LIVEBLOG", "title": self.evaluation["headline"],
            "description": f"Following approval from the US FDA, the company has launched Sitagliptin tablets. Lupin was quoting at ₹{tick}.",
            "source_url": f"https://example.com/{n}"}]
        return self.daemon.process_cycle()

    def test_price_tick_update_is_not_a_new_post(self):
        self.assertEqual(self.cycle(1, "2,081"), 1)
        for n, (hhmm, tick) in enumerate([((9, 19), "2,090"), ((10, 21), "2,081"), ((12, 25), "2,060")], 2):
            self.now = self.now.replace(hour=hhmm[0], minute=hhmm[1])     # the real repeat times on 30 Nov
            self.assertEqual(self.cycle(n, tick), 0)
        self.daemon.dispatcher.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
