# AstroPlanner — Implementation Plan

> **Status (updated 2026-12-10):** Implemented; full quality gate green —
> `pytest` 108 passed, `ruff check`, `ruff format --check`, `mypy src` all clean.
> Since 2026-12-09: optional double-star separation bounds (`min/max_separation_arcsec`),
> double-star magnitude filters apply to the **fainter component**, meridian transit
> in the session window is a **hard filter**, azimuth sector half-width reduced to
> ±45°, a negative-declination sign bug in the OpenNGC fetch was fixed, and the
> surface-brightness filter (`filter_mode`) was **removed** at the user's request
> (SB is still stored in the database but never used). Source data files are in
> place and the full pipeline has been exercised end-to-end (4,114 DSOs,
> 5,463 Struve entries).
> This plan has been updated in place to match as-built reality. Key deviations from
> the original plan are recorded in the "Summary of Key Technical Decisions" table and
> inline below (Python 3.13, no `astroplan`, SEDS Messier dropped, fixed-width WDS
> parser, renamed magnitude config fields, azimuth-based direction sector, analytical
> transit). Known open items are listed at the bottom.

## Goal

Build a Python CLI application called **AstroPlanner** that helps amateur astronomers plan their observation sessions. The app reads a YAML config file with session parameters (location, time, direction, equipment, SQM), queries a local SQLite catalog database of deep sky objects and Struve double stars, calculates which targets are observable under the given conditions, and outputs a formatted markdown table of recommended targets.

The project consists of two isolated phases:
1. **Data Fetcher** (`astroplanner fetch`) — Downloads catalogs (OpenNGC — including Messier objects via its `M` cross-reference column — and WDS filtered for Struve double stars) and populates a SQLite database
2. **Core Planner** (`astroplanner plan`) — Filters and presents observable targets as markdown output

---

## Steps

### Step 1: Project Initialization
- Create project directory `astroplanner/`
- Initialize git repository with `git init`
- Initialize Python project with `uv init astroplanner`
- Create project structure:

```
astroplanner/
├── pyproject.toml
├── README.md
├── input.yaml.sample
├── .gitignore
├── src/
│   └── astroplanner/
│       ├── __init__.py
│       ├── __main__.py          # CLI entry point: fetch, plan commands
│       ├── fetch.py             # Phase 1: catalog data fetching (OpenNGC, WDS)
│       ├── planner.py           # Phase 2: core planning logic
│       ├── config.py            # YAML config parsing and Pydantic validation
│       ├── catalog.py           # SQLite database operations (init, schema, queries)
│       ├── calculations.py      # Limiting magnitude, coordinate transforms, visibility
│       └── output.py            # Markdown table generation
├── data/                    # Source files for fetch command
│   ├── openngc_database_files/  # From OpenNGC GitHub repo
│   └── README.md            # Instructions for obtaining source data
├── tests/                   # Test suite mirroring src/ layout
│   ├── test_config.py       # Config parsing and validation tests
│   ├── test_calculations.py # Limiting magnitude, visibility tests
│   ├── test_catalog.py      # SQLite schema and query tests
│   ├── test_fetch.py        # Data fetcher tests (incl. WDS fixed-width parser)
│   ├── test_planner.py      # End-to-end planning pipeline tests (DB layer stubbed)
│   └── test_output.py       # Markdown generation tests
└── astroplanner.db          # SQLite database (gitignored)
```

### Step 2: Create Dependencies (`pyproject.toml`)
- Set `python = ">=3.13"` *(as-built: raised from 3.11)*
- Add dependencies:
  - `astropy` — coordinate systems, time handling, sidereal time calculations, AltAz transforms
  - *(astroplan was dropped as-built: unused; astropy alone covers everything needed)*
  - `pyyaml` — YAML config file parsing
  - `pydantic` — input validation for config parameters
  - `click` — CLI framework with subcommands (`fetch`, `plan`)
- Add `[project.scripts]` entry: `astroplanner = astroplanner.__main__:cli`

