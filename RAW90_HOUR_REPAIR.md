# Isolated raw90 source repair (not deployed to main)

The old daily download workflow suppresses failed hours and treats partially filled CSV files as cache hits. The independently scanned 2026-12-25 artifact from run 51703943953 matched all 8,503,474 reported ticks but 20/90 dates contained only one UTC quote hour. No existing legacy day CSV is accepted as a complete source by this repair tool.

`python scripts/raw90_repair.py --root /private/raw90-v3 --calendar /private/official-hours.json --calendar-sha256 SHA256 --workers 4 --retries 3`

The calendar must be a separately authenticated XAUUSD market calendar for every UTC date in the interval, including closed dates. Schema: `symbol` = `XAUUSD`, `source_reference` = authoritative source identity, `days` = mapping of ISO dates to arrays of UTC hours expected to contain quotes (empty array means verified closed date). The CLI rejects calendars with fewer than 90 open dates. A digest is required from independent verification; the repair code does not invent holidays or treat HTTP errors as closures.

Every open hour is acquired independently, strictly decoded, and retained as original BI5 bytes with URL, SHA-256 and row-count receipt. A successful partial day cannot be published. Legacy cache is untouched. Valid per-hour caches resume across repair attempts; corrupt caches are re-fetched, or blocked with `--audit-only` (no network; rebuilds derived data). Any failed scheduled-open hour blocks the day; invalid prior derived CSVs move to quarantine. Output contains progress heartbeat and aggregate receipt. The `RAW_HOURS_COMPLETE_PENDING_INDEPENDENT_CERTIFICATION` status is deliberately not QUANTIS production certification: broker calendar/authenticity and independent quote-derived inventory still require verification.

The isolated branch adds a fast regression workflow; it does not alter the scheduled main raw90 workflow or start large market downloads without a trusted calendar. No raw market data or credential is committed.
