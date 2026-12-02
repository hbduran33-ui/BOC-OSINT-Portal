"""Same case reported from different angles must become one record; different seizures must stay separate."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect as C  # noqa: E402
import extract as X  # noqa: E402

RATES = {k: v for k, v in json.load(open(ROOT / "collector/config/sources.json"))["usd_rates"].items() if not k.startswith("_")}


def rec(i, date, headline, ph=True, country="Philippines"):
    r = X.extract(headline, "", ph, country, RATES)
    r.update(id=f"t{i}", date=date, year=int(date[:4]), month=date[:7], headline=headline, source_name=f"s{i}",
             source_domain=f"s{i}.com", source_type="x", source_rep="C · Established national media",
             url=f"https://s{i}.com/a", also_reported_by=[], method="auto (rules)", first_seen=date)
    return r


class DedupeTests(unittest.TestCase):
    def test_merge_into_when_new_report_is_earlier_and_twice(self):
        # Regression (run #14): an earlier-dated duplicate changed the stored record's date during merge.
        store = [rec(1, "2026-07-20", "Laos police seize 521kg of methamphetamine from private jet bound for Manila carrying Filipino passenger")]
        new = [rec(2, "2026-07-05", "Filipino Arrested in Laos as Authorities Seize 521kg of Suspected Shabu"),
               rec(3, "2026-07-03", "PDEA links 521-kg Laos meth seizure to Filipino syndicate")]
        C.merge_into(store, new)
        self.assertEqual(len(store), 1)
        self.assertEqual(store[0]["date"], "2026-07-03")

    def test_laos_case_from_three_angles(self):
        recs = [rec(1, "2026-10-11", "Filipino Arrested in Laos as Authorities Seize 521kg of Suspected Shabu"),
                rec(2, "2026-10-10", "Filipino suspected of booking jet linked to 521-kg meth seizure in Laos"),
                rec(3, "2026-10-09", "NCID: Filipino national paid US$49,500 to book private jet linked to 521kg meth seizure in Laos", False, "Malaysia")]
        out, _ = C.dedupe_store(recs)
        self.assertEqual(len(out), 1)
        self.assertIn("Seize 521kg", out[0]["headline"])
        self.assertIsNone(out[0]["value_usd"])          # the jet payment is not the seizure value

    def test_laos_case_two_weeks_of_coverage_with_typo(self):
        recs = [rec(1, "2026-10-01", "Laos police seize 521kg of methamphetamine from private jet bound for Manila carrying Filipino passenger"),
                rec(2, "2026-10-11", "Filipino Arrested in Laos as Authorities Seize 521kg of Suspected Shabu"),
                rec(3, "2026-10-14", "Filipino ex-pilot, compatriot linked to 52-kg Laos drug haul"),
                rec(4, "2026-10-16", "PDEA links 521-kg Laos meth seizure to Filipino syndicate")]
        out, _ = C.dedupe_store(recs)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["date"], "2026-10-01")

    def test_different_seizures_stay_separate(self):
        recs = [rec(1, "2026-10-12", "BOC seizes P30-M shabu at NAIA from Bangkok passenger"),
                rec(2, "2026-10-13", "BOC seizes P12-M shabu at NAIA from Kuala Lumpur passenger")]
        out, _ = C.dedupe_store(recs)
        self.assertEqual(len(out), 2)


if __name__ == "__main__":
    unittest.main()


class SameStoryTwiceTests(unittest.TestCase):
    def test_same_story_from_feed_and_news_index_is_one_case(self):
        # Inquirer feed copy (with summary -> PNP, Northern Mindanao) and Google News copy (headline only -> other place)
        h = "P2.8M ‘smuggled’ cigarettes seized along Lanao del Norte coast"
        a = dict(rec(1, "2026-12-01", h), category="Cigarettes & tobacco", value_usd=48160.0, location="Northern Mindanao (Cagayan de Oro)", agencies=["PNP"])
        b = dict(rec(2, "2026-12-01", h), category="Cigarettes & tobacco", value_usd=48160.0, location="BARMM / Cotabato", agencies=[])
        store = [a]
        C.merge_into(store, [b])
        self.assertEqual(len(store), 1)

    def test_same_words_different_values_stay_separate(self):
        store = [rec(1, "2024-03-02", "BOC seizes P3 billion vapes")]
        C.merge_into(store, [rec(2, "2024-03-04", "BOC seizes P4.6 billion vapes")])
        self.assertEqual(len(store), 2)

    def test_lanao_del_norte_maps_to_cagayan_de_oro(self):
        self.assertEqual(C.X.place("seized along Lanao del Norte coast")["district"], "Port of Cagayan de Oro")
        self.assertEqual(C.X.place("seized in Marawi, Lanao del Sur")["location"], "BARMM / Cotabato")


class SourceHealthTests(unittest.TestCase):
    def test_source_removed_only_when_refused_and_never_found(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            C.DATA = Path(d)
            cfg = {"sources": [{"id": "A", "name": "Refuses", "domain": "a.gov"}, {"id": "B", "name": "Refuses but in news index", "domain": "b.com"}]}
            for _ in range(3):
                st = {"A": {"feed_status": ["Blocked (403)", "No recent items"], "articles": 0},
                      "B": {"feed_status": ["Blocked (403)"], "articles": 2}}
                C.update_health(cfg, st, {})
            # A: refused and nothing ever found through the news index -> removed; B: refused but found via the index -> kept
            self.assertEqual([s["id"] for s in C.active_sources(cfg)], ["B"])