### Step 3: Create Config Parser (`src/astroplanner/config.py`)
- Define `SessionConfig` Pydantic model with validation:
  ```python
  class SessionConfig(BaseModel):
      latitude: float = Field(..., ge=-90, le=90, description="Observer latitude")
      longitude: float = Field(..., ge=-180, le=180, description="Observer longitude")
      start_time: str = Field(..., description="Session start (ISO 8601 with TZ)")
      end_time: str = Field(..., description="Session end (ISO 8601 with TZ)")
      direction: Literal["north", "south", "east", "west"]
      min_altitude: float = Field(
          ..., ge=0, le=90, description="Min altitude above horizon (degrees)"
      )
      max_altitude: float = Field(
          ..., ge=0, le=90, description="Max altitude above horizon (degrees)"
      )
      telescope_diameter_mm: float = Field(
          ..., gt=0, description="Telescope aperture in mm"
      )
      sqm: float = Field(..., ge=18.0, le=23.0, description="SQM reading from your meter")
      # Hard magnitude range as numeric bounds on the magnitude scale
      # (smaller number = brighter object). Both optional.
      brightest_magnitude: float | None = None
      faintest_magnitude: float | None = None
      catalog_type: Literal["dso", "double_stars"]
      # As-built: optional angular separation bounds (arcsec, inclusive) for
      # double stars only; DSO rows carry no separation field
      min_separation_arcsec: float | None = None
      max_separation_arcsec: float | None = None
  ```
- Load config from `input.yaml` in the same directory as the script (or specified via `--config` flag)
- Parse datetimes with timezone info using `astropy.time.Time`
- Validate that `start_time < end_time`
- Add helper: `load_config(config_path: str = "input.yaml") -> SessionConfig`

### Step 4: Create Sample Config (`input.yaml.sample`)
- Create complete sample file with commented descriptions for each field:
  ```yaml
  # Observer location (WGS84 coordinates)
  latitude: 40.7128       # Your latitude (-90 to 90, North positive)
  longitude: -74.0060     # Your longitude (-180 to 180, West negative)

  # Session time (ISO 8601 with timezone offset)
  start_time: "2025-01-15T21:00:00+01:00"   # Example: Jan 15, 9 PM CET
  end_time: "2025-01-16T03:00:00+01:00"      # Example: Jan 16, 3 AM CET

  # Observation direction (cardinal)
  # App searches ±45° sector centered on this direction (as-built 2026-12-10:
  # reduced from ±60°; targets are additionally required to transit during the
  # session window)
  direction: south

  # Altitude limits above horizon (degrees)
  min_altitude: 20   # Objects below this altitude are ignored
  max_altitude: 80   # Objects above this are too close to zenith (avoiding airmass issues)

  # Equipment and sky quality
  telescope_diameter_mm: 200   # Telescope aperture in millimeters
  sqm: 21.5                   # Your SQM-L meter reading (typical range: 19-22)

  # Optional hard magnitude range (numeric bounds on the magnitude scale;
  # smaller number = brighter object)
  # brightest_magnitude: 3      # Reject objects brighter than mag 3
  # faintest_magnitude: 14      # Reject objects fainter than mag 14

  # Target catalog type
  catalog_type: dso            # "dso" or "double_stars"
  ```
- Include comments explaining SQM (measured with SQM-L device, not estimated)
- Save as `input.yaml.sample` in project root

### Step 5: Create SQLite Schema (`src/astroplanner/catalog.py` - part 1)
- Define database path as `./astroplanner.db` relative to project root
- Create two tables:

**Table: `deep_sky_objects`**
```sql
CREATE TABLE IF NOT EXISTS deep_sky_objects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,                    -- e.g., "M31" or "NGC 224"
    constellation TEXT NOT NULL,           -- e.g., "Andromeda"
    ra_hours REAL NOT NULL,                -- Right Ascension hours (0-24)
    ra_minutes REAL NOT NULL,              -- RA minutes (0-59)
    ra_seconds REAL NOT NULL,              -- RA seconds (0-59.999)
    dec_degrees REAL NOT NULL,             -- Declination degrees (-90 to 90)
    dec_minutes REAL NOT NULL,             -- Dec minutes (0-59)
    dec_seconds REAL NOT NULL,             -- Dec seconds (0-59.999)
    ra_decimal REAL NOT NULL,              -- RA converted to decimal hours
    dec_decimal REAL NOT NULL,             -- Dec converted to decimal degrees
    magnitude REAL NOT NULL,               -- Apparent visual magnitude
    obj_type TEXT NOT NULL,                -- e.g., "Galaxy", "Nebula", "Open Cluster"
    angular_size TEXT NOT NULL,            -- Angular size (e.g., "62.0 x 38.0 arcmin")
    cross_ref_messier TEXT,                -- Messier number if applicable (e.g., "M31")
    surface_brightness REAL,               -- As-built: OpenNGC SurfBr (B-band mag/arcsec², galaxies only; NULL otherwise)
    source TEXT NOT NULL                   -- e.g., "OpenNGC"
); -- Note: sexagesimal components (hours/minutes/seconds) are stored for formatted output;
   -- RA/Dec decimal columns are also stored to avoid repeated conversion.
CREATE INDEX IF NOT EXISTS idx_dso_ra ON deep_sky_objects(ra_decimal);
CREATE INDEX IF NOT EXISTS idx_dso_dec ON deep_sky_objects(dec_decimal);
CREATE INDEX IF NOT EXISTS idx_dso_constellation ON deep_sky_objects(constellation);
```

