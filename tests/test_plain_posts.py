"""Posts carry the news only: no source link, plain words, same numbers.

Fixtures are bullets from posts that went live on @Pahal_investment on 18 to 28 Nov 2026.
"""
import re
import unittest
from datetime import datetime

from src import composer, editorial
from src.concall_summary import format_concall
from src.formatter import Formatter
from src.plain_words import plain
from src.scheduler import IST

NOW = datetime(2026, 11, 28, 17, 30, tzinfo=IST)
ITEM = {"id": "BSE_1", "company": "Landsmill Green Ltd", "source": "BSE",
        "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/abc.pdf",
        "pdf_url": "https://nsearchives.nseindia.in/corporate/abc.pdf"}
NO_SOURCE = re.compile(r"https?://|href=|\bsource\b|\bfiling\b\s*$|bseindia|nseindia", re.I)


class NoSourceLineTests(unittest.TestCase):
    def assertNoSource(self, text):
        self.assertTrue(text)
        self.assertIsNone(NO_SOURCE.search(text), text)

    def test_filing_post_has_no_source_link(self):
        p, why = composer.compose_filing(
            ITEM, {"summary_points": ["Northern Railway has awarded an order of Rs. 2.79 crores for 57 sets."]},
            editorial.Event("ORDER WIN", "t"), NOW, NOW)
        self.assertEqual(why, "OK")
        self.assertNoSource(p.text())

    def test_prebuilt_posts_have_no_source_link(self):
        cases = [
            {"template": "MACRO", "label": "RBI", "title": "Repo rate held at 6.5%",
             "bullets": ["The Monetary Policy Committee kept the repo rate at 6.5% on 5 December 2026."]},
            {"template": "C", "points": ["Revenue grew 12% YoY to ₹534 crore in Q2 FY27",
                                         "EBITDA margin at 15.9% in Q2 FY27"]},
            {"template": "RAW", "event": "LISTING", "text": "<b>Example Ltd – LISTING</b>\n• Lists on 1 Dec 2026"},
        ]
        for pre in cases:
            with self.subTest(template=pre["template"]):
                p, why = composer.compose_prebuilt(dict(ITEM, _prebuilt=pre), NOW, NOW)
                self.assertEqual(why, "OK")
                self.assertNoSource(p.text())

    def test_template_helpers_take_no_link(self):
        self.assertNoSource(editorial.format_event("Example", "ORDER WIN", ["Order worth ₹10 crore"]))
        self.assertNoSource(editorial.format_macro("PIB", "GST collections", ["GST collections at ₹1.9 lakh crore"]))
        self.assertNoSource(format_concall("Example", ["Revenue grew 12% YoY"]))

    def test_formatter_post_has_no_source_link(self):
        post = Formatter.format_post({"category": "ORDER_WIN", "headline": "Example Ltd – ORDER WIN",
                                      "summary_points": ["Order worth ₹10 crore from NHAI on 3 Nov 2026"]}, ITEM)
        self.assertNoSource(post)


