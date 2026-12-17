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
    ("Illegal drugs", r"\bsyabu\b|hydroponic|\bweed\b|etomidate|\bK2\b|kratom|\bbhang\b|charas|\byaba\b|\bdadah\b|\bin drugs\b|drug smuggling|drug trafficking|drugs? haul|drugs? bust|drugs worth|worth of drugs|seiz\w* (?:\w+ ){0,3}drugs\b|cocaina|eroina|hashish|hachís|haxixe|kokaina|كبتاجون|كبتاغون|captagon|حبوب مخدرة|أقراص مخدرة|cocaína|cocaïne|kokain|kokaina|marihuana|maconha|heroína|héroïne|metanfetamina|méthamphétamine|stupéfiant|estupefaciente|\bsabu\b|ganja|narkoba|ma túy|毒品|冰毒|可卡因|大麻|海洛因|覚醒剤|コカイン|麻薬|마약|필로폰|코카인|مخدرات|كوكايين|حشيش|наркотик|кокаин|героин|uyuşturucu|Drogen|\bdroga\b|stupefacent|ยาเสพติด|ยาบ้า|ไอซ์|shabu|methamphetamine|\bmeth\b|\bice\b(?= (?:drug|haul|worth|shipment))|fentanyl|opioids?|opium|captagon|tramadol|\bkhat\b|hashish|\bhash\b|cannabis resin|\bcrack\b|\bLSD\b|\bGHB\b|amphetamines?|yaba|stimulants?|psychotropic|prohibited drugs?|banned drugs?|illegal substances?|controlled substances?|heroine?\b|cocaine|marijuana|\bkush\b|cannabis|ecstasy|\bmdma\b|ketamine|heroin|party drugs?|illegal drugs?|dangerous drugs?|illicit drugs?|narcotics?|\bdrugs? (?:shipment|haul|bust)"),
    ("Vapes & e-cigarettes", r"vaporis|vaporiz|vapeador|cigarro eletrônico|cigarette électronique|rokok elektrik|thuốc lá điện tử|電子煙|电子烟|전자담배|электронн\w* сигарет|elektronik sigara|\bvapes?\b|vaping|e-cigarettes?|vaporized nicotine|vape products?"),
    ("Cigarettes & tobacco", r"\bciggies?\b|\bcigs?\b|kretek|\bbidis?\b|chewing tobacco|shisha|\bhookah\b|cigarrillos|tabaco|cigarros|cigarettes de contrebande|\btabac\b|\brokok\b|thuốc lá|香菸|香烟|卷烟|たばこ|담배|سجائر|تبغ|сигарет|\bsigara\b|sigaretten|Zigaretten|sigarette|บุหรี่|cigarettes?|cigars?\b|cigarillos?|tobacco|\breams?\b|\bsigarilyo"),
    ("Agricultural & food products", r"\bfood\b|foodstuffs?|areca|betel|poppy seeds|kendu|cocoa|cacao|coffee|\bgarlic\b|\bmeat\b|\bchicken\b|\bpork\b|\bbeef\b|frozen fish|\bfruits?\b|vegetables|\bcarrots?\b|potatoes|\bcattle\b|livestock|\bgoats?\b|\bcows?\b|\brice\b|\bsugar\b|onions?|carrots?|garlic|mackerel|frozen (?:meat|fish|chicken|pork|food|agri)|\bpork\b|chicken|\bbeef\b|\bmeat\b|vegetables?|agri(?:cultural)?\b|agri-|fruits?|potato(?:es)?|ginger|food products?|\bfish\b|seafood"),
    ("Fuel & petroleum", r"\bpetrol\b|\bPMS\b|\bdiesel\b|kerosene|\bLPG\b|smuggled oil|combustible|gasolina|diésel|combustível|carburant|\bBBM\b|solar ilegal|xăng|燃油|柴油|軽油|유류|وقود|топлив|akaryakıt|brandstof|Kraftstoff|carburante|น้ำมันเถื่อน|\bfuel\b|diesel|gasoline|petroleum|\bLPG\b|oil smuggling"),
    ("Counterfeit & IPR goods", r"falsificad|piratería|contrefaçon|contrefait|barang palsu|hàng giả|仿冒|假冒|偽物|위조|مقلد|контрафакт|sahte|namaak|Fälschung|contraffa|สินค้าปลอม|counterfeit|\bfake\b|imitation|\bIPR\b|knock-?offs?|pirated"),
    ("Firearms & explosives", r"firecrackers?|fireworks|armas de fuego|\barmas\b|armes|senjata api|vũ khí|槍|枪|銃|총기|أسلحة|оружи|\bsilah|wapens|Waffen|\barmi\b|อาวุธปืน|firearms?|\bguns?\b|rifles?|pistols?|ammunition|explosives?|bullets|grenades?"),
    ("Wildlife & natural resources", r"leopard|tigers?\b|tigress|tarantulas?|parrots?|snake venom|\bvenom\b|\beels?\b|turtles?|tortoises?|lizards?|corals?|shark fins?|sea cucumbers?|\bsnakes?\b|vipers?|monkeys?|orangutans?|rosewood|sandalwood|red sanders|marfim|marfil|ivoire|pangolín|pangolim|trenggiling|tê tê|ngà voi|象牙|穿山甲|عاج|слонов\w* кост|fildişi|ivoor|Elfenbein|avorio|งาช้าง|นอแรด|vida silvestre|fauna silvestre|faune sauvage|satwa liar|動物|野生動物|wildlife|endangered|pangolin|turtles?|tortoises?|\bbirds?\b|reptiles?|ivory|lumber|timber|\blogs\b|corals?|sea cucumbers?|CITES|exotic animals?|giant clams?"),
    ("Currency & precious metals", r"counterfeit currency|fake currency|banknotes|divisas|efectivo|dinero en efectivo|dinheiro|espèces|devises|uang tunai|ngoại tệ|現金|现金|외화|عملات|валют|döviz|contant geld|Bargeld|contanti|\boro\b|\bouro\b|emas|vàng|黃金|黄金|金塊|금괴|ذهب|золот|altın|goud|\bGold\b|undeclared (?:cash|money|currency|dollars)|foreign currency|\bcash\b|\bgold\b|jewel(?:ry|lery)"),
    ("Vehicles & machinery", r"motorcycle parts|vehicles?|luxury cars?|motorcycles?|\bcars\b|heavy equipment"),
    ("Pharmaceuticals & chemicals", r"medications?|unlicensed medic|cyanide|precursors?|steroids|pharmaceutical|medicines?|unregistered drugs|precursor|chemicals?"),
    ("General merchandise & misdeclared goods", r"smartphones|gadgets|game cards|trading cards|textiles|garments|cosmetics|liquor|\bwine\b|\bbeer\b|artifacts|antiquities|\bAI chips?\b|semiconductors?|e-waste|electronic waste|used clothing|ukay|general merchandise|assorted goods|electronics?|misdeclared|undeclared goods|smuggled goods|contraband"),
]
CATEGORIES_RE = [(name, re.compile(rx, re.I)) for name, rx in CATEGORIES]