**Table: `double_stars`**
```sql
CREATE TABLE IF NOT EXISTS double_stars (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,                    -- e.g., "Mizar" or "STF 2740"
    constellation TEXT NOT NULL,           -- e.g., "Ursa Major"
    ra_hours REAL NOT NULL,
    ra_minutes REAL NOT NULL,
    ra_seconds REAL NOT NULL,
    dec_degrees REAL NOT NULL,
    dec_minutes REAL NOT NULL,
    dec_seconds REAL NOT NULL,
    ra_decimal REAL NOT NULL,
    dec_decimal REAL NOT NULL,
    mag_primary REAL NOT NULL,             -- Primary star magnitude
    mag_secondary REAL NOT NULL,           -- Secondary star magnitude
    separation_arcsec REAL NOT NULL,       -- Separation in arcseconds
    position_angle REAL NOT NULL,          -- Position angle (degrees from N through E)
    source TEXT NOT NULL                   -- "Struve_from_WDS"
);
CREATE INDEX IF NOT EXISTS idx_ds_ra ON double_stars(ra_decimal);
CREATE INDEX IF NOT EXISTS idx_ds_dec ON double_stars(dec_decimal);
CREATE INDEX IF NOT EXISTS idx_ds_constellation ON double_stars(constellation);
```
- Add helper functions *(as-built signatures — records first, `db_path` defaults to the
  module-level `DB_PATH` resolved via `pathlib` to the project root)*:
  - `init_db(db_path: Path = DB_PATH) -> None` — Creates tables if not exists
  - `clear_table(table_name: str, db_path: Path = DB_PATH) -> None` — Truncates one table
  - `clear_tables(db_path: Path = DB_PATH) -> None` — Clears both tables (for `--clear` flag)
  - `insert_dso_batch(records: list[dict], db_path: Path = DB_PATH) -> int` — Batch insert DSOs
  - `insert_ds_batch(records: list[dict], db_path: Path = DB_PATH) -> int` — Batch insert double stars
  - `get_all_dso(db_path: Path = DB_PATH) -> list[dict]` — Fetch all DSOs
  - `get_all_double_stars(db_path: Path = DB_PATH) -> list[dict]` — Fetch all double stars
- *(As-built: `double_stars` magnitude/separation/position-angle columns are nullable so
  partial WDS records insert without IntegrityError.)*

### Step 6: Create Data Fetcher (`src/astroplanner/fetch.py`)
- CLI command: `astroplanner fetch [--clear] [--catalog TYPE]`
- **--clear**: Drops existing tables before inserting
- **--catalog**: Optional filter; if `dso` only downloads DSO sources, if `double_stars` only downloads WDS

**Part A: Download OpenNGC (Deep Sky Objects)**
- Clone from `https://github.com/mattiaverga/openngc` or instruct user to place CSV files in `data/openngc_database_files/`
- Parse `NGC.csv` (semicolon-delimited, with header; 13 columns of interest)
- Extract fields: name, constellation, RA (`HH:MM:SS.ss`), Dec (`±DD:MM:SS.s`), magnitude, type, angular size
- As-built: also extracts the `SurfBr` column (mean B-band surface brightness
  within the 25 mag/arcsec² isophote, galaxies only) into the nullable
  `surface_brightness` column. The value is **stored but unused** — the SB filter
  was removed at the user's request (2026-12-10).
- Messier objects are covered via OpenNGC's `M` cross-reference column (107 entries)
- Filter out objects with magnitude > 15 (too faint for amateur use)
- Insert into `deep_sky_objects` table

**Part B: SEDS Messier Catalog — DROPPED as-built**
- `messcat.dat` no longer exists (every candidate URL returns an HTML catch-all page).
- OpenNGC's `M` column already provides Messier cross-references, so a separate
  Messier source (and its duplication problem) is unnecessary.

