"""Export tables and views from ethnobotany.db into typed Parquet files for Hugging Face."""

import shutil
import sqlite3
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "ethnobotany.db"
SCHEMA_PATH = ROOT / "schema.sql"
OUT_DIR = ROOT / "hf_upload"
PARQUET_DIR = OUT_DIR / "data"

SCHEMAS = {
    "plant": pa.schema([
        ("plant_id", pa.string()),
        ("usda_master_id", pa.int64()),
        ("scientific_name", pa.string()),
        ("genus", pa.string()),
        ("species_epithet", pa.string()),
        ("infra_epithet", pa.string()),
        ("common_name", pa.string()),
        ("rank", pa.string()),
        ("family", pa.string()),
        ("family_common", pa.string()),
        ("parent_id", pa.string()),
        ("growth_habit", pa.string()),
        ("duration", pa.string()),
        ("plant_guide_url", pa.string()),
        ("is_csp", pa.int64()),
    ]),
    "plant_name": pa.schema([
        ("plant_id", pa.string()),
        ("name", pa.string()),
        ("name_type", pa.string()),
    ]),
    "tribe": pa.schema([
        ("tribe_id", pa.int64()),
        ("tribe_name", pa.string()),
        ("nation", pa.string()),
    ]),
    "source": pa.schema([
        ("source_id", pa.int64()),
        ("citation", pa.string()),
        ("authors", pa.string()),
        ("year", pa.int64()),
        ("title", pa.string()),
    ]),
    "use_type": pa.schema([
        ("use_type_id", pa.int64()),
        ("category", pa.string()),
        ("subcategory", pa.string()),
    ]),
    "place": pa.schema([
        ("place_id", pa.string()),
        ("level", pa.string()),
        ("name", pa.string()),
        ("country", pa.string()),
        ("parent_id", pa.string()),
    ]),
    "plant_place": pa.schema([
        ("plant_id", pa.string()),
        ("place_id", pa.string()),
    ]),
    "use": pa.schema([
        ("use_id", pa.int64()),
        ("plant_id", pa.string()),
        ("tribe_id", pa.int64()),
        ("use_type_id", pa.int64()),
        ("source_id", pa.int64()),
        ("pages", pa.string()),
        ("match_type", pa.string()),
        ("naeb_species_id", pa.int64()),
        ("naeb_name", pa.string()),
        ("naeb_usda_symbol", pa.string()),
        ("notes", pa.string()),
    ]),
    "v_shared_use": pa.schema([
        ("plant_a", pa.string()),
        ("plant_b", pa.string()),
        ("tribe_id", pa.int64()),
        ("use_type_id", pa.int64()),
        ("n_uses_a", pa.int64()),
        ("n_uses_b", pa.int64()),
    ]),
    "v_co_ingredient": pa.schema([
        ("plant_a", pa.string()),
        ("plant_b", pa.string()),
        ("use_id", pa.int64()),
        ("tribe_id", pa.int64()),
        ("use_type_id", pa.int64()),
        ("source_plant_id", pa.string()),
        ("mentioned_plant_id", pa.string()),
        ("notes", pa.string()),
    ]),
}


def export_all():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PARQUET_DIR.mkdir(parents=True, exist_ok=True)

    shutil.copy2(DB_PATH, OUT_DIR / "ethnobotany.db")
    shutil.copy2(SCHEMA_PATH, OUT_DIR / "schema.sql")

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        for name, arrow_schema in SCHEMAS.items():
            df = pd.read_sql_query(f"SELECT * FROM {name}", con)
            for field in arrow_schema:
                if pa.types.is_integer(field.type):
                    df[field.name] = df[field.name].astype("Int64")
                elif pa.types.is_string(field.type):
                    df[field.name] = df[field.name].astype("string")

            table = pa.Table.from_pandas(df, schema=arrow_schema, preserve_index=False)
            out_file = PARQUET_DIR / f"{name}.parquet"
            pq.write_table(table, out_file, compression="snappy")

            # Read back and verify row count and schema
            check = pq.read_table(out_file)
            assert check.num_rows == len(df), f"{name}: row mismatch {check.num_rows} != {len(df)}"
            assert check.schema.equals(arrow_schema), f"{name}: schema mismatch"
            print(f"{name:16s} {check.num_rows:>7d} rows -> {out_file.relative_to(ROOT)}")

        # Spot-checks for CSV type-loss hazards
        place_tbl = pq.read_table(PARQUET_DIR / "place.parquet")
        place_ids = place_tbl.column("place_id").to_pylist()
        assert "01013" in place_ids, "Leading-zero FIPS '01013' missing from place.parquet"

        plant_tbl = pq.read_table(PARQUET_DIR / "plant.parquet")
        master_col = plant_tbl.column("usda_master_id")
        assert pa.types.is_int64(master_col.type), f"Unexpected type: {master_col.type}"
        assert master_col.null_count == 14, f"Expected 14 nulls, got {master_col.null_count}"
        print("Verified place_id='01013' (string) and plant.usda_master_id (int64, 14 nulls)")
    finally:
        con.close()


if __name__ == "__main__":
    export_all()