DRUG_TYPES = [
    ("Methamphetamine (shabu)", r"shabu|methamphetamine|\bmeth\b"),
    ("Cocaine", r"cocaine"),
    ("Cannabis / kush", r"marijuana|\bkush\b|cannabis"),
    ("Ecstasy / MDMA", r"ecstasy|\bmdma\b|party drugs?"),
    ("Ketamine", r"ketamine"),
    ("Heroin", r"heroin"),
    ("Fentanyl / opioids", r"fentanyl|opioids?|opium|tramadol"),
    ("Captagon / amphetamines", r"captagon|(?<!meth)amphetamines?|yaba"),
    ("Cannabis resin / hashish", r"hashish|\bhash\b|cannabis resin"),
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
    (r"Cagayan de Oro|\bCDO\b|Misamis Oriental|Misor|Tagoloan|Iligan|Naawan|Lanao del Norte|Kolambugan|Kauswagan|Tubod|Maigo|Lala, Lanao", "Northern Mindanao (Cagayan de Oro)", 8.4822, 124.6472, "Port of Cagayan de Oro", "Mindanao"),
    (r"Tawi-Tawi|Bongao", "Tawi-Tawi", 5.0292, 119.7729, "Port of Zamboanga", "Mindanao"),
    (r"\bSulu\b|Jolo", "Sulu", 6.0520, 121.0020, "Port of Zamboanga", "Mindanao"),
    (r"Basilan", "Basilan", 6.5000, 122.0800, "Port of Zamboanga", "Mindanao"),
    (r"Zamboanga Sibugay|Olutanga", "Zamboanga Sibugay", 7.5222, 122.3150, "Port of Zamboanga", "Mindanao"),
    (r"Pagadian|Zamboanga del Sur", "Zamboanga del Sur", 7.8257, 123.4370, "Port of Zamboanga", "Mindanao"),
    (r"Zamboanga", "Zamboanga City", 6.9214, 122.0790, "Port of Zamboanga", "Mindanao"),
    (r"Davao del Sur|Sta\.? Cruz|Santa Cruz", "Davao del Sur", 6.8370, 125.4140, "Port of Davao", "Mindanao"),
    (r"General Santos|Sarangani|GenSan", "General Santos", 6.1164, 125.1716, "Port of Davao", "Mindanao"),
    (r"Cotabato|Maguindanao|Lanao del Sur|Marawi|BARMM|Bangsamoro", "BARMM / Cotabato", 7.2236, 124.2464, "Port of Davao", "Mindanao"),
    (r"Davao", "Davao City", 7.0731, 125.6128, "Port of Davao", "Mindanao"),
    (r"Mindanao", "Mindanao (unspecified)", 7.8, 124.8, "", "Mindanao"),
]
PLACES_RE = [(re.compile(p, re.I), name, lat, lon, dist, grp) for p, name, lat, lon, dist, grp in PLACES]

# --------------------------------------------------------------------------
# Countries for origin / destination. City aliases map to their country.
# --------------------------------------------------------------------------
COUNTRY_ALIASES = {
    "united states": "United States", "usa": "United States", "u.s.": "United States",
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
    # more countries
    "argentina": "Argentina", "bolivia": "Bolivia", "chile": "Chile", "paraguay": "Paraguay", "uruguay": "Uruguay",
    "venezuela": "Venezuela", "panama": "Panama", "costa rica": "Costa Rica", "guatemala": "Guatemala",
    "honduras": "Honduras", "el salvador": "El Salvador", "dominican republic": "Dominican Republic",
    "jamaica": "Jamaica", "haiti": "Haiti", "trinidad and tobago": "Trinidad and Tobago", "guyana": "Guyana",
    "suriname": "Suriname", "portugal": "Portugal", "ireland": "Ireland", "scotland": "United Kingdom",
    "england": "United Kingdom", "wales": "United Kingdom", "britain": "United Kingdom", "switzerland": "Switzerland",
    "austria": "Austria", "denmark": "Denmark", "sweden": "Sweden", "norway": "Norway", "finland": "Finland",
    "greece": "Greece", "turkey": "Turkey", "türkiye": "Turkey", "turkiye": "Turkey", "romania": "Romania",
    "bulgaria": "Bulgaria", "ukraine": "Ukraine", "russia": "Russia", "czech republic": "Czechia", "czechia": "Czechia",
    "hungary": "Hungary", "serbia": "Serbia", "albania": "Albania", "montenegro": "Montenegro", "malta": "Malta",
    "cyprus": "Cyprus", "lithuania": "Lithuania", "latvia": "Latvia", "estonia": "Estonia", "slovenia": "Slovenia",
    "slovakia": "Slovakia", "morocco": "Morocco", "algeria": "Algeria", "tunisia": "Tunisia", "libya": "Libya",
    "egypt": "Egypt", "sudan": "Sudan", "senegal": "Senegal", "guinea-bissau": "Guinea-Bissau", "mali": "Mali",
    "niger": "Niger", "cameroon": "Cameroon", "benin": "Benin", "togo": "Togo", "ivory coast": "Côte d'Ivoire",
    "côte d'ivoire": "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire", "tanzania": "Tanzania", "mozambique": "Mozambique",
    "angola": "Angola", "namibia": "Namibia", "botswana": "Botswana", "madagascar": "Madagascar", "mauritius": "Mauritius",
    "israel": "Israel", "lebanon": "Lebanon", "syria": "Syria", "iraq": "Iraq", "kuwait": "Kuwait",
    "bahrain": "Bahrain", "oman": "Oman", "yemen": "Yemen", "kazakhstan": "Kazakhstan", "uzbekistan": "Uzbekistan",
    "tajikistan": "Tajikistan", "kyrgyzstan": "Kyrgyzstan", "turkmenistan": "Turkmenistan", "mongolia": "Mongolia",
    "maldives": "Maldives", "fiji": "Fiji", "samoa": "Samoa", "tonga": "Tonga", "solomon islands": "Solomon Islands",
    "vanuatu": "Vanuatu", "palau": "Palau", "east timor": "Timor-Leste", "north korea": "North Korea",
    # major ports / cities (map to country)
    "rotterdam": "Netherlands", "amsterdam": "Netherlands", "antwerp": "Belgium", "hamburg": "Germany",
    "algeciras": "Spain", "madrid": "Spain", "barcelona": "Spain", "le havre": "France",
    "marseille": "France", "paris": "France", "felixstowe": "United Kingdom", "heathrow": "United Kingdom",
    "dublin": "Ireland", "lisbon": "Portugal", "istanbul": "Turkey", "sydney": "Australia", "melbourne": "Australia",
    "brisbane": "Australia", "perth": "Australia", "auckland": "New Zealand", "mumbai": "India", "chennai": "India",
    "delhi": "India", "kolkata": "India", "karachi": "Pakistan", "lahore": "Pakistan", "colombo": "Sri Lanka",
    "port klang": "Malaysia", "johor": "Malaysia", "penang": "Malaysia", "bangkok": "Thailand", "ho chi minh": "Vietnam",
    "hanoi": "Vietnam", "haiphong": "Vietnam", "jakarta": "Indonesia", "bali": "Indonesia", "busan": "South Korea",
    "incheon": "South Korea", "seoul": "South Korea", "tokyo": "Japan", "osaka": "Japan", "narita": "Japan",
    "shenzhen": "China", "guangzhou": "China", "shanghai": "China", "beijing": "China", "taipei": "Taiwan",
    "kaohsiung": "Taiwan", "lagos": "Nigeria", "mombasa": "Kenya", "nairobi": "Kenya", "durban": "South Africa",
    "johannesburg": "South Africa", "sao paulo": "Brazil", "guayaquil": "Ecuador",
    "cartagena": "Colombia", "buenaventura": "Colombia", "bogota": "Colombia", "manzanillo": "Mexico",
    "miami": "United States", "houston": "United States", "san diego": "United States", "el paso": "United States",
    "laredo": "United States", "nogales": "United States", "puerto rico": "United States", "hawaii": "United States",
    "toronto": "Canada", "vancouver": "Canada", "montreal": "Canada", "jeddah": "Saudi Arabia", "riyadh": "Saudi Arabia",
    "abu dhabi": "United Arab Emirates", "doha": "Qatar", "dhaka": "Bangladesh", "chittagong": "Bangladesh",
    "yangon": "Myanmar", "phnom penh": "Cambodia", "vientiane": "Laos", "macao": "Macau", "shan state": "Myanmar",
}
# Nationality words used to spot where a seizure happened ("Australian Border Force", "Malaysian police").
# Philippine demonyms are deliberately excluded: "Filipino arrested in Japan" happened in Japan.
DEMONYMS = {
    "american": None, "australian": "Australia", "british": "United Kingdom", "uk": "United Kingdom",
    "indian": "India", "pakistani": "Pakistan", "sri lankan": "Sri Lanka", "bangladeshi": "Bangladesh",
    "malaysian": "Malaysia", "indonesian": "Indonesia", "thai": "Thailand", "vietnamese": "Vietnam",
    "cambodian": "Cambodia", "japanese": "Japan", "korean": "South Korea", "south korean": "South Korea",
    "taiwanese": "Taiwan", "chinese": "China", "singaporean": "Singapore", "spanish": "Spain", "italian": "Italy",
    "french": "France", "german": "Germany", "dutch": "Netherlands", "belgian": "Belgium", "irish": "Ireland",
    "portuguese": "Portugal", "greek": "Greece", "turkish": "Turkey", "colombian": "Colombia",
    "ecuadorian": "Ecuador", "mexican": "Mexico", "brazilian": "Brazil", "peruvian": "Peru", "nigerian": "Nigeria",
    "kenyan": "Kenya", "south african": "South Africa", "emirati": "United Arab Emirates", "saudi": "Saudi Arabia",
    "new zealand": "New Zealand", "canadian": "Canada", "iranian": "Iran", "afghan": "Afghanistan",
}
AGENCY_COUNTRY = [
    (r"\bNACOC\b|Narcotics Control Commission|Tema Port|Kotoka|Ghana Revenue Authority", "Ghana"),
    (r"\bGOF\b|General Operations Force|\bPDRM\b|\bMMEA\b|\bAPMM\b", "Malaysia"),
    (r"\bCBP\b|Customs and Border Protection|\bDEA\b|\bFBI\b|\bHSI\b|U\.?S\.? Coast Guard|Homeland Security", "United States"),
    (r"Australian Border Force|\bABF\b|Australian Federal Police|\bAFP\b(?=.*Australia)", "Australia"),
    (r"UK Border Force|\bBorder Force\b|National Crime Agency|\bNCA\b|HMRC", "United Kingdom"),
    (r"Guardia Civil|Policía Nacional", "Spain"), (r"Guardia di Finanza|Carabinieri", "Italy"),
    (r"Royal Malaysia(?:n)? (?:Police|Customs)|\bRMCD\b|\bAADK\b", "Malaysia"),
    (r"Central Narcotics Bureau|\bCNB\b|Immigration and Checkpoints Authority|\bICA\b", "Singapore"),
    (r"Narcotics Control Bureau|\bNCB\b|\bDRI\b|Directorate of Revenue Intelligence", "India"),
    (r"Badan Narkotika|\bBNN\b|Bea Cukai", "Indonesia"), (r"\bONCB\b", "Thailand"),
    (r"Hong Kong Customs|C&ED", "Hong Kong"), (r"Korea Customs Service", "South Korea"),
    (r"New Zealand Customs", "New Zealand"), (r"Canada Border Services|\bCBSA\b|\bRCMP\b", "Canada"),
    (r"Nigeria Customs|\bNDLEA\b", "Nigeria"), (r"\bSARS\b(?=.*(?:customs|South Africa))|\bSAPS\b", "South Africa"),
    (r"Policía Federal|Receita Federal", "Brazil"), (r"Dubai Customs|Dubai Police", "United Arab Emirates"),
]
AGENCY_COUNTRY_RE = [(re.compile(rx), c) for rx, c in AGENCY_COUNTRY]
_country_names = sorted(COUNTRY_ALIASES, key=len, reverse=True)
_country_alt = "|".join(re.escape(c) for c in _country_names)
ORIGIN_RE = re.compile(r"(?:originat(?:ed|ing) (?:from|in)|shipped from|came from|coming from|arriv(?:ed|ing) from|from)\s+(?:the\s+)?(" + _country_alt + r")\b", re.I)
DEST_RE = re.compile(r"(?:bound for|destined (?:for|to)|en route to|headed (?:for|to)|intended for|consigned to)\s+(?:the\s+)?(" + _country_alt + r")\b", re.I)
PH_LINK_RE = re.compile(r"Philippin|Filipin|\bPinoy|\bPinay|Manila|Mindanao|Cebu|Davao|\bNAIA\b", re.I)
PH_LOCATED_RE = re.compile(r"in (?:the )?Philippines|in Manila|Philippine (?:Customs|authorities|police|coast guard|navy|drug|port)|"
                           r"Bureau of Customs|\bPDEA\b|\bPNP\b|\bNAIA\b|\bPCG\b|Philippine National Police", re.I)
