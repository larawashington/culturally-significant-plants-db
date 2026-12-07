PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_plant_connection;
DROP VIEW IF EXISTS v_co_ingredient;
DROP VIEW IF EXISTS v_shared_use;

DROP TABLE IF EXISTS use;
DROP TABLE IF EXISTS plant_place;
DROP TABLE IF EXISTS plant_name;
DROP TABLE IF EXISTS place;
DROP TABLE IF EXISTS source;
DROP TABLE IF EXISTS tribe;
DROP TABLE IF EXISTS use_type;
DROP TABLE IF EXISTS plant;

CREATE TABLE plant (
    plant_id        TEXT    PRIMARY KEY,
    usda_master_id  INTEGER,
    scientific_name TEXT    NOT NULL,
    genus           TEXT    NOT NULL,
    species_epithet TEXT    NOT NULL,
    infra_epithet   TEXT,
    common_name     TEXT,   -- nullable for added parent species (is_csp = 0)
    rank            TEXT    NOT NULL CHECK (rank IN ('species', 'subspecies', 'variety')),
    family          TEXT    NOT NULL,
    family_common   TEXT,
    parent_id       TEXT    REFERENCES plant(plant_id),
    growth_habit    TEXT,
    duration        TEXT,
    plant_guide_url TEXT,
    is_csp          INTEGER NOT NULL CHECK (is_csp IN (0, 1))
);

CREATE TABLE plant_name (
    plant_id  TEXT NOT NULL REFERENCES plant(plant_id),
    name      TEXT NOT NULL,
    name_type TEXT NOT NULL CHECK (name_type IN ('accepted', 'synonym', 'naeb')),
    PRIMARY KEY (plant_id, name)
);

CREATE TABLE tribe (
    tribe_id   INTEGER PRIMARY KEY,
    tribe_name TEXT    NOT NULL UNIQUE,
    nation     TEXT    NOT NULL
);

CREATE TABLE source (
    source_id INTEGER PRIMARY KEY,
    citation  TEXT    NOT NULL UNIQUE,
    authors   TEXT    NOT NULL,
    year      INTEGER NOT NULL,
    title     TEXT    NOT NULL
);

CREATE TABLE use_type (
    use_type_id INTEGER PRIMARY KEY,
    category    TEXT    NOT NULL CHECK (category IN ('Drug', 'Food', 'Fiber', 'Dye', 'Other')),
    subcategory TEXT    NOT NULL,
    UNIQUE (category, subcategory)
);

CREATE TABLE place (
    place_id  TEXT PRIMARY KEY, -- US-36, CA-01, or 5-digit county FIPS
    level     TEXT NOT NULL CHECK (level IN ('state', 'county')),
    name      TEXT NOT NULL,
    country   TEXT NOT NULL,
    parent_id TEXT REFERENCES place(place_id)
);

CREATE TABLE plant_place (
    plant_id TEXT NOT NULL REFERENCES plant(plant_id),
    place_id TEXT NOT NULL REFERENCES place(place_id),
    PRIMARY KEY (plant_id, place_id)
);

CREATE TABLE use (
    use_id           INTEGER PRIMARY KEY,
    plant_id         TEXT    NOT NULL REFERENCES plant(plant_id),
    tribe_id         INTEGER NOT NULL REFERENCES tribe(tribe_id),
    use_type_id      INTEGER NOT NULL REFERENCES use_type(use_type_id),
    source_id        INTEGER NOT NULL REFERENCES source(source_id),
    pages            TEXT,
    match_type       TEXT    NOT NULL CHECK (match_type IN ('exact', 'synonym', 'broader')),
    naeb_species_id  INTEGER NOT NULL,
    naeb_name        TEXT    NOT NULL,
    naeb_usda_symbol TEXT,
    notes            TEXT
);

CREATE INDEX idx_plant_parent      ON plant(parent_id);
CREATE INDEX idx_plant_family      ON plant(family);
CREATE INDEX idx_plant_name_name   ON plant_name(name);
CREATE INDEX idx_place_parent      ON place(parent_id);
CREATE INDEX idx_plant_place_place ON plant_place(place_id);
CREATE INDEX idx_tribe_nation      ON tribe(nation);
CREATE INDEX idx_use_plant         ON use(plant_id);
CREATE INDEX idx_use_tribe         ON use(tribe_id);
CREATE INDEX idx_use_type          ON use(use_type_id);
CREATE INDEX idx_use_source        ON use(source_id);
CREATE INDEX idx_use_tribe_type    ON use(tribe_id, use_type_id, plant_id);

CREATE VIEW v_shared_use AS
SELECT
    u1.plant_id    AS plant_a,
    u2.plant_id    AS plant_b,
    u1.tribe_id,
    u1.use_type_id,
    COUNT(DISTINCT u1.use_id) AS n_uses_a,
    COUNT(DISTINCT u2.use_id) AS n_uses_b
FROM use u1
JOIN use u2
  ON u1.tribe_id    = u2.tribe_id
 AND u1.use_type_id = u2.use_type_id
 AND u1.plant_id    < u2.plant_id
GROUP BY u1.plant_id, u2.plant_id, u1.tribe_id, u1.use_type_id;

-- co-mentioned plants in use.notes (excludes self and parent/child)
CREATE VIEW v_co_ingredient AS
WITH norm AS MATERIALIZED (
    SELECT
        u.use_id,
        u.plant_id,
        u.tribe_id,
        u.use_type_id,
        u.notes,
        ' ' || LOWER(
            REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
                u.notes, '.', ' '), ',', ' '), ';', ' '), ':', ' '), '(', ' '), ')', ' ')
        ) || ' ' AS norm_notes
    FROM use u
    WHERE u.notes IS NOT NULL
),
targets AS MATERIALIZED (
    SELECT
        plant_id,
        parent_id,
        '% ' || LOWER(common_name) || ' %' AS pattern
    FROM plant
    WHERE common_name IS NOT NULL
      AND LENGTH(common_name) >= 4
)
SELECT
    CASE WHEN n.plant_id < t.plant_id THEN n.plant_id ELSE t.plant_id END AS plant_a,
    CASE WHEN n.plant_id < t.plant_id THEN t.plant_id ELSE n.plant_id END AS plant_b,
    n.use_id,
    n.tribe_id,
    n.use_type_id,
    n.plant_id AS source_plant_id,
    t.plant_id AS mentioned_plant_id,
    n.notes
FROM norm n
JOIN plant p1 ON p1.plant_id = n.plant_id
JOIN targets t
  ON t.plant_id != n.plant_id
 AND COALESCE(p1.parent_id, '') != t.plant_id
 AND COALESCE(t.parent_id, '') != p1.plant_id
 AND n.norm_notes LIKE t.pattern;

CREATE VIEW v_plant_connection AS
SELECT
    plant_a,
    plant_b,
    'shared_use' AS connection_type,
    tribe_id,
    use_type_id,
    NULL AS use_id
FROM v_shared_use
UNION ALL
SELECT
    plant_a,
    plant_b,
    'co_ingredient' AS connection_type,
    tribe_id,
    use_type_id,
    use_id
FROM v_co_ingredient;
