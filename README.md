# RMO OSINT Seizure Portal

An open-source register and dashboard of seizures in three views: **in the Philippines**, **abroad of shipments originating from the Philippines**, and **worldwide**. It updates itself **every day at 12:00 AM and 12:00 PM Philippine Time** and accepts reports **only from whitelisted reputable sources** worldwide.

Modelled on the RDIPP OSINT Portal (Sri Lanka Customs) and adapted for the Bureau of Customs. It covers **all commodities**, not only drugs.

| Page | What it shows |
|---|---|
| `index.html`: Overview | KPIs, Philippine seizure-location map, BOC collection districts, monthly trend, commodity and agency breakdowns, world map of linked countries, latest seizures |
| `seizure-register/` | Philippine Seizures: seizures made in the Philippines. Filters (commodity, agency, BOC district, country, route type, year, source type, keyword, map click), a table linking to each source, CSV export |
| `seizure-register/from-ph.html` | Seizures from the Philippines: seizures by other countries of goods originating from the Philippines, on a world map, with country ranking, commodities, a monthly trend, a table and CSV export |
| `seizure-register/world.html` | World Seizures: every seizure worldwide on a world map, with top countries, commodities, agencies, a monthly trend, a filterable table and CSV export. Philippine-linked records are marked |
| `source-register/` | The reputable-source whitelist, with live accessibility status recorded on every run |

## What counts as a record

**Customs administration and international illicit trade only.** A seizure is kept only when the report shows a customs or cross-border trade link:
- a customs or border agency
- smuggling, contraband or misdeclared goods
- an import, export, shipment, container, cargo or parcel
- a port, airport, seaport or border
- an interception at sea
- a cross-border route
- international wildlife trafficking

Purely domestic enforcement, such as street-level drug buy-busts, drug den raids and cultivation or eradication, is excluded. Stored records are re-checked on every run. The reason a record qualifies is saved in `trade_basis`.

Single seizure events, in one of three scopes:
- **Philippines:** seizures made in the Philippines by BOC, PDEA, PNP, PCG, the Navy/AFP, NBI, DA and others.
- **From the Philippines:** seizures made by other countries with a Philippine origin. A record counts when the report says the goods came from the Philippines, or shows a Philippine connection (a Filipino national or courier, a flight or route from Manila, Cebu, Clark or Davao, a Philippine carrier, or a Philippine-flagged vessel or crew). The reason is stored in `ph_origin_basis`.
- **World:** every seizure in every country, with no Philippine link needed. Those bound for the Philippines are flagged. The World page and the Overview's World count also include the two sections above.
- **Commodities:** illegal drugs, cigarettes and tobacco, vapes, agricultural and food products, fuel, counterfeit goods, firearms, wildlife, currency, vehicles, pharmaceuticals and chemicals, general or misdeclared merchandise.
- **Excluded automatically:** annual or year-to-date totals, destruction and condemnation events, auctions and donations, items with no seizure, and anything not published by a whitelisted source.
- **Duplicates:** the same event reported by several outlets is merged into one record. Official sources take priority as the primary link, and the other outlets are kept under *also reported by*.

## How the twice-daily update works

