# BOC OSINT Seizure Portal

An open-source register and dashboard of **seizures linked to the Philippines**. It updates itself **every day at 12:00 AM and 12:00 PM Philippine Time** and accepts reports **only from whitelisted reputable sources** worldwide.

Modelled on the RDIPP OSINT Portal (Sri Lanka Customs) and adapted for the Bureau of Customs. It covers **all commodities**, not only drugs.

| Page | What it shows |
|---|---|
| `index.html`: Overview | KPIs, Philippine seizure-location map, BOC collection districts, monthly trend, commodity and agency breakdowns, world map of linked countries, latest seizures |
| `seizure-register/` | Every record. Filters (commodity, agency, BOC district, origin country, route type, year, source type, keyword, map click), quick chips, a table linking to each source, CSV export |
| `source-register/` | The reputable-source whitelist, with live accessibility status recorded on every run |

## What counts as a record

- **In scope:** single seizure events involving the Philippines:
  - BOC operations at any port or district
  - seizures by PDEA, PNP, PCG, the Navy/AFP, NBI, DA and others
  - inbound shipments intercepted abroad that were bound for the Philippines
  - seizures abroad that are explicitly linked to the Philippines
- **Commodities:** illegal drugs, cigarettes and tobacco, vapes, agricultural and food products, fuel, counterfeit goods, firearms, wildlife, currency, vehicles, pharmaceuticals and chemicals, general or misdeclared merchandise.
- **Excluded automatically:** annual or year-to-date totals, destruction and condemnation events, auctions and donations, items with no seizure, and anything not published by a whitelisted source.
- **Duplicates:** the same event reported by several outlets is merged into one record. Official sources take priority as the primary link, and the other outlets are kept under *also reported by*.

## How the twice-daily update works

```
GitHub Actions (cron 16:00 & 04:00 UTC = 00:00 & 12:00 PHT)
  └─ collector/collect.py
       1. reads collector/config/sources.json (the whitelist + topic queries)
       2. fetches direct RSS feeds, plus Google News RSS limited to the last 3 days
       3. keeps only items whose publisher domain is on the whitelist
       4. relevance filter → extraction (commodity, agency, value ₱, quantity, place → BOC district, origin, route)
       5. de-duplicates against stored records and merges coverage
       6. writes data/seizures.json|csv, data/sources.json|csv, data/meta.json
  └─ commits data/ → deploys the site to GitHub Pages
```

The collector uses only the Python standard library, so there is nothing to install.

**Optional AI extraction:** add a repository secret `ANTHROPIC_API_KEY`. Claude will then refine each record's category, agencies, value and route, and reject items that are not single seizures. Without it, the rule-based extractor in `collector/extract.py` is used. You can change the model with an optional `CLAUDE_MODEL` environment variable in the workflow.

## Set it up (about 10 minutes)

1. Create a new GitHub repository (public is free for Pages), e.g. `BOC-OSINT-Portal`.
2. Upload the contents of this folder to the `main` branch, including the hidden `.github/` folder, `.gitignore` and `.nojekyll`.
3. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
4. **Settings → Actions → General → Workflow permissions: Read and write permissions.**
5. **Actions tab → "Update seizure data & deploy portal" → Run workflow** for the first collection. After that it runs by itself at 00:00 and 12:00 PHT.
6. Your portal will be live at `https://<your-username>.github.io/<repo-name>/`.

Notes:
- GitHub can start scheduled runs a few minutes late at busy times.
- GitHub pauses scheduled workflows in a repository with no activity for 60 days. The data commits from each run normally count as activity. If the schedule ever stops, re-enable it from the Actions tab.

## Maintaining it

- **Add or remove a source:** edit `collector/config/sources.json` (`domain`, `type`, `ph_context`, optional `feeds`).
- **Tune what is collected:** edit `topic_queries` in the same file.
- **Fix the rules:** edit `collector/extract.py` (keywords, gazetteer → BOC district, units), then run `python -m unittest discover tests`.
- **Correct a record by hand:** edit `data/seizures.json` and run `python collector/collect.py --rebuild` to regenerate the CSV and stats.
- **Test offline:** `python collector/collect.py --fixtures tests/fixtures` (run it in a copy of the folder, because it writes to `data/`).

`collector/seed_records.json` holds 44 records from January–November 2026 that were verified by hand from public reports. They are used only when `data/seizures.json` is empty.

## Data governance

Every record comes from a publicly accessible report and links to it. **No restricted law-enforcement data is used or permitted.** That includes WCO CEN data, E2M or other BOC internal systems, and case files. `.gitignore` blocks common restricted-data file names. Values and quantities are as stated by the source, and districts for inland locations are approximate. Treat the register as open-source indicators, not official statistics.
