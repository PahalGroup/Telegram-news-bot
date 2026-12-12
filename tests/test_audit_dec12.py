"""Regressions from the 30 Nov - 12 Dec 2026 channel audit against the reference channel."""
import json
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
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
        self.assertTrue(text.startswith("🔁 <b>Meesho Ltd – BLOCK DEAL</b>"))
        self.assertIn("Svf Ii Meerkat De Llc sold <b>7.35 crore</b> shares at <b>₹256.00</b> | Value <b>₹1,881.60 Cr</b>", text)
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


FX = Path(__file__).parent / "fixtures" / "sources"


class FlashLines(unittest.TestCase):
    """Real FinancialJuice lines from 4 Dec (RBI) and 10 Dec 2026 (Fed, CPI, Trump)."""

    def topic(self, line):
        from sources.flash_fetcher import classify, clean
        hit = classify(clean(line))
        return hit[0] if hit else None

    def test_rbi_decision_and_projections_are_kept(self):
        for line in ("RBI chief: MPC raises key repo rate by 50 basis points|FJ",
                     "India repo rate stays at 6.00%, RBI chief says|FJ",
                     "RBI chief: FY27 real GDP expansion projected at 7.5% (prior 7.1%)|FJ"):
            self.assertEqual(self.topic(line), "RBI", line)

    def test_rbi_colour_lines_are_dropped(self):
        self.assertIsNone(self.topic("RBI chief: external sector signals improvement|FJ"))

    def test_fed_decision_survives_breaking_prefix(self):
        self.assertEqual(self.topic("‼ BREAKING: US INTEREST RATE DECISION ACTUAL 4.25% (FORECAST 4.25%, PREVIOUS 4%)"), "FED")
        self.assertEqual(self.topic("❗Federal Reserve raises key overnight interest rate 25 basis points to 4.00-4.25% range"), "FED")

    def test_fed_regional_speakers_and_analysts_are_dropped(self):
        self.assertIsNone(self.topic("Fed's Waller: rates may need to rise 25 bps more|FJ"))
        self.assertIsNone(self.topic("JPMorgan's Michele: it's hard to see rate cut or stay flat.|FJ"))

    def test_trump_market_lines_only(self):
        self.assertEqual(self.topic("Trump: Rate should be lower, inflation was better than expected|FJ"), "TRUMP")
        self.assertIsNone(self.topic("Trump signs executive order to try minors as adults for violent crimes|FJ"))

    def test_us_cpi_print(self):
        self.assertEqual(self.topic("❗ US CPI YOY ACTUAL 3.7% (FORECAST 3.7%, PREVIOUS -)"), "US_DATA")

    def test_only_policy_decisions_go_out_in_quiet_hours(self):
        from sources.flash_fetcher import any_hour
        self.assertTrue(any_hour("FED", "Federal Reserve raises key overnight interest rate 25 basis points"))
        self.assertFalse(any_hour("FED", "Fed median projection for longer-run funds rate rises to 3.4%"))
        self.assertFalse(any_hour("TRUMP", "Trump: The Fed hurt the country by raising rates"))

    def test_preview_page_and_truth_feed_parse(self):
        from sources.flash_fetcher import parse_telegram, parse_truth, classify
        msgs = parse_telegram((FX / "fj_preview.html").read_text())
        self.assertEqual(len(msgs), 8)
        self.assertTrue(all(m["id"].startswith("FJ_") and m["published_at"].endswith("+00:00") for m in msgs))
        posts = parse_truth((FX / "truth_feed.xml").read_text())
        kept = [p["text"][:30] for p in posts if classify(p["text"], "truth")]
        self.assertIn("THE FED IS KILLING THE MARKET!", kept)
        self.assertFalse(any(k.startswith("I am strongly in favor") for k in kept))   # daylight-saving post
        self.assertFalse(any(k.startswith("RT") for k in kept))

    def test_rbi_flash_post_reads_clean(self):
        item = {"id": "FJ_1", "kind": "fj", "_prebuilt": {"template": "FLASH", "label": "🏦 RBI", "topic": "RBI",
                "text": "RBI chief: MPC raises key repo rate by 50 basis points", "any_hour": True}}
        pending, why = compose_prebuilt(item, datetime(2026, 12, 4, 10, 3, 40, tzinfo=IST))
        self.assertEqual(pending.text(), "<b>🏦 RBI – RBI chief</b>\n• MPC raises key repo rate by <b>50 basis points</b>")
        self.assertTrue(pending.any_hour)


