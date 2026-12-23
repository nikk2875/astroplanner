# Astronomical Data Sources

## Deep Sky Objects

### OpenNGC
**Source:** [mattiaverga/openngc](https://github.com/mattiaverga/openngc) (CC-BY-SA-4.0)

1. Clone or download the repository
2. Place the CSV files from `database_files/` into `data/openngc_database_files/`

The fetch command parses `NGC.csv` (semicolon-delimited, with header). Messier
objects are picked up via OpenNGC's `M` cross-reference column, so no separate
Messier catalog is needed. OpenNGC's `SurfBr` column (mean B-band surface
brightness within the 25 mag/arcsec² isophote, galaxies only) is stored in the
database `surface_brightness` column but is not used for filtering.

## Double Stars

### Washington Double Star Catalog (WDS)
**Sources:** [USNO WDS WebText files](https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/)
(mirror: [GSU Double Star Library](https://www.astro.gsu.edu/wds/dsl.html),
maintained by the WDS project lead; alternative: VizieR catalog `B/wds`)

1. Obtain the WDS main catalog text file (e.g. the USNO `wdsweb_summ2.txt`
   consolidated file, or the `wdsnewerweb1.txt`–`wdsnewerweb4.txt` RA-range
   partitions)
2. Place it in this directory (`data/`) as **`wds_catalog.txt`** — any `wds*.txt`
   name is picked up
3. The fetch command filters for Struve (STF/STT) discoverer entries

The files use a **fixed-width column layout** documented in the
[WDS format specification (WDS BIBLE)](https://www.astro.gsu.edu/wds/Webtextfiles/wdsweb_format.txt).
Do not reformat or re-wrap the files; the parser relies on exact column
positions.

Verified 2026-12-09 against the WDS BIBLE spec: the consolidated file contains
157,995 systems, every data line exactly 130 columns, and yields 5,463
Struve (STF/STT) entries. Note: header/`<pre>` lines and blank lines in the
download are skipped automatically.

## Updating Data

Run `uv run astroplanner fetch --clear` to refresh the database from source files.

## License Notes

- **OpenNGC**: CC-BY-SA-4.0
- **WDS**: US Government public domain data
