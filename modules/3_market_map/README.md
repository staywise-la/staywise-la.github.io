# Module 3: Market map

**Goal:** show what each part of LA is like, so travelers can pick an area and hosts can see the market.

**Owner:** _name_

## Key idea

- **Cluster neighbourhoods, not single listings.** The map shows areas, so the unit is the area: each neighbourhood's listings are combined into one row.
- **The silhouette gap did not replicate.** An early test gave about 0.13 for listings vs. 0.24 for neighbourhoods. With the final features, both levels score about 0.18–0.24 (binary features such as pool or short stay split listings into tight lumps). Use the product goal and stability, not silhouette, as the reason for clustering areas.

## Inputs

- **Unit:** neighbourhoods with at least 30 listings (about 184). Merge smaller ones into a neighbour or mark them "not enough data".
- **Features per neighbourhood:**
  - median price of short stays
  - share of short stays
  - share of entire homes
  - share of professional hosts (10+ listings)
  - share with a pool
  - share with beach access
  - median guests
  - median rating
  - median estimated occupancy
- **Shapes:** `neighbourhoods.geojson`.

## Methods

- **Market types:** K-means and GMM on the standardized features; choose K with silhouette and BIC; PCA for a 2D view.
- **Connected regions:** spectral (graph) clustering. Neighbouring areas are linked, and each link is weighted by feature similarity, so regions form contiguous blocks on the map.
- **Listing types (optional):** cluster listings without location to name types, e.g. "beach house", "pool villa", "private room".

## Preliminary results (Sep 2026 snapshot)

Notebook: [`notebooks/01_ky_market_map_prelim.ipynb`](notebooks/01_ky_market_map_prelim.ipynb). Figures: `reports/figures/market_*.png`. The notebook's last cell has the full summary.

- **Five market types** (K-means, K = 5, on 184 areas with 30+ listings, 97.6% of listings):

  | Type | Areas | Median short-stay price | Short stays | Examples |
  |---|---|---|---|---|
  | Short-stay suburbs | 71 | $208 | 88% | Pasadena, Glendale, Burbank, Torrance |
  | Mostly-monthly homes | 49 | $331 | 26% | Silver Lake, Echo Park, Los Feliz, North Hollywood |
  | Upscale pool homes | 28 | $443 | 33% | Hollywood, West Hollywood, Beverly Hills, Encino |
  | Monthly rooms & pro hosts | 21 | $310 | 16% | Exposition Park, Westwood, Koreatown, Mid-City |
  | Beach towns | 15 | $438 | 65% | Santa Monica, Venice, Long Beach, Manhattan Beach |

  - **Silhouette:** 0.21. Areas form a continuum: no K scores above 0.24.
  - **K = 5:** chosen for stability and readable types. K = 4 scores slightly higher on silhouette but merges the pool homes into the monthly homes.
- **Stable:**
  - **Bootstrap:** resampling listings within areas gives a median ARI of 0.77 (5th percentile 0.56).
  - **Across quarters:** clustering Mar and Jun 2026 separately agrees with Sep at ARI 0.80 and 0.82.
- **Rules shape the market (supported, as an association):**
  - **City lines:** market types line up with the official groups, ARI 0.29 (permutation p < 0.001). 70 of 71 "short-stay suburbs" are outside the City of LA.
  - **Short-stay share:** the mean across areas is 25% in the City of LA vs. 81% in other cities (p < 0.001). Separate cities are short-stay heavy, e.g. West Hollywood 70%, Pasadena 76%, Glendale 78%.
  - **Registration numbers:** 71% of short-stay listings in the City of LA show a City home-sharing number (`HSR…`), vs. 0.2% elsewhere.
  - **Not causal:** this fits the short-term rental rules explanation but does not prove it.
- **Professional monthly rentals near USC and UCLA: confirmed.**
  - **USC:** Exposition Park (87% professional hosts, 98.5% monthly) and University Park.
  - **UCLA:** Westwood (59%, 91%).
- **Connected regions:**
  - **Spectral clustering** on the neighbour graph gives 7 contiguous regions.
  - **Trade-off:** each region is one block on the map but mixed in features (silhouette ≈ 0). The K-means types break into 31 pieces.
  - **Suggestion:** colour the map by type; use regions only for a coarse overview.
- **Most influential feature:** short-stay share. Dropping it changes the clusters most (ARI 0.40 vs. the full solution).

## Evaluation

- **Quality:** silhouette; stability (re-run on bootstrap samples, compare with ARI).
- **Hypothesis test:** ARI between our clusters and the official groups (City of LA / Other Cities / Unincorporated).

## To-do

- [x] Neighbourhood feature table
- [x] K-means / GMM + choose K
- [x] Graph clustering on the neighbour graph
- [x] Stability + ARI with the official groups
- [x] Name each cluster and write a short profile
- [ ] Export `web/data/neighbourhoods.geojson` with cluster labels and stats (a draft `market.json` is written to `data/interim/market_map/`)
- [ ] Interactive map in `web/app/modules/map.js`; align its `MIN_LISTINGS` (20) with the 30 used here
- [ ] Market map section of `web/report/index.html`
- [ ] Move `area_features()` from the notebook into a module `.py` file

## Reminders

- Estimated occupancy is near 0 in monthly-rental areas because it is based on short-stay reviews. Explain this on the map.