class QuietHours(unittest.TestCase):
    def test_policy_decision_jumps_the_quiet_hours_queue(self):
        from src.scheduler import Outbox, Pending
        box = Outbox()
        night = datetime(2026, 12, 10, 0, 31, tzinfo=IST)
        box.put(Pending("a", "X", "ORDER WIN", "<b>X Ltd – ORDER WIN</b>", ["Order worth ₹100 crore"], night, night))
        fed = Pending("b", "🇺🇸 FED", "FLASH|FED|", "<b>🇺🇸 FED</b>", ["Federal Reserve raises rates"], night, night)
        fed.any_hour = True
        box.put(fed)
        self.assertEqual(box.due(night).key, "b")
        self.assertIsNone(box.due(night.replace(minute=40)))

    def test_decision_merged_into_a_queued_outlook_line_still_goes_out(self):
        # 10 Dec 00:31:32 an outlook line (not a decision) was queued; at 00:32:05 the rate
        # decision folded into it and waited for 07:00.
        from src.scheduler import Outbox, Pending
        box = Outbox()
        night = datetime(2026, 12, 10, 0, 31, 32, tzinfo=IST)
        box.put(Pending("a", "🇺🇸 FED", "FLASH|FED|", "<b>🇺🇸 FED</b>", ["Fed sees 2.5% GDP growth in 2027"], night, night))
        fed = Pending("b", "🇺🇸 FED", "FLASH|FED|", "<b>🇺🇸 FED</b>", ["Federal Reserve raises rate 25 bps"], night, night)
        fed.any_hour = True
        box.put(fed)
        sent = box.due(night.replace(second=40))
        self.assertIsNotNone(sent)
        self.assertIn("Federal Reserve raises rate 25 bps", sent.bullets)


class MarketClose(unittest.TestCase):
    """Real NSE allIndices / gainers / losers of 11 Dec 2026 (Sensex from Yahoo)."""

    def data(self):
        return json.loads((FX / "nse_close_11dec.json").read_text())

    def test_recap_lists_indices_movers_sectors_and_breadth(self):
        from src.market_close import build_close
        text = build_close(self.data(), datetime(2026, 12, 11, 15, 40, tzinfo=IST))
        self.assertTrue(text.startswith("<b>🔔 MARKET CLOSE – 11 Dec 2026</b>"))
        for fact in ("🟢 <b>Nifty 50:</b> 25,921.80 (+202.35 | <b>+0.79%</b>)", "<b>Sensex:</b> 84,605.19",
                     "<b>Bank Nifty:</b> 64,552.90", "<b>India VIX:</b> 14.85", "TMPV +3.35%", "DRREDDY −3.47%",
                     "Auto +1.64% led", "IT −0.88% lagged", "34 up · 16 down"):
            self.assertIn(fact, text)

    def test_another_days_close_is_not_posted(self):
        from src.market_close import build_close
        self.assertIsNone(build_close(self.data(), datetime(2026, 12, 14, 15, 40, tzinfo=IST)))

    def test_slot_is_weekdays_at_1540_only(self):
        from src import morning_pack
        self.assertIn("market_close", morning_pack.due_slots(datetime(2026, 12, 11, 15, 41, tzinfo=IST), {}))
        self.assertNotIn("market_close", morning_pack.due_slots(datetime(2026, 12, 12, 15, 41, tzinfo=IST), {}))
        self.assertNotIn("market_close", morning_pack.due_slots(datetime(2026, 12, 11, 15, 56, tzinfo=IST), {}))

    def test_posts_once_per_day_across_cycles(self):
        from unittest.mock import patch
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = RealtimeDaemon.__new__(RealtimeDaemon)
        d.state = StateStore(str(Path(tmp.name) / "w.db"), str(Path(tmp.name) / "s.json"))
        d.morning_done = d.state.morning_done
        d.dry_run = True
        d.dry_posts = []
        now = datetime(2026, 12, 11, 15, 41, tzinfo=IST)
        with patch("src.market_close.fetch_close", return_value=self.data()):
            d.check_morning_pack(now)
            d.check_morning_pack(now.replace(minute=45))
        self.assertEqual(len(d.dry_posts), 1)
        self.assertIn("MARKET CLOSE", d.dry_posts[0]["text"])


class RbiStaleBackend(unittest.TestCase):
    """12 Dec 2026: one RBI host served an RSS that ended on 23 Nov, the other was current."""

    @staticmethod
    def rss(title, prid, when):
        return (f"<rss><channel><item><title>{title}</title><description>{title}</description>"
                f"<pubDate>{when}</pubDate><link>https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid={prid}"
                f"</link></item></channel></rss>").encode()

    def fetch(self, by_host):
        from unittest.mock import patch
        from sources.rbi_fetcher import RBIFetcher

        def urlopen(req, **kw):
            body = by_host[req.full_url.split("/")[2]]
            if isinstance(body, Exception):
                raise body
            resp = MagicMock()
            resp.__enter__.return_value.read.return_value = body
            return resp
        with patch("sources.rbi_fetcher.urllib.request.urlopen", side_effect=urlopen), \
             patch("sources.rbi_fetcher.fresh_rss_date", return_value=True):
            return [i["title"] for i in RBIFetcher().fetch_press_releases()]

    def test_current_host_wins_over_stale_host(self):
        stale = self.rss("Old D-SIB list", 64025, "Mon, 23 Nov 2026 16:30:00")
        fresh = self.rss("Monetary Policy Statement 2026-27", 64116, "Fri, 04 Dec 2026 10:00:00")
        for stale_host, fresh_host in (("rbi.org.in", "www.rbi.org.in"), ("www.rbi.org.in", "rbi.org.in")):
            with self.subTest(stale=stale_host):
                self.assertIn("Monetary Policy Statement 2026-27", self.fetch({stale_host: stale, fresh_host: fresh}))

    def test_one_host_failing_is_not_an_outage(self):
        fresh = self.rss("Monetary Policy Statement 2026-27", 64116, "Fri, 04 Dec 2026 10:00:00")
        for down, up in (("rbi.org.in", "www.rbi.org.in"), ("www.rbi.org.in", "rbi.org.in")):
            with self.subTest(down=down):
                self.assertEqual(self.fetch({down: TimeoutError("slow"), up: fresh}), ["Monetary Policy Statement 2026-27"])