PH_ORIGIN_RE = re.compile(r"(?:from|originat\w* (?:from|in)|shipped from|exported from|sent from|left|departed)\s+(?:the\s+)?(?:Philippines|Manila|Cebu|Davao|Clark)", re.I)
# Signs that a seizure abroad has a Philippine origin even when the report never says "from the Philippines".
PH_ORIGIN_SIGNS = [
    ("Route via the Philippines", r"(?:flight|flew|arriv\w*|travel\w*|came|coming|departed|transit\w*|stopover|connecting)\s+(?:\w+\s+){0,3}(?:from|via|through|in)\s+(?:Manila|Cebu|Clark|Davao|Iloilo|the Philippines)|via Manila|Manila-(?:originating|origin)|from NAIA"),
    ("Philippine carrier", r"Philippine Airlines|\bPAL flight|Cebu Pacific|PAL Express|AirAsia Philippines"),
    ("Philippine-flagged vessel / crew", r"Philippine-flagged|Philippine[- ]registered|Filipino crew|Philippine crew"),
    ("Philippine national involved", r"\bFilipin[oa]s?\b|\bPinoy\b|\bPinay\b|Philippine (?:national|citizen|passport|man|woman|courier|passenger|traveller|traveler)s?|\bOFWs?\b|overseas Filipino"),
]
PH_ORIGIN_SIGNS_RE = [(n, re.compile(rx, re.I)) for n, rx in PH_ORIGIN_SIGNS]


def ph_origin_basis(text, org=""):
    """Why a foreign seizure counts as 'from the Philippines' ('' if it does not)."""
    if org == "Philippines":
        return "Stated origin: the Philippines"
    for name, rx in PH_ORIGIN_SIGNS_RE:
        if rx.search(text or ""):
            return name
    return ""


_dem_alt = "|".join(re.escape(d) for d in sorted(DEMONYMS, key=len, reverse=True))
LOC_RE = re.compile(r"\b(" + _country_alt + "|" + _dem_alt + r")\b", re.I)
SEIZURE_PLACE_RE = re.compile(r"\b(" + _country_alt + r")\b[\w\s'-]{0,25}?\b(?:seizure|haul|bust|raid|interception|drug seizure)s?\b", re.I)
IN_PLACE_RE = re.compile(r"\b(?:in|at|off|near)\s+(?:the\s+)?(" + _country_alt + r")\b", re.I)
PH_PLACE_DEST_RE = re.compile(r"bound for\s+[A-Z][\w .'-]*(?:City|Cavite|Batangas|Pampanga|Philippines)", re.I)