**Part C: Download WDS and Filter for Struve Double Stars** *(as-built: fixed-width parser)*
- User downloads the WDS main catalog from
  `https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/` (mirror:
  `https://www.astro.gsu.edu/wds/Webtextfiles/`; alternative: VizieR `B/wds`):
  - As-built: a single consolidated file, `data/wds_catalog.txt` (renamed from the
    USNO `wdsweb_summ2.txt` download); any `wds*.txt` name in `data/` is picked up.
    Verified 2026-12-09: 157,995 systems, all data lines exactly 130 columns,
    layout matches the WDS BIBLE spec column-for-column.
- Lines are **fixed-width, 130 columns** per the USNO "WDS BIBLE"
  (`https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/wdsweb_format.txt`):
  - Cols 1-10: coarse 2000 coordinates (`hhmm.t±ddmm`) — fallback only
  - Cols 11-17: Discoverer & number (e.g., `STF3053`)
  - Cols 39-45: PA first/last; Cols 47-57: separation first/last
  - Cols 59-69: magnitudes primary/secondary
  - Cols 113-130: precise coordinates (`HHMMSS.ss±DDMMSS.s`) — authoritative
- Parser (`_parse_wds_line`) slices exact column positions; whitespace-splitting
  is wrong because designations contain embedded spaces and empty fields collapse
- Prefers the most recent ("last") measurement for PA/separation; magnitudes stay
  `None` when blank (no fabricated defaults)
- **Filter**: Keep only entries whose discoverer starts with `STF` or `STT`
- Insert into `double_stars` table with `source = "Struve_from_WDS"`
- **Error handling**: If no WDS files are present, log a warning and return 0;
  continue with whatever files exist. Do not abort the entire fetch.

**Part D: Summary Output**
- Logged via `logging` (not `print`):
  ```
  Fetch complete: DSO=12450, Double Stars=5387, Database: <project root>/astroplanner.db
  ```

### Step 7: Create Limiting Magnitude Calculator (`src/astroplanner/calculations.py` - part 1)
- Function `calculate_limiting_magnitude(telescope_diameter_mm: float, sqm: float) -> float`:
  - Convert SQM to NELM (Naked Eye Limiting Magnitude):
    ```python
    # Linear interpolation from known reference points
    ref_points = [
        (22.0, 7.0),  # SQM 22.0 → NELM 7.0 (practically darkest sky)
        (21.0, 6.4),  # SQM 21.0 → NELM 6.4
        (20.0, 5.7),  # SQM 20.0 → NELM 5.7
        (19.0, 4.9),  # SQM 19.0 → NELM 4.9
    ]
    # Interpolate to find NELM for given SQM
    nelm = interpolate_sqm_to_nelm(sqm, ref_points)
    ```
  - Calculate telescope limiting magnitude:
    ```python
    import math

    aperture_mm = telescope_diameter_mm
    pupil_mm = 7.0  # Average dark-adapted human pupil diameter

    # Bradley Schaefer's formula (adapted for SQM input)
    lm = nelm + 5 * math.log10(aperture_mm / pupil_mm)

    return lm
    ```
  - Return calculated limiting magnitude (higher = can see fainter objects)

- Function `apply_hard_filters(magnitude: float, brightest_magnitude: float | None,
  faintest_magnitude: float | None) -> bool` *(as-built names)*:
  - Return `True` if object passes hard filters (or no filters set)
  - Logic:
    ```python
    too_bright = brightest_magnitude is not None and magnitude < brightest_magnitude
    too_faint = faintest_magnitude is not None and magnitude > faintest_magnitude
    return not (too_bright or too_faint)
    ```

### Step 8: Create Visibility Calculator (`src/astroplanner/calculations.py` - part 2)
- Function `get_target_alt_az(ra_decimal, dec_decimal, observer_location, time_utc)`:
  - Use `astropy.coordinates.SkyCoord` to create target coordinate:
    ```python
    from astropy.coordinates import SkyCoord, EarthLocation, AltAz
    from astropy.time import Time

    target = SkyCoord(ra=ra_decimal * u.hourangle, dec=dec_decimal * u.deg, frame="icrs")
    observer = EarthLocation(
        lat=observer_location["lat"] * u.deg, lon=observer_location["lon"] * u.deg
    )
    altaz_frame = AltAz(obstime=time_utc, location=observer)
    altaz = target.transform_to(altaz_frame)
    return {"altitude": altaz.alt.value, "azimuth": altaz.az.value}
    ```

