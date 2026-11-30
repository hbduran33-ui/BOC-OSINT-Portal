"""Rule-based extraction of seizure facts from a news headline + summary.

Standard library only. Every function takes plain text and returns plain values,
so the rules can be unit-tested without network access.
"""
import re

# --------------------------------------------------------------------------
# Commodity taxonomy (BOC-oriented). The category whose keyword appears
# earliest in the headline wins; the summary is the fallback.
# --------------------------------------------------------------------------
CATEGORIES = [
    ("Illegal drugs", r"shabu|methamphetamine|\bmeth\b|cocaine|marijuana|\bkush\b|cannabis|ecstasy|\bmdma\b|ketamine|heroin|party drugs?|illegal drugs?|dangerous drugs?|illicit drugs?|narcotics?|\bdrugs? (?:shipment|haul|bust)"),
    ("Vapes & e-cigarettes", r"\bvapes?\b|vaping|e-cigarettes?|vaporized nicotine|vape products?"),
    ("Cigarettes & tobacco", r"cigarettes?|tobacco|\breams?\b"),
    ("Agricultural & food products", r"\brice\b|\bsugar\b|onions?|carrots?|garlic|mackerel|frozen (?:meat|fish|chicken|pork|food|agri)|\bpork\b|chicken|\bbeef\b|\bmeat\b|vegetables?|agri(?:cultural)?\b|agri-|fruits?|potato(?:es)?|ginger|food products?|\bfish\b|seafood"),
    ("Fuel & petroleum", r"\bfuel\b|diesel|gasoline|petroleum|\bLPG\b|oil smuggling"),
    ("Counterfeit & IPR goods", r"counterfeit|\bfake\b|imitation|\bIPR\b|knock-?offs?|pirated"),
    ("Firearms & explosives", r"firearms?|\bguns?\b|rifles?|pistols?|ammunition|explosives?|bullets|grenades?"),
    ("Wildlife & natural resources", r"wildlife|endangered|pangolin|turtles?|tortoises?|\bbirds?\b|reptiles?|ivory|lumber|timber|\blogs\b|corals?|sea cucumbers?|CITES|exotic animals?|giant clams?"),
    ("Currency & precious metals", r"undeclared (?:cash|money|currency|dollars)|foreign currency|\bcash\b|\bgold\b|jewel(?:ry|lery)"),
    ("Vehicles & machinery", r"vehicles?|luxury cars?|motorcycles?|\bcars\b|heavy equipment"),
    ("Pharmaceuticals & chemicals", r"pharmaceutical|medicines?|unregistered drugs|precursor|chemicals?"),
    ("General merchandise & misdeclared goods", r"used clothing|ukay|general merchandise|assorted goods|electronics?|misdeclared|undeclared goods|smuggled goods|contraband"),
]
CATEGORIES_RE = [(name, re.compile(rx, re.I)) for name, rx in CATEGORIES]

DRUG_TYPES = [
    ("Methamphetamine (shabu)", r"shabu|methamphetamine|\bmeth\b"),
    ("Cocaine", r"cocaine"),
    ("Cannabis / kush", r"marijuana|\bkush\b|cannabis"),
    ("Ecstasy / MDMA", r"ecstasy|\bmdma\b|party drugs?"),
    ("Ketamine", r"ketamine"),
    ("Heroin", r"heroin"),
]

