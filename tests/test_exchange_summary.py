"""NSE filings are judged on NSE's own summary and event name, not the bare
"has informed the Exchange" line. Rows are real public NSE announcements from 28 Nov 2026."""
import json
import unittest
from datetime import datetime
from pathlib import Path

from scripts.replay_reference import replay
from src.daemon import nse_item

ROWS = json.loads((Path(__file__).parent / "fixtures" / "nse_summary_rows.json").read_text())


def filing(row):
    t = datetime.strptime(row["an_dt"], "%d-%b-%Y %H:%M:%S").isoformat()
    return {"src": "NSE", "id": "", "t": t + "+05:30", "raw": row}


def post_for(symbol):
    row = next(r for r in ROWS if r["symbol"] == symbol)
    return replay([filing(row)])[0]


class NseSummaryItems(unittest.TestCase):
    def test_summary_becomes_description_without_boilerplate(self):
        row = next(r for r in ROWS if r["symbol"] == "E2E")
        item = nse_item(row)
        self.assertEqual(item["subcat"], "Bagging/Receiving of orders/contracts")
        self.assertIn("USD 14.63 million", item["description"])
        self.assertNotIn("Regulation 30", item["description"])
        self.assertNotIn("promoter", item["description"].lower())


class NseSummaryPosts(unittest.TestCase):
    def assertPosted(self, symbol, *facts):
        result = post_for(symbol)
        self.assertEqual(result["stage"], "queued", result.get("reason"))
        for fact in facts:
            self.assertIn(fact, result["post"])
        self.assertNotIn("Source", result["post"])
        return result["post"]

    def test_order_value_in_a_later_sentence_still_counts(self):
        self.assertPosted("E2E", "ORDER WIN", "USD 14.63 million", "₹136 crore")

    def test_licence_suspension_is_the_news(self):
        self.assertPosted("DRREDDY", "suspends the manufacturing license", "two days")

    def test_refinery_capex_is_posted(self):
        self.assertPosted("BPCL", "₹1,26,656 crore", "Ramayapatnam")

    def test_ceo_resignation(self):
        self.assertPosted("HERITGFOOD", "MANAGEMENT CHANGE", "resigned as CEO")

    def test_order_win_amount(self):
        self.assertPosted("KEC", "ORDER WIN", "₹1,407 crore")

    def test_procedural_filings_stay_out(self):
        for desc in ("Copy of Newspaper Publication", "Shareholders meeting",
                     "Analysts/Institutional Investor Meet/Con. Call Updates"):
            row = next(r for r in ROWS if r["desc"] == desc)
            self.assertNotEqual(replay([filing(row)])[0]["stage"], "queued", desc)


if __name__ == "__main__":
    unittest.main()
