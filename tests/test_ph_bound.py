import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect as C

ITEM = """<rss><channel><item><title>CBSA seizes 300 kg of methamphetamine in shipping container destined for the Philippines - Canada.ca</title>
<link>https://www.canada.ca/en/border-services-agency/news/2026/07/cbsa-seizes-300-kg.html</link><pubDate>Fri, 17 Jul 2026 14:00:00 GMT</pubDate>
<source url="https://www.canada.ca">Canada.ca</source></item></channel></rss>"""


class PhBoundTests(unittest.TestCase):
    def test_cbsa_case_found_when_past_months_are_searched_again(self):
        cfg = json.load(open(Path(__file__).resolve().parent.parent / "collector/config/sources.json"))
        with tempfile.TemporaryDirectory() as d:
            C.DATA = Path(d); C.log = lambda *a: None; C.time.sleep = lambda s: None
            months = [f"{y}-{m:02d}" for y in (2023, 2024, 2025, 2026) for m in range(1, 13)]
            C.save_json(C.DATA / "backfill_state.json", {"done": months})          # history already searched before
            def fetch(url, timeout=25):
                if "destined+for+the+Philippines" in url or "destined%20for%20the%20Philippines" in url or "destined%22+for" in url:
                    if "2026-07-01" in url:
                        return 200, ITEM.encode()
                return 200, b"<rss><channel></channel></rss>"
            C.fetch = fetch
            store = []
            C.backfill(cfg, store, {"USD": 1, "PHP": 0.0172}, 3, 20)
            hits = [r for r in store if "destined for the Philippines" in r["headline"]]
            self.assertEqual(len(hits), 1)
            r = hits[0]
            self.assertEqual((r["seizure_country"], r["destination"], r["qty_kg"], r["source_rep"][:1]), ("Canada", "Philippines", 300.0, "A"))
            st = json.loads((C.DATA / "backfill_state.json").read_text())
            self.assertTrue(st["extra_complete"])


if __name__ == "__main__":
    unittest.main()