```
GitHub Actions (cron 16:00 & 04:00 UTC = 00:00 & 12:00 PHT)
  └─ collector/collect.py
       1. reads collector/config/sources.json (the whitelist + topic queries)
       2. fetches direct RSS feeds, plus Google News RSS (Philippine queries: last 3 days;
          world queries across 17 English-language editions: last 24 hours; customs searches in
          16 other languages); then a rotating slice of 180 worldwide sources is searched in its own
          language (site: query, last 7 days) — the whole list of ~1,500 sources is covered every ~4 days.
          Rotation position: data/rotation_state.json
       3. keeps only items from whitelisted publishers or official government websites (.gov, .gov.xx, .go.xx, ...)
       4. relevance filter → extraction (scope, country where seized, commodity, agency, value in any currency
          → approx. US$ and ₱, quantity, place → BOC district, origin, destination)
       5. de-duplicates against stored records and merges coverage
       6. writes data/seizures.json|csv (Philippines + From the Philippines),
          data/world/YYYY-MM.json|csv (World, one file per month), data/world_index.json,
          data/sources.json|csv, data/meta.json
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
- **Tune what is collected:** edit `topic_queries` (Philippines), `ph_origin_queries`, `world_queries` and `gnews_editions` in the same file.
- **Exchange rates:** edit `usd_rates` in the same file. These are approximate rates used only to compare values.
- **Fix the rules:** edit `collector/extract.py` (keywords, gazetteer → BOC district, units), then run `python -m unittest discover tests`.
- **Correct a record by hand:** edit `data/seizures.json` and run `python collector/collect.py --rebuild` to regenerate the CSV and stats.
- **Test offline:** `python collector/collect.py --fixtures tests/fixtures` (run it in a copy of the folder, because it writes to `data/`).

`collector/seed_records.json` holds 44 records from January–November 2026 that were verified by hand from public reports. They are used only when `data/seizures.json` is empty.

## Source reputation tiers

Every source carries a tier, shown as a badge next to each record and on the Sources page:

| Tier | Meaning |
|---|---|
| **A · Official** | Government agencies and international bodies, the primary record (includes auto-accepted official government websites) |
| **B · Wire / outlet of record** | International news agencies and global newspapers of record |
| **C · Established national media** | Major national newspapers and broadcasters |
| **D · Regional / specialist** | Regional papers, and trade or investigative specialists |

When several outlets report the same seizure, the highest-tier source becomes the main link. Tiers are set in `collector/config/sources.json` (`reputation`).

## Historical backfill

Besides the latest news, every run also searches **past months**, one month at a time and newest first, using Google News date-range searches. It continues until the whole 3-year window is covered, then stops automatically.
- Progress is saved in `data/backfill_state.json` and shown on the Overview as **History: X of 36 months**.
- Each run spends up to `backfill_minutes_per_run` minutes on it (default 12, about 4 months per run). With the twice-daily schedule, the full 3 years are collected in about 4–5 days.
- To finish sooner, press **Run workflow** a few extra times.
- To re-collect a month, delete it from the `done` list in `data/backfill_state.json`.

## Data retention (3 years)

The portal keeps a **rolling 3-year window**. On every run, records whose seizure date is more than 3 years old are deleted from `data/seizures.json`, and world month files that fall outside the window are removed. The cut-off date appears on the site as "Data window". To change the window, edit `retention_years` in `collector/config/sources.json`. Deleted records stay in the repository's commit history.

## Data governance

Every record comes from a publicly accessible report and links to it. **No restricted law-enforcement data is used or permitted.** That includes WCO CEN data, E2M or other BOC internal systems, and case files. `.gitignore` blocks common restricted-data file names. Values and quantities are as stated by the source, and districts for inland locations are approximate. Treat the register as open-source indicators, not official statistics.

## Worldwide source register (credit)

About 1,370 worldwide sources (customs, police and drug agencies, state news agencies, national media in 220
countries and territories) build on the public **RDIPP OSINT Source Register** prepared by Sankha Karunasekara,
Sri Lanka Customs (https://github.com/sankhaKarunasekara/RDIPP_OSINT). Entries marked Dead or DNS-failed there were
left out; reputation tiers (A–D) were assigned by RMO. These sources carry `"origin": "RDIPP OSINT register"` in
`collector/config/sources.json`. Headlines from local-language sources are stored in their original language.

## Unreadable sources are removed

The BOC website (customs.gov.ph) was removed: it refuses automated access and is not in Google's news index;
BOC seizures are captured from the media reports of its releases. Any source whose feed refuses access (HTTP 401/403)
on 3 updates in a row, and for which nothing was ever found through the news index, is dropped automatically.
The list is kept in data/source_health.json and in meta.json ("sources_removed").

## Values and quantities from the article text

Headlines often leave out the value or quantity. For records missing either, the collector opens the article
(Google News links are first resolved to the publisher's page), reads the description and first paragraphs, and fills
the missing value and/or quantity. It never overwrites a value already read from the headline. About 5 minutes per
regular update are used for this; once the history backfill is complete, the hourly runs do only this. Each record is
tried at most twice ("enriched" field). Articles behind paywalls or on sites that refuse automated access cannot be read.

## Data checks applied to stored records (every update)

Each update re-checks every automatic record with the current rules:
- follow-up stories (probes, charges, permits revoked, "not linked", hand-overs) and period totals
  ("last year", "in October", "FY26", "since the start of") are removed;
- Philippine outlets: nationalities and origins ("Canadian parcel", "Chinese national", "Laos shipment") are not the
  place of seizure; the record stays in the Philippines unless the headline places the seizure abroad;
- a bare "$" or "Rs" is read as the local currency of the country where the seizure was made (HK$, A$, J$, PKR, LKR ...);
- one name per country (Hong Kong, Macau ...); regional source labels are not used as seizure countries;
- same-day reports of one seizure by different outlets are merged.
Official feeds: Government of Canada news (CBSA, RCMP) is read directly, back to the start of the 3-year window.

## Summaries

Every record has a `summary` column in seizures.csv and the world CSVs (and in "Export what I'm viewing"):
- with an ANTHROPIC_API_KEY repository secret, Claude writes a 2-sentence summary in its own words from the
  article's opening (who seized what, how much, value, where, concealment, route, arrests) - `summary_source`
  "Claude (article text)";
- without it, a factual summary is built from the record (agency, quantity, commodity, value, place, date, route,
  conveyance) - `summary_source` "rules (headline + article facts)".
On the website the summary shows when you hover over a headline.
- `key_quote`: one short phrase from the article in its own wording (at most 14 words), the sentence that states the
  seizure, cut around the seizure verb. Taken from the publisher's feed description or the article's opening. It is kept
  short on purpose: a quotation with a link to the source, not a copy of the article.