# --------------------------------------------------------------------------
# Agencies. "domestic_only" patterns only count when the source is Philippine.
# --------------------------------------------------------------------------
AGENCIES = [
    ("BOC", r"Bureau of Customs|\bBOC\b|\bBoC\b|BOC-|Customs Commissioner|Customs chief|Port of Clark|BOC-NAIA"),
    ("PDEA", r"\bPDEA\b|Philippine Drug Enforcement"),
    ("PNP", r"\bPNP\b|Philippine National Police|\bpolice\b|\bCIDG\b|Maritime Group"),
    ("PCG", r"\bPCG\b|Coast Guard"),
    ("Navy / AFP", r"Philippine Navy|\bNavy\b|Naval|Marines|\bAFP\b|\bArmy\b|military|NCWM|WMNC"),
    ("NBI", r"\bNBI\b|National Bureau of Investigation"),
    ("DA / BPI / BFAR", r"Department of Agriculture|\bDA\b|\bBPI\b|\bBFAR\b|Plant Industry"),
    ("BIR", r"\bBIR\b|Bureau of Internal Revenue"),
    ("PPA / port police", r"Ports Authority|\bPPA\b|port police"),
    ("DENR", r"\bDENR\b|Environment and Natural Resources"),
    ("Foreign customs / border agency", r"(?:Hong Kong|Japan|Japanese|Korea|Korean|Malaysian|Royal Malaysian|Singapore|Thai|Vietnam|Australian|New Zealand|US|U\.S\.|Taiwan) Customs|Border Force|\bCBP\b|Customs and Border Protection|Australian Border Force"),
    ("Foreign police / drug agency", r"\bDEA\b|Federal Police|Royal Malaysia Police|Central Narcotics Bureau|\bCNB\b|Interpol|Europol"),
]
AGENCIES_RE = [(name, re.compile(rx)) for name, rx in AGENCIES]
GENERIC_CUSTOMS_RE = re.compile(r"\bCustoms\b")

# --------------------------------------------------------------------------
# Gazetteer: place keyword -> (display name, lat, lon, nearest BOC collection
# district, island group). District assignment is approximate.
# --------------------------------------------------------------------------
DISTRICTS = {
    "Port of Manila": (14.5866, 120.9690),
    "Manila International Container Port": (14.6097, 120.9580),
    "NAIA": (14.5086, 121.0198),
    "Port of Clark": (15.1859, 120.5600),
    "Port of Subic": (14.8167, 120.2833),
    "Port of Batangas": (13.7565, 121.0453),
    "Port of San Fernando": (16.6159, 120.3166),
    "Port of Aparri": (18.3570, 121.6400),
    "Port of Limay": (14.5617, 120.5980),
    "Port of Legazpi": (13.1391, 123.7438),
    "Port of Iloilo": (10.6969, 122.5644),
    "Port of Cebu": (10.2970, 123.9020),
    "Port of Tacloban": (11.2440, 125.0039),
    "Port of Surigao": (9.7840, 125.4950),
    "Port of Cagayan de Oro": (8.4822, 124.6472),
    "Port of Zamboanga": (6.9214, 122.0790),
    "Port of Davao": (7.0731, 125.6128),
}

