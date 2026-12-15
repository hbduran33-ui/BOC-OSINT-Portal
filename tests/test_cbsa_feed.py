import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect as C

FEED = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>CBSA</title>
<entry><title>CBSA seizes 300 kg of methamphetamine in shipping container destined for the Philippines</title>
<link href="https://www.canada.ca/en/border-services-agency/news/2026/07/cbsa-seizes-300-kg.html"/><updated>2026-07-17T10:00:00-04:00</updated>
<summary>CBSA officers in Halifax seized 299.7 kg of methamphetamine during an export examination.</summary></entry>
<entry><title>CBSA delivers more results for Canada's Border Plan in 2026</title><link href="https://www.canada.ca/y"/>
<updated>2026-12-07T10:00:00-05:00</updated><summary>Overview.</summary></entry></feed>"""


class CbsaFeedTests(unittest.TestCase):
    def test_official_canada_feed_reads_older_releases(self):
        cfg = json.load(open(Path(__file__).resolve().parent.parent / "collector/config/sources.json"))
        src = [s for s in cfg["sources"] if s["domain"] == "canada.ca"]
        cfg = dict(cfg, sources=src, topic_queries=[], ph_origin_queries=[], ph_bound_queries=[], world_queries=[],
                   core_world_queries=[], languages={}, gnews_editions=[])
        C.fetch = lambda url, timeout=25: (200, FEED) if "canadaborderservices" in url else (200, b"<rss><channel></channel></rss>")
        C.time.sleep = lambda s: None; C.log = lambda *a: None
        with tempfile.TemporaryDirectory() as d:
            C.DATA = Path(d)
            cands, _, _, _ = C.collect(cfg)
        recs = C.build_records(cands, {"USD": 1, "PHP": 0.0172, "CAD": 0.73})
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual((r["date"], r["seizure_country"], r["destination"], r["qty_kg"], r["source_rep"][:1]), ("2026-07-17", "Canada", "Philippines", 300.0, "A"))


if __name__ == "__main__":
    unittest.main()
