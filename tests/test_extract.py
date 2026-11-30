"""Run: python -m unittest discover tests   (no network needed)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import extract as X  # noqa: E402


class ExtractTests(unittest.TestCase):
    def test_value_formats(self):
        self.assertEqual(X.value_php("BOC seizes P56.6-M shabu"), 56_600_000)
        self.assertEqual(X.value_php("P1.36-B shabu shipment"), 1_360_000_000)
        self.assertEqual(X.value_php("worth PHP807,000"), 807_000)
        self.assertEqual(X.value_php("₱1-billion haul"), 1_000_000_000)
        self.assertIsNone(X.value_php("Port 3 reopened"))

    def test_category_earliest_keyword_wins(self):
        self.assertEqual(X.category("BOC seizes illicit cigarettes, vapes"), "Cigarettes & tobacco")
        self.assertEqual(X.category("e-cigarette shipment seized"), "Vapes & e-cigarettes")
        self.assertEqual(X.category("Kush concealed in Labubu toys"), "Illegal drugs")

    def test_quantity(self):
        self.assertEqual(X.quantity("8,324 grams of shabu")[:3], (8324, "g", 8.324))
        self.assertEqual(X.quantity("73.002 kilograms")[1], "kg")
        self.assertEqual(X.quantity("182,821 reams")[1], "reams")

    def test_agencies_and_place(self):
        a = X.agencies("The Bureau of Customs and PDEA intercepted ...")
        self.assertEqual(a[:2], ["BOC", "PDEA"])
        self.assertEqual(X.place("seized at NAIA Terminal 3")["district"], "NAIA")
        self.assertEqual(X.place("off Basilan waters")["district"], "Port of Zamboanga")

    def test_origin_destination(self):
        self.assertEqual(X.origin("shipment originated from Hong Kong"), "Hong Kong")
        self.assertEqual(X.origin("arrived from Las Vegas, Nevada"), "United States")
        self.assertEqual(X.destination("cocaine bound for the Philippines"), "Philippines")

    def test_relevance_filters(self):
        self.assertFalse(X.is_relevant("BOC destroys P300-M smuggled cigarettes", "", True)[0])
        self.assertFalse(X.is_relevant("Customs seized P80-B illicit goods so far this year", "", True)[0])
        self.assertFalse(X.is_relevant("Hong Kong Customs seizes 10kg ketamine", "from Thailand", False, world=False)[0])
        self.assertTrue(X.is_relevant("Hong Kong Customs seizes 10kg ketamine", "from Thailand", False)[0])
        self.assertTrue(X.is_relevant("Japan Customs finds 20 kg shabu in parcel from Manila", "", False)[0])
        self.assertFalse(X.is_relevant("Rebels seize power in capital", "", False)[0])

    def test_scope_and_country(self):
        R = {"USD": 1, "PHP": 0.0172, "AUD": 0.66, "EUR": 1.1, "INR": 0.0118}
        e = X.extract("BOC seizes P12.5-M shabu at NAIA", "", True, "Philippines", R)
        self.assertEqual((e["scope"], e["seizure_country"], e["currency"]), ("Philippines", "Philippines", "PHP"))
        e = X.extract("Australian Border Force seizes 300kg meth shipped from the Philippines", "A$270 million", False, "Australia", R)
        self.assertEqual((e["scope"], e["seizure_country"], e["origin"]), ("From the Philippines", "Australia", "Philippines"))
        e = X.extract("Police seize €50 million of cocaine in Rotterdam port", "", False, "International", R)
        self.assertEqual((e["scope"], e["seizure_country"], e["value_usd"]), ("World", "Netherlands", 55_000_000))
        e = X.extract("Indian customs seize gold worth Rs 2.5 crore at Mumbai airport", "", False, "India", R)
        self.assertEqual((e["seizure_country"], e["value_local"]), ("India", 25_000_000))
        self.assertEqual(X.category("Police seize contraband cigarettes"), "Cigarettes & tobacco")
        self.assertTrue(X.is_relevant("Hong Kong Customs seizes cocaine bound for the Philippines", "", False)[0])
        self.assertTrue(X.is_relevant("PCG nabs P5.2-M smuggled cigarettes", "", True)[0])


if __name__ == "__main__":
    unittest.main()