# Order matters: more specific keywords first.
PLACES = [
    (r"\bNAIA\b|Ninoy Aquino International Airport|Terminal [1-3]\b", "NAIA, Pasay", 14.5086, 121.0198, "NAIA", "Luzon"),
    (r"\bMICP\b|Manila International Container Port|North Harbor|Pier 18", "MICP / North Harbor, Manila", 14.6097, 120.9580, "Manila International Container Port", "Luzon"),
    (r"Port of Manila|South Harbor|\bPOM\b", "Port of Manila (South Harbor)", 14.5866, 120.9690, "Port of Manila", "Luzon"),
    (r"Port of Clark|Clark Freeport|\bClark\b", "Clark, Pampanga", 15.1859, 120.5600, "Port of Clark", "Luzon"),
    (r"Subic", "Subic Bay Freeport", 14.8167, 120.2833, "Port of Subic", "Luzon"),
    (r"Batangas", "Batangas", 13.7565, 121.0453, "Port of Batangas", "Luzon"),
    (r"La Union|San Fernando", "San Fernando, La Union", 16.6159, 120.3166, "Port of San Fernando", "Luzon"),
    (r"Pangasinan", "Pangasinan", 16.0433, 120.3333, "Port of San Fernando", "Luzon"),
    (r"Ilocos", "Ilocos", 17.5747, 120.3869, "Port of San Fernando", "Luzon"),
    (r"Aparri|Cagayan Valley|\bCagayan province|Isabela", "Aparri, Cagayan", 18.3570, 121.6400, "Port of Aparri", "Luzon"),
    (r"Limay|Bataan", "Limay, Bataan", 14.5617, 120.5980, "Port of Limay", "Luzon"),
    (r"Legazpi|Legaspi|Albay|Sorsogon|Matnog|Camarines", "Bicol (Legazpi)", 13.1391, 123.7438, "Port of Legazpi", "Luzon"),
    (r"Pasay", "Pasay City", 14.5378, 121.0014, "NAIA", "Luzon"),
    (r"Valenzuela", "Valenzuela City", 14.7011, 120.9830, "Manila International Container Port", "Luzon"),
    (r"Navotas", "Navotas City", 14.6667, 120.9417, "Manila International Container Port", "Luzon"),
    (r"Malabon|Caloocan|Tondo|Bulacan", "North Metro Manila / Bulacan", 14.6760, 120.9600, "Manila International Container Port", "Luzon"),
    (r"Quezon City|Mandaluyong|Makati|Taguig|Paranaque|Parañaque|Muntinlupa|Pasig", "Metro Manila", 14.5995, 121.0360, "Port of Manila", "Luzon"),
    (r"Cavite|Bacoor|Imus|Naic", "Cavite", 14.4791, 120.8970, "Port of Manila", "Luzon"),
    (r"Laguna", "Laguna", 14.2691, 121.4113, "Port of Manila", "Luzon"),
    (r"Pampanga|Angeles City", "Pampanga", 15.0794, 120.6200, "Port of Clark", "Luzon"),
    (r"Nueva Ecija|Talavera|Tarlac", "Central Luzon (Nueva Ecija/Tarlac)", 15.5784, 120.9300, "Port of Clark", "Luzon"),
    (r"Mindoro", "Mindoro", 13.1000, 121.1000, "Port of Batangas", "Luzon"),
    (r"Palawan|Puerto Princesa", "Palawan", 9.7392, 118.7353, "Port of Manila", "Luzon"),
    (r"Iloilo", "Iloilo", 10.6969, 122.5644, "Port of Iloilo", "Visayas"),
    (r"Negros Occidental|Bacolod|Sipalay|Negros", "Negros Occidental", 10.6765, 122.9509, "Port of Iloilo", "Visayas"),
    (r"Mandaue|Gothong|Cebu", "Cebu / Mandaue", 10.2970, 123.9020, "Port of Cebu", "Visayas"),
    (r"Dumaguete", "Dumaguete", 9.3068, 123.3054, "Port of Cebu", "Visayas"),
    (r"Bohol|Tagbilaran", "Bohol", 9.6500, 123.8500, "Port of Cebu", "Visayas"),
    (r"Tacloban|Leyte|Samar", "Eastern Visayas (Tacloban)", 11.2440, 125.0039, "Port of Tacloban", "Visayas"),
    (r"Surigao", "Surigao", 9.7840, 125.4950, "Port of Surigao", "Mindanao"),
    (r"Agusan|Butuan|Nasipit", "Agusan del Norte", 8.9475, 125.5406, "Port of Surigao", "Mindanao"),
    (r"Cagayan de Oro|\bCDO\b|Misamis Oriental|Misor|Tagoloan|Iligan|Naawan", "Northern Mindanao (Cagayan de Oro)", 8.4822, 124.6472, "Port of Cagayan de Oro", "Mindanao"),
    (r"Tawi-Tawi|Bongao", "Tawi-Tawi", 5.0292, 119.7729, "Port of Zamboanga", "Mindanao"),
    (r"\bSulu\b|Jolo", "Sulu", 6.0520, 121.0020, "Port of Zamboanga", "Mindanao"),
    (r"Basilan", "Basilan", 6.5000, 122.0800, "Port of Zamboanga", "Mindanao"),
    (r"Zamboanga Sibugay|Olutanga", "Zamboanga Sibugay", 7.5222, 122.3150, "Port of Zamboanga", "Mindanao"),
    (r"Pagadian|Zamboanga del Sur", "Zamboanga del Sur", 7.8257, 123.4370, "Port of Zamboanga", "Mindanao"),
    (r"Zamboanga", "Zamboanga City", 6.9214, 122.0790, "Port of Zamboanga", "Mindanao"),
    (r"Davao del Sur|Sta\.? Cruz|Santa Cruz", "Davao del Sur", 6.8370, 125.4140, "Port of Davao", "Mindanao"),
    (r"General Santos|Sarangani|GenSan", "General Santos", 6.1164, 125.1716, "Port of Davao", "Mindanao"),
    (r"Cotabato|Maguindanao|Lanao|BARMM|Bangsamoro", "BARMM / Cotabato", 7.2236, 124.2464, "Port of Davao", "Mindanao"),
    (r"Davao", "Davao City", 7.0731, 125.6128, "Port of Davao", "Mindanao"),
    (r"Mindanao", "Mindanao (unspecified)", 7.8, 124.8, "", "Mindanao"),
]
PLACES_RE = [(re.compile(p, re.I), name, lat, lon, dist, grp) for p, name, lat, lon, dist, grp in PLACES]