# --------------------------------------------------------------------------
# Value (PHP) and quantity
# --------------------------------------------------------------------------
VALUE_RE = re.compile(
    r"(?<![A-Za-z])(?:₱|PHP|Php|PhP|P)\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"\s*-?\s*(billion|million|thousand|bilyon|milyon|B|M|K)?(?![A-Za-z])")
MULT = {"billion": 1e9, "bilyon": 1e9, "b": 1e9, "million": 1e6, "milyon": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}

QTY_UNITS = (r"metric tons?|tonnes?|tons?|toneladas?|kilogrammes?|kilograms?|kilogramos?|quilos?|kilos?|kgs?|grammes?|grams?|gramos?|gms?|g(?![a-z])|"
             r"reams?|master ?cases?|master ?boxes?|cases?|boxes|cartons?|cartones|packs?|packets?|bungkus|sachets?|"
             r"sticks?|batang|cigarettes|cigars|sacks?|bags|container vans?|containers?|liters?|litres?|litros?|"
             r"pieces|pcs|units|tablets|pills|capsules|bottles|heads|bales|bricks|blocks|packages|parcels")
QTY_RE = re.compile(
    r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+(?!\.?\d)|\d+(?:[.,]\d+)?)\s*-?\s*"
    r"(?:(million|thousand|juta|ribu|mil|lakh|crore)\s+)?(?:(?:of|de)\s+)?"
    r"(" + QTY_UNITS + r")\b", re.I)
UNIT_NORM = [
    (r"metric tons?|tonnes?|tons?|toneladas?", "t"), (r"kilogrammes?|kilograms?|kilogramos?|quilos?|kilos?|kgs?", "kg"),
    (r"grammes?|grams?|gramos?|gms?|g", "g"), (r"reams?", "reams"), (r"master ?cases?|master ?boxes?", "master cases"),
    (r"cases?", "cases"), (r"boxes|cartons?|cartones", "boxes"), (r"packs?|packets?|bungkus|sachets?", "packs"),
    (r"sticks?|batang|cigarettes", "sticks"), (r"cigars", "cigars"), (r"sacks?|bags", "sacks/bags"),
    (r"container vans?|containers?", "containers"), (r"liters?|litres?|litros?", "litres"), (r"pieces|pcs|units", "pieces"),
    (r"tablets|pills|capsules", "tablets"), (r"bottles", "bottles"), (r"heads", "heads"), (r"bales", "bales"),
    (r"bricks|blocks", "bricks"), (r"packages|parcels", "packages"),
]

CONVEYANCE = [
    ("Air passenger", r"passenger|luggage|baggage|Terminal [1-3]|check-?in"),
    ("Air cargo / parcel", r"parcel|courier|postal|air cargo|balikbayan|inbound shipment|abandoned shipment"),
    ("Sea container", r"containers?|container vans?|\bport\b|shipment|vessel from"),
    ("Small vessel / maritime", r"motorbanca|motorboat|\bbanca\b|watercraft|boat|vessel|off the coast|waters off|seaborne|maritime"),
    ("Land / warehouse", r"warehouse|truck|\bvan\b|cold storage|checkpoint|storage facility|raid"),
]
CONVEYANCE_RE = [(n, re.compile(rx, re.I)) for n, rx in CONVEYANCE]

SEIZURE_RE = re.compile(r"incaut|decomis|aseguran|aseguró|asegura\b|interceptan|confiscan|apreend|apreensão|apreensões|saisi|saisie|confisqu|disita|menyita|penyitaan|digagalkan|menggagalkan|gagalkan|amankan|diamankan|dirampas|merampas|rampasan|thu giữ|tịch thu|bắt giữ|phát hiện|查獲|查获|緝獲|缉获|截獲|截获|檢獲|检获|起獲|起获|沒收|没收|押収|摘発|적발|압수|ضبط|حجز|مصادرة|إحباط|изъял|изъят|изъяти|задержан|пресечен|ele geçir|yakalandı|el konuldu|onderschept|in beslag|beslaglegging|aangetroffen|beschlagnahm|sichergestellt|abgefangen|stellt\b.{0,60}\bsicher\b|stellen\b.{0,60}\bsicher\b|Sicherstellung|sequestr|intercettat|ยึด|จับกุม|seiz|confiscat|intercept|\bnab|haul|foil|\bbust|recover|nasabat|kumpiska|apprehen|forfeit|thwart|uncover|\bfinds?\b|\bfound\b|discover|offload|detect|\bcaught\b|\braid", re.I)
ARREST_RE = re.compile(r"arrest|nabbed|detained|charged", re.I)
GEOPOLITICS_RE = re.compile(r"Ayungin|Scarborough|West Philippine Sea|South China Sea|Second Thomas|resupply mission|Spratly", re.I)
EXCLUDE_RE = re.compile(r"destroy|destruction|condemn|disposal|auction|\bburn|incinerat|donat|distribut", re.I)
COURT_RE = re.compile(r"\bcourt\b|\btrial\b|convict|sentenc|\bjailed\b|\bacquit|\bverdict|\bappeal|\bplead|\bguilty\b|\bindict|\bextradit|\bICC\b", re.I)
# Follow-up stories about an earlier seizure: dropped even when they mention "seized" / "intercepted".
FOLLOW_UP_RE = re.compile(r"\bdestroy(?:s|ed)\b|\bdestruction\b|\bincinerat|\bburn(?:s|ed|t) (?:\w+ ){0,3}(?:seized|confiscated|drugs|contraband)|\bno charges\b|\b(?:one|two|\d+) (?:week|month)s? after\b|\bnot linked\b|\bwatched after\b|\brevok|permit (?:cancel|revok)|cancel\w* (?:\w+ ){0,3}permit|\bthis time\b|"
                          r"\bbefore seizure\b|(?:orders?|begins?|launch\w*|opens?|starts?)\s+(?:an?\s+)?(?:\w+\s+)?probe\b|\bprobe (?:underway|launched)\b|^\W*(?:\w+\s+){0,2}probe into\b|\bcompensation\b|\bhands? over seized\b|"
                          r"\bto distribute seized\b|\bstore and maintain\b", re.I)
NOT_A_SEIZURE_RE = re.compile(r"fake (?:\w+ )?identit|identity fraud|\bimpersonat|\bvows?\b|\bwarns?\b|\burges?\b|\bplans?\b|\bseeks?\b|\beyes\b|\bintensif|crackdown|\bcampaign|\bdrive\b|"
                              r"\bregrets?\b|\blaments?\b|\breacts?\b|\bdenies\b|\bdeny\b|\bcondemns?\b|\bslams?\b|\bprobe[ds]?\b|\bprobing\b|investigat|\blinked to\b.*\bprobed?\b|"
                              r"\btrial\b|\bcourt\b|\bICC\b|\bprobe\b|\bhearing\b|\bsenate\b|\bsenator|\bcongress|\bbill\b|\blaw\b|"
                              r"sentenc|convict|\bjail|acquit|\bverdict|\bappeal|\bpolicy|\bmeasures?\b|\bguidelines?\b|"
                              r"\bwebinar|\bforum\b|\bsummit|\bMOU\b|\bMOA\b|\bpartnership|\btraining\b|\bworkshop|\binterview|\bopinion|\beditorial|\bcolumn\b", re.I)
SUMMARY_RE = re.compile(r"\bin (?:January|February|March|April|May|June|July|August|September|October|November|December)(?: 20\d\d)?\W*$|\b(?:last|past) (?:month|week|\d+ (?:days|weeks|months))\b|delivering results|announces? record|\bHow (?:\w+ ){0,3}helped smuggle\b|since the (?:start|beginning)|this summer|this (?:fiscal )?year|\bFY ?\d|fiscal year|\breports? (?:shows?|reveals?)\b|as (?:\w+ )?(?:busts|seizures) (?:jump|rise|surge|soar)|bringing (?:\w+ ){0,4}to\b|most seizures|raps vs \d{2,}|against \d{3,} |\d{3,} (?:people|persons|suspects) (?:arrested|charged)|last year|vorig jaar|l'an dernier|l'année dernière|el año pasado|ano passado|neared \d|record (?:year|high)|\bin 20\d\d\b(?! (?:operation|raid))|this year|so far|since january|year-to-date|\bytd\b|first (?:quarter|half|semester)|in \d+ years|record[- ]high|total seizures?|\bannual\b|accomplishments?", re.I)


