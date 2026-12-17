#!/usr/bin/env python3
"""Collect seizure reports from reputable sources, in three scopes:

  * Philippines           - seizures made in the Philippines (all agencies, all commodities)
  * From the Philippines  - seizures made abroad of shipments originating from the Philippines
  * World                 - seizures made anywhere else in the world

Runs twice a day from GitHub Actions (00:00 and 12:00 Asia/Manila).
Standard library only: no pip install needed.

Usage:
  python collector/collect.py                      # live run
  python collector/collect.py --fixtures DIR       # offline test run: reads *.xml from DIR
  python collector/collect.py --rebuild            # rebuild outputs from the stored records only

Outputs (data/):
  seizures.json / seizures.csv        Philippines + From the Philippines (full records)
  world/YYYY-MM.json / .csv           World scope, one compact file per month
  world_index.json                    list of world months with counts
  sources.json / sources.csv          source register with accessibility status
Records older than "retention_years" (default 3) are deleted automatically on every run.
  meta.json                           run information and totals

Optional: set ANTHROPIC_API_KEY to let Claude refine the extracted fields.
"""
import argparse
import csv
import email.utils
import hashlib
import html
import collections
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract as X  # noqa: E402

START = time.monotonic()
RUN_BUDGET_MIN = 25          # GitHub job limit is 30 min; leave time to save and commit
ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "collector" / "config" / "sources.json"
SEED = ROOT / "collector" / "seed_records.json"
DATA = ROOT / "data"
WORLD = DATA / "world"
PHT = ZoneInfo("Asia/Manila")
UA = "Mozilla/5.0 (compatible; RMO-OSINT-Portal/2.1)"
GNEWS = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"
PH_EDITION = ["en-PH", "PH", "PH:en"]
TIER = {"Philippine government agency": 0, "Foreign government & international body": 1,
        "International news agency": 2, "Philippine national media": 3,
        "Specialist trade & maritime media": 4, "International media": 4}
SCOPES = ("Philippines", "From the Philippines", "World")

# Official government domains anywhere in the world are accepted automatically.
OFFICIAL_PORTALS = {"canada.ca", "rcmp.ca", "zoll.de", "bka.de", "government.nl", "politie.nl", "om.nl", "fiod.nl",
                    "belastingdienst.nl", "police.uk", "unodc.org", "wcoomd.org", "interpol.int", "europol.europa.eu",
                    "customs.govt.nz", "police.govt.nz", "abf.gov.au", "afp.gov.au", "cbp.gov", "dea.gov", "justice.gov", "ice.gov"}
def is_portal(domain):
    d = domain.lower().removeprefix("www.")
    return any(d == p or d.endswith("." + p) for p in OFFICIAL_PORTALS)


GOV_RE = re.compile(r"(^|\.)(gov|go|gob|gouv|govt|gv|government|mil)\.[a-z]{2}$|\.(gov|mil|int)$|\.europa\.eu$|\.gc\.ca$|\.admin\.ch$|(^|\.)gov\.uk$")
TLD_COUNTRY = {"ph": "Philippines", "uk": "United Kingdom", "au": "Australia", "nz": "New Zealand", "ca": "Canada",
               "in": "India", "my": "Malaysia", "sg": "Singapore", "hk": "Hong Kong", "id": "Indonesia", "th": "Thailand",
               "vn": "Vietnam", "jp": "Japan", "kr": "South Korea", "tw": "Taiwan", "cn": "China", "za": "South Africa",
               "ng": "Nigeria", "ke": "Kenya", "gh": "Ghana", "ae": "United Arab Emirates", "sa": "Saudi Arabia",
               "pk": "Pakistan", "lk": "Sri Lanka", "bd": "Bangladesh", "br": "Brazil", "ar": "Argentina", "co": "Colombia",
               "ec": "Ecuador", "mx": "Mexico", "pe": "Peru", "cl": "Chile", "es": "Spain", "fr": "France", "it": "Italy",
               "de": "Germany", "nl": "Netherlands", "be": "Belgium", "ie": "Ireland", "pt": "Portugal", "gr": "Greece",
               "tr": "Turkey", "il": "Israel", "eg": "Egypt", "ma": "Morocco", "ch": "Switzerland", "eu": "International"}

FULL_FIELDS = ["id", "scope", "date", "year", "month", "seizure_country", "category", "detail", "quantity", "unit",
               "qty_kg", "value_local", "currency", "value_usd", "value_php", "agency", "agencies", "boc_involved",
               "district", "location", "island_group", "lat", "lon", "origin", "destination", "ph_bound", "conveyance",
               "link_type", "ph_origin_basis", "trade_basis", "headline", "source_name", "source_domain", "source_type", "source_rep", "url", "also_reported_by",
               "method", "first_seen", "enriched", "summary", "summary_source", "ai_summary", "ai_tries", "key_quote", "quote_tries"]
# Compact columns for the (much larger) world files.
WORLD_COLS = ["id", "date", "seizure_country", "category", "detail", "quantity", "unit", "qty_kg", "value_local",
              "currency", "value_usd", "agencies", "origin", "destination", "ph_bound", "conveyance", "headline",
              "source_name", "source_domain", "source_type", "url", "also", "source_rep", "enriched", "summary", "summary_source", "ai_summary", "ai_tries", "key_quote", "quote_tries"]


# ----------------------------------------------------------------------------- helpers
def log(*a):
    print(*a, file=sys.stderr, flush=True)


def now_pht():
    return datetime.now(timezone.utc).astimezone(PHT)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, obj, compact=False):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=None if compact else 1,
                                     separators=(",", ":") if compact else None), encoding="utf-8")


