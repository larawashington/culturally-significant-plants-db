# Ethnobotany of USDA Culturally Significant Plants

Pipeline that collects, cleans, and loads ethnobotanical uses and plant distribution data for the 259 plants on the USDA Culturally Significant Plants (CSP) list into a SQLite database (`ethnobotany.db`) and Parquet exports.

Published dataset on Hugging Face: https://huggingface.co/datasets/larawashington/usda-csp-ethnobotany

[![Live Visualization](https://img.shields.io/badge/Live_Site-Launch_3D_Visualization_%E2%86%92-84a96e?style=for-the-badge&labelColor=0e0d0b)](https://psam5505-javascript.github.io/CSP-viz/)

## Pipeline

![End-to-end data pipeline](images/pipeline.svg)

## Data model

![Relational data model](images/data_model.svg)

## Repository layout

| Path | What it does |
|---|---|
| `notebooks/01_collect.ipynb` | Fetches USDA PLANTS API data and scrapes NAEB species/use pages into `data/raw/` |
| `notebooks/02_clean.ipynb` | Normalizes names, links NAEB pages to USDA symbols, splits tribes/sources/places into `data/clean/` |
| `notebooks/03_database.ipynb` | Builds `ethnobotany.db` from `schema.sql`, checks foreign keys, and answers research queries |
| `helpers.py` | Cached HTTP helpers (`cached_get`, `cached_post`) with polite delays and retries |
| `schema.sql` | SQLite DDL: 8 tables, 11 indexes, and 3 connection views |
| `scripts/export_hf.py` | Exports typed Parquet files and copies `ethnobotany.db` + `schema.sql` into `hf_upload/` |
| `images/` | Pipeline and relational data model diagrams |

The raw and clean CSVs in `data/raw/` and `data/clean/` are included in the repository; the HTTP scrape cache (`data/raw/cache/`), generated database (`*.db`), `hf_upload/`, and local reference folders (`archive/`, `docs/`, `plant-silhouettes/`) are excluded by `.gitignore`.

## How to rebuild locally

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the notebooks in order (`notebooks/01_collect.ipynb` → `02_clean.ipynb` → `03_database.ipynb`). Note that scraping all 9,862 NAEB detail pages in notebook 01 takes about 3 hours on a cold cache.
3. Export the Hugging Face bundle (`hf_upload/`):
   ```bash
   python scripts/export_hf.py
   ```

## Sources and citations

- **USDA PLANTS Database** (`https://plants.usda.gov`): CSP list, plant profiles, synonyms, and state/county distribution (U.S. federal government public domain).
- **Native American Ethnobotany Database** (`http://naeb.brit.org`): compiled by Daniel E. Moerman and hosted by the Botanical Research Institute of Texas (BRIT). Each of the 185 underlying publications is stored in the `source` table.

## Historical sources note

The ethnobotanical records come from publications written between 1874 and 1993, mostly by outside anthropologists and botanists rather than the Indigenous communities named. Historical spellings and dated exonyms are kept verbatim in `tribe.tribe_name` for traceability, while `tribe.nation` groups regional subdivisions.

## License

Code, SQL schema, and notebooks in this repository are released under the [MIT License](LICENSE). Upstream USDA PLANTS data is public domain; NAEB records are shared for research and educational use with attribution to Moerman / BRIT and the original sources in `source`.
