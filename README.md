# AstroPlanner

A Python CLI application that helps amateur astronomers plan their observation sessions. AstroPlanner reads a YAML config file with session parameters (location, time, direction, equipment, SQM), queries a local SQLite catalog database of deep sky objects and Struve double stars, calculates which targets are observable under the given conditions, and outputs a formatted markdown table of recommended targets.

## Installation

```bash
cd astroplanner
uv sync
```

## Usage

### 1. Populate the database (one-time setup)

```bash
# Download all catalogs (DSO + double stars)
uv run astroplanner fetch

# Update only DSO catalog
uv run astroplanner fetch --catalog dso

# Clear and re-fetch everything
uv run astroplanner fetch --clear
```

**Note:** Before running `fetch`, you need to obtain source data files:

- **OpenNGC**: Clone [mattiaverga/openngc](https://github.com/mattiaverga/openngc) and place CSV files from `database_files/` into `data/openngc_database_files/` (Messier objects are covered via OpenNGC's `M` cross-reference column)
- **WDS Struve**: Download the WDS main catalog text file from [USNO WDS WebText files](https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/) (mirror: [GSU Double Star Library](https://www.astro.gsu.edu/wds/dsl.html)) and place it in `data/` as `wds_catalog.txt` (any `wds*.txt` name works)

See `data/README.md` for detailed instructions.

### 2. Configure your session

Copy the sample config and edit it:

```bash
cp input.yaml.sample input.yaml
# Edit input.yaml with your location, time, equipment, and SQM
```

### 3. Plan your observation session

```bash
# Use default paths (input.yaml → output.md)
uv run astroplanner plan

# Custom config/output paths
uv run astroplanner plan --config my_session.yaml --output targets.md
```

## Configuration

See `input.yaml.sample` for a complete example with comments. Key fields:

| Field | Description | Example |
|-------|-------------|---------|
| `latitude` | Observer latitude (-90 to 90) | `40.7128` |
| `longitude` | Observer longitude (-180 to 180) | `-74.0060` |
| `start_time` | Session start (ISO 8601) | `"2025-01-15T21:00:00+01:00"` |
| `end_time` | Session end (ISO 8601) | `"2025-01-16T03:00:00+01:00"` |
| `direction` | Cardinal direction to search | `south` |
| `min_altitude` | Minimum altitude above horizon (°) | `20` |
| `max_altitude` | Maximum altitude above horizon (°) | `80` |
| `telescope_diameter_mm` | Telescope aperture (mm) | `200` |
| `sqm` | Sky Quality Meter reading | `21.5` |
| `catalog_type` | Target type | `dso` or `double_stars` |

The app searches a ±45° sector centered on `direction` and keeps only objects
whose meridian **transit falls inside the session window**.
| `brightest_magnitude` / `faintest_magnitude` | Optional hard magnitude bounds | `14` |
| `min_separation_arcsec` / `max_separation_arcsec` | Optional angular separation bounds for double stars (arcsec) | `1` / `30` |

### DSO filtering

Deep sky objects are filtered on **total magnitude**: optional hard bounds
(`brightest_magnitude` / `faintest_magnitude`) plus rejection of objects fainter
than the calculated limiting magnitude. Surface brightness is stored in the
database but not used for filtering.

Double-star magnitude filtering always uses the **fainter component** of the pair,
so a pair is only listed when both stars are within reach of your setup.
The optional `min_separation_arcsec` / `max_separation_arcsec` bounds apply to
`double_stars` only (DSOs carry no separation field).

## Data Sources

- **Deep Sky Objects**: OpenNGC ([CC-BY-SA-4.0](https://github.com/mattiaverga/openngc)), including Messier objects via its `M` cross-reference column; galaxy surface brightness via its `SurfBr` column
- **Double Stars**: Washington Double Star Catalog (WDS, US Government public domain), filtered for Struve catalog entries

## Limiting Magnitude

AstroPlanner uses Bradley Schaefer's formula to calculate the limiting magnitude:

```
lm = nelm + 5 · log10(D / pupil)
```

Where:
- `nelm` is derived from your SQM reading via linear interpolation
- `D` is your telescope aperture in mm
- `pupil` is the average dark-adapted human pupil diameter (7mm)

## License

Project: MIT License
Data sources have their own licenses (see `data/README.md`).