- ~~Function `calculate_direction_sector`~~ — **DROPPED as-built.** The original
  design converted cardinal directions to an RA window, but "looking south" is an
  *azimuth* concept, not an RA one. Replaced with:
  - `azimuth_within_sector(azimuth: float, direction: str, half_width: float = SECTOR_HALF_WIDTH_DEG) -> bool`
  - Checks whether an observed azimuth lies within ±45° of the direction's azimuth (as-built 2026-12-10: reduced from ±60°)
    center (north 0°, east 90°, south 180°, west 270°), handling 0°/360° wraparound.
  - `check_target_visibility` samples altitude/azimuth and applies this sector test,
    so the direction filter is now actually enforced (it was dead code before).

- Function `classify_object_lifecycle(dec_decimal: float, observer_lat: float) -> str`:
  - Classify object based on declination and observer latitude *(as-built: hemisphere-aware)*:
    - `limit = 90 - |lat|`; if `|dec| > limit`, same-sign dec/lat → **"circumpolar"**,
      opposite-sign → **"never_rises"**; otherwise **"rises_sets"**
  - Return classification string for use in visibility determination

- Function `check_target_visibility(target_ra, target_dec, start_time, end_time, observer_location, direction, min_alt, max_alt)`:
  - First call `classify_object_lifecycle()` to determine object type
  - **Never rises**: Skip immediately (not visible at this latitude)
  - **Circumpolar**: Check if altitude stays within bounds throughout
  - **Rises & sets**: Sample target altitude/azimuth at ~15-minute intervals during the
    session *(as-built: pure `astropy.time.TimeDelta` stepping — the `numpy` dependency
    was removed)*. A target is `visible` if at some sample it satisfies
    `min_alt <= alt <= max_alt` **and** its azimuth lies in the requested direction
    sector (via `azimuth_within_sector`).
  - Returns dict: `visible`, `max_altitude`, `transits`, `transit_time`, `lifecycle`.

- Function `find_transit_time(ra, dec, observer_location, start_time, end_time) -> Time | None`:
  - **As-built: analytical.** Meridian transit occurs when local sidereal time equals
    the target's RA; LST advances at a constant rate, so transit is computed from
    `start_time.sidereal_time("apparent", longitude=...)` plus
    `(ra - lst_start.hour) % 24 / 1.00273790935` solar hours.
  - Return `astropy.time.Time` object or `None` if no transit occurs within the window.

### Step 9: Create Core Planner (`src/astroplanner/planner.py`)
- CLI command: `astroplanner plan [--output output.md]`
- Load and validate config from `input.yaml`:
  ```python
  config = load_config("input.yaml")
  observer = {
      "lat": config.latitude,
      "lon": config.longitude,
  }
  ```

- Query SQLite for targets of the specified `catalog_type`:
  ```python
  if config.catalog_type == "dso":
      targets = get_all_dso("./astroplanner.db")
  else:
      targets = get_all_double_stars("./astroplanner.db")
  ```

- Calculate limiting magnitude:
  ```python
  lm = calculate_limiting_magnitude(config.telescope_diameter_mm, config.sqm)
  logging.info("Calculated limiting magnitude: %.1f", lm)
  ```

- For each target, apply filters and check visibility *(as-built: for double stars
  the magnitude used by the filters is the **fainter component**, `max(mag_primary,
  mag_secondary)` ignoring `None`s, so a pair is only listed when both stars are
  within reach; filters skipped when magnitude is `None`)*
- As-built (2026-12-10): a surface-brightness filter (`filter_mode`) was implemented
  and then **removed at the user's request** — DSOs are filtered on total magnitude
  only. `surface_brightness` remains a database column (stored, unused).
- As-built: optional separation bounds (`min_separation_arcsec` /
  `max_separation_arcsec`, inclusive) are applied per target via
  `calculations.passes_separation_filter()`; skipped when the row has no
  `separation_arcsec` (i.e. DSOs).
