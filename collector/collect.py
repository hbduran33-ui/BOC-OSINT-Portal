#!/usr/bin/env python3
"""Collect Philippine-linked seizure reports from whitelisted reputable sources.

Runs twice a day from GitHub Actions (00:00 and 12:00 Asia/Manila).
Standard library only: no pip install needed.

Usage:
  python collector/collect.py                      # live run
  python collector/collect.py --fixtures DIR       # offline test run: reads *.xml from DIR
  python collector/collect.py --rebuild            # rebuild outputs from the stored records only

Optional: set ANTHROPIC_API_KEY to let Claude refine the extracted fields
(category, agency, value, quantity, route). Without it, rule-based extraction is used.
"""
import argparse
import csv
import email.utils
import hashlib
import html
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

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "collector" / "config" / "sources.json"
SEED = ROOT / "collector" / "seed_records.json"
DATA = ROOT / "data"
PHT = ZoneInfo("Asia/Manila")
UA = "Mozilla/5.0 (compatible; BOC-OSINT-Portal/1.0; +https://github.com/)"
GNEWS = "https://news.google.com/rss/search?q={q}&hl=en-PH&gl=PH&ceid=PH:en"
LOOKBACK = "when:3d"
TIER = {"Philippine government agency": 0, "Foreign government & international body": 1,
        "International news agency": 2, "Philippine national media": 3,
        "Specialist trade & maritime media": 4, "International media": 4}
CSV_FIELDS = ["id", "date", "year", "month", "category", "detail", "quantity", "unit", "qty_kg", "value_php",
              "agency", "agencies", "boc_involved", "district", "location", "island_group", "lat", "lon",
              "origin", "destination", "conveyance", "link_type", "headline", "source_name", "source_domain",
              "source_type", "url", "also_reported_by", "method", "first_seen"]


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
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=None if compact else 1,
                                     separators=(",", ":") if compact else None), encoding="utf-8")


def host_of(url):
    h = urllib.parse.urlparse(url or "").hostname or ""
    return h[4:] if h.startswith("www.") else h


def match_source(domain, sources):
    """Return the whitelisted source whose domain equals or is a parent of `domain`."""
    domain = (domain or "").lower()
    best = None
    for s in sources:
        d = s["domain"].lower()
        if domain == d or domain.endswith("." + d):
            if best is None or len(d) > len(best["domain"]):
                best = s
    return best


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