# --------------------------------------------------------------------------
# Countries for origin / destination. City aliases map to their country.
# --------------------------------------------------------------------------
COUNTRY_ALIASES = {
    "united states": "United States", "usa": "United States", "u.s.": "United States", "us": "United States",
    "united states of america": "United States", "california": "United States", "las vegas": "United States",
    "nevada": "United States", "los angeles": "United States", "new york": "United States", "texas": "United States",
    "mexico": "Mexico", "guadalajara": "Mexico", "canada": "Canada", "brazil": "Brazil", "colombia": "Colombia",
    "peru": "Peru", "ecuador": "Ecuador", "united kingdom": "United Kingdom", "uk": "United Kingdom",
    "london": "United Kingdom", "netherlands": "Netherlands", "germany": "Germany", "france": "France",
    "spain": "Spain", "belgium": "Belgium", "italy": "Italy", "croatia": "Croatia", "poland": "Poland",
    "south africa": "South Africa", "zambia": "Zambia", "nigeria": "Nigeria", "kenya": "Kenya",
    "ethiopia": "Ethiopia", "uganda": "Uganda", "zimbabwe": "Zimbabwe", "ghana": "Ghana",
    "united arab emirates": "United Arab Emirates", "uae": "United Arab Emirates", "dubai": "United Arab Emirates",
    "qatar": "Qatar", "saudi arabia": "Saudi Arabia", "pakistan": "Pakistan", "afghanistan": "Afghanistan",
    "iran": "Iran", "india": "India", "sri lanka": "Sri Lanka", "bangladesh": "Bangladesh", "nepal": "Nepal",
    "china": "China", "hong kong": "Hong Kong", "macau": "Macau", "taiwan": "Taiwan", "japan": "Japan",
    "south korea": "South Korea", "korea": "South Korea", "vietnam": "Vietnam", "viet nam": "Vietnam",
    "laos": "Laos", "lao": "Laos", "cambodia": "Cambodia", "thailand": "Thailand", "myanmar": "Myanmar",
    "malaysia": "Malaysia", "kuala lumpur": "Malaysia", "sabah": "Malaysia", "singapore": "Singapore",
    "indonesia": "Indonesia", "brunei": "Brunei", "timor-leste": "Timor-Leste", "australia": "Australia",
    "new zealand": "New Zealand", "papua new guinea": "Papua New Guinea", "guam": "United States",
    "philippines": "Philippines", "the philippines": "Philippines", "manila": "Philippines",
}
_country_names = sorted(COUNTRY_ALIASES, key=len, reverse=True)
_country_alt = "|".join(re.escape(c) for c in _country_names)
ORIGIN_RE = re.compile(r"(?:originat(?:ed|ing) (?:from|in)|shipped from|came from|coming from|arriv(?:ed|ing) from|from)\s+(?:the\s+)?(" + _country_alt + r")\b", re.I)
DEST_RE = re.compile(r"(?:bound for|destined (?:for|to)|en route to|headed (?:for|to)|intended for|consigned to)\s+(?:the\s+)?(" + _country_alt + r")\b", re.I)
PH_LINK_RE = re.compile(r"Philippin|Filipin|\bPinoy|\bPinay|Manila|Mindanao|Cebu|Davao|\bNAIA\b", re.I)
PH_PLACE_DEST_RE = re.compile(r"bound for\s+[A-Z][\w .'-]*(?:City|Cavite|Batangas|Pampanga|Philippines)", re.I)

