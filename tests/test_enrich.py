import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect as C

RATES = {"USD": 1, "PHP": 0.0172, "MYR": 0.22}
PAGE = """<html><head><meta property="og:description" content="Customs officers in Kedah foiled two attempts to smuggle drugs."></head>
<body><nav><p>Subscribe to our newsletter for the latest updates every morning and evening.</p></nav>
<article><h1>Kedah Customs Foils Two Drug Smuggling Attempts</h1>
<p>ALOR SETAR, Dec 1 (Bernama) -- The Royal Malaysian Customs Department seized 85.3 kilogrammes of syabu worth RM2.73 million in two separate raids last week.</p>
<p>This year the department has seized drugs worth RM150 million in total, its director said in a statement to reporters.</p>
</article></body></html>"""


class EnrichTests(unittest.TestCase):
    def rec(self, **kw):
        r = {"id": "x", "date": "2026-12-01", "scope": "World", "seizure_country": "Malaysia", "headline": "Kedah Customs Foils Two Drug Smuggling Attempts",
             "category": "Illegal drugs", "value_usd": None, "quantity": None, "url": "https://www.bernama.com/x", "method": "auto (rules)"}
        r.update(kw); return r

    def test_lead_skips_boilerplate_and_keeps_first_paragraphs(self):
        lead = C.article_lead(PAGE)
        self.assertIn("85.3 kilogrammes", lead); self.assertNotIn("newsletter", lead)

    def test_value_and_quantity_from_lead_not_annual_total(self):
        r = self.rec(); got = C.fill_from_text(r, C.article_lead(PAGE), RATES)
        self.assertEqual(sorted(got), ["quantity", "value"])
        self.assertEqual((r["value_local"], r["currency"]), (2730000.0, "MYR"))
        self.assertAlmostEqual(r["qty_kg"], 85.3)

    def test_existing_value_is_not_overwritten(self):
        r = self.rec(value_usd=1.0, value_local=1.0, currency="USD"); C.fill_from_text(r, C.article_lead(PAGE), RATES)
        self.assertEqual(r["value_local"], 1.0)

    def test_enrich_resolves_google_links_and_marks_done(self):
        C.log = lambda *a: None; C.time.sleep = lambda s: None
        C.resolve_gnews = lambda urls: {u: "https://www.bernama.com/x" for u in urls}
        C.http_get = lambda url, **k: PAGE
        a = self.rec(url="https://news.google.com/rss/articles/CBMiABC123?oc=5")
        b = self.rec(id="y", value_usd=5.0, quantity=3, url="https://e.com/y")      # nothing missing: skipped
        st = C.enrich([a, b], RATES, 1)
        self.assertEqual((st["value"], st["quantity"], st["opened"], st["quotes"]), (1, 1, 2, 2))   # b opened only for its quote
        self.assertTrue(a["enriched"].startswith("2:"))
        self.assertIn("seized 85.3 kilogrammes of syabu", a["key_quote"]); self.assertLessEqual(len(a["key_quote"].strip("…").split()), 14)
        self.assertEqual(C.enrich([a], RATES, 1)["opened"], 0)                       # not opened again

    def test_batchexecute_reply_parsing(self):
        reply = ')]}\'\n\n[["wrb.fr","Fbv4je","[\\"garturlres\\",\\"https://www.nst.com.my/news/crime/2026/12/1\\",1]",null,null,null,"generic"]]'
        self.assertEqual(C.parse_batch(reply), ["https://www.nst.com.my/news/crime/2026/12/1"])


if __name__ == "__main__":
    unittest.main()
