import io, json, os, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect as C


class SummaryTests(unittest.TestCase):
    def test_fact_summary(self):
        r = {"date": "2026-07-17", "scope": "World", "seizure_country": "Canada", "agencies": ["Customs / border agency"],
             "detail": "Methamphetamine", "category": "Illegal drugs", "quantity": 299.7, "unit": "kg",
             "origin": "", "destination": "Philippines", "conveyance": "Sea container"}
        s = C.fact_summary(r)
        self.assertEqual(s, "Customs seized 299.7 kg of methamphetamine in Canada (reported 17 Jul 2026). "
                            "Route: unknown origin → Philippines. Conveyance: Sea container.")

    def test_philippine_value_and_the(self):
        r = {"date": "2026-12-14", "scope": "Philippines", "seizure_country": "Philippines", "agencies": ["BOC"], "detail": "",
             "category": "Illegal drugs", "value_local": 7.6e9, "currency": "PHP", "value_usd": 130720000, "location": "Port of Manila"}
        self.assertIn("worth PHP 7.6 billion (about US$130.7 million) in Port of Manila, the Philippines", C.fact_summary(r))

    def test_ai_summary_used_when_key_set(self):
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        sent = {}
        def fake_urlopen(req, timeout=40):
            sent["body"] = json.loads(req.data)
            return Resp(json.dumps({"content": [{"text": "Customs officers in Halifax found 299.7 kg of meth hidden under a crate of solar panels bound for the Philippines."}]}).encode())
        orig = C.urllib.request.urlopen
        C.urllib.request.urlopen = fake_urlopen
        os.environ["ANTHROPIC_API_KEY"] = "test"
        try:
            r = {"headline": "CBSA seizes 300 kg of methamphetamine", "date": "2026-07-17"}
            r["ai_summary"] = C.ai_summary(r, "On January 9, 2026, officers ...")
            C.set_summary(r)
        finally:
            C.urllib.request.urlopen = orig
            del os.environ["ANTHROPIC_API_KEY"]
        self.assertTrue(r["summary"].startswith("Customs officers in Halifax"))
        self.assertEqual(r["summary_source"], "Claude (article text)")
        self.assertIn("own words", sent["body"]["messages"][0]["content"])

    def test_no_key_no_ai(self):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.assertEqual(C.ai_summary({"headline": "x"}, "text"), "")


if __name__ == "__main__":
    unittest.main()