- As-built: targets whose meridian **transit falls outside the session window** are
  dropped (hard filter, reusing the analytical `find_transit_time`):
  ```python
  observable_targets = []

  for target in targets:
      # 0. Separation bounds (double_stars only)
      if separation is not None and not passes_separation_filter(
          separation, config.min_separation_arcsec, config.max_separation_arcsec
      ):
          continue

      # 1. Apply hard magnitude filters first (if set)
      if not apply_hard_filters(
          magnitude, config.brightest_magnitude, config.faintest_magnitude
      ):
          continue

      # 2. Calculate limiting magnitude filter
      if magnitude is not None and magnitude > lm:
          continue  # Too faint for this equipment/SQM

      # 3. Check visibility during session
      visibility = check_target_visibility(...)
      if not visibility["visible"]:
          continue

      # 4. Require a meridian transit inside the session window
      if not visibility["transits"]:
          continue

      target["max_altitude"] = visibility["max_altitude"]
      target["transits"] = visibility["transits"]
      target["limiting_mag"] = lm
      observable_targets.append(target)
  ```

- Sort by max altitude (highest first = best viewing):
  ```python
  observable_targets.sort(key=lambda x: x["max_altitude"], reverse=True)
  ```

- If no targets found, log and return early:
  ```python
  if not observable_targets:
      logging.warning("No observable targets found for the given conditions.")
      return
  ```

### Step 10: Create Markdown Output (`src/astroplanner/output.py`)
- Function `generate_markdown(targets: list[dict], catalog_type: str, config: SessionConfig) -> str`:
  - Header with session info:
    ```markdown
    # AstroPlanner Observation List
    
    ## Session Details
    | Parameter | Value |
    |-----------|-------|
    | Date | {start_time.date()} to {end_time.date()} |
    | Location | {lat}° {lon}° |
    | Direction | {direction} (±45° sector) |
    | Telescope | {telescope_diameter_mm}mm aperture |
    | SQM | {sqm} mag/arcsec² |
    | Limiting Magnitude | {limiting_mag:.1f} |
    | Min Altitude | {min_alt}° |
    | Max Altitude | {max_alt}° |
    
    ## Observable Targets
    ```

  - **For DSO table** with columns *(as-built: an `SB` column was added on
    2026-12-10 and removed the same day when the SB filter was dropped)*:
    | Name | Constellation | RA (h:m:s) | Dec (d:m:s) | Mag | Type | Angular Size | Max Alt | Transits |
    
    - Format RA/Dec in sexagesimal from decimal values
    - Show magnitude to 1 decimal place
    - Transit column: "✓" if transits during session, "—" otherwise

  - **For double star table** with columns:
    | Name | Constellation | RA (h:m:s) | Dec (d:m:s) | Mag (P/S) | Separation | Max Alt | Transits |
    
    - Format separation as "{sep}arcsec, {pa}°"

  - Footer with calculation notes:
    ```markdown
    ## Notes
    
    - Limiting magnitude calculated using Bradley Schaefer's formula
    - Targets are sorted by maximum altitude during session (highest first)
    - "Transits" indicates if target crosses meridian during your session
    - SQM measured with Sky Quality Meter at observation site
    - RA/Dec coordinates are J2000.0 epoch
    
    Generated by AstroPlanner on {datetime.now().strftime("%Y-%m-%d %H:%M")}
    ```

- Function `save_markdown(content: str, output_path: str) -> None`:
  - Default output: `output.md` in current directory
  - Allow custom output path via `--output` CLI flag
  - Use `pathlib.Path` for file operations
  - Write content to file with UTF-8 encoding

### Step 11: Create CLI Entry Point (`src/astroplanner/__main__.py`)
- Use `click` for CLI interface:
  ```python
  import click
  
  @click.group()
  def cli():
      """AstroPlanner - Plan your astronomy observation sessions."""
      pass
  
  @cli.command()
  @click.option('--clear', is_flag=True, help='Drop existing tables before inserting')
  @click.option('--catalog', type=click.Choice(['dso', 'double_stars']), default=None,
                help='Fetch only this catalog type (default: both)')
  def fetch(clear, catalog):
      """Download astronomical catalogs and populate the SQLite database."""
      import logging
      logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
      from astroplanner.fetch import fetch_catalogs
      fetch_catalogs(clear=clear, catalog_type=catalog)
  
  @cli.command()
  @click.option('--config', 'config_path', default='input.yaml',
                help='Path to input YAML config file')
  @click.option('--output', 'output_path', default='output.md',
                help='Path for output markdown file (default: output.md)')
  def plan(config_path, output_path):
      """Plan observation session and generate target list."""
      import logging
      logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
      from astroplanner.planner import plan_session
      plan_session(config_path=config_path, output_path=output_path)
  
cli()
  ```

