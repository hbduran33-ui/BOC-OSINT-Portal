import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import extract as X

R = {"USD": 1, "PHP": 0.0172, "HKD": 0.128, "INR": 0.0118, "PKR": 0.0036, "AUD": 0.66, "BDT": 0.0082}


class PhilippineOutletPlaceTests(unittest.TestCase):
    def test_nationality_or_origin_is_not_the_place(self):
        for t in ["BoC intercepts Canadian parcel containing illegal drugs", "Misdeclared Chinese food products intercepted",
                  "Airport police arrest Malaysian over 15-kilo ‘shabu’", "BOC seizes P291-M worth of suspected shabu from Kenya and Malaysia"]:
            self.assertEqual(X.seizure_country(t, "", True, "Philippines"), "Philippines", t)

    def test_foreign_seizures_reported_by_philippine_outlets_stay_abroad(self):
        for t, c in [("Malaysia foils $12 million AI chip smuggling bid", "Malaysia"),
                     ("3,000 tarantulas in dirty socks: Peru airport thwarts smuggling plot", "Peru"),
                     ("PDEA links 521-kg Laos meth seizure to Filipino syndicate", "Laos"),
                     ("Filipino arrested in Taiwan after customs find 3kg meth in luggage", "Taiwan")]:
            self.assertEqual(X.seizure_country(t, "", True, "Philippines"), c, t)


class FollowUpAndTotalsTests(unittest.TestCase):
    def test_follow_ups_and_totals_are_not_seizures(self):
        for t in ["Financial probe launched into intercepted Laos drug shipment", "Dutertes not linked to foiled Laos drug shipment — Jonvic Remulla",
                  "Laos shipments watched after P1.36 billion shabu haul", "Agri chief revokes import permit of seized imported Vietnamese rice",
                  "£3 billion worth of illegal drugs seized by Border Force last year", "BGB seizes smuggled goods, drugs worth Tk273cr in October",
                  "Chinese coast guard boarded PH ship, seized rifles, punctured boats off Ayungin Shoal, says Brawner"]:
            self.assertFalse(X.is_relevant(t, "", True)[0], t)

    def test_real_seizures_still_pass(self):
        for t in ["Syria foils major arms smuggling attempt to Lebanon: What we know", "Cocaine worth $59m seized in probe into 1.4-tonne smuggling plot",
                  "VADOC — Three Arrested, More Than $300,000 in Drugs Seized in Multi-Agency Investigation into Smuggling"]:
            self.assertTrue(X.is_relevant(t, "", False)[0], t)


class LocalCurrencyTests(unittest.TestCase):
    def test_local_dollar_and_rupee(self):
        e = X.extract("Hong Kong Customs seizes suspected cannabis buds worth about $4.7 million", "", False, "United States", R)
        self.assertEqual(e["currency"], "HKD")
        self.assertEqual(X.extract("Rs91m marijuana smuggling bid foiled at Karachi airport", "", False, "Pakistan", R)["currency"], "PKR")
        self.assertEqual(X.extract("Gold bars worth Tk1.32 crore seized at Dhaka airport", "", False, "Bangladesh", R)["value_local"], 13200000.0)

    def test_one_name_per_country(self):
        self.assertEqual(X.canon_country("Hong Kong, China"), "Hong Kong")
        self.assertEqual(X.canon_country("Regional (Europe)"), "")
        self.assertEqual(X.seizure_country("U.K. authorities seize 5 tons of cocaine worth over $500 million", "", False, "United States"), "United Kingdom")


if __name__ == "__main__":
    unittest.main()