# --------------------------------------------------------------------------
# Value (PHP) and quantity
# --------------------------------------------------------------------------
VALUE_RE = re.compile(
    r"(?<![A-Za-z])(?:₱|PHP|Php|PhP|P)\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"\s*-?\s*(billion|million|thousand|bilyon|milyon|B|M|K)?(?![A-Za-z])")
MULT = {"billion": 1e9, "bilyon": 1e9, "b": 1e9, "million": 1e6, "milyon": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}

QTY_RE = re.compile(
    r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*-?\s*"
    r"(metric tons?|tons?|kilograms?|kilos?|kgs?|grams?|gms?|g(?![a-z])|reams?|master ?cases?|master ?boxes?|cases?|boxes|sacks?|"
    r"bags|container vans?|containers?|liters?|litres?|pieces|pcs|tablets|bottles|heads|cartons?)\b", re.I)
UNIT_NORM = [
    (r"metric tons?|tons?", "t"), (r"kilograms?|kilos?|kgs?", "kg"), (r"grams?|gms?|g", "g"),
    (r"reams?", "reams"), (r"master ?cases?|master ?boxes?", "master cases"), (r"cases?", "cases"),
    (r"boxes|cartons?", "boxes"), (r"sacks?|bags", "sacks/bags"), (r"container vans?|containers?", "containers"),
    (r"liters?|litres?", "litres"), (r"pieces|pcs", "pieces"), (r"tablets", "tablets"), (r"bottles", "bottles"),
    (r"heads", "heads"),
]

CONVEYANCE = [
    ("Air passenger", r"passenger|luggage|baggage|Terminal [1-3]|check-?in"),
    ("Air cargo / parcel", r"parcel|courier|postal|air cargo|balikbayan|inbound shipment|abandoned shipment"),
    ("Sea container", r"containers?|container vans?|\bport\b|shipment|vessel from"),
    ("Small vessel / maritime", r"motorbanca|motorboat|\bbanca\b|watercraft|boat|vessel|off the coast|waters off|seaborne|maritime"),
    ("Land / warehouse", r"warehouse|truck|\bvan\b|cold storage|checkpoint|storage facility|raid"),
]
CONVEYANCE_RE = [(n, re.compile(rx, re.I)) for n, rx in CONVEYANCE]

SEIZURE_RE = re.compile(r"seiz|confiscat|intercept|\bnab|haul|foil|smuggl|\bbust|recover|nasabat|kumpiska|apprehen|forfeit|thwart|uncover", re.I)
EXCLUDE_RE = re.compile(r"destroy|destruction|condemn|disposal|auction|\bburn|incinerat|donat|distribut", re.I)
SUMMARY_RE = re.compile(r"\bin 20\d\d\b(?! (?:operation|raid))|this year|so far|since january|year-to-date|\bytd\b|first (?:quarter|half|semester)|in \d+ years|record[- ]high|total seizures?|\bannual\b|accomplishments?", re.I)


def first_match(regex_list, text):
    """Return the name whose regex matches earliest in text, or None."""
    best = None
    for name, rx in regex_list:
        m = rx.search(text)
        if m and (best is None or m.start() < best[1]):
            best = (name, m.start())
    return best[0] if best else None


def category(title, summary=""):
    return first_match(CATEGORIES_RE, title) or first_match(CATEGORIES_RE, summary) or "Other / unspecified"


def detail(cat, text):
    if cat == "Illegal drugs":
        names = [n for n, rx in DRUG_TYPES if re.search(rx, text, re.I)]
        return ", ".join(dict.fromkeys(names)) or "Unspecified drugs"
    return ""


def agencies(text, domestic=True):
    found = []
    for name, rx in AGENCIES_RE:
        m = rx.search(text)
        if m:
            found.append((m.start(), name))
    if domestic and not any(n == "BOC" for _, n in found):
        m = GENERIC_CUSTOMS_RE.search(text)
        if m and not re.search(r"(?:Hong Kong|Japan|Korea|Malaysian|Singapore|Thai|Australian|U\.?S\.?|Taiwan|New Zealand) Customs", text):
            found.append((m.start(), "BOC"))
    found.sort()
    names = list(dict.fromkeys(n for _, n in found))
    return names


def value_php(title, summary=""):
    for text in (title, summary):
        best = None
        for m in VALUE_RE.finditer(text or ""):
            num = float(m.group(1).replace(",", ""))
            mult = MULT.get((m.group(2) or "").lower(), 1)
            v = num * mult
            if v < 1000:          # "P3" etc. without a multiplier is noise
                continue
            if best is None:
                best = v          # first value in the text is normally the headline value
        if best:
            return round(best, 2)
    return None


def quantity(text):
    m = QTY_RE.search(text or "")
    if not m:
        return None, "", None
    num = float(m.group(1).replace(",", ""))
    raw = m.group(2).lower()
    unit = next((u for rx, u in UNIT_NORM if re.fullmatch(rx, raw, re.I)), raw)
    kg = num if unit == "kg" else num / 1000 if unit == "g" else num * 1000 if unit == "t" else None
    return num, unit, (round(kg, 3) if kg is not None else None)


def place(text):
    for rx, name, lat, lon, dist, grp in PLACES_RE:
        if rx.search(text or ""):
            return {"location": name, "lat": lat, "lon": lon, "district": dist, "island_group": grp}
    return {"location": "", "lat": None, "lon": None, "district": "", "island_group": ""}


def origin(text):
    for m in ORIGIN_RE.finditer(text or ""):
        c = COUNTRY_ALIASES[m.group(1).lower()]
        if c != "Philippines":
            return c
    return ""


def destination(text):
    m = DEST_RE.search(text or "")
    if m:
        return COUNTRY_ALIASES[m.group(1).lower()]
    if PH_PLACE_DEST_RE.search(text or ""):
        return "Philippines"
    return ""


def conveyance(text):
    return first_match(CONVEYANCE_RE, text) or ""


def is_relevant(title, summary, ph_context):
    text = f"{title} {summary}"
    if not SEIZURE_RE.search(text):
        return False, "no seizure verb"
    if EXCLUDE_RE.search(title) and not re.search(r"seiz|intercept|confiscat", title, re.I):
        return False, "destruction/disposal"
    if SUMMARY_RE.search(title):
        return False, "aggregate statistics"
    if not ph_context and not PH_LINK_RE.search(text):
        return False, "no Philippine link"
    cat = category(title, summary)
    if cat == "Other / unspecified" and not re.search(r"smuggl", text, re.I):
        return False, "no commodity"
    return True, ""


def extract(title, summary, ph_context=True):
    """Return a dict of seizure fields for one article."""
    text = f"{title}. {summary}"
    cat = category(title, summary)
    ags = agencies(text, domestic=ph_context)
    qty, unit, kg = quantity(text)
    pl = place(text)
    org = origin(text)
    dst = destination(text)
    if not dst and pl["location"]:
        dst = "Philippines"
    if org and pl["location"]:
        link = "Inbound to the Philippines"
    elif re.search(r"from the Philippines|from Manila|Philippine-made|Filipino (?:courier|passenger|national)", text, re.I) and not pl["location"]:
        link = "Foreign seizure linked to the Philippines"
    elif dst and dst != "Philippines" and pl["location"]:
        link = "Outbound from the Philippines"
    elif not ph_context and not pl["location"]:
        link = "Foreign seizure linked to the Philippines"
    else:
        link = "Domestic (within the Philippines)"
    return {
        "category": cat,
        "detail": detail(cat, text),
        "agencies": ags,
        "agency": ags[0] if len(ags) == 1 else ("Joint: " + ", ".join(ags[:3]) if ags else "Unspecified"),
        "boc_involved": "BOC" in ags,
        "value_php": value_php(title, summary),
        "quantity": qty,
        "unit": unit,
        "qty_kg": kg,
        **pl,
        "origin": org,
        "destination": dst,
        "conveyance": conveyance(text),
        "link_type": link,
    }