### Step 12: Create `.gitignore`
- Add entries:
  ```
  # Database
  *.db
  
  # Python
  __pycache__/
  *.py[cod]
  *.so
  .Python
  build/
  develop-eggs/
  dist/
  downloads/
  eggs/
  .eggs/
  lib/
  lib64/
  parts/
  sdist/
  var/
  wheels/
  *.egg-info/
  .venv/
  
  # Output files (user-generated)
  output.md
  
  # Environment variables
  .env
  
  # Data source files (can be re-downloaded)
  data/*.csv
  data/wds*.txt
  
  # OS files
  .DS_Store
  Thumbs.db
  ```

### Step 13: Create README.md
- Project description and purpose
- Installation instructions:
  ```bash
  cd astroplanner
  uv sync
  ```
- Usage examples:
  ```bash
  # 1. Populate the database (one-time setup)
  uv run astroplanner fetch
  
  # Update only DSO catalog
  uv run astroplanner fetch --catalog dso
  
  # Clear and re-fetch everything
  uv run astroplanner fetch --clear
  
  # 3. Run linting and formatting
  uv run ruff check --fix . && uv run ruff format .
  
  # 4. Run type checking
  uv run mypy src
  
  # 5. Run tests
  uv run pytest tests/
  
  # 6. Plan your observation session
  uv run astroplanner plan
  
  # Custom config/output paths
  uv run astroplanner plan --config my_session.yaml --output targets.md
  ```
- Config file explanation with sample values (reference `input.yaml.sample`)
- Data sources:
  - **Deep Sky Objects**: OpenNGC (CC-BY-SA-4.0), including Messier objects via its `M` cross-reference column
  - **Double Stars**: Washington Double Star Catalog (WDS, US Government public domain), filtered for Struve catalog entries
