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

    def test_customs_trade_scope(self):
        self.assertFalse(X.is_relevant("P455.6M worth of shabu seized in Zamboanga City drug bust", "buy-bust operation", True)[0])
        self.assertFalse(X.is_relevant("Police seize 2kg cannabis in Leeds house raid", "", False)[0])
        self.assertTrue(X.is_relevant("PCG nabs motorbanca with P5.2-M smuggled cigarettes", "", True)[0])
        self.assertTrue(X.is_relevant("Police seize €50 million of cocaine in Rotterdam port", "", False)[0])
        self.assertTrue(X.is_relevant("BOC seizes P12.5-M shabu at NAIA", "", True)[0])

    def test_not_seizures(self):
        for h in ["Duterte's trial litmus test for ICC", "BOC vows to intensify crackdown on smuggling",
                  "Customs intensifies anti-smuggling drive ahead of holidays", "Senate probes P3B cigarette smuggling",
                  "Court convicts smuggler over 2024 shabu shipment seized at MICP"]:
            self.assertFalse(X.is_relevant(h, "", True)[0], h)
        self.assertTrue(X.is_relevant("P24.35-M smuggled cigars seized", "", True)[0])
        self.assertEqual(X.category("P24.35-M smuggled cigars seized"), "Cigarettes & tobacco")

    def test_ph_origin_without_explicit_mention(self):
        R = {"USD": 1, "PHP": 0.0172}
        e = X.extract("Filipino arrested in Taiwan after customs find 3kg meth in luggage", "", False, "Taiwan", R)
        self.assertEqual((e["scope"], e["ph_origin_basis"]), ("From the Philippines", "Philippine national involved"))
        e = X.extract("Customs seize Philippine-flagged vessel carrying smuggled fuel off Sabah", "", False, "Malaysia", R)
        self.assertEqual(e["scope"], "From the Philippines")
        e = X.extract("Police seize cocaine in Rotterdam port", "", False, "Netherlands", R)
        self.assertEqual((e["scope"], e["ph_origin_basis"]), ("World", ""))
        self.assertTrue(X.is_relevant("Two Filipinas arrested at Narita with stimulants", "", False)[0])
        self.assertTrue(X.is_relevant("Hong Kong Customs seizes cocaine bound for the Philippines", "", False)[0])
        self.assertTrue(X.is_relevant("PCG nabs P5.2-M smuggled cigarettes", "", True)[0])


if __name__ == "__main__":
    unittest.main()


class TestLocalLanguages(unittest.TestCase):
    def test_foreign_language_customs_seizures_are_kept(self):
        for t in ["Aduana de Panamá incauta 300 kilos de cocaína en contenedor",
                  "Receita Federal apreende 1 tonelada de cocaína no Porto de Santos",
                  "La douane saisit 2 tonnes de cannabis au port du Havre",
                  "Bea Cukai gagalkan penyelundupan sabu 5 kg di Bandara Soekarno-Hatta",
                  "香港海關檢獲約值8000萬元懷疑可卡因",
                  "관세청, 필로폰 20kg 밀수 적발",
                  "الجمارك تضبط 5 ملايين قرص كبتاجون في ميناء جدة",
                  "Zoll stellt 3 Tonnen Kokain im Hamburger Hafen sicher"]:
            self.assertTrue(X.is_relevant(t, "", False)[0], t)

    def test_foreign_language_domestic_or_non_seizure_dropped(self):
        for t in ["Polizei nimmt Drogendealer in Berliner Wohnung fest", "Alcalde inaugura nuevo mercado municipal"]:
            self.assertFalse(X.is_relevant(t, "", False)[0], t)


class TestMoreCurrencies(unittest.TestCase):
    R = {"USD": 1, "PHP": 0.0172, "MYR": 0.22, "IDR": 6.2e-05, "BRL": 0.18}

    def test_malaysian_and_indonesian_values(self):
        for t, c, v, cur in [("GOF seizes over RM100mil in smuggled goods in Kelantan", "Malaysia", 1e8, "MYR"),
                             ("Kedah Customs Foils Two Drug Smuggling Attempts, Seizes Over RM2.5 Million In Drugs", "Malaysia", 2.5e6, "MYR"),
                             ("Polis rampas dadah bernilai RM3.4 juta", "Malaysia", 3.4e6, "MYR"),
                             ("Bea Cukai sita sabu senilai Rp 1,2 miliar", "Indonesia", 1.2e9, "IDR"),
                             ("Receita Federal apreende R$ 300 mil em cigarros", "Brazil", 3e5, "BRL")]:
            e = X.extract(t, "", False, c, self.R)
            self.assertEqual((e["value_local"], e["currency"]), (v, cur), t)

    def test_suspects_nationality_is_not_seizure_country(self):
        e = X.extract("NACOC confirms four Tema Port cocaine bust suspects are Dutch nationals", "", False, "Ghana", self.R)
        self.assertEqual(e["seizure_country"], "Ghana")
        self.assertEqual(X.extract("Kedah Customs Foils Two Drug Smuggling Attempts, Seizes Over RM2.5 Million In Drugs", "", False, "Malaysia", self.R)["category"], "Illegal drugs")