def first_match(regex_list, text):
    """Return the name whose regex matches earliest in text, or None."""
    best = None
    for name, rx in regex_list:
        m = rx.search(text)
        if m and (best is None or m.start() < best[1]):
            best = (name, m.start())
    return best[0] if best else None


GENERAL = "General merchandise & misdeclared goods"


# Broad words, used only when no specific commodity is named ("Over 6 kg drugs seized", "seize cash").
CATEGORY_HINTS = [(c, re.compile(rx, re.I)) for c, rx in [('Illegal drugs', '\\bdrugs?\\b|narcotics?|psychotropic'), ('Currency & precious metals', '\\bcash\\b|\\bgold\\b|\\bsilver\\b'), ('Vehicles & machinery', '\\bdrones?\\b|spare parts|auto parts'), ('Pharmaceuticals & chemicals', 'chemicals?|\\bpills\\b(?! of)'), ('Wildlife & natural resources', '\\bskins?\\b|\\bhides?\\b|\\blogs?\\b|\\bbirds?\\b|timber'), ('General merchandise & misdeclared goods', '\\bphones?\\b|electronics?|consumer goods|alcohol'), ('Fuel & petroleum', '\\boil\\b(?= (?:tanker|smuggl|worth))')]]


def category(title, summary=""):
    specific = [c for c in CATEGORIES_RE if c[0] != GENERAL]
    for text in (title, summary):
        hit = first_match(specific, text)
        if hit:
            return hit
    for text in (title, summary):
        hit = first_match(CATEGORY_HINTS, text)
        if hit:
            return hit
    if first_match([c for c in CATEGORIES_RE if c[0] == GENERAL], f"{title} {summary}"):
        return GENERAL
    return "Other / unspecified"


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
    raw_num, mult, raw = m.group(1), (m.group(2) or "").lower(), m.group(3).lower()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw_num):          # 80.000 batang (dot as thousands separator)
        raw_num = raw_num.replace(".", "")
    elif re.fullmatch(r"\d+,\d{1,2}", raw_num):                 # 12,7 juta (comma as decimal)
        raw_num = raw_num.replace(",", ".")
    num = float(raw_num.replace(",", "")) * {"million": 1e6, "juta": 1e6, "mil": 1e6, "thousand": 1e3, "ribu": 1e3, "lakh": 1e5, "crore": 1e7}.get(mult, 1)
    unit = next((u for rx, u in UNIT_NORM if re.fullmatch(rx, raw, re.I)), raw)
    kg = num if unit == "kg" else num / 1000 if unit == "g" else num * 1000 if unit == "t" else None
    return num, unit, (round(kg, 3) if kg is not None else None)


# Places whose mapping was corrected: stored records with the old mapping are re-mapped from their headline.
# (pattern in headline, location it was wrongly given)
PLACE_FIXES = [(re.compile(r"Lanao del Norte", re.I), "BARMM / Cotabato")]


def place(text):
    for rx, name, lat, lon, dist, grp in PLACES_RE:
        if rx.search(text or ""):
            return {"location": name, "lat": lat, "lon": lon, "district": dist, "island_group": grp}
    return {"location": "", "lat": None, "lon": None, "district": "", "island_group": ""}


def origin(text, allow_ph=False):
    for m in ORIGIN_RE.finditer(text or ""):
        c = COUNTRY_ALIASES[m.group(1).lower()]
        if c != "Philippines" or allow_ph:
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


# --------------------------------------------------------------------------
# Money in any major currency. Rates to USD are approximate and live in
# collector/config/sources.json ("usd_rates") so they can be edited.
# --------------------------------------------------------------------------
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_MUL = r"\s*-?\s*((?i:billion|million|thousand|trillion|bilion|miliar|triliun|juta|ribu|mil|bn|mn|m|b|k|crore|cr|lakh|lac|bilyon|milyon))?(?![A-Za-z])"
MONEY_PATTERNS = [
    ("USD", r"(?:US\$|USD\s?|U\.S\.\s?\$)" + _NUM + _MUL),
    ("AUD", r"(?:A\$|AU\$|AUD\s?)" + _NUM + _MUL), ("NZD", r"(?:NZ\$|NZD\s?)" + _NUM + _MUL),
    ("CAD", r"(?:C\$|CA\$|CAD\s?)" + _NUM + _MUL), ("SGD", r"(?:S\$|SGD\s?)" + _NUM + _MUL),
    ("HKD", r"(?:HK\$|HKD\s?)" + _NUM + _MUL), ("TWD", r"(?:NT\$|TWD\s?)" + _NUM + _MUL),
    ("PHP", r"(?:₱|PHP\s?|Php\s?|PhP\s?)" + _NUM + _MUL),
    ("EUR", r"(?:€\s?|EUR\s?)" + _NUM + _MUL), ("EUR", _NUM + _MUL + r"\s*euros?\b"),
    ("GBP", r"(?:£\s?|GBP\s?)" + _NUM + _MUL), ("GBP", _NUM + _MUL + r"\s*pounds?\b(?! of)"),
    ("MYR", r"(?:RM\s?|MYR\s?)" + _NUM + _MUL), ("INR", r"(?:₹\s?|Rs\.?\s?|INR\s?)" + _NUM + _MUL),
    ("INR", _NUM + _MUL + r"\s*rupees?\b"), ("IDR", r"(?:Rp\.?\s?|IDR\s?)(\d+,\d{1,2})\s*((?i:miliar|juta|triliun|ribu))"), ("IDR", r"(?:Rp\.?\s?|IDR\s?)" + _NUM + _MUL),
    ("THB", _NUM + _MUL + r"\s*baht\b"), ("JPY", r"(?:¥\s?|JPY\s?)" + _NUM + _MUL), ("JPY", _NUM + _MUL + r"\s*yen\b"),
    ("KRW", _NUM + _MUL + r"\s*won\b"), ("NGN", r"(?:₦\s?|N(?=\d))" + _NUM + _MUL), ("NGN", _NUM + _MUL + r"\s*naira\b"),
    ("AED", r"(?:AED\s?|Dh\s?)" + _NUM + _MUL), ("AED", _NUM + _MUL + r"\s*dirhams?\b"),
    ("ZAR", _NUM + _MUL + r"\s*rand\b"), ("CNY", _NUM + _MUL + r"\s*yuan\b"), ("VND", _NUM + _MUL + r"\s*(?:dong|VND)\b"),
    ("PKR", r"PKR\s?" + _NUM + _MUL),
    ("BRL", r"R\$\s?" + _NUM + _MUL), ("ZAR", r"(?<![A-Za-z$])R\s?(\d+(?:[.,]\d+)?)\s*-?\s*((?i:billion|million|bn|mn|m))(?![A-Za-z])"), ("BDT", r"(?:Tk\.?\s?|৳\s?|BDT\s?)" + _NUM + _MUL), ("GHS", r"(?:GH₵\s?|GH¢\s?|GHS\s?|GHC\s?)" + _NUM + _MUL), ("GHS", _NUM + _MUL + r"\s*cedis?\b"),
]
MONEY_RE = [(cur, re.compile(r"(?<![A-Za-z])" + rx)) for cur, rx in MONEY_PATTERNS]
# Amounts that are payments, not the value of the seized goods ("paid US$49,500 to book a jet").
NOT_SEIZURE_VALUE_RE = re.compile(r"(?:\bpaid|\bpay(?:s|ing)?|\bbribes?|\bfined?|\bfines\b|\breward|\bbounty|\bfees?\b|\bbook(?:ing|ed)?\b|\bransom|\bbail|\bsalary|\bcost of)\W+(?:\w+\W+){0,3}$", re.I)
DOLLAR_RE = re.compile(r"(?<![A-Z])\$\s?" + _NUM + _MUL)
RUPEE_BY_COUNTRY = {"Pakistan": "PKR", "Sri Lanka": "LKR", "Nepal": "NPR", "Mauritius": "MUR", "Seychelles": "SCR"}
COUNTRY_CANON = {"Hong Kong, China": "Hong Kong", "Hong Kong SAR": "Hong Kong", "Macao, China": "Macau", "Macao": "Macau",
                 "Taiwan, China": "Taiwan", "Republic of Korea": "South Korea", "Korea": "South Korea", "Viet Nam": "Vietnam",
                 "Türkiye": "Turkey", "Russian Federation": "Russia", "Czechia": "Czech Republic", "UAE": "United Arab Emirates",
                 "USA": "United States", "UK": "United Kingdom", "Ivory Coast": "Côte d'Ivoire"}