class PlainWordsTests(unittest.TestCase):
    def test_letter_preamble_and_legal_titles_are_dropped(self):
        self.assertEqual(
            plain("In this regard, we would like to inform you that the Hon'ble National Company Law Tribunal, "
                  "Chandigarh Bench (‘Hon’ble NCLT’) vide its order dated November 27, 2026 (‘Order’), "
                  "has approved the Scheme."),
            "The National Company Law Tribunal, Chandigarh Bench in its order dated November 27, 2026, "
            "has approved the Scheme.")
        self.assertEqual(
            plain("In this connection, we further inform you that the Company has received an appellate order "
                  "dated November 27, 2026."),
            "The Company has received an appellate order dated November 27, 2026.")

    def test_first_person_resignation_reads_as_news(self):
        self.assertEqual(
            plain("I, Jasman Singh Chadha, hereby tender my resignation from the office of Whole-time Director, "
                  "and as a Director, of Landsmill Green Limited (formerly known as Excel Realty N Infra Limited),."),
            "Jasman Singh Chadha has resigned as Whole-time Director, and as a Director, of Landsmill Green Limited "
            "(formerly known as Excel Realty N Infra Limited).")
        self.assertEqual(
            plain("Mr. Easwara Narayanan, Chief Operating Officer, has tendered his resignation with effect from "
                  "the close of business hours on 30th November 2026, due to personal reasons"),
            "Mr. Easwara Narayanan, Chief Operating Officer, has resigned from the close of business hours on "
            "30th November 2026, due to personal reasons")

    def test_rupee_amounts_read_short_and_keep_their_value(self):
        self.assertEqual(
            plain("buyback of 85,59,525 Equity Shares for a consideration amounting to Rs. 3,73,88,00,520/- "
                  "(Rupees Three Hundred Seventy-Three Crore Eighty-Eight Lakhs Five Hundred and Twenty only) "
                  "falls under the ambit of Related Party Transaction as per the provisions of Section 2(76) "
                  "of the Companies Act, 2013 and Regulation 2(1)(zc) and 23 of SEBI Listing Regulations."),
            "Buyback of 85,59,525 Equity Shares for a consideration amounting to ₹373.88 crore "
            "falls under the ambit of Related Party Transaction.")
        self.assertEqual(plain("Mr. X, COO, in terms of the SEBI Listing Regulations has resigned on 30th November 2026"),
                         "Mr. X, COO has resigned on 30th November 2026")
        self.assertEqual(plain("Turnover for FY26: Rs 5.90 crores"), "Turnover for FY26: ₹5.90 crore")
        self.assertEqual(plain("Order of INR 25 crore"), "Order of ₹25 crore")
        self.assertEqual(plain("an addition of Rs.25,89,48,981/- made vide order dated 30.03.2024"),
                         "An addition of ₹25.89 crore made by order dated 30.03.2024")
        # Lakh-sized rupee amounts and share counts stay as written.
        self.assertEqual(plain("Fee of Rs. 4,50,000 paid for 8,000 shares"), "Fee of ₹4,50,000 paid for 8,000 shares")

    def test_news_wire_tag_and_headline_are_plain(self):
        self.assertEqual(plain("New Delhi, Nov 29 (IANS) A 50 bps rate hike call now looks certain."),
                         "A 50 bps rate hike call now looks certain.")
        p, _ = composer.compose_filing({"id": "N1", "source": "NEWS", "source_url": "https://example.com/a"},
                                       {"headline": "Blackstone sells 1.55% stake in IGI for Rs 280 crore",
                                        "summary_points": ["New Delhi, Nov 27 (PTI) It sold 67.16 lakh shares at Rs 417 each."]},
                                       editorial.Event("UPDATE", "macro"), NOW, NOW)
        self.assertEqual(p.text(), "📰 <b>Blackstone sells 1.55% stake in IGI for ₹280 crore</b>\n"
                                   "• It sold <b>67.16 lakh</b> shares at <b>₹417</b> each.")

    def test_cut_off_lead_repeated_in_full_is_kept_once(self):
        lead = "The Company has entered into a Share Purchase Agreement on 22nd October, 2026 with Piyush Karnawat"
        self.assertEqual(plain(lead + " for sale of its stake in DAPL,.... " + lead + " for sale of its entire stake."),
                         lead + " for sale of its entire stake.")

    def test_numbers_survive_every_rewrite(self):
        live = ["Resignation Mr. Easwara Narayanan, Chief Operating Officer and a member of SMP of the Company in "
                "terms of the SEBI Listing Regulations has tendered his resignation with effect from the close of "
                "business hours on 30th November 2026, due to personal reasons",
                "Acquisition of 80.87% equity shares of Autopay Payment solutions Limited",
                "Northern Railway has awarded an order of Rs. 2.79 crores for 57 sets in accordance with RDSO Drg.",
                "HSBC maintains a Buy rating on Kalyan Jewellers, setting a target price of ₹830—28% above its close."]
        for line in live:
            with self.subTest(line=line):
                nums = lambda s: re.findall(r"\d[\d,]*(?:\.\d+)?", s)
                self.assertEqual(nums(plain(line)), nums(line))

    def test_filing_bullets_use_plain_words(self):
        out = composer.filing_bullets(["The Company has received a resignation letter dated 28/11/2026 from "
                                       "Mr. Sachin Manseta, tendering his resignation from the position of "
                                       "Independent Director of the Company."])
        self.assertEqual(out, ["The Company has received a resignation letter dated 28/11/2026 from "
                               "Mr. Sachin Manseta, resigning as Independent Director of the Company."])


if __name__ == "__main__":
    unittest.main()