class FiiDiiPost(unittest.TestCase):
    def test_11_dec_flows_read_plainly(self):
        from src.formatter import Formatter
        self.assertEqual(Formatter.format_fii_dii("11-DEC-2026", Decimal("-444.45"), Decimal("1272.32")),
                         "📊 <b>FII / DII ACTIVITY – 11 DEC 2026</b>\n\n"
                         "🟢 <b>DII Net Buy:</b> ₹1,272.32 Cr\n"
                         "🔴 <b>FII/FPI Net Sell:</b> ₹444.45 Cr\n"
                         "🟢 <b>Total Net Buy:</b> ₹827.87 Cr\n\n"
                         "💡 DIIs bought more than FIIs sold: net inflow of <b>₹827.87 Cr</b>.\n"
                         "<i>NSE provisional data, cash market</i>")

    def test_meaning_line_follows_the_signs(self):
        from src.formatter import Formatter
        last = lambda f, d: Formatter.format_fii_dii("X", Decimal(f), Decimal(d)).splitlines()[-2]
        self.assertIn("DIIs bought less than FIIs sold: net outflow of <b>₹1,500.00 Cr</b>", last("-2000", "500"))
        self.assertIn("FIIs bought more than DIIs sold", last("900", "-100"))
        self.assertIn("Both FIIs and DIIs sold: net outflow", last("-1", "-2"))


class Polish(unittest.TestCase):
    def test_header_gets_a_category_emoji_once(self):
        from src.polish import header_emoji
        cases = {"<b>Lupin Ltd – ORDER WIN</b>": "📝", "<b>Infosys Ltd – Q3 FY27 RESULTS</b>": "📊",
                 "<b>Lupin Ltd – EARNINGS CALL</b>": "🎙️", "<b>Ujaas Energy Ltd – TAX DEMAND</b>": "⚠️",
                 "<b>Travel Food Services Ltd – MANAGEMENT CHANGE</b>": "👤", "<b>RBI – Monetary Policy Statement</b>": "🏦",
                 "<b>Govt cuts windfall tax</b>": "📰", "<b>Tata Steel Ltd – UPDATE</b>": "📢"}
        for hdr, emoji in cases.items():
            self.assertEqual(header_emoji(hdr), f"{emoji} {hdr}")
        flash = "<b>🏦 RBI – RBI chief</b>"
        self.assertEqual(header_emoji(flash), flash)

    def test_figures_bold_once(self):
        from src.polish import polish
        self.assertEqual(polish("<b>X Ltd – ORDER WIN</b>", ["Order worth ₹1,407 crore from NHAI", "Up <b>5%</b>"]),
                         "📝 <b>X Ltd – ORDER WIN</b>\n• Order worth <b>₹1,407 crore</b> from NHAI\n• Up <b>5%</b>")


class FlashContradiction(unittest.TestCase):
    def test_stays_line_after_a_hike_is_dropped(self):
        from sources.flash_fetcher import classify, drop_contradicted
        lines = ["RBI chief: MPC raises key repo rate by 50 basis points", "India repo rate stays at 6.00%, RBI chief says",
                 "RBI chief: standing deposit facility rate raised to 5.75%", "RBI chief: standing deposit facility rate stays at 5.75%",
                 "RBI chief: Marginal standing facility rate at 6.25%"]
        items = []
        for t in lines:
            topic, label = classify(t, "fj")
            items.append({"text": t, "topic": topic, "label": label})
        kept = [i["text"] for i in drop_contradicted(items)]
        self.assertEqual(kept, [lines[0], lines[2], lines[4]])

    def test_a_real_hold_is_kept(self):
        from sources.flash_fetcher import classify, drop_contradicted
        t = "India repo rate stays at 6.00%, RBI chief says"
        topic, label = classify(t, "fj")
        self.assertEqual(len(drop_contradicted([{"text": t, "topic": topic, "label": label}])), 1)
