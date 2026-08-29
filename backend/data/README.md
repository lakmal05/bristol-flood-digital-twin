# Runtime data directory

This folder stores runtime artefacts.

## Transport resilience files

After the first successful public transport fetch, V3.3 writes:

- `transport_stops_last_success.csv`
- `transport_routes_last_success.json`
- `transport_cache_meta.json`

These files are the **last successful real public-data snapshot**. If Overpass and NaPTAN are later unavailable, the application can continue to show the cached stop/route snapshot with status `STALE CACHE`.

The cache is not labelled live and includes the original save timestamp.

## SQLite

The digital twin also creates `snapshots.db` for timestamped project risk snapshots.

Do not describe either transport cache or SQLite model snapshots as official emergency records.