# ----------------------------------------------------------------------------- feed parsing
def parse_feed(raw):
    """Parse RSS 2.0 or Atom. Returns list of dicts: title, link, summary, published, source_url, source_name."""
    items = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        src = it.find("source")
        items.append({
            "title": clean(it.findtext("title")),
            "link": (it.findtext("link") or "").strip(),
            "summary": clean(it.findtext("description")),
            "published": it.findtext("pubDate") or "",
            "source_url": src.get("url") if src is not None else "",
            "source_name": clean(src.text) if src is not None else "",
        })
    ns = "{http://www.w3.org/2005/Atom}"
    for e in root.iter(ns + "entry"):
        link = e.find(ns + "link")
        items.append({
            "title": clean(e.findtext(ns + "title")),
            "link": link.get("href") if link is not None else "",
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
def llm_refine(title, summary, rec):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return rec
    prompt = (
        "Extract seizure facts from this news item. Reply with JSON only, keys: "
        "is_single_seizure (bool; false for annual totals, destruction events or policy news), "
        "category (one of: " + "; ".join(n for n, _ in X.CATEGORIES) + "; Other / unspecified), "
        "detail (short commodity description), agencies (list of short names, e.g. BOC, PDEA, PNP, PCG, NBI), "
        "value_php (number or null), quantity (number or null), unit (string), "
        "origin (country or empty), destination (country or empty).\n\n"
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
        rec["_reject"] = "LLM: not a single seizure"
        return rec
    for k in ("category", "detail", "value_php", "quantity", "unit", "origin", "destination"):
        if j.get(k) not in (None, "", []):
            rec[k] = j[k]
    if j.get("agencies"):
        rec["agencies"] = j["agencies"]
        rec["agency"] = j["agencies"][0] if len(j["agencies"]) == 1 else "Joint: " + ", ".join(j["agencies"][:3])
        rec["boc_involved"] = "BOC" in j["agencies"]
    rec["method"] = "auto (rules + Claude)"
    return rec


# ----------------------------------------------------------------------------- de-duplication
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP = set("the a an of in at to for and with on by from as is are was were over worth php p million billion seized seizes seize".split())


def tokens(s):
    return {t for t in TOKEN_RE.findall((s or "").lower()) if t not in STOP and len(t) > 2}


def same_event(a, b):
    try:
        da, db = datetime.fromisoformat(a["date"]), datetime.fromisoformat(b["date"])
    except ValueError:
        return False
    if abs((da - db).days) > 4:
        return False
    if a["category"] != b["category"]:
        return False
    va, vb = a.get("value_php"), b.get("value_php")
    if va and vb and abs(va - vb) / max(va, vb) < 0.03:
        return True
    ta, tb = tokens(a["headline"]), tokens(b["headline"])
    if ta and tb and len(ta & tb) / len(ta | tb) >= 0.5:
        return True
    return False


def merge(primary, other):
    """Keep the higher-tier source as primary; list the rest under also_reported_by."""
    if TIER.get(other["source_type"], 9) < TIER.get(primary["source_type"], 9):
        primary, other = other, primary
        primary["also_reported_by"] = other.get("also_reported_by", []) + primary.get("also_reported_by", [])
        primary["id"] = other["id"]
        primary["first_seen"] = min(primary["first_seen"], other["first_seen"])
    seen = {primary["source_domain"]} | {x["domain"] for x in primary.get("also_reported_by", [])}
    for x in [{"name": other["source_name"], "domain": other["source_domain"], "url": other["url"]}] + other.get("also_reported_by", []):
        if x["domain"] not in seen:
            primary.setdefault("also_reported_by", []).append(x)
            seen.add(x["domain"])
    for k in ("value_php", "quantity", "unit", "qty_kg", "origin", "destination", "location", "district", "lat", "lon", "island_group", "conveyance"):
        if primary.get(k) in (None, "") and other.get(k) not in (None, ""):
            primary[k] = other[k]
    return primary


def make_id(rec):
    h = hashlib.sha1((rec["url"] or rec["headline"]).encode()).hexdigest()[:6].upper()
    code = {"BOC": "BOC", "PDEA": "PDEA", "PNP": "PNP", "PCG": "PCG", "Navy / AFP": "AFP", "NBI": "NBI"}
    first = rec["agencies"][0] if rec.get("agencies") else ""
    return f"PH-{code.get(first, 'OTH')}-{rec['date'].replace('-', '')}-{h}"


# ----------------------------------------------------------------------------- main collection
def collect(cfg, fixtures=None):
    sources = cfg["sources"]
    status = {s["id"]: {"feed_status": [], "articles": 0} for s in sources}
    candidates = []

    jobs = []  # (label, url, source_or_None)
    for s in sources:
        for f in s.get("feeds", []):
            jobs.append(("feed", f, s))
        q = f'site:{s["domain"]} (seized OR seizes OR intercepted OR smuggled OR confiscated) {LOOKBACK}'
        jobs.append(("gnews-site", GNEWS.format(q=urllib.parse.quote(q)), s))
    for tq in cfg.get("topic_queries", []):
        jobs.append(("gnews-topic", GNEWS.format(q=urllib.parse.quote(f"{tq} {LOOKBACK}")), None))

    if fixtures:
        files = sorted(Path(fixtures).glob("*.xml"))
        jobs = [("fixture", str(p), None) for p in files]

    for kind, url, src in jobs:
        try:
            if kind == "fixture":
                code, raw = 200, Path(url).read_bytes()
            else:
                code, raw = fetch(url)
                time.sleep(1.0)   # be polite
            items = parse_feed(raw)
            st = "Live (RSS)" if kind == "feed" else "Live"
        except urllib.error.HTTPError as e:
            items, st = [], ("Blocked" if e.code in (401, 403, 429) else "Error") + f" ({e.code})"
        except Exception as e:  # timeouts, DNS, bad XML
            items, st = [], "Unreachable" if "timed out" not in str(e) else "Timeout"
            log(f"  ! {kind} {url[:90]}: {e}")
        if src and kind == "feed":
            status[src["id"]]["feed_status"].append(st)
        if src and kind == "gnews-site":
            status[src["id"]]["feed_status"].append("Indexed" if items else ("No recent items" if st == "Live" else st))
        for it in items:
            if kind == "feed":
                s = src
            else:
                s = match_source(host_of(it["source_url"]) or host_of(it["link"]), sources)
            if not s:
                continue  # not a whitelisted reputable source
            status[s["id"]]["articles"] += 1
            title = strip_publisher(it["title"], it["source_name"])
            summary = it["summary"]
            if summary.startswith(title):
                summary = summary[len(title):]
            summary = strip_publisher(summary, it["source_name"]) if it["source_name"] else summary
            candidates.append((title, summary, it, s))
    return candidates, status


def build_records(candidates):
    out = []
    t_now = now_pht()
    for title, summary, it, s in candidates:
        ok, why = X.is_relevant(title, summary, s["ph_context"])
        if not ok:
            continue
        d = parse_date(it["published"]) or t_now
        if d < t_now - timedelta(days=10):
            continue
        rec = X.extract(title, summary, ph_context=s["ph_context"])
        rec.update({
            "date": d.date().isoformat(),
            "headline": title,
            "source_name": s["name"], "source_domain": s["domain"], "source_type": s["type"], "source_id": s["id"],
            "url": it["link"], "also_reported_by": [], "method": "auto (rules)",
            "first_seen": t_now.isoformat(timespec="minutes"),
        })
        rec = llm_refine(title, summary, rec)
        if rec.pop("_reject", None):
            continue
        rec["year"] = int(rec["date"][:4])
        rec["month"] = rec["date"][:7]
        rec["id"] = make_id(rec)
        out.append(rec)
    return out


def merge_into(store, new):
    added = 0
    by_url = {r["url"]: r for r in store}
    for rec in new:
        if rec["url"] in by_url:
            continue
        hit = next((r for r in store if same_event(r, rec)), None)
        if hit:
            idx = store.index(hit)
            store[idx] = merge(hit, rec)
        else:
            store.append(rec)
            added += 1
        by_url[rec["url"]] = rec
    store.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    return added


# ----------------------------------------------------------------------------- outputs
def write_outputs(store, cfg, status, run_info):
    DATA.mkdir(exist_ok=True)
    save_json(DATA / "seizures.json", {"generated": run_info["finished"], "rows": store}, compact=True)
    with open(DATA / "seizures.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in store:
            row = dict(r)
            row["agencies"] = "; ".join(r.get("agencies", []))
            row["also_reported_by"] = " | ".join(f'{x["domain"]} {x["url"]}' for x in r.get("also_reported_by", []))
            w.writerow(row)

    prev = {s["id"]: s for s in load_json(DATA / "sources.json", {"rows": []})["rows"]}
    cases = {}
    for r in store:
        cases[r.get("source_domain")] = cases.get(r.get("source_domain"), 0) + 1
        for x in r.get("also_reported_by", []):
            cases[x["domain"]] = cases.get(x["domain"], 0) + 1
    rows = []
    for s in cfg["sources"]:
        st = status.get(s["id"]) if status else None
        p = prev.get(s["id"], {})
        if st and st["feed_status"]:
            fs = st["feed_status"]
            live = any(x.startswith("Live") or x in ("Indexed", "No recent items") for x in fs)
            access = "Live (RSS)" if "Live (RSS)" in fs else ("Live" if live else fs[0])
        else:
            access = p.get("status", "Not yet checked")
        rows.append({
            "id": s["id"], "name": s["name"], "country": s["country"], "type": s["type"], "domain": s["domain"],
            "feeds": s.get("feeds", []), "status": access,
            "articles_scanned": p.get("articles_scanned", 0) + (st["articles"] if st else 0),
            "records": cases.get(s["domain"], 0),
            "last_checked": run_info["finished"] if st else p.get("last_checked", ""),
        })
    save_json(DATA / "sources.json", {"generated": run_info["finished"], "rows": rows})
    with open(DATA / "sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            r = dict(r, feeds=" ".join(r["feeds"]))
            w.writerow(r)

    fin = datetime.fromisoformat(run_info["finished"])
    nxt = fin.replace(minute=0, second=0, microsecond=0)
    nxt = nxt.replace(hour=12) if fin.hour < 12 else (nxt + timedelta(days=1)).replace(hour=0)
    meta = {
        "last_updated": run_info["finished"], "next_scheduled": nxt.isoformat(timespec="minutes"),
        "schedule": "Daily at 00:00 and 12:00 Philippine Time (UTC+8)",
        "records_total": len(store), "records_added_last_run": run_info["added"],
        "candidates_last_run": run_info["candidates"], "sources_total": len(cfg["sources"]),
        "mode": run_info["mode"],
    }
    save_json(DATA / "meta.json", meta)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", help="offline test: directory of RSS .xml files")
    ap.add_argument("--rebuild", action="store_true", help="only rebuild outputs from stored records")
    args = ap.parse_args()

    cfg = load_json(CONFIG, None)
    store = load_json(DATA / "seizures.json", {"rows": []})["rows"]
    if not store and SEED.exists():
        store = load_json(SEED, [])
        log(f"Seeded {len(store)} manually verified records")
        for r in store:
            r.setdefault("first_seen", now_pht().isoformat(timespec="minutes"))

    status, n_cand, added, mode = None, 0, 0, "rebuild"
    if not args.rebuild:
        mode = "fixtures" if args.fixtures else "live"
        cands, status = collect(cfg, args.fixtures)
        n_cand = len(cands)
        new = build_records(cands)
        added = merge_into(store, new)
        log(f"{n_cand} whitelisted items scanned, {len(new)} seizure reports, {added} new events")

    meta = write_outputs(store, cfg, status, {
        "finished": now_pht().isoformat(timespec="minutes"), "added": added, "candidates": n_cand, "mode": mode})
    log(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