def canon_country(c):
    """One name per country; regional labels (e.g. 'Regional (Europe)') are not a seizure country."""
    c = COUNTRY_CANON.get(c or "", c or "")
    return "" if c.startswith("Regional") or c in ("International", "Global") else c


DOLLAR_BY_COUNTRY = {"Australia": "AUD", "New Zealand": "NZD", "Canada": "CAD", "Singapore": "SGD",
                     "Hong Kong": "HKD", "Taiwan": "TWD", "Jamaica": "JMD", "Trinidad and Tobago": "TTD", "Fiji": "FJD",
                     "Brunei": "BND", "Namibia": "NAD", "Barbados": "BBD", "Belize": "BZD", "Guyana": "GYD"}
MULT2 = dict(MULT, bn=1e9, mn=1e6, crore=1e7, cr=1e7, lakh=1e5, lac=1e5, trillion=1e12, bilion=1e9, miliar=1e9, triliun=1e12, juta=1e6, ribu=1e3, mil=1e6)
# "mil" means million in Malaysian/English news (RM100mil) but thousand in Spanish/Portuguese (R$ 300 mil).
MIL_THOUSAND = {"BRL", "MXN", "ARS", "COP", "CLP", "PEN", "EUR"}


def _amount(m, num_group=1, cur=""):
    raw, mul = m.group(num_group), (m.group(num_group + 1) or "").lower()
    if cur in ("IDR", "MYR") and mul in ("juta", "miliar", "triliun", "ribu", "bilion") and re.fullmatch(r"\d+,\d{1,2}", raw):
        raw = raw.replace(",", ".")          # Indonesian/Malay decimal comma: "Rp 1,2 miliar"
    num = float(raw.replace(",", ""))
    if mul == "mil" and cur in MIL_THOUSAND:
        return num * 1e3
    return num * MULT2.get(mul, 1)


def money(title, summary="", ph_context=True, source_country=""):
    """Return (amount, currency) for the first stated value, preferring the headline."""
    for text in (title, summary):
        text = text or ""
        hits = []
        for cur, rx in MONEY_RE:
            for m in rx.finditer(text):
                hits.append((m.start(), _amount(m, 1, cur), cur))
        for m in DOLLAR_RE.finditer(text):
            if not any(abs(h[0] - m.start()) <= 3 for h in hits):
                hits.append((m.start(), _amount(m), DOLLAR_BY_COUNTRY.get(source_country, "USD")))
        if ph_context:
            for m in VALUE_RE.finditer(text):
                if not any(abs(h[0] - m.start()) <= 4 for h in hits):
                    num = float(m.group(1).replace(",", "")) * MULT.get((m.group(2) or "").lower(), 1)
                    hits.append((m.start(), num, "PHP"))
        hits = [h for h in sorted(hits) if h[1] >= 1000 and not NOT_SEIZURE_VALUE_RE.search(text[max(0, h[0] - 40):h[0]])
                and not (h[2] == "ZAR" and source_country not in ("South Africa", "Namibia", "Lesotho", "Eswatini"))]
        if hits:
            return round(hits[0][1], 2), hits[0][2]
    return None, ""


WORLD_AGENCIES = [
    ("Customs / border agency", r"\bRevenue officers?\b|Revenue Commissioners|\bDRI\b|Directorate of Revenue Intelligence|\bCBIC\b|\bBSF\b|Border Security Force|\bBGB\b|\bICA\b|\bFBR\b|\bZATCA\b|\bNCS\b|Nigeria Customs|\bKRA\b|\bSARS\b|Border Force|\bABF\b|\bCBSA\b|\bCBP\b|\bHMRC\b|\bC&ED\b|Excise|Guardia Civil|\bGNR\b|\bJKDM\b|\bAADK\b|\bMMEA\b|\bAPMM\b|Frontier Corps|\bRangers\b|[Aa]duana|[Aa]lfândega|[Rr]eceita [Ff]ederal|[Dd]ouane|[Bb]ea [Cc]ukai|[Kk]astam|[Hh]ải quan|海關|海关|税関|세관|관세청|جمارك|[Тт]аможн|[Gg]ümrük|[Zz]oll\b|[Dd]ogana|[Gg]uardia di [Ff]inanza|ศุลกากร|[Cc]ustoms|Border Force|Border Protection|\bCBP\b|\bCBSA\b|\bABF\b|Border Guard|Revenue|\bHMRC\b|\bDRI\b|Bea Cukai"),
    ("Police / drug agency", r"\bCISF\b|\bNCB\b|Narcotics Control Bureau|\bANF\b|Anti-Narcotics Force|\bFIA\b|\bBNN\b|\bCNB\b|\bNDLEA\b|\bDNC\b|\bDEA\b|\bHSI\b|\bFBI\b|\bRCMP\b|\bAFP\b(?=.{0,40}(?:Australia|Federal))|Australian Federal Police|\bNCA\b|National Crime Agency|\bPSNI\b|\bGarda[ií]?\b|\bCarabinieri\b|\bGendarmerie\b|\bSTF\b|\bCID\b|\bNIA\b|\bEFCC\b|\bNAFDAC\b|\bcops?\b|[Pp]olice|\bGOF\b|General Operations Force|\bPDRM\b|\bNACOC\b|[Pp]olic[ií]a|[Pp]olícia|[Pp]olizia|[Pp]olizei|[Pp]olitie|[Pp]olis|[Pp]olisi|công an|警方|警察|경찰|شرطة|[Пп]олици|[Пп]олиц|[Pp]olis\b|[Pp]olice|\bDEA\b|\bFBI\b|\bHSI\b|Narcotics|Drug Enforcement|\bNCB\b|\bCNB\b|\bNCA\b|Guardia Civil|Carabinieri|\bBNN\b|\bNDLEA\b|\bAADK\b|Anti-Narcotics|gendarmerie|Gendarmerie|Europol|Interpol|INTERPOL"),
    ("Navy / coast guard / military", r"[Nn]avy|[Nn]aval|[Cc]oast [Gg]uard|[Mm]ilitary|[Aa]rmy|[Mm]arines|[Aa]rmed [Ff]orces|Frontex"),
    ("Wildlife / environment agency", r"[Ww]ildlife (?:Service|Department|authority)|Forest Department|Fish and Wildlife|\bKWS\b"),
]
WORLD_AGENCIES_RE = [(n, re.compile(rx)) for n, rx in WORLD_AGENCIES]


def world_agencies(text):
    found = sorted((m.start(), n) for n, rx in WORLD_AGENCIES_RE for m in [rx.search(text)] if m)
    return list(dict.fromkeys(n for _, n in found))