def host_of(url):
    h = (urllib.parse.urlparse(url or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def match_source(domain, sources, auto):
    """Whitelisted source for this domain, or an automatic entry for an official government domain."""
    domain = (domain or "").lower()
    best = None
    for s in sources:
        d = s["domain"].lower()
        if domain == d or domain.endswith("." + d):
            if best is None or len(d) > len(best["domain"]):
                best = s
    if best:
        return best
    if domain and (GOV_RE.search(domain) or is_portal(domain)):
        if domain not in auto:
            tld = domain.rsplit(".", 1)[-1]
            country = TLD_COUNTRY.get(tld, "United States" if tld in ("gov", "mil") else "International")
            auto[domain] = {"id": "AUTO-" + domain, "name": domain, "country": country, "domain": domain,
                            "type": "Philippine government agency" if country == "Philippines" else "Foreign government & international body",
                            "feeds": [], "ph_context": country == "Philippines", "auto": True, "reputation": "A · Official"}
        return auto[domain]
    return None


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def gnews(query, edition):
    hl, gl, ceid = edition
    return GNEWS.format(q=urllib.parse.quote(query), hl=hl, gl=gl, ceid=urllib.parse.quote(ceid))


# ----------------------------------------------------------------------------- feed parsing
def parse_feed(raw):
    items = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        src = it.find("source")
        items.append({
            "title": clean(it.findtext("title")), "link": (it.findtext("link") or "").strip(),
            "summary": clean(it.findtext("description")), "published": it.findtext("pubDate") or "",
            "source_url": src.get("url") if src is not None else "",
            "source_name": clean(src.text) if src is not None else "",
        })
    ns = "{http://www.w3.org/2005/Atom}"
    for e in root.iter(ns + "entry"):
        link = e.find(ns + "link")
        items.append({
            "title": clean(e.findtext(ns + "title")), "link": link.get("href") if link is not None else "",
            "summary": clean(e.findtext(ns + "summary") or e.findtext(ns + "content")),
            "published": e.findtext(ns + "updated") or e.findtext(ns + "published") or "",
            "source_url": "", "source_name": "",
        })
    return items


def parse_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(PHT)


def strip_publisher(title, publisher):
    if publisher and title.endswith(" - " + publisher):
        return title[: -len(publisher) - 3].strip()
    return re.sub(r"\s+[-|–]\s+[^-|–]{2,40}$", "", title).strip()


# ----------------------------------------------------------------------------- optional LLM refinement
def llm_refine(title, summary, rec, rates):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return rec
    prompt = (
        "Extract seizure facts from this news item. Reply with JSON only, keys: "
        "is_single_seizure (bool; false for annual totals, destruction events, court cases about old seizures, or non-contraband news), "
        "seizure_country (country where the seizure was made), "
        "category (one of: " + "; ".join(n for n, _ in X.CATEGORIES) + "; Other / unspecified), "
        "detail (short commodity description), agencies (list of short agency names), "
        "value (number or null), currency (ISO code or empty), quantity (number or null), unit (string), "
        "origin (country the goods came from, or empty), destination (country or empty).\n\n"
        f"Headline: {title}\nSummary: {summary}")
    body = json.dumps({"model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 400,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            txt = json.loads(r.read())["content"][0]["text"]
        j = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    except Exception as e:  # never let the optional step break a run
        log("  LLM refine skipped:", e)
        return rec
    if j.get("is_single_seizure") is False:
        rec["_reject"] = True
        return rec
    for k in ("seizure_country", "category", "detail", "quantity", "unit", "origin", "destination"):
        if j.get(k) not in (None, "", []):
            rec[k] = j[k]
    if j.get("value") and j.get("currency") in rates:
        rec["value_local"], rec["currency"] = j["value"], j["currency"]
        rec["value_usd"] = round(j["value"] * rates[j["currency"]], 2)
        rec["value_php"] = j["value"] if j["currency"] == "PHP" else round(rec["value_usd"] / rates["PHP"], 2)
    if j.get("agencies"):
        rec["agencies"] = j["agencies"]
        rec["agency"] = j["agencies"][0] if len(j["agencies"]) == 1 else "Joint: " + ", ".join(j["agencies"][:3])
        rec["boc_involved"] = any(a in ("BOC", "Bureau of Customs") for a in j["agencies"])
    set_scope(rec)
    rec["method"] = "auto (rules + Claude)"
    return rec


def set_scope(rec):
    if rec.get("seizure_country") == "Philippines":
        rec["scope"] = "Philippines"
        rec["ph_origin_basis"] = ""
    elif rec.get("origin") == "Philippines" or rec.get("ph_origin_basis"):
        if rec.get("origin") == "Philippines":
            rec["ph_origin_basis"] = "Stated origin: the Philippines"
        rec["scope"] = "From the Philippines"
        rec["link_type"] = "Seized abroad, originating from the Philippines"
    else:
        rec["scope"] = "World"
    rec["ph_bound"] = rec.get("destination") == "Philippines"


# ----------------------------------------------------------------------------- de-duplication
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP = set("the a an of in at to for and with on by from as is are was were over worth php p million billion seized seizes seize".split())


def tokens(s):
    return {t for t in TOKEN_RE.findall((s or "").lower()) if t not in STOP and len(t) > 2}


def same_event(a, b):
    """True when two reports describe the same seizure (possibly from different angles)."""
    try:
        days = abs((datetime.fromisoformat(a["date"]) - datetime.fromisoformat(b["date"])).days)
    except ValueError:
        return False
    rare = a.get("scope") == b.get("scope") == "From the Philippines"
    qa, qb = a.get("qty_kg"), b.get("qty_kg")
    same_qty = bool(qa and qb and abs(qa - qb) / max(qa, qb) <= 0.02)
    # Big cases get follow-up coverage for weeks: same weight => allow 30 days; PH-origin cases abroad => 21 days.
    window = 30 if (same_qty and qa >= 10) else (21 if rare else 4)
    if days > window or a["category"] != b["category"]:
        return False
    if a.get("seizure_country") and b.get("seizure_country") and a["seizure_country"] != b["seizure_country"]:
        return False
    ta, tb = tokens(a["headline"]), tokens(b["headline"])
    jac = len(ta & tb) / len(ta | tb) if ta and tb else 0
    va, vb = a.get("value_usd"), b.get("value_usd")
    conflict = (va and vb and abs(va - vb) / max(va, vb) > 0.05) or (qa and qb and abs(qa - qb) / max(qa, qb) > 0.05)
    if jac >= 0.85 and days <= 3 and not conflict:
        return True                # same headline (e.g. one outlet's story found twice): same case, whatever the mapping
    if (a.get("scope") == b.get("scope") == "World" and days <= 1 and not conflict and jac >= 0.35
            and (a.get("detail") or "") == (b.get("detail") or "") and (qa or va) is None and (qb or vb) is None):
        return True                # two outlets, same day, same country and commodity, no figures to tell them apart
    if va and vb and abs(va - vb) / max(va, vb) < 0.01 and jac >= 0.4 and days <= 2:
        return True                # same value and largely the same words: same case even if places were read differently
    if a.get("location") and b.get("location") and a["location"] != b["location"]:
        return False
    if same_qty:
        return True                # same weight, same country, same commodity: same case
    if qa and qb:
        ratio = max(qa, qb) / min(qa, qb)
        typo = rare and abs(ratio - 10) / 10 <= 0.02      # e.g. "52 kg" misreported for "521 kg"
        if abs(qa - qb) / max(qa, qb) > 0.05 and not typo:
            return False
    if va and vb and abs(va - vb) / max(va, vb) < 0.03:
        return True
    if rare:
        return True                # PH-origin seizures abroad are rare: same country + commodity + week = same case
    if va and vb:
        return False
    return jac >= 0.6


def dedupe_store(store):
    """Re-run the duplicate check over all stored records (rules may have improved since they were saved)."""
    store.sort(key=lambda r: (r["date"], rank(r)))
    out, by_date, merged = [], {}, 0
    for r in store:
        d0 = datetime.fromisoformat(r["date"])
        near = [x for k in range(-30, 1) for x in by_date.get((d0 + timedelta(days=k)).date().isoformat(), [])]
        hit = next((x for x in near if same_event(x, r)), None)
        if hit:
            m = merge(hit, r)
            out[next(i for i, x in enumerate(out) if x is hit)] = m
            for k, lst in by_date.items():   # replace by identity; merge() may have changed dates
                if any(x is hit for x in lst):
                    by_date[k] = [x for x in lst if x is not hit]
                    break
            by_date.setdefault(m["date"], []).append(m)
            merged += 1
        else:
            out.append(r)
            by_date.setdefault(r["date"], []).append(r)
    out.sort(key=lambda r: (r["date"], r.get("id", "")), reverse=True)
    return out, merged


def rank(r):
    rep = r.get("source_rep") or ""
    return "ABCD".index(rep[0]) if rep[:1] in "ABCD" and rep else 4 + TIER.get(r.get("source_type"), 5)


SIDE_ANGLE_RE = re.compile(r"\bpaid\b|\bbook(?:ed|ing)?\b|\blinked to\b|\bsuspected of\b|\bprobe|\bregrets?\b|\bties?\b|\bbehind\b|\bwho\b|\bmastermind", re.I)


def headline_score(r):
    """Prefer headlines that report the seizure itself, with figures."""
    h = r.get("headline", "")
    return (2 if X.SEIZURE_RE.search(h.split(":")[-1][:60]) else 0) - (2 if SIDE_ANGLE_RE.search(h) else 0) + \
        (1 if r.get("qty_kg") or r.get("quantity") else 0) + (1 if r.get("value_usd") else 0)


def merge(primary, other):
    """Keep the higher-tier source as primary (ties: the more seizure-focused headline); list the rest under also_reported_by."""
    if rank(other) < rank(primary) or (rank(other) == rank(primary) and headline_score(other) > headline_score(primary)):
        primary, other = dict(other), primary
        primary["also_reported_by"] = other.get("also_reported_by", []) + primary.get("also_reported_by", [])
        primary["id"] = other["id"]
        primary["first_seen"] = min(primary.get("first_seen", ""), other.get("first_seen", "")) or primary.get("first_seen", "")
        if other.get("method", "").startswith("manual"):
            primary["method"] = other["method"]
    if other.get("date") and other["date"] < primary.get("date", "9999"):
        primary["date"], primary["year"], primary["month"] = other["date"], other.get("year", primary.get("year")), other.get("month", primary.get("month"))
    seen = {primary["source_domain"]} | {x["domain"] for x in primary.get("also_reported_by", [])}
    for x in [{"name": other["source_name"], "domain": other["source_domain"], "url": other["url"]}] + other.get("also_reported_by", []):
        if x["domain"] not in seen:
            primary.setdefault("also_reported_by", []).append(x)
            seen.add(x["domain"])
    for k in ("value_local", "currency", "value_usd", "value_php", "quantity", "unit", "qty_kg", "origin", "destination",
              "location", "district", "lat", "lon", "island_group", "conveyance"):
        if primary.get(k) in (None, "") and other.get(k) not in (None, ""):
            primary[k] = other[k]
    set_scope(primary)
    return primary


def make_id(rec):
    h = hashlib.sha1((rec["url"] or rec["headline"]).encode()).hexdigest()[:6].upper()
    code = {"BOC": "BOC", "PDEA": "PDEA", "PNP": "PNP", "PCG": "PCG", "Navy / AFP": "AFP", "NBI": "NBI"}
    prefix = {"Philippines": "PH", "From the Philippines": "XPH", "World": "W"}.get(rec.get("scope"), "W")
    first = rec["agencies"][0] if rec.get("agencies") else ""
    return f"{prefix}-{code.get(first, 'OTH')}-{rec['date'].replace('-', '')}-{h}"


# ----------------------------------------------------------------------------- storage
def migrate(rec, rates):
    """Bring records written by version 1 up to the current schema."""
    rec.setdefault("seizure_country", "Philippines" if not str(rec.get("link_type", "")).startswith("Foreign") else "")
    if "value_usd" not in rec:
        v = rec.get("value_php")
        rec["value_local"], rec["currency"] = (v, "PHP") if v else (None, "")
        rec["value_usd"] = round(v * rates["PHP"], 2) if v else None
    if "scope" not in rec:
        set_scope(rec)
        if rec["scope"] == "Philippines" and not rec.get("link_type"):
            rec["link_type"] = "Domestic (within the Philippines)"
    rec.setdefault("ph_bound", rec.get("destination") == "Philippines")
    rec.setdefault("also_reported_by", [])
    if str(rec.get("method", "auto")).startswith("auto"):
        refresh(rec, rates)
    return rec


def refresh(rec, rates):
    """Re-read fields that newer rules can now fill from the stored headline (values, agencies, seizure country)."""
    h = rec.get("headline") or ""
    in_ph = rec.get("scope") == "Philippines"
    sc = rec["seizure_country"] = X.canon_country(rec.get("seizure_country", ""))
    if rec.get("origin"):
        rec["origin"] = X.canon_country(rec["origin"])
    if rec.get("currency") == "INR" and sc in X.RUPEE_BY_COUNTRY and not re.search(r"₹|\bINR\b|Indian rupee", h):
        rec["value_usd"] = None                  # read again below as the local rupee
    bare_dollar = re.search(r"(?<![A-Za-z])\$\s?\d", h) and not re.search(r"\b(?:US|USD|U\.S\.)\s?\$|\bUSD\b", h)
    if rec.get("value_usd") and rec.get("currency") == "USD" and sc in X.DOLLAR_BY_COUNTRY and bare_dollar:
        rec["value_usd"] = None          # "$" in a Hong Kong / Australian ... report is the local dollar: read again below
    if not rec.get("quantity"):
        qty, unit, kg = X.quantity(h)
        if qty:
            rec.update(quantity=qty, unit=unit, qty_kg=kg)
    if not rec.get("value_usd"):
        amount, cur = X.money(h, "", ph_context=in_ph, source_country=sc)
        if cur == "INR" and sc in X.RUPEE_BY_COUNTRY and not re.search(r"₹|\bINR\b|Indian rupee", h):
            cur = X.RUPEE_BY_COUNTRY[sc]
        if amount and cur in rates:
            usd = round(amount * rates[cur], 2)
            rec.update(value_local=amount, currency=cur, value_usd=usd,
                       value_php=amount if cur == "PHP" else (round(usd / rates["PHP"], 2) if rates.get("PHP") else None))
    if not in_ph:
        if not rec.get("agencies") or rec.get("agencies") == ["Unspecified"]:
            rec["agencies"] = X.world_agencies(h)
        if X.NATIONALITY_RE.search(h):
            c = X.seizure_country(h, "", False, "")
            if c and c != rec.get("seizure_country") and c != "Philippines":
                rec["seizure_country"] = c


def world_to_row(r):
    return [r.get("id"), r.get("date"), r.get("seizure_country"), r.get("category"), r.get("detail"), r.get("quantity"),
            r.get("unit"), r.get("qty_kg"), r.get("value_local"), r.get("currency"), r.get("value_usd"),
            r.get("agencies") or [], r.get("origin"), r.get("destination"), bool(r.get("ph_bound")), r.get("conveyance"),
            r.get("headline"), r.get("source_name"), r.get("source_domain"), r.get("source_type"), r.get("url"),
            [[x["domain"], x["url"]] for x in r.get("also_reported_by", [])], r.get("source_rep", ""), r.get("enriched", ""),
            r.get("summary", ""), r.get("summary_source", ""), r.get("ai_summary", ""), r.get("ai_tries", 0),
            r.get("key_quote", ""), r.get("quote_tries", 0)]


def row_to_world(row, cols):
    r = dict(zip(cols, row))
    r["also_reported_by"] = [{"domain": d, "url": u, "name": d} for d, u in r.pop("also", [])]
    r["scope"] = "World"
    r["year"], r["month"] = int(r["date"][:4]), r["date"][:7]
    r.setdefault("method", "auto (rules)")
    r.setdefault("first_seen", r["date"])
    return r


def load_store(rates):
    store = load_json(DATA / "seizures.json", {"rows": []})["rows"]
    if not store and SEED.exists():
        store = load_json(SEED, [])
        log(f"Seeded {len(store)} manually verified records")
    for f in sorted(WORLD.glob("*.json")):
        j = load_json(f, {"cols": WORLD_COLS, "rows": []})
        store += [row_to_world(r, j["cols"]) for r in j["rows"]]
    return [migrate(r, rates) for r in store]


# ----------------------------------------------------------------------------- collection
HEALTH_FILE = "source_health.json"
REMOVE_AFTER = 3   # consecutive refused checks (with nothing ever found through the news index) before a source is dropped


def active_sources(cfg):
    """Sources still in use: those our own checks found unreadable by every route are left out."""
    health = load_json(DATA / HEALTH_FILE, {})
    return [s for s in cfg["sources"] if not health.get(s["id"], {}).get("removed")]


def update_health(cfg, status, prev_rows):
    """A source is removed when its direct feed refuses us (401/403) on REMOVE_AFTER updates in a row AND it has
    never produced an article or a record through any route (Google's news index included)."""
    health = load_json(DATA / HEALTH_FILE, {})
    removed_now = []
    for s in cfg["sources"]:
        st = status.get(s["id"]) if status else None
        if not st or not st["feed_status"]:
            continue
        h = health.setdefault(s["id"], {"refused": 0, "ever_found": False})
        if st["articles"] or prev_rows.get(s["id"], {}).get("records") or prev_rows.get(s["id"], {}).get("articles_scanned"):
            h["ever_found"] = True
        refused = any(x.startswith("Blocked") for x in st["feed_status"]) and not any(x.startswith("Live") or x == "Indexed" for x in st["feed_status"])
        h["refused"] = h["refused"] + 1 if refused else 0
        if h["refused"] >= REMOVE_AFTER and not h["ever_found"] and not h.get("removed"):
            h.update({"removed": True, "removed_on": now_pht().date().isoformat(), "name": s["name"], "domain": s["domain"]})
            removed_now.append(s["name"])
    save_json(DATA / HEALTH_FILE, health)
    return removed_now


def collect(cfg, fixtures=None, window=None, deadline=None, only=None):
    """window=(after, before) ISO dates for a historical month; None = latest news.
    deadline = time.monotonic() value after which remaining queries are skipped.
    only = list of queries: run just these (all editions) - used to search past months for newly added queries."""
    sources = active_sources(cfg) if not fixtures else cfg["sources"]
    ph_t = f"after:{window[0]} before:{window[1]}" if window else "when:3d"
    world_t = f"after:{window[0]} before:{window[1]}" if window else "when:1d"
    world_editions = cfg.get("backfill_editions", [["en-US", "US", "US:en"], ["en-GB", "GB", "GB:en"]]) if window else cfg.get("gnews_editions", [PH_EDITION])
    auto = {}
    status = {s["id"]: {"feed_status": [], "articles": 0} for s in sources}
    candidates = []
    jobs = []  # (kind, url, source_or_None)
    if only:
        for ed in world_editions:
            for q in only:
                jobs.append(("gnews-origin", gnews(f"{q} {ph_t}", ed), None))
    for s in ([] if only else sources):
        if not window and not s.get("rotate"):
            for f in s.get("feeds", []):
                jobs.append(("feed", f, s))
        if s.get("ph_context"):
            q = f'site:{s["domain"]} (seized OR seizes OR intercepted OR smuggled OR confiscated OR nabbed OR foiled) {ph_t}'
            jobs.append(("gnews-site", gnews(q, PH_EDITION), s))
    for q in ([] if only else cfg.get("topic_queries", [])):
        jobs.append(("gnews-topic", gnews(f"{q} {ph_t}", PH_EDITION), None))
    full = set(cfg.get("full_world_editions", [])) if not window else None
    for ed in ([] if only else world_editions):
        for q in cfg.get("ph_origin_queries", []) + (cfg.get("ph_bound_queries", []) if (full is None or ed[1] in full) else []):
            jobs.append(("gnews-origin", gnews(f"{q} {ph_t}", ed), None))
        wq = cfg.get("world_queries", []) if (full is None or ed[1] in full) else cfg.get("core_world_queries", cfg.get("world_queries", []))
        for q in wq:
            jobs.append(("gnews-world", gnews(f"{q} {world_t}", ed), None))
    langs = cfg.get("languages", {})
    # Local-language searches (Spanish, Portuguese, French, Arabic, Chinese ...)
    for lang, (hl, gl, ceid, _terms, qs) in ({} if only else langs).items():
        for q in qs:
            jobs.append(("gnews-world", gnews(f"{q} {world_t if not window else ph_t}", [hl, gl, ceid]), None))
    # Rotating per-source searches: every worldwide source is visited in turn, a slice per run.
    if not window and not fixtures and not only:
        pool = [s for s in sources if s.get("rotate")]
        n = int(cfg.get("rotation_per_run", 180))
        rot = load_json(DATA / "rotation_state.json", {"pos": 0})
        pos = rot.get("pos", 0) % max(1, len(pool))
        batch = (pool[pos:] + pool[:pos])[:n]
        for s in batch:
            for f in s.get("feeds", []):
                jobs.append(("feed", f, s))
            hl, gl, ceid, terms, _ = langs.get(s.get("language", "English"), langs.get("English", ["en-US", "US", "US:en", "(seized OR seizure OR customs)", []]))
            jobs.append(("gnews-site", gnews(f'site:{s["domain"]} {terms} when:7d', [hl, gl, ceid]), s))
        save_json(DATA / "rotation_state.json", {"pos": (pos + len(batch)) % max(1, len(pool)), "pool": len(pool),
                                                 "updated": now_pht().isoformat(timespec="minutes")})
    if fixtures:
        jobs = [("fixture", str(p), None) for p in sorted(Path(fixtures).glob("*.xml"))]

    seen_links = set()
    for i, (kind, url, src) in enumerate(jobs):
        if deadline and time.monotonic() > deadline:
            log(f"  time budget reached after {i}/{len(jobs)} queries")
            return candidates, status, auto, False
        try:
            if kind == "fixture":
                raw = Path(url).read_bytes()
            else:
                _, raw = fetch(url)
                time.sleep(0.5)   # be polite
            items = parse_feed(raw)
            st = "Live (RSS)" if kind == "feed" else "Live"
        except urllib.error.HTTPError as e:
            items, st = [], ("Blocked" if e.code in (401, 403, 429) else "Error") + f" ({e.code})"
            if e.code == 429:
                log("  rate limited; pausing 30 s"); time.sleep(30)
        except Exception as e:
            items, st = [], "Timeout" if "timed out" in str(e) else "Unreachable"
            log(f"  ! {kind} {url[:90]}: {e}")
        if src and kind == "feed":
            status[src["id"]]["feed_status"].append(st)
        if src and kind == "gnews-site":
            status[src["id"]]["feed_status"].append("Indexed" if items else ("No recent items" if st == "Live" else st))
        for it in items:
            if it["link"] in seen_links:
                continue
            seen_links.add(it["link"])
            s = src if kind == "feed" else match_source(host_of(it["source_url"]) or host_of(it["link"]), sources, auto)
            if not s:
                continue  # not a reputable source
            st_ = status.setdefault(s["id"], {"feed_status": ["Live"], "articles": 0})
            st_["articles"] += 1
            title = strip_publisher(it["title"], it["source_name"])
            # Google News descriptions only repeat the headline or list *other* stories, so ignore them.
            summary = "" if kind.startswith("gnews") else it["summary"]
            if summary.startswith(title):
                summary = summary[len(title):]
            summary = strip_publisher(summary, it["source_name"]) if it["source_name"] else summary
            candidates.append((title, summary, it, s))
        if i and i % 50 == 0:
            log(f"  {i}/{len(jobs)} queries, {len(candidates)} candidate items")
    return candidates, status, auto, True


def build_records(candidates, rates, min_date=None):
    out = []
    t_now = now_pht()
    min_date = min_date or (t_now - timedelta(days=10)).date()
    for title, summary, it, s in candidates:
        ok, _ = X.is_relevant(title, summary, s["ph_context"])
        if not ok:
            continue
        d = parse_date(it["published"]) or t_now
        # Official feeds that carry years of releases (history_feed) are read back to the start of the retention window.
        if d.date() < (retention_cutoff(3) if s.get("history_feed") and min_date > retention_cutoff(3) else min_date):
            continue
        rec = X.extract(title, summary, ph_context=s["ph_context"], source_country=s["country"], rates=rates)
        rec.update({
            "date": d.date().isoformat(), "headline": title,
            "source_name": s["name"] if not s.get("auto") else (it.get("source_name") or s["name"]),
            "source_domain": s["domain"], "source_type": s["type"], "source_rep": s.get("reputation", ""), "url": it["link"],
            "also_reported_by": [], "method": "auto (rules)", "first_seen": t_now.isoformat(timespec="minutes"),
        })
        if summary and not rec.get("key_quote"):
            rec["key_quote"] = key_quote(summary)
        rec = llm_refine(title, summary, rec, rates)
        if rec.pop("_reject", None):
            continue
        rec["year"], rec["month"] = int(rec["date"][:4]), rec["date"][:7]
        rec["id"] = make_id(rec)
        out.append(rec)
    return out


def merge_into(store, new):
    added = {k: 0 for k in SCOPES}
    by_url = {r["url"] for r in store}
    by_date = {}
    for r in store:
        by_date.setdefault(r["date"], []).append(r)
    for rec in new:
        if rec["url"] in by_url:
            continue
        d0 = datetime.fromisoformat(rec["date"])
        near = [r for k in range(-30, 31) for r in by_date.get((d0 + timedelta(days=k)).date().isoformat(), [])]
        hit = next((r for r in near if same_event(r, rec)), None)
        if hit:
            merged = merge(hit, rec)
            idx = next(i for i, r in enumerate(store) if r is hit)
            store[idx] = merged
            for k, lst in by_date.items():  # drop the old entry by identity, wherever it is filed
                if any(r is hit for r in lst):
                    by_date[k] = [r for r in lst if r is not hit]
                    break
            by_date.setdefault(merged["date"], []).append(merged)
        else:
            store.append(rec)
            by_date.setdefault(rec["date"], []).append(rec)
            added[rec["scope"]] += 1
        by_url.add(rec["url"])
    store.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    return added


# ----------------------------------------------------------------------------- retention
def retention_cutoff(years):
    """First date that is kept: same calendar day `years` years ago (Philippine Time)."""
    today = now_pht().date()
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


GEO_FIELDS = ("scope", "seizure_country", "location", "district", "island_group", "lat", "lon", "origin", "destination",
              "ph_bound", "link_type", "ph_origin_basis")


def recheck(store, cfg, rates):
    """Apply today's rules to stored automatic records: drop follow-up / non-seizure stories, and re-place
    seizures reported by Philippine outlets (nationality or origin words are not the place of seizure)."""
    kept, dropped, moved = [], collections.Counter(), 0
    sources = cfg["sources"]
    for r in store:
        if not str(r.get("method", "auto")).startswith("auto"):
            kept.append(r)
            continue
        s = match_source(r.get("source_domain", ""), sources, {}) or {}
        ph = bool(s.get("ph_context"))
        ok, why = X.is_relevant(r.get("headline", ""), "", ph or r.get("scope") != "World")
        if not ok:
            dropped[why] += 1
            continue
        if not ph and X.norm_abbrev(r.get("headline", "")) != r.get("headline", ""):
            c = X.seizure_country(r["headline"], "", False, s.get("country", ""))
            if c and c != r.get("seizure_country") and r.get("scope") == "World":
                r["seizure_country"] = c
                moved += 1
        if ph:
            c = X.seizure_country(r["headline"], "", True, s.get("country", "Philippines"))
            if c and c != r.get("seizure_country"):
                e = X.extract(r["headline"], r.get("detail", ""), True, s.get("country", "Philippines"), rates)
                for k in GEO_FIELDS:
                    if k in e:
                        r[k] = e[k]
                r["seizure_country"] = c
                moved += 1
        kept.append(r)
    if dropped or moved:
        log(f"Re-check with current rules: removed {sum(dropped.values())} ({dict(dropped)}), re-placed {moved}")
    return kept


def apply_trade_scope(store):
    """Drop stored records with no customs / international-trade link (re-checked on every run)."""
    kept, dropped = [], 0
    for r in store:
        # Only evidence from the report itself: headline, commodity detail, agencies named, stated origin.
        # (The nearest-district label is assigned by the collector, so it is not evidence; the location is.)
        text = " ".join(str(r.get(k) or "") for k in ("headline", "detail", "location")) + " " + \
            " ".join(a for a in (r.get("agencies") or []) if a in ("BOC", "Customs / border agency")) + \
            (f" originating from {r['origin']}" if r.get("origin") and r.get("origin") != r.get("seizure_country") else "")
        basis = X.trade_basis(text) or (r.get("ph_origin_basis") or "")
        if not basis or (X.DOMESTIC_ONLY_RE.search(r.get("headline", "")) and not X.trade_basis(text)):
            dropped += 1
            continue
        if str(r.get("method", "")).startswith("auto"):
            ok, _ = X.is_relevant(r.get("headline", ""), "", True)
            if not ok:
                dropped += 1
                continue
            cat = X.category(r.get("headline", ""), "")
            if cat != "Other / unspecified" and cat != r.get("category"):
                r["category"], r["detail"] = cat, X.detail(cat, r.get("headline", ""))
        r["trade_basis"] = r.get("trade_basis") or basis
        for rx, wrong in X.PLACE_FIXES:
            if r.get("location") == wrong and rx.search(r.get("headline", "")):
                r.update(X.place(r["headline"]))
        kept.append(r)
    return kept, dropped


def apply_retention(store, years):
    cutoff = retention_cutoff(years).isoformat()
    kept = [r for r in store if r.get("date", "") >= cutoff]
    return kept, len(store) - len(kept), cutoff


# ----------------------------------------------------------------------------- outputs
def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            row = dict(r)
            row["agencies"] = "; ".join(r.get("agencies") or [])
            row["also_reported_by"] = " | ".join(f'{x["domain"]} {x["url"]}' for x in r.get("also_reported_by", []))
            w.writerow(row)


def stamp_reputation(store, cfg):
    """Label every record (and every 'also reported by' link) with its source's reputation tier."""
    rep = {s["domain"]: s.get("reputation", "") for s in cfg["sources"]}
    def of(domain):
        if domain in rep:
            return rep[domain]
        return "A · Official" if (GOV_RE.search(domain or "") or is_portal(domain or "")) else ""
    for r in store:
        r["source_rep"] = of(r.get("source_domain"))
        for x in r.get("also_reported_by", []):
            x["rep"] = of(x.get("domain"))


def write_outputs(store, cfg, status, auto, run_info):
    DATA.mkdir(exist_ok=True)
    stamp_reputation(store, cfg)
    for r in store:
        set_summary(r)
    ph = [r for r in store if r["scope"] in ("Philippines", "From the Philippines")]
    world = [r for r in store if r["scope"] == "World"]
    save_json(DATA / "seizures.json", {"generated": run_info["finished"], "rows": ph}, compact=True)
    write_csv(DATA / "seizures.csv", ph, FULL_FIELDS)

    months = {}
    for r in world:
        months.setdefault(r["month"], []).append(r)
    for m, rows in months.items():
        save_json(WORLD / f"{m}.json", {"cols": WORLD_COLS, "rows": [world_to_row(r) for r in rows]}, compact=True)
        write_csv(WORLD / f"{m}.csv", rows, [f for f in FULL_FIELDS if f not in ("district", "location", "island_group", "lat", "lon", "boc_involved", "link_type", "scope", "value_php", "first_seen", "method")])
    for f in list(WORLD.glob("*.json")) + list(WORLD.glob("*.csv")):
        if f.stem not in months:      # month now outside the retention window (or emptied)
            f.unlink()
    idx = [{"month": m, "records": len(months[m]), "value_usd": round(sum(r.get("value_usd") or 0 for r in months[m]), 2)}
           for m in sorted(months, reverse=True)]
    save_json(WORLD.parent / "world_index.json", {"generated": run_info["finished"], "months": idx})

    prev = {s["id"]: s for s in load_json(DATA / "sources.json", {"rows": []})["rows"]}
    cases = {}
    for r in store:
        for d in [r.get("source_domain")] + [x["domain"] for x in r.get("also_reported_by", [])]:
            cases[d] = cases.get(d, 0) + 1
    removed_now = update_health(cfg, status, prev) if status else []
    if removed_now:
        log(f"Removed {len(removed_now)} source(s) that refuse access and are not in the news index: {', '.join(removed_now)}")
    health = load_json(DATA / HEALTH_FILE, {})
    run_info["sources_removed"] = sorted(h.get("name", k) for k, h in health.items() if h.get("removed"))
    all_sources = active_sources(cfg) + list(auto.values()) + [p for p in prev.values() if p.get("auto") and p["domain"] not in auto]
    rows = []
    for s in all_sources:
        st = status.get(s["id"]) if status else None
        p = prev.get(s["id"], {})
        if st and st["feed_status"]:
            fs = st["feed_status"]
            live = any(x.startswith("Live") or x in ("Indexed", "No recent items") for x in fs)
            access = "Live (RSS)" if "Live (RSS)" in fs else ("Live" if live else fs[0])
        elif st and st["articles"]:
            access = "Live"
        else:
            access = p.get("status") or ("Queued (rotation)" if s.get("rotate") else "Not yet checked")
        rows.append({
            "id": s["id"], "name": s["name"], "country": s["country"], "region": s.get("region", ""), "language": s.get("language", "English"),
            "type": s["type"], "domain": s["domain"], "origin": s.get("origin", ""),
            "feeds": s.get("feeds", []), "status": access, "auto": bool(s.get("auto")), "reputation": s.get("reputation", "A · Official" if s.get("auto") else ""),
            "articles_scanned": p.get("articles_scanned", 0) + (st["articles"] if st else 0),
            "records": cases.get(s["domain"], 0),
            "last_checked": run_info["finished"] if (st and (st["feed_status"] or st["articles"])) else p.get("last_checked", ""),
        })
    save_json(DATA / "sources.json", {"generated": run_info["finished"], "rows": rows})
    with open(DATA / "sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(dict(r, feeds=" ".join(r["feeds"])))

    fin = datetime.fromisoformat(run_info["finished"])
    nxt = fin.replace(minute=0, second=0, microsecond=0)
    nxt = nxt.replace(hour=12) if fin.hour < 12 else (nxt + timedelta(days=1)).replace(hour=0)
    count = {k: sum(1 for r in store if r["scope"] == k) for k in SCOPES}
    meta = {
        "last_updated": run_info["finished"], "next_scheduled": nxt.isoformat(timespec="minutes"),
        "schedule": "Daily at 00:00 and 12:00 Philippine Time (UTC+8)",
        "records_total": len(store), "records_by_scope": count,
        "records_added_last_run": sum(run_info["added"].values()), "added_by_scope_last_run": run_info["added"],
        "candidates_last_run": run_info["candidates"], "sources_total": len(rows), "mode": run_info["mode"],
        "sources_removed": run_info.get("sources_removed", []),
        "retention_years": run_info["retention_years"], "retention_from": run_info["retention_from"],
        "records_deleted_last_run": run_info["deleted"],
        "backfill": {k: v for k, v in load_json(DATA / "backfill_state.json", {}).items() if k != "done"},
    }
    save_json(DATA / "meta.json", meta)
    return meta


# ----------------------------------------------------------------------------- article reading (values & quantities)
# Headlines often leave out the value or the quantity that the article states. For records missing either, the
# collector opens the article itself (resolving Google News links to the publisher's page first) and reads the lead.
ENRICH_MAX_TRIES = 2
ENRICH = {"minutes": 5.0}          # per regular run; hourly runs use the whole budget once the backfill is complete
ART_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8", "Accept-Language": "en;q=0.9",
}


def http_get(url, timeout=20, limit=600_000):
    req = urllib.request.Request(url, headers=ART_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit).decode("utf-8", "replace")


def gnews_id(url):
    m = re.search(r"news\.google\.com/(?:rss/)?articles/([A-Za-z0-9_-]+)", url or "")
    return m.group(1) if m else ""


def resolve_gnews(urls):
    """Google News article links -> publisher URLs (Google's own decoding endpoint, in one batch)."""
    params, out = {}, {}
    for u in urls:
        gid = gnews_id(u)
        if not gid:
            continue
        try:
            page = http_get(f"https://news.google.com/articles/{gid}", limit=300_000)
            sg = re.search(r'data-n-a-sg="([^"]+)"', page)
            ts = re.search(r'data-n-a-ts="([^"]+)"', page)
            if sg and ts:
                params[u] = (gid, ts.group(1), sg.group(1))
        except Exception:
            continue
        time.sleep(0.3)
    if not params:
        return out
    reqs = [["Fbv4je", '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
             '"X","X",1,[1,1,1],1,1,null,0,0,null,0],"%s",%s,"%s"]' % p] for p in params.values()]
    data = ("f.req=" + urllib.parse.quote(json.dumps([reqs]))).encode()
    try:
        req = urllib.request.Request("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=data,
                                     headers=dict(ART_HEADERS, **{"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}))
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8", "replace")
    except Exception:
        return out
    found = parse_batch(text)
    for u, real in zip(params.keys(), found):
        out[u] = real
    return out


def parse_batch(text):
    """Publisher URLs from a Google batchexecute reply (they sit inside JSON-in-JSON, so quotes are escaped)."""
    return [u.encode().decode("unicode_escape") for u in re.findall(r'garturlres\\",\\"(https?://[^\\"]+)\\"', text)]


def article_lead(page):
    """The description and the first paragraphs of an article page: where the seizure facts are stated."""
    parts = []
    for rx in (r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', r'<meta[^>]+content="([^"]*)"[^>]+property="og:description"',
               r'<meta[^>]+name="description"[^>]+content="([^"]*)"'):
        m = re.search(rx, page, re.I)
        if m:
            parts.append(html.unescape(m.group(1)))
            break
    body = page
    m = re.search(r"<article\b.*?</article>", page, re.S | re.I)
    if m:
        body = m.group(0)
    paras = [clean(html.unescape(re.sub(r"<[^>]+>", " ", p))) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S | re.I)]
    paras = [p for p in paras if len(p) > 60 and not re.search(r"cookie|subscribe|newsletter|all rights reserved|advertis", p, re.I)]
    parts += paras[:4]
    return " ".join(parts)[:4000]


def fill_from_text(r, text, rates):
    """Fill a missing value and/or quantity from article text. Returns the names of the fields filled."""
    got = []
    in_ph = r.get("scope") == "Philippines"
    if not r.get("value_usd"):
        amount, cur = X.money(text, "", ph_context=in_ph, source_country=r.get("seizure_country", ""))
        if amount and cur in rates:
            usd = round(amount * rates[cur], 2)
            r.update(value_local=amount, currency=cur, value_usd=usd,
                     value_php=amount if cur == "PHP" else (round(usd / rates["PHP"], 2) if rates.get("PHP") else None))
            got.append("value")
    if not r.get("quantity"):
        qty, unit, kg = X.quantity(text)
        if qty:
            r.update(quantity=qty, unit=unit, qty_kg=kg)
            got.append("quantity")
    return got


# ----------------------------------------------------------------------------- summaries
SUMMARY_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")


def _fmt_qty(r):
    q, u = r.get("quantity"), r.get("unit") or ""
    if not q:
        return ""
    q = float(q)
    n = f"{q:,.0f}" if q >= 1000 else f"{q:,.2f}".rstrip("0").rstrip(".")
    return f"{n} {u}".strip()


def _fmt_money(r):
    v, c = r.get("value_local"), r.get("currency") or ""
    if not v:
        return ""
    v = float(v)
    for div, suf in ((1e9, " billion"), (1e6, " million"), (1e3, " thousand")):
        if v >= div:
            txt = f"{c} {v / div:,.2f}".rstrip("0").rstrip(".") + suf
            break
    else:
        txt = f"{c} {v:,.0f}"
    if c != "USD" and r.get("value_usd"):
        u = float(r["value_usd"])
        txt += f" (about US${u / 1e6:,.1f} million)" if u >= 1e6 else f" (about US${u:,.0f})"
    return txt


def fact_summary(r):
    """A one-to-two sentence summary built from the record's facts (used when no AI summary is available)."""
    short = {"Customs / border agency": "Customs", "Police / drug agency": "Police", "Navy / coast guard / military": "Navy / coast guard",
             "Wildlife / environment agency": "Wildlife authorities", "Navy / AFP": "Navy / AFP"}
    ags = [short.get(a, a) for a in (r.get("agencies") or []) if a and a != "Unspecified"]
    who = " and ".join(ags[:2]) if ags else "Authorities"
    what = (r.get("detail") or r.get("category") or "contraband").lower()
    if what.startswith("other"):
        what = "contraband"
    qty, val = _fmt_qty(r), _fmt_money(r)
    obj = f"{qty} of {what}" if qty else what
    where = r.get("location") if r.get("scope") != "World" and r.get("location") else ""
    country = r.get("seizure_country") or ""
    the = {"Philippines", "Netherlands", "United States", "United Kingdom", "United Arab Emirates", "Bahamas", "Maldives",
           "Gambia", "Czech Republic", "Dominican Republic", "Central African Republic", "Democratic Republic of the Congo"}
    place = ", ".join(x for x in (where, ("the " + country) if country in the else country) if x)
    when = datetime.fromisoformat(r["date"]).strftime("%d %b %Y") if r.get("date") else ""
    s1 = f"{who} seized {obj}" + (f" worth {val}" if val else "") + (f" in {place}" if place else "") + (f" (reported {when})" if when else "") + "."
    bits = []
    if r.get("origin") or r.get("destination"):
        bits.append(f"Route: {r.get('origin') or 'unknown origin'} → {r.get('destination') or country or 'unknown destination'}.")
    if r.get("conveyance"):
        bits.append(f"Conveyance: {r['conveyance']}.")
    if r.get("ph_origin_basis") and r.get("scope") != "Philippines":
        bits.append(f"Philippine link ({r['ph_origin_basis'][0].lower() + r['ph_origin_basis'][1:]}).")
    return " ".join([s1] + bits)


def ai_summary(r, lead):
    """Two-sentence summary in Claude's own words from the article's opening (needs ANTHROPIC_API_KEY)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or not lead:
        return ""
    prompt = ("Summarise this customs / illicit-trade seizure news report for a customs risk analyst in at most 2 sentences "
              "(max 55 words), in your own words (no quotations). State who seized what, how much, its value, where and when, "
              "how it was concealed or detected, the route, and any arrests - only facts stated in the text. Reply with the summary only.\n\n"
              f"Headline: {r.get('headline', '')}\nArticle opening: {lead[:3000]}")
    body = json.dumps({"model": SUMMARY_MODEL, "max_tokens": 160, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            return clean(json.loads(resp.read())["content"][0]["text"])[:600]
    except Exception as e:
        log("  AI summary skipped:", e)
        return ""


QUOTE_MAX_WORDS = 14


def key_quote(text):
    """A short phrase in the reporter's own words (at most 14 words) that states the seizure: the sentence that
    reports the seizure, cut to the words around the seizure verb. Kept short on purpose: a quotation, not a copy."""
    cands = []
    for n, sent in enumerate(re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"])", clean(text or ""))):
        if len(sent) < 25 or re.search(r"cookie|subscribe|newsletter|advertis|all rights reserved|click here", sent, re.I):
            continue
        if not X.SEIZURE_RE.search(sent):
            continue
        score = 2 * bool(X.QTY_RE.search(sent)) + 2 * bool(X.money(sent, "")[0]) + bool(re.search(r"\bseiz|confiscat|intercept", sent, re.I))
        cands.append((-score, n, sent))
    for _, _, sent in sorted(cands)[:1]:
        words = sent.split()
        idx = next((i for i, w in enumerate(words) if X.SEIZURE_RE.search(w)), 0)
        start = max(0, idx - 4)
        part = words[start:start + QUOTE_MAX_WORDS]
        q = " ".join(part).strip(" ,;:-–—\"'“”‘’")
        if start > 0:
            q = "…" + q
        if start + QUOTE_MAX_WORDS < len(words):
            q += "…"
        return q
    return ""


def set_summary(r):
    if r.get("ai_summary"):
        r["summary"], r["summary_source"] = r["ai_summary"], "Claude (article text)"
    else:
        r["summary"], r["summary_source"] = fact_summary(r), "rules (headline + article facts)"


def enrich(store, rates, minutes):
    """Open the articles of records that lack a value or a quantity, newest first, within a time budget."""
    deadline = time.monotonic() + minutes * 60
    want_ai = bool(os.environ.get("ANTHROPIC_API_KEY"))
    todo = [r for r in store if str(r.get("method", "auto")).startswith("auto") and r.get("url") and (
            ((not r.get("value_usd") or not r.get("quantity")) and int(str(r.get("enriched") or "0").split(":")[0] or 0) < ENRICH_MAX_TRIES)
            or (want_ai and not r.get("ai_summary") and int(r.get("ai_tries") or 0) < ENRICH_MAX_TRIES)
            or (not r.get("key_quote") and int(r.get("quote_tries") or 0) < ENRICH_MAX_TRIES))]
    todo.sort(key=lambda r: r["date"], reverse=True)
    stats = {"opened": 0, "value": 0, "quantity": 0, "failed": 0, "summaries": 0, "quotes": 0}
    for i in range(0, len(todo), 10):
        if time.monotonic() > deadline:
            break
        batch = todo[i:i + 10]
        real = resolve_gnews([r["url"] for r in batch if gnews_id(r["url"])])
        for r in batch:
            if time.monotonic() > deadline:
                break
            tries = int(str(r.get("enriched") or "0").split(":")[0] or 0) + 1
            url = real.get(r["url"]) or (r["url"] if not gnews_id(r["url"]) else "")
            got = []
            if url:
                try:
                    lead = article_lead(http_get(url))
                    got = fill_from_text(r, lead, rates)
                    stats["opened"] += 1
                    if not r.get("key_quote"):
                        r["quote_tries"] = int(r.get("quote_tries") or 0) + 1
                        r["key_quote"] = key_quote(lead)
                        stats["quotes"] += bool(r["key_quote"])
                    if want_ai and not r.get("ai_summary"):
                        r["ai_tries"] = int(r.get("ai_tries") or 0) + 1
                        r["ai_summary"] = ai_summary(r, lead)
                        stats["summaries"] += bool(r["ai_summary"])
                except Exception:
                    stats["failed"] += 1
                    r["quote_tries"] = int(r.get("quote_tries") or 0) + 1
                    if want_ai:
                        r["ai_tries"] = int(r.get("ai_tries") or 0) + 1
            else:
                stats["failed"] += 1
                r["quote_tries"] = int(r.get("quote_tries") or 0) + 1
                if want_ai:
                    r["ai_tries"] = int(r.get("ai_tries") or 0) + 1
            for g in got:
                stats[g] += 1
            # done when both are known or nothing more can be found; otherwise retry on a later run
            r["enriched"] = f"{ENRICH_MAX_TRIES if (got or url) else tries}:{'+'.join(got) or 'none'}"
            time.sleep(0.4)
    log(f"Article reading: opened {stats['opened']} articles, filled {stats['value']} values and {stats['quantity']} quantities, "
        f"took {stats['quotes']} key quotes, wrote {stats['summaries']} AI summaries "
        f"({stats['failed']} could not be opened; {max(0, len(todo) - stats['opened'] - stats['failed'])} left for later runs)")
    return stats


# ----------------------------------------------------------------------------- historical backfill
def backfill(cfg, store, rates, years, minutes):
    """Search past months one at a time (newest first) until the whole retention window is covered.
    Progress is kept in data/backfill_state.json, so each run continues where the last one stopped."""
    state = load_json(DATA / "backfill_state.json", {"done": []})
    done = set(state.get("done", []))
    today = now_pht().date()
    first = retention_cutoff(years).replace(day=1)
    months, y, m = [], today.year, today.month
    while True:
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        if datetime(y, m, 1).date() < first:
            break
        months.append(f"{y:04d}-{m:02d}")
    pending = [mo for mo in months if mo not in done]
    added = {k: 0 for k in SCOPES}
    deadline = time.monotonic() + minutes * 60
    for mo in pending:
        if time.monotonic() > deadline - 60:
            break
        y, m = int(mo[:4]), int(mo[5:])
        after = f"{mo}-01"
        before = f"{y + (m == 12):04d}-{(m % 12) + 1:02d}-01"
        log(f"Backfill {mo} ({after} to {before})")
        cands, _, _, finished = collect(cfg, window=(after, before), deadline=deadline)
        new = build_records(cands, rates, min_date=first)
        new = [r for r in new if after <= r["date"] < before or r["date"] < after]   # Google dates can drift a little
        got = merge_into(store, new)
        for k in added:
            added[k] += got[k]
        log(f"  {mo}: {len(cands)} items, {len(new)} seizure reports, new events {got}")
        if finished:
            done.add(mo)
    # Queries added later (e.g. "bound for the Philippines") are also run over months already searched.
    extra = [q for q in cfg.get("ph_bound_queries", []) if q not in state.get("extra_queries_done", {}).get("_queries", [])]
    xdone = set(state.get("extra_queries_done", {}).get("months", [])) if not extra else set()
    xq = cfg.get("ph_bound_queries", [])
    for mo in [m_ for m_ in months if m_ in done and m_ not in xdone]:
        if time.monotonic() > deadline - 60 or not xq:
            break
        y, m = int(mo[:4]), int(mo[5:])
        after, before = f"{mo}-01", f"{y + (m == 12):04d}-{(m % 12) + 1:02d}-01"
        cands, _, _, finished = collect(cfg, window=(after, before), deadline=deadline, only=xq)
        new = build_records(cands, rates, min_date=first)
        got = merge_into(store, new)
        for k in added:
            added[k] += got[k]
        log(f"  {mo} (new PH-bound searches): {len(cands)} items, new events {got}")
        if finished:
            xdone.add(mo)
    state = {"done": sorted(done, reverse=True), "months_total": len(months),
             "months_done": len([mo for mo in months if mo in done]), "updated": now_pht().isoformat(timespec="minutes"),
             "extra_queries_done": {"_queries": xq, "months": sorted(xdone, reverse=True)},
             "extra_complete": all(m_ in xdone for m_ in months)}
    save_json(DATA / "backfill_state.json", state)
    return added, state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", help="offline test: directory of RSS .xml files")
    ap.add_argument("--rebuild", action="store_true", help="only rebuild outputs from stored records")
    ap.add_argument("--no-backfill", action="store_true", help="skip the historical backfill step")
    ap.add_argument("--backfill-only", action="store_true", help="only continue the historical backfill (hourly runs)")
    ap.add_argument("--no-enrich", action="store_true", help="do not open articles to fill missing values / quantities")
    args = ap.parse_args()
    if os.environ.get("BACKFILL_ONLY", "").lower() == "true":
        args.backfill_only = True

    cfg = load_json(CONFIG, None)
    rates = {k: v for k, v in cfg.get("usd_rates", {}).items() if not k.startswith("_")} or {"USD": 1, "PHP": 0.0172}
    store = load_store(rates)
    status, auto, n_cand, added, mode = None, {}, 0, {k: 0 for k in SCOPES}, "rebuild"
    if args.backfill_only:
        st = load_json(DATA / "backfill_state.json", {})
        mode = "backfill"
        if st.get("months_total") and st.get("months_done", 0) >= st["months_total"] and st.get("extra_complete"):
            log("Backfill complete; this hourly run only reads articles to fill missing values and quantities.")
            ENRICH["minutes"] = RUN_BUDGET_MIN - 2
        else:
            years_ = int(cfg.get("retention_years", 3))
            mins = RUN_BUDGET_MIN - (time.monotonic() - START) / 60 - 1 - ENRICH["minutes"]
            log(f"Backfill-only run, budget {mins:.1f} min")
            added, bstate = backfill(cfg, store, rates, years_, max(0.0, mins))
            log(f"Backfill progress: {bstate['months_done']}/{bstate['months_total']} months")
    elif not args.rebuild:
        mode = "fixtures" if args.fixtures else "live"
        cands, status, auto, _ = collect(cfg, args.fixtures, deadline=START + 20 * 60)
        n_cand = len(cands)
        new = build_records(cands, rates)
        added = merge_into(store, new)
        log(f"{n_cand} items from reputable sources, {len(new)} seizure reports, new events: {added}")
        if not args.fixtures and not args.no_backfill:
            years_ = int(cfg.get("retention_years", 3))
            left = RUN_BUDGET_MIN - (time.monotonic() - START) / 60 - ENRICH["minutes"]
            mins = min(float(os.environ.get("BACKFILL_MINUTES", cfg.get("backfill_minutes_per_run", 12))), left)
            log(f"Backfill budget this run: {mins:.1f} min")
            b_added, bstate = backfill(cfg, store, rates, years_, max(0.0, mins))
            for k in added:
                added[k] += b_added[k]
            log(f"Backfill progress: {bstate['months_done']}/{bstate['months_total']} months")
    store = recheck(store, cfg, rates)
    store, not_trade = apply_trade_scope(store)
    store, n_merged = dedupe_store(store)
    if mode in ("live", "backfill") and not args.no_enrich:
        left = RUN_BUDGET_MIN + 1 - (time.monotonic() - START) / 60
        enrich(store, rates, max(0.0, min(ENRICH["minutes"], left)))
    log(f"Duplicate check: merged {n_merged} report(s) into existing cases")
    log(f"Customs / international trade scope: removed {not_trade} record(s) with no customs or cross-border link")
    years = int(cfg.get("retention_years", 3))
    store, deleted, cutoff = apply_retention(store, years)
    log(f"Retention: keeping records from {cutoff} ({years} years); deleted {deleted} older record(s)")
    meta = write_outputs(store, cfg, status, auto, {
        "finished": now_pht().isoformat(timespec="minutes"), "added": added, "candidates": n_cand, "mode": mode,
        "retention_years": years, "retention_from": cutoff, "deleted": deleted})
    log(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
