# Ethnobotany of USDA Culturally Significant Plants: Project Plan

**Course:** Parsons Data Structures, final project
**Last updated:** 2026-12-02 (simplified from v1, which is in `archive/PLAN-v1-2026-11-12.md`)

---

## 1. Goal

Build **one SQLite database** that holds every documented use of every plant on the USDA Culturally Significant Plants (CSP) list. Each use is broken down by tribe, use type and source, so you can query the connections between plants.

**Who it's for:** researchers who use SQL to explore which plants connect to which, and how.

**Questions it should answer.** We don't know yet what the data will show, so this is a starting list:

1. Which plant was used by the most tribes?
2. Which plants have the most varied uses (the most different use types)?
3. Which plants were used for the same purpose (e.g. Cold Remedy) by many tribes?
4. Which pairs of plants did the same tribe use for the same purpose? (a plant ↔ plant connection)
5. Which plants were prepared or used **together** in one remedy or food? (from the notes)
6. Which tribes used the widest range of CSP plants?
7. Which plants are mostly food, mostly medicine, or both?
8. Which plant families are most culturally significant by number of uses?

The final notebook answers each of these with a SQL query.

---

## 2. What we already have

The scraping is mostly done. The CSVs in `data/` came from `reference_get_data.ipynb`, and I checked them three independent ways (9,639 uses, no duplicates). **We reuse them instead of scraping again.**

| File | Rows | What it is |
|---|---|---|
| `usda_culturally_significant.csv` | 265 | the CSP list (259 unique symbols) |
| `usda_profiles.csv` | 265 | family, growth habit, MasterId |
| `usda_distribution.csv` | 109,349 | where each plant grows: about 5.6k state rows and 104k county rows |
| `naeb_species_index.csv` | 4,260 | every NAEB species name and id |
| `naeb_uses_tidy.csv` | 9,639 | **one row per documented use:** plant, tribe, category, subcategory, source |

What the existing data already contains: **9,639 uses, 235 tribe names, 185 publications, 176 use types**, covering roughly 200–230 of the 259 CSP plants.

**Still missing:**
- **USDA synonyms.** About 260 quick API calls. They let us match plants that NAEB lists under an older name (e.g. *Salix interior* → *Salix exigua*).
- **NAEB notes.** The free text on each use's own page (part used, preparation, other ingredients). This takes 9,639 requests, about 1.5 hours unattended, cached and resumable. **Decided: scrape them.**

---

## 3. Pipeline: 3 notebooks

The old plan had 8 notebooks. This one has 3: **collect → clean → database**.

| # | Notebook | Does | Output |
|---|---|---|---|
| — | `helpers.py` | cached, polite HTTP requests (already written) | — |
| 01 | `01_collect.ipynb` | Loads the existing CSVs and fetches only what's missing: synonyms, and the notes as a long background run. Everything is cached and safe to re-run. | `data/raw/*.csv` |
| 02 | `02_clean.ipynb` | Turns raw data into tidy tables: matches NAEB names to CSP plants, splits out tribes, sources and use types, and parses the notes | `data/clean/*.csv` |
| 03 | `03_database.ipynb` | Creates the schema, loads the CSVs, runs integrity checks, builds the connection views, and answers the §1 questions | `schema.sql`, `ethnobotany.db` |

What each notebook teaches:
- **01:** APIs vs scraping, caching, resumable jobs.
- **02:** the core of the project: name matching, normalization (one fact in one place), regex and keyword parsing.
- **03:** primary and foreign keys, joins, self-joins, views, aggregation.

`01_usda_plants.ipynb` is an empty skeleton from the old plan. It gets replaced by `01_collect.ipynb`.

---

## 4. Database schema (simplified)

Eight core tables plus three parsed from the notes. `PK` = primary key, `FK` = foreign key.

```
plant ─┬─< plant_name            (every name that points to a plant, for matching)
       ├─< plant_place >── place (where it grows; county → state, self-referencing)
       ├── parent_id → plant     (variety → its species)
       └─< use >── tribe
             ├── use_type        (category + subcategory, e.g. Drug / Cold Remedy)
             ├── source          (the publication)
             └─< use_part / use_preparation / use_ingredient   (parsed from notes)
```