NATIONALITY_RE = re.compile(r"\b[A-Z][a-z]+(?:-[A-Z][a-z]+)?\s+(?:nationals?|citizens?|passengers?|man|woman|men|women|suspects?|couriers?|traffickers?|crew|boats?|vessels?|ships?|dhows?|trawlers?|trucks?|-flagged \w+)\b|\b(?:are|were|is)\s+[A-Z][a-z]+\s+nationals?\b")


PH_SIGN_RE = re.compile(r"\bBOC\b|\bBoC\b|Bureau of Customs|\bPDEA\b|\bPNP\b|\bNBI\b|\bPCG\b|\bNAIA\b|\bCIDG\b|\bPNP-|"
                        r"(?<![A-Za-z])(?:P|₱|PHP\s?)\d|\bpesos?\b|\bBarangay\b|\bbrgy\b|Mindanao|Luzon|Visayas", re.I)
def foreign_subject(title):
    """'Malaysia foils ...', 'Peru airport thwarts ...', 'Japan Customs finds ...': a foreign country acting as the subject."""
    m = re.match(r"^(?:[^:]{0,80}:\s*)?(?:the\s+)?([A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*){0,2})(?:'s)?(?:\s+[A-Za-z]+){0,3}?\s+"
                 r"(?:seiz|foil|intercept|thwart|nab|arrest|confiscat|find|found|bust|catch|caught|stop)", title)
    if not m:
        return ""
    words = m.group(1).split()
    for n in range(len(words), 0, -1):
        c = COUNTRY_ALIASES.get(" ".join(words[:n]).lower())
        if c:
            return c
    return ""


def norm_abbrev(t):
    """'U.K.' / 'U.S.' / 'U.A.E.' -> country names, so the country rules can read them."""
    return re.sub(r"\bU\.S\.(?:A\.)?", "United States", re.sub(r"\bU\.K\.", "United Kingdom", re.sub(r"\bU\.A\.E\.", "UAE", t or "")))


def seizure_country(title, summary, ph_context, source_country, org="", dst=""):
    """Best guess of the country where the seizure was made."""
    title, summary = norm_abbrev(title), norm_abbrev(summary)
    text = f"{title}. {summary}"
    if ph_context:
        # A Philippine outlet reports a Philippine seizure unless the headline clearly places it abroad. Nationalities
        # ("Canadian parcel", "7 Chinese nabbed") and origins ("Laos drug shipment") are not the place of seizure.
        m = SEIZURE_PLACE_RE.search(title)
        if m and not re.search(r"shipment|cargo|parcel|package|consignment|from", m.group(0), re.I) and not place(title)["location"]:
            c = COUNTRY_ALIASES.get(m.group(1).lower())
            if c and c != "Philippines":
                return c
        if PH_SIGN_RE.search(title) or place(title)["location"]:
            m = IN_PLACE_RE.search(title)
            if not (m and COUNTRY_ALIASES[m.group(1).lower()] != "Philippines" and not ORIGIN_RE.search(title[max(0, m.start() - 15):m.end()])
                    and not PH_SIGN_RE.search(title[:m.start()])):
                return "Philippines"
        c = foreign_subject(title)
        if c:
            return c
        for rx, c in AGENCY_COUNTRY_RE:
            if rx.search(title) and c != "Philippines":
                return c
        m = IN_PLACE_RE.search(title)
        if m and COUNTRY_ALIASES[m.group(1).lower()] != "Philippines" and not ORIGIN_RE.search(title[max(0, m.start() - 15):m.end()]):
            return COUNTRY_ALIASES[m.group(1).lower()]
        m = SEIZURE_PLACE_RE.search(title)
        if m and not re.search(r"shipment|cargo|parcel|package|consignment|from", m.group(0), re.I):
            c = COUNTRY_ALIASES.get(m.group(1).lower())
            if c:
                return c
        return "Philippines"
    # A place stated with the seizure itself wins ("Laos meth seizure", "seized in Laos", "at Rotterdam port").
    m = SEIZURE_PLACE_RE.search(title)
    if m:
        c = COUNTRY_ALIASES.get(m.group(1).lower())
        if c and c != "Philippines" and not place(title)["location"]:
            return c
    if ph_context and place(title)["location"]:
        return "Philippines"
    m = IN_PLACE_RE.search(title)
    if m and COUNTRY_ALIASES[m.group(1).lower()] != "Philippines" and not ORIGIN_RE.search(title[max(0, m.start() - 15):m.end()]):
        return COUNTRY_ALIASES[m.group(1).lower()]
    if PH_LOCATED_RE.search(title):
        return "Philippines"
    for rx, c in AGENCY_COUNTRY_RE:
        if rx.search(title):
            return c
    skip = [m.span() for m in NATIONALITY_RE.finditer(text)]
    for rx in (ORIGIN_RE, DEST_RE):
        skip += [m.span() for m in rx.finditer(text)]
    m = IN_PLACE_RE.search(title)
    if m and not any(a <= m.start() < b for a, b in skip):
        c = COUNTRY_ALIASES[m.group(1).lower()]
        return c
    for part in (title, summary):
        off = 0 if part is title else len(title) + 2
        for m in LOC_RE.finditer(part or ""):
            if any(a <= m.start() + off < b for a, b in skip):
                continue
            w = m.group(1).lower()
            c = COUNTRY_ALIASES.get(w) or DEMONYMS.get(w)
            if c and c != "Philippines":
                return c
            if c == "Philippines" and part is title and not PH_ORIGIN_RE.search(title):
                return "Philippines"
    if ph_context:
        return "Philippines"
    return source_country if source_country and source_country != "International" else ""


# --------------------------------------------------------------------------
# Customs / international illicit trade test. A record is kept only when the
# report shows a customs, border or cross-border trade dimension.
# --------------------------------------------------------------------------
TRADE_SIGNS = [
    ("Customs / border agency", r"Bureau of Customs|\bBOC\b|\bBoC\b|[Cc]ustoms|Border Force|Border Protection|\bCBP\b|\bCBSA\b|\bABF\b|Border Guard|border police|port police|Revenue Service|\bHMRC\b|\bDRI\b|Bea Cukai"),
    ("Smuggling / contraband", r"smuggl|contraband|misdeclar|undeclared|illicit trade|illegal(?:ly)? import|technical smuggling|economic sabotage|unregistered imported|untaxed|without (?:import )?permits?"),
    ("Import / export shipment", r"\bimport|\bexport|shipment|consignment|containers?\b|container vans?|cargo|parcel|courier|balikbayan|freight|bill of lading|transship|re-export"),
    ("Port / airport / border", r"\bports?\b|seaport|airport|\bNAIA\b|terminal [1-3]|wharf|pier\b|harbou?r|border crossing|\bborder\b|checkpoint at the border|free ?port|freeport|international container"),
    ("Maritime interdiction", r"(?:off|waters off|at sea|high seas|vessel|motorboat|motorbanca|banca|watercraft|ship|boat)\b.{0,60}(?:intercept|seiz|board|apprehend)|(?:intercept|seiz)\w*.{0,60}(?:vessel|motorboat|motorbanca|watercraft|boat|ship)\b"),
    ("Cross-border route", r"bound for|destined (?:for|to)|en route to|originat\w* (?:from|in)|shipped from|arriv\w* from|flight from|from abroad|overseas|cross-border|transnational|international (?:drug|trafficking|syndicate|smuggling)"),
    ("Wildlife / CITES trade", r"CITES|wildlife traffick|ivory|pangolin|rhino horn|endangered species"),
    ("Customs / cross-border (local language)", r"\bpuerto|\bporto\b|\bporti\b|\bport (?:de|du|d')|Guardia di Finanza|Guardia Civil|Receita|frontera|aduana|contrabando|aeropuerto|frontera|importaci|exportaci|cargamento|contenedor|alfândega|alfandega|receita federal|aeroporto|fronteira|contêiner|douane|contrebande|aéroport|frontière|conteneur|cargaison|bea cukai|kastam|penyelundupan|selundup|pelabuhan|bandara|lapangan terbang|perbatasan|sempadan|kontainer|hải quan|buôn lậu|cảng|sân bay|biên giới|海關|海关|走私|港口|機場|机场|邊境|边境|貨櫃|集装箱|進口|进口|税関|密輸|空港|세관|밀수|공항|항만|관세청|جمارك|الجمارك|تهريب|ميناء|مطار|منفذ|таможн|контрабанд|аэропорт|границ|gümrük|kaçak|liman|havalimanı|smokkel|haven|luchthaven|douane|zoll|schmuggel|hafen|flughafen|dogana|doganal|contrabbando|ศุลกากร|ลักลอบ|ท่าเรือ|สนามบิน|ชายแดน"),
]
TRADE_SIGNS_RE = [(n, re.compile(rx, re.I)) for n, rx in TRADE_SIGNS]
DOMESTIC_ONLY_RE = re.compile(r"buy-?bust|drug den|drug pusher|street[- ]level|sachets?|tokhang|marijuana (?:plantation|eradication)|cultivat|drug user|anti-illegal drugs? operation in (?:barangay|brgy)", re.I)


