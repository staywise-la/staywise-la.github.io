# Module 3: Market map

**Goal:** show what each part of LA is like, so travelers can pick an area and hosts can see the market.

**Owner:** _name_

## Run it

```sh
sh modules/3_market_map/run_all.sh     # about 1 minute, from the repo root
```

| Step | Script | Writes |
|---|---|---|
| 1 | `s01_market_types.py` | `reports/market_map/k_selection.csv`, `evaluation.csv`, `sensitivity.csv`, `areas.csv`, `type_profiles.csv` |
| 2 | `s02_regions.py` | `regions_selection.csv`, `type_pieces.csv`, adds `region` to `areas.csv` |
| 3 | `s03_city_line.py` | `city_line_groups.csv`, `city_line_bins.csv`, `city_line_rd.csv`, `city_line_placebo.csv`, `official_groups*.csv` |
| 4 | `s04_figures.py` | `reports/figures/market_*.png`; the report's three figures also go to `web/report/img/` |
| 5 | `s05_export.py` | `web/data/market.json`, `web/data/neighbourhoods.geojson` (the app's map tab reads these) |

Shared code (paths, features, geometry, figure style) is in `mm_common.py`. The bulky area table goes to the git-ignored `data/interim/market_map/`. The notebook [`notebooks/01_ky_market_map.ipynb`](notebooks/01_ky_market_map.ipynb) walks through the results; it reads the outputs and never writes figures.

## Key idea

- **Cluster neighbourhoods, not single listings.** The map shows areas, so each neighbourhood's listings are combined into one row.
- **The silhouette gap did not replicate.** An early test gave about 0.13 for listings vs. 0.24 for neighbourhoods. With the final features both levels score about 0.18 to 0.24, so the reason to cluster areas is the product, not the score.
- **Shrink before clustering.** A share from 12 listings is noisy. Empirical Bayes pulls each area toward the LA average by an amount learned from the data, which makes the types much more stable.

## Inputs

- **Snapshot:** Sep 2026 (43,781 listings, 264 areas with listings). Mar and Jun 2026 are used only to check stability.
- **Unit:**
  - 184 neighbourhoods with at least 30 listings (97.6% of listings) define the types.
  - 48 areas with 10 to 29 listings get the nearest type, marked low confidence.
  - 32 areas with fewer than 10 listings say "not enough data".
- **Features per neighbourhood (8):**
  - shares of short stays (under 30 nights), entire homes, professional hosts (10+ listings), pools and beach access: beta-binomial empirical Bayes
  - mean guests and mean rating: normal empirical Bayes
  - **price index:** the area effect in `log price ~ area + room type + log guests + bedrooms + baths + quote length`, on all priced listings, shrunk toward 0. It compares an area with similar listings elsewhere. Quote length matters: a 30-night quote is far cheaper per night than a 1-night quote.
- **Left out:** estimated occupancy. It is based on short-stay reviews, so it is near 0 wherever listings are monthly.
- **Shapes:** `data/processed/neighbourhoods.geojson`.

## Results (Sep 2026)

### Market types (K-means, K = 5)

| Type | Areas | Listings | Median short-stay quote | vs. similar LA listings | Short stays | Defining trait | Examples |
|---|---|---|---|---|---|---|---|
| Short-stay suburbs | 70 | 11,968 | $205 | −24% | 88% | short stays; none in the City of LA | Pasadena, Glendale, Burbank, Culver City |
| Mostly-monthly homes | 48 | 9,571 | $329 | −7% | 26% | entire homes, 30+ nights | Hollywood, Silver Lake, Inglewood, North Hollywood |
| Upscale with pools | 32 | 8,593 | $438 | +9% | 36% | 44% pools, larger places | West Hollywood, Downtown, Beverly Hills, Hollywood Hills West |
| Beach towns | 14 | 7,722 | $418 | +45% | 64% | 39% beach access | Long Beach, Venice, Santa Monica, Manhattan Beach |
| Monthly rooms & pro hosts | 20 | 4,855 | $299 | −17% | 17% | 47% professional hosts, private rooms | Exposition Park, Mid-City, Westwood, Koreatown |

(Medians across each type's areas.)

- **Choosing K:**
  - Silhouette is flat, 0.20 to 0.24 for K = 2 to 10, because neighbourhoods form a continuum.
  - K = 5 is the most stable: median bootstrap ARI 0.82, vs. 0.60 to 0.73 for the other K.
  - Its silhouette, 0.230 [0.212, 0.248], is inside the interval of the best K (6).
  - GMM BIC does not settle K: it is flat from 5 to 8 with diagonal covariances and favours 3 to 4 with full covariances.
- **Naming:** types are named from the cluster centres by fixed rules (`SIGNATURES` in `mm_common.py`). The code stops if a centre matches zero rules or more than one.
- **Most influential feature:** short-stay share. Dropping it moves the solution most (ARI 0.43 with the full solution), then beach access (0.68) and pools (0.79).
- **USC and UCLA:** professional monthly rentals are confirmed. In Exposition Park (USC), 87% of listings belong to professional hosts and 98.5% ask for 30+ nights.

### Evaluation (K = 5, 184 areas)

| Method | Silhouette [95% CI] | Bootstrap stability, ARI [middle 95%] | Mar / Jun vs. Sep, ARI |
|---|---|---|---|
| Baseline: K-means on raw features | 0.03 [0.01, 0.05] | 0.43 [0.31, 0.60] | 0.48 / 0.54 |
| First pass: standardized raw features (log price) | 0.21 [0.19, 0.23] | 0.75 [0.50, 0.89] | 0.80 / 0.82 |
| **Ours: shrunk features + price index** | **0.23 [0.21, 0.25]** | **0.82 [0.67, 0.92]** | **0.84 / 0.91** |

- **Stability:** K-means is re-run on 200 resamples of listings drawn within each area, using the same resamples for every method.
- **Silhouette:** measured on each method's own standardized features; brackets are bootstrap intervals over areas (`airbnb.evaluate.bootstrap_ci`).

### Do rules shape the market? (supported, as an association)

The City of LA allows short stays only in a registered primary home.

- **Registration numbers:** 71% of City-of-LA short stays show a City registration number (`HSR…`), vs. 0.2% elsewhere.
- **Short-stay share by group:** 25% of listings in the City, 77% in other cities, 90% in unincorporated areas.
- **Regression discontinuity at the city line:**
  - **Design:** local-linear fit 1 km each side, triangular kernel. Listings within 150 m of the line are left out because Inside Airbnb moves locations by up to 150 m. Intervals come from 2,000 bootstrap resamples of neighbourhoods.
  - **Short-stay share:** jumps **+55 points [47, 66]**. It is +51 at 0.5 km, +58 at 2 km, and +52 [43, 65] among entire homes only.
  - **Without the 150 m gap:** the estimate drops to +37 (+24 at 0.5 km). Listings right at the line are a mix of both sides.
  - **Registration numbers:** −32 points [−39, −25].
  - **Housing does not jump (balance check):**
    - entire homes −3 [−12, +7]
    - pools +17 [−10, +34]
    - guests +0.03 [−0.5, +0.8]
    - bedrooms −0.26 [−0.53, +0.13]
    - rating −0.05 [−0.11, +0.03]
    - professional hosts borderline: +16 [−0.2, +26]
  - **Placebos:**
    - Fake lines 1.5 and 2 km inside or outside the City show no jump; all intervals include 0.
    - Across ordinary borders, the gap in short-stay share between neighbours is 0.11 (both inside the City) or 0.15 (both outside). Across the city line it is 0.47 [0.40, 0.54].
- **Types vs. official groups:** ARI 0.31, permutation p < 0.001 (10,000 permutations). None of the 70 short-stay suburbs is in the City of LA.
- **Not causal:** this fits the home-sharing-rules explanation but does not prove it.

### Connected regions

- **Types are scattered:** K-means ignores location, so the five types form 26 separate pieces on the map.
- **Method:** Ward clustering restricted to touching areas (queen contiguity; enclaves and Catalina connected) vs. spectral clustering on the same graph.
- **Ward wins at every R:**
  - With 8 regions it explains 49% of feature variance vs. 31% for spectral.
  - Silhouette 0.11 vs. −0.02.
  - Both give contiguous regions.
- **The 8 regions:** Coast, Central LA & Westside, Northeast LA, Downtown, Koreatown & South LA, Luxury hills, Valleys & foothills, Outer suburbs. At 7 regions, the valleys and central LA merge into one 74-area block.
- **Use:** the app colours by type and shows the region as context.

## Web

- **Map tab:** `web/app/modules/map.js` draws an SVG choropleth from `neighbourhoods.geojson`. No map library and no tile server.
- **Colours:** each type has a light and a dark colour, both checked with a colour-blind-safety validator.
- **Features:**
  - legend buttons that highlight a type; Central LA / whole-county view; City of LA boundary toggle
  - an area picker (keyboard), a detail card with LA-average ticks, type cards, a city-line card marked as inference, and a full table
- **Data loading:** like `reviews.js`, it loads the real files from `web/data/` directly, even while `config.js` points at mock data.

## To-do

- [x] Neighbourhood feature table (empirical Bayes + price index)
- [x] K-means / GMM, choose K, baseline vs. ours
- [x] Connected regions (Ward vs. spectral)
- [x] Stability + ARI with the official groups
- [x] City of LA line: regression discontinuity with balance and placebo checks
- [x] Name each cluster and write a short profile
- [x] Export `web/data/market.json` and `neighbourhoods.geojson`
- [x] Interactive map in `web/app/modules/map.js`
- [x] Market map section of `web/report/index.html`
- [ ] Optional: listing types (cluster listings without location, e.g. "beach house", "pool villa")

## Reminders

- Estimated occupancy is near 0 in monthly-rental areas because it is based on short-stay reviews. It is not used.
- Prices are Sep 2026 quotes, not bookings.
