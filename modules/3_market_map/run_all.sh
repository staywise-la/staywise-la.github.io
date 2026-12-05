#!/bin/sh
# Rebuild the market map from the processed data (run from the repo root). About 1 minute.
set -e
PY=${PY:-.venv/bin/python}
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"   # same as `pip install -e .`, in case the venv's .pth is skipped
D=modules/3_market_map
$PY $D/s01_market_types.py    # features, choice of K, baseline vs. ours, market types
$PY $D/s02_regions.py         # connected regions: Ward (contiguous) vs. spectral
$PY $D/s03_city_line.py       # City of LA line: jump, balance, placebos, official groups
$PY $D/s04_figures.py         # reports/figures/market_*.png (+ web/report/img/)
$PY $D/s05_export.py          # web/data/market.json, web/data/neighbourhoods.geojson