def trade_basis(text):
    """Why a seizure is customs / international-trade related ('' if it is not)."""
    for name, rx in TRADE_SIGNS_RE:
        if rx.search(text or ""):
            return name
    return ""


ADJ_SEIZED_RE = re.compile(r"\b(?:into|of|on|over|to|about|behind|after|the|a|an|its|their)\s+(?:foiled|intercepted|seized|confiscated|thwarted)\s+(?=[A-Za-z'‘])", re.I)


def seizure_act(title):
    """True when the headline reports the act of seizing (a verb), not only a 'seized ...' / 'foiled ...' item it talks about."""
    t = ADJ_SEIZED_RE.sub(" ", title)
    if re.search(r"announc\w* (?:the )?seizure|reports? (?:a |the )?seizure", t, re.I):
        return True
    t = re.sub(r"\bseizures?\b|\bconfiscations?\b|\binterceptions?\b", " ", t, flags=re.I)
    return bool(SEIZURE_RE.search(t))


def is_relevant(title, summary, ph_context=True, world=True):
    text = f"{title} {summary}"
    # The headline itself must report a seizure / interception (summaries can carry other stories).
    # An arrest counts only with a stated quantity, or a Filipino carrying a clearly named contraband commodity.
    strong = category(title) in ("Illegal drugs", "Cigarettes & tobacco", "Vapes & e-cigarettes", "Firearms & explosives",
                                 "Wildlife & natural resources", "Currency & precious metals")
    if not SEIZURE_RE.search(title) and not (ARREST_RE.search(title) and (QTY_RE.search(title) or (ph_origin_basis(title) and strong))):
        return False, "no seizure in headline"
    if COURT_RE.search(title):
        return False, "court / case news about an older seizure"
    if FOLLOW_UP_RE.search(title):
        return False, "follow-up story about an earlier seizure"
    specific = bool(re.search(r"seizure|haul", title, re.I) and (QTY_RE.search(title) or money(title, "")[0])) and not SUMMARY_RE.search(title)
    if NOT_A_SEIZURE_RE.search(title) and not seizure_act(title) and not (specific and not re.search(r"\bvows?\b|\bslams?\b|\bdenies\b|\bfake\b", title, re.I)):
        return False, "statement / policy news"
    if EXCLUDE_RE.search(title) and not re.search(r"seiz|intercept|confiscat", title, re.I):
        return False, "destruction/disposal"
    if GEOPOLITICS_RE.search(title):
        return False, "maritime dispute incident, not illicit trade"
    if SUMMARY_RE.search(title) and not re.search(r"\b\d+(?:st|nd|rd|th) such\b", title):
        return False, "aggregate statistics"
    if not world and not ph_context and not PH_LINK_RE.search(text):
        return False, "no Philippine link"
    if re.search(r"seiz\w* (?:power|control|the moment|opportunit|initiative)|seizures? (?:disorder|in (?:patients|children|dogs))|epilep", text, re.I):
        return False, "not a contraband seizure"
    cat = category(title, summary)
    if cat == "Other / unspecified" and not re.search(r"smuggl|contraband", text, re.I):
        return False, "no commodity"
    basis = trade_basis(text) or ph_origin_basis(text)
    if not basis:
        return False, "no customs / international trade link"
    if DOMESTIC_ONLY_RE.search(title) and not re.search(r"smuggl|customs|import|shipment|port|airport|border|vessel", text, re.I):
        return False, "domestic enforcement only"
    return True, ""


def extract(title, summary, ph_context=True, source_country="", rates=None):
    """Return a dict of seizure fields for one article."""
    rates = rates or {}
    text = f"{title}. {summary}"
    cat = category(title, summary)
    qty, unit, kg = quantity(text)
    org = origin(text, allow_ph=True)
    if not org and PH_ORIGIN_RE.search(text):
        org = "Philippines"
    dst = destination(text)
    country = canon_country(seizure_country(title, summary, ph_context, canon_country(source_country), org, dst))
    in_ph = country == "Philippines"
    pl = place(text) if (in_ph and (ph_context or PH_LINK_RE.search(text))) else \
        {"location": "", "lat": None, "lon": None, "district": "", "island_group": ""}
    if in_ph and org == "Philippines":
        org = ""
    basis = "" if in_ph else ph_origin_basis(text, org)
    ags = agencies(text, domestic=ph_context or in_ph) if in_ph else world_agencies(text)
    # A bare "$" is the currency of the country where the seizure was made (HK$ in Hong Kong, A$ in Australia ...).
    dollar_country = country if (country in DOLLAR_BY_COUNTRY or country == "United States") else source_country
    amount, cur = money(title, summary, ph_context=ph_context or in_ph, source_country=dollar_country)
    if cur == "INR" and country in RUPEE_BY_COUNTRY and not re.search(r"₹|\bINR\b|Indian rupee", text):
        cur = RUPEE_BY_COUNTRY[country]          # "Rs" in a Pakistani / Sri Lankan report is the local rupee
    usd = round(amount * rates[cur], 2) if amount and cur in rates else None
    php = amount if cur == "PHP" else (round(usd / rates["PHP"], 2) if usd and rates.get("PHP") else None)
    if not dst and in_ph:
        dst = "Philippines"
    if in_ph:
        scope = "Philippines"
        link = "Inbound to the Philippines" if org else "Domestic (within the Philippines)"
    elif basis:
        scope, link = "From the Philippines", "Seized abroad, originating from the Philippines"
    else:
        scope = "World"
        link = "Bound for the Philippines" if dst == "Philippines" else "Other countries"
    return {
        "scope": scope, "seizure_country": country,
        "category": cat, "detail": detail(cat, text),
        "agencies": ags,
        "agency": ags[0] if len(ags) == 1 else ("Joint: " + ", ".join(ags[:3]) if ags else "Unspecified"),
        "boc_involved": "BOC" in ags,
        "value_local": amount, "currency": cur, "value_usd": usd, "value_php": php,
        "quantity": qty, "unit": unit, "qty_kg": kg,
        **pl,
        "origin": org, "destination": dst,
        "conveyance": conveyance(text),
        "link_type": link,
        "ph_bound": dst == "Philippines",
        "ph_origin_basis": basis,
        "trade_basis": trade_basis(text) or (basis and "Cross-border route") or "",
    }