- Limiting magnitude formula explanation (Bradley Schaefer's formula: `lm = nelm + 5·log10(D/pupil)`)
- How to run linting, type checking, and tests (see README usage examples)
- How to obtain source data (links and instructions in `data/README.md`)
- License information (project license + attribution for data sources)

### Step 14: Create `data/README.md` *(updated as-built; see the actual file)*
- Documents only the two live sources:
  - **OpenNGC**: place `NGC.csv` (semicolon-delimited) in `data/openngc_database_files/`
  - **WDS**: place the catalog text file as `data/wds_catalog.txt` (any `wds*.txt`
    name works); fixed-width layout must not be re-wrapped (parser relies on exact
    column positions)
- SEDS Messier instructions removed (source is dead; OpenNGC `M` column replaces it)

### Step 15: Create `input.yaml.sample` in project root
- Copy the sample from Step 4 into `input.yaml.sample`
- Include clear comments for each field
- Add note about SQM being manually measured

---

## Summary of Key Technical Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Coordinate library** | `astropy` only *(astroplan dropped as-built)* | Industry standard, handles all coordinate transforms, sidereal time; astroplan was unused |
| **Time handling** | `astropy.time.Time` | Built-in timezone support, sidereal time calculation |
| **Object classification** | Never rises / Circumpolar / Rises & sets | Determines visibility semantics per latitude |
| **Config format** | YAML (`pyyaml`) | Human-readable, easy to edit for observers |
| **Config validation** | `pydantic` | Type checking, clear error messages |
| **Database** | SQLite (embedded) | No server needed, portable, single file |
| **CLI framework** | `click` | Clean API, good for subcommands (`fetch`, `plan`) |
| **Package manager** | `uv` + `pyproject.toml` | Fast, modern Python tooling |
| **Python version** | `>=3.13` | Matches `.python-version` and AGENTS.md (raised from 3.11 as-built) |
| **Logging** | `logging` module | Per AGENTS.md; replace all `print` with structured logging |
| **File paths** | `pathlib.Path` | Per AGENTS.md; avoid `os.path` |
| **SQM source** | Manual entry in YAML | Most accurate; no reliable API exists for coordinate-based lookup |
| **DSO sources** | OpenNGC only | CC-BY-SA-4.0; ~14K objects; Messier covered via the `M` column (SEDS `messcat.dat` is dead) |
| **Double star source** | WDS filtered for Struve only | ~5,300 curated amateur-friendly entries from USNO public domain data |
| **DSO filter criterion** | Total magnitude only *(as-built 2026-12-10)* | An SB filter (`filter_mode`) was implemented, then removed at the user's request; `surface_brightness` is stored in the database but unused |
| **Double-star magnitude filter** | Fainter component (`max(mag_primary, mag_secondary)`) | A pair is only listed when both stars are within reach |
| **Separation bounds** | Optional, inclusive, double stars only | `min/max_separation_arcsec` in config; DSO rows have no separation field |
| **Transit requirement** | Hard filter | Targets whose meridian transit falls outside the session window are dropped |
| **Azimuth sector** | ±45° half-width | Reduced from ±60° as-built |
| **Testing** | `pytest` mirroring `src/` layout | Per AGENTS.md; tests required before completion |
| **Lint/Typecheck** | `ruff` + `mypy` | Per AGENTS.md; must pass before calling it done |

---

## Data Flow Diagram

```
User provides input.yaml (location, time, direction, equipment, SQM)
    ↓
astroplanner plan
    ↓
Load config → Validate parameters
    ↓
Query SQLite database for targets of chosen catalog type
    ↓
For each target:
  ├─ Apply separation bounds (double stars only, optional)
  ├─ Apply hard magnitude filters (if set)
  ├─ Calculate limiting magnitude from telescope + SQM
  ├─ Check if brighter than limiting magnitude
  ├─ Calculate altitude/azimuth at session times
  ├─ Check if within direction sector (±45°)
  ├─ Check if above min_altitude during session
  └─ Require a meridian transit inside the session window
    ↓
Sort by max altitude (descending)
    ↓
Generate markdown table → Save to output.md
```

---

This plan is complete and matches the as-built implementation. All clarifications have been addressed:
- ✅ WDS filtered for Struve only (fixed-width parser per USNO "WDS BIBLE")
- ✅ SQM entered manually in YAML config
- ✅ SQLite database with two tables (DSO + double stars)
- ✅ Data fetcher as isolated CLI command
- ✅ Source data handled via `data/` subfolder
- ✅ All catalog sources verified and licensed appropriately (SEDS dropped — dead source)
- ✅ `src/` layout per AGENTS.md
- ✅ `tests/` directory mirroring `src/` layout (incl. `test_planner.py`, `test_output.py`)
- ✅ `logging` module used instead of `print`
- ✅ `pathlib.Path` used for file operations
- ✅ Linting (`ruff`) and type checking (`mypy`) pass; `pytest` suite exists

## Open items (as of 2026-12-09)

- ~~**Failing tests**~~ — **RESOLVED 2026-12-09**: all 11 failures fixed; full gate
  green (94 passed). Fixes:
  - `config.py`: added module-level `_parse_datetime` with `datetime.fromisoformat`
    fallback so ISO strings with `+HH:MM` offsets (the format documented in
    `input.yaml.sample`) are accepted; `start_time_obj`/`end_time_obj` use it too.
  - `config.py`: start<end ordering check moved from a field validator (never fired)
    to a `@model_validator(mode="after")`.
  - `fetch.py::_parse_wds_line`: dec-sign position in precise coordinates located
    dynamically (real lines have 9-char RA fields, not 10).
  - `catalog.py`: batch-insert counts via `conn.total_changes` delta
    (`SELECT changes()` returns 1 after `executemany`).
  - Stale test fixtures updated (`test_fetch.py` approx tolerance, `test_catalog.py`
    missing `init_db`, `test_planner.py` degenerate dec==latitude target).
- ~~**Data files**~~ — **RESOLVED**: `data/openngc_database_files/NGC.csv` and
  `addendum.csv` are in place; the WDS consolidated file lives at
  `data/wds_catalog.txt` (verified against the WDS BIBLE). Fetch populates 4,114
  DSOs (3,203 with surface brightness stored) and 5,463 Struve entries; `plan`
  has been exercised end-to-end.
- ~~**Negative-dec sign bug**~~ — **RESOLVED 2026-12-10**: `fetch.py` double-negated
  declinations (`lstrip("+")` does not strip `-`), flipping all 2,008 southern
  objects; fixed and covered by a regression test. Database repopulated with
  `fetch --clear`.
- ~~**Surface-brightness filtering**~~ — **REMOVED 2026-12-10** at the user's
  request: `filter_mode`, `passes_surface_brightness_filter`, and the output `SB`
  column were deleted. The `surface_brightness` database column remains (populated
  by fetch, unused by the planner). Note: OpenNGC `SurfBr` is B-band while SQM is
  effectively V-band — relevant only if SB filtering is ever reinstated.
