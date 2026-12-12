"""12 Dec 2026 follow-up: Truth Social endorsement leak, post text cleanup, and the PIB probe's early-morning failures."""
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from sources.flash_fetcher import classify, parse_truth
from sources.pib_fetcher import PIBFetcher
from src.composer import compose_prebuilt
from datetime import datetime, timezone

FX = Path(__file__).parent / "fixtures" / "sources"

FIRMENT = ("It is my Great Honor to endorse America First Patriot, Gabe Firment, who is running to represent the "
           "wonderful people of Louisiana's 5th Congressional District! A Highly Respected State Representative, Small "
           "Business Owner, and Civic Leader, prior to running for Congress, Gabe has dedicated his life to serving his "
           "Community. As your next Congressman, Gabe will fight tirelessly to Grow our Economy, Champion our Farmers "
           "and American Agriculture, Cut Taxes and Regulations.")
MIGUEZ = ("It is my Great Honor to endorse MAGA Warrior, Blake Miguez, who is running to represent the tremendous "
          "people of Louisiana's 6th Congressional District! A Seventh Generation Louisianian, and very popular State "
          "Senator, Blake has dedicated his life to serving his Community. As your next Congressman, Blake will work "
          "tirelessly to Champion our Amazing Farmers and Ranchers, Grow our Economy, Cut Taxes and Regulations.")


def truth_post(text):
    return {"id": "TRUTH_1", "kind": "truth",
            "_prebuilt": {"template": "FLASH", "label": "🇺🇸 TRUMP", "topic": "TRUMP", "text": text}}


class TruthSocialFilter(unittest.TestCase):
    def test_louisiana_endorsements_are_dropped(self):
        self.assertIsNone(classify(FIRMENT, "truth"))
        self.assertIsNone(classify(MIGUEZ, "truth"))

    def test_feed_endorsements_dropped_and_market_posts_kept(self):
        posts = {p["id"]: p["text"] for p in parse_truth((FX / "truth_feed_dec12.xml").read_text())}
        for pid in ("TRUTH_43935", "TRUTH_43934", "TRUTH_43917", "TRUTH_43916"):
            self.assertIsNone(classify(posts[pid], "truth"), pid)
        for pid in ("TRUTH_43931", "TRUTH_43930", "TRUTH_43919", "TRUTH_43913", "TRUTH_43848"):   # Fed posts
            self.assertEqual(classify(posts[pid], "truth"), ("TRUMP", "🇺🇸 TRUMP"), pid)
        self.assertFalse([t for t in posts.values() if classify(t, "truth") and "endorse" in t.lower()])

    def test_market_moving_trump_posts_pass(self):
        for text in (
            "The Federal Reserve Board just drove down the Stock Market 1500 points. Their Interest Rate Policy is INSANE!",
            "I am placing a 25% Tariff on all goods from China, and India will pay a big price too if they keep buying Russian Oil!",
            "We just signed a Trade Deal with India. Tariffs on Indian goods will be cut, and the Dollar and Stock Market will love it!",
            "Oil prices are too high. OPEC must pump more, or China and India will suffer. President DJT",
        ):
            self.assertEqual(classify(text, "truth"), ("TRUMP", "🇺🇸 TRUMP"), text)

    def test_paragraphs_get_spaces_and_entities_decode(self):
        posts = {p["id"]: p["text"] for p in parse_truth((FX / "truth_feed_dec12.xml").read_text())}
        self.assertIn("Congressional District! A Highly Respected State Representative", posts["TRUTH_43935"])
        self.assertIn("Congressional District! A Seventh Generation Louisianian", posts["TRUTH_43934"])
        self.assertIn("Louisiana's 5th", posts["TRUTH_43935"])
        self.assertIn("Federal Reserve Board: These Numbers", posts["TRUTH_43913"])
        self.assertFalse([t for t in posts.values() if "&#" in t or "</p>" in t])

    def test_double_escaped_entity_in_feed_decodes(self):
        xml = ("<rss><channel><item><link>https://www.trumpstruth.org/statuses/1</link>"
               "<description><![CDATA[<p>India&#x27;s tariffs &amp;#x27;unfair&amp;#x27;</p>]]></description>"
               "<pubDate>Sat, 12 Dec 2026 15:31:49 +0000</pubDate></item></channel></rss>")
        self.assertEqual(parse_truth(xml)[0]["text"], "India's tariffs 'unfair'")

    def test_apostrophe_is_not_shown_as_entity_in_post(self):
        pending, _ = compose_prebuilt(truth_post(FIRMENT), datetime(2026, 12, 12, 21, 12, tzinfo=timezone.utc))
        text = pending.text()
        self.assertIn("Louisiana's 5th Congressional District! A Highly", text)
        self.assertNotIn("&#x27;", text)
        self.assertNotIn("&#39;", text)


class PIBEmptyDay(unittest.TestCase):
    def fetch(self, page, status=200):
        session = MagicMock()
        session.get.return_value = MagicMock(status_code=status, text=page)
        return PIBFetcher(session).fetch_releases()

    def test_day_with_no_release_yet_is_empty_not_broken(self):
        page = (FX / "pib_allrel_no_release.html").read_text()
        self.assertIn("No Release Found", page)
        self.assertEqual(self.fetch(page), [])

    def test_day_with_releases_still_parses(self):
        self.assertTrue(self.fetch((FX / "pib_allrel.html").read_text()))

    def test_changed_layout_still_fails(self):
        with self.assertRaisesRegex(RuntimeError, "layout changed"):
            self.fetch("<html><body>Service unavailable</body></html>")

    def test_http_error_still_fails(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            self.fetch("", status=503)


if __name__ == "__main__":
    unittest.main()
