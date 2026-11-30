# Data

Everything in this folder except this README is git-ignored. Get the files from the team Google Drive.

## Folder layout

Use the same folder names as on Google Drive, so the loader finds the files:

```
data/
├── raw/
│   ├── 2025-12-04/      ← one folder per quarterly snapshot (scrape date)
│   ├── 2026-03-16/
│   ├── 2026-06-15/
│   └── 2026-09-14/
│       ├── listings.csv.gz          (detailed listings, ~27 MB)
│       ├── reviews.csv.gz           (full review history, ~200 MB)
│       ├── calendar.csv.gz          (availability next 365 days, no prices)
│       └── neighbourhoods.geojson   (270 neighbourhood shapes)
├── interim/             ← cleaned files you create
└── processed/           ← built by python -m airbnb.clean and python -m airbnb.amenities all
    ├── listings/            (snapshot_date=<date>/part-0.parquet)
    ├── calendar/            (snapshot_date=<date>/part-0.parquet)
    ├── listing_attributes/  (snapshot_date=<date>/part-0.parquet, 30 amenity attributes)
    ├── reviews.parquet
    ├── amenity_map.csv
    ├── neighbourhoods.geojson
    ├── build_report.json
    └── listing_attributes_report.json
```

**After a data change is merged, download `processed/` from Drive again.** `git pull` doesn't bring data. Replace the whole folder rather than single files. See [docs/data_processing.md](../docs/data_processing.md) ("Before you use the data").

- Only the detailed `.csv.gz` files are needed. The summary `listings.csv` and `reviews.csv` are subsets.
- Rename each snapshot folder to its scrape date (YYYY-MM-DD) so they sort correctly.

## Loading

Load the cleaned tables (from `data/processed/`) through the shared loader:

```python
from airbnb.load import load_processed

listings = load_processed("listings")                          # all 4 quarters, with snapshot_date
latest   = load_processed("listings", snapshots="2026-09-14")  # one quarter
attrs    = load_processed("listing_attributes")                # 30 amenity attributes
reviews  = load_processed("reviews")                           # full review history
calendar = load_processed("calendar", snapshots="2026-09-14")

both = listings.merge(attrs, left_on=["id", "snapshot_date"], right_on=["listing_id", "snapshot_date"])
```

The older `load_listings`, `load_reviews` and `load_calendar` read the raw CSVs in `data/raw/` and skip the cleaning. Use them only if you need the raw data.

## Things to know

Full details, with numbers, are in [docs/data_processing.md](../docs/data_processing.md).

- **Repeated listings:** the same listing appears in several quarters. Filter on `snapshot_date` unless you are studying change over time.
- **Reviews:** `reviews.parquet` comes from the latest snapshot, which already holds the full history. Use `comments_clean`.
- **Price:**
  - Use `price_num` (a number), not `price` (text).
  - It is a per-night value from a quote whose length varies (`price_quote_nights`, often 1, 2 or 30 nights).
  - The 2025-12-04 quarter has no prices.
- **Amenities:** use `listing_attributes`. Amenities are self-reported, so `False` means "not listed", not "does not have".
- **Empty columns:** from 2026-03-16 on, many host columns are completely empty, for example `host_since`, `host_response_rate`, `host_acceptance_rate`, `instant_bookable` and `neighborhood_overview`. The numeric `bathrooms` is empty in 2026-09-14, so use `baths_num` instead.
- **Estimated columns:** `estimated_occupancy_l365d` and `estimated_revenue_l365d` are Inside Airbnb's estimates from review counts, not real bookings.
- **Calendar:** `available = False` does not always mean booked; the host may have blocked the date.
- **Photos:** only one cover photo URL per listing (`picture_url`). If you download photos, keep them in `data/images/` (ignored).

## Source and credit

[Inside Airbnb](https://insideairbnb.com/get-the-data/), Los Angeles. Credit the source on the website and in the report, and follow its license terms.