| Table | One row = | Key columns |
|---|---|---|
| `plant` | one CSP plant (plus a parent species if NAEB only records the species) | `plant_id` (USDA symbol), `scientific_name`, `common_name`, `family`, `rank`, `parent_id`, `is_csp` |
| `plant_name` | one name string → one plant | `plant_id`, `name`, `name_type` (`accepted` / `synonym` / `naeb`) |
| `tribe` | one NAEB tribe name | `tribe_id`, `tribe_name` (as NAEB writes it), `nation` (split at the comma, then checked by hand: 235 names → about 197 nations) |
| `source` | one publication | `source_id`, `citation`, `authors`, `year` |
| `use_type` | one category/subcategory pair | `use_type_id`, `category`, `subcategory` |
| **`use`** | **one documented use (the fact table, 9,639 rows)** | `use_id` (NAEB id), `plant_id`, `tribe_id`, `use_type_id`, `source_id`, `pages`, `notes`, `naeb_name`, `match_type` (`exact` / `synonym` / `broader`) |
| `place` | one state/province or one county | `place_id` (county = 5-digit FIPS, state = `US-36` / `CA-01`), `level`, `name`, `country`, `parent_id` (county → state) |
| `plant_place` | one plant × one place | `plant_id`, `place_id` |
| `use_part` · `use_preparation` | one use × one part / preparation | `use_id`, `part` / `preparation` |
| `use_ingredient` | one use × one other ingredient | `use_id`, `ingredient_text`, `plant_id` (NULL if it isn't a CSP plant) |

**Connections are SQL views.** They are computed from the tables and never stored, so they can't go out of date.
- `v_shared_use`: two plants used by the **same tribe for the same use type**. Works with the data we already have.
- `v_co_ingredient`: two plants named **in the same use** (from the notes).
- `v_plant_connection`: both views combined, with a `connection_type` column.

**What's simpler than v1:**
- `taxon` is renamed `plant`.
- The flattening and publishing notebook (08) is gone for now.

---

## 5. Decisions made (from v1's open questions)

| Question | Decision | Why |
|---|---|---|
| Re-scrape everything, or reuse? | **Reuse** the verified CSVs and fetch only the gaps | The counts match three ways, so re-scraping adds time and nothing else. |
| Which plant does a use link to? | The **most specific** match: the variety if NAEB names it, otherwise the species. `parent_id` lets you roll up to species in a query. | Keeps detail, and rolling up is one join. |
| Who is it for? | **SQL researchers** exploring connections | You said so. It means the normalized database is the product, and flat exports can wait. |
| Location on the use row? | **No.** NAEB uses have no location. Plant range lives in its own table. | Crossing uses with counties turns 9,639 rows into about 5.4M false ones. |
| Notes keyword lists | Decided in notebook 02 **after reading a sample of notes** | You can't pick good keywords before seeing the text. |
| HF configs, flat tables, versioning, NULL docs | **Later**, once the database exists | You said not to worry about the config yet. |
| Silhouettes | **Moved** to `plant-silhouettes/` and not part of this project | Paused visualization work. |

---

## 6. Decisions from the 2026-12-02 questions

| Question | Decision | What it means for the build |
|---|---|---|
| Q1. Notes | **Scrape them** | Notebook 01 runs the roughly 1.5 h scrape in the background. Notebook 02 parses part, preparation and co-ingredients with keyword lists chosen after reading a sample. |
| Q2. Geography | **States and counties** | One `place` table holds both levels: each county points to its state (a self-reference). `plant_place` links plants to places. A state-level question is one join. |
| Q3. Broader names | **Include them, flagged** | Uses recorded under a broader or lumped name (variety → species, *Hierochloe hirta* ← *H. odorata*) link to the broader plant row, with `use.match_type = 'broader'`. Researchers can filter them out. |
| Q4. Tribes | **Keep both levels** | `tribe_name` is kept as NAEB writes it, plus a `nation` column. Queries can count at either level, and the README says which level each example uses. |

## 7. Later (not now)

- **Publishing:** code on GitHub, data on Hugging Face. Pick the configs once we can see the data.
- **Citations:** USDA PLANTS; Moerman, *Native American Ethnobotany* (via BRIT NAEB); each publication in `source`.
- **CARE / Indigenous data note** for the README. The data comes from historical (1874–1993), outsider-authored publications. Some NAEB tribe names are dated exonyms (e.g. "Eskimo"). We keep them as the source wrote them, and the `nation` column can hold current names.

---

## 8. Folder layout

```
Final-Project/
  PLAN.md                    this file
  helpers.py                 cached HTTP helpers
  01_collect.ipynb  02_clean.ipynb  03_database.ipynb   (to create)
  reference_get_data.ipynb   the original scrape: answer key, don't edit
  data/                      existing CSVs; raw/ and clean/ for the new notebooks
  pdfs/                      reference PDFs (CSP list, Kindscher 1998)
  archive/                   old plan, week-10 exploration notebooks
  plant-silhouettes/         PAUSED, separate project (see its README.md)
```
