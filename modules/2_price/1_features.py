"""Feature engineering pipeline for Module 2 (Price Evaluation).

Builds the model-ready feature table from short-stay listings and saves it
to `data/processed/price/features.parquet`.
"""
from __future__ import annotations

import re
import numpy as np
import pandas as pd
from sklearn.preprocessing import MultiLabelBinarizer

from airbnb import config
from airbnb.load import load_listings, short_stay_with_price


def parse_bathrooms(text: object) -> float:
    """Convert `bathrooms_text` (e.g. '1.5 baths', 'Half-bath') to float."""
    if not isinstance(text, str):
        return np.nan
    if "half" in text.lower():
        return 0.5
    match = re.search(r"(\d+(\.\d+)?)", text)
    return float(match.group(1)) if match else np.nan


def build_features(snapshot: str = "latest", top_k_amenities: int = 30) -> pd.DataFrame:
    """Load short-stay listings and engineer features required by Module 2."""
    raw_df = load_listings(snapshot)
    df = short_stay_with_price(raw_df)

    # 1. Parse bathrooms & shared bathroom flag
    df["bathrooms_num"] = df["bathrooms_text"].map(parse_bathrooms)
    df["is_shared_bath"] = (
        df["bathrooms_text"].fillna("").str.lower().str.contains("shared").astype(int)
    )

    # 2. Binary encode Superhost status ('t'/'f' -> 1/0)
    if "host_is_superhost" in df.columns:
        df["is_superhost"] = (df["host_is_superhost"] == "t").astype(int)
    else:
        df["is_superhost"] = 0

    # 3. Keyword-matched amenity flags required by 3_hedonic.py and 4_figures.py
    keyword_map = {
        "kw_pool": ("pool",),
        "kw_hot_tub": ("hot tub",),
        "kw_pets_allowed": ("pets allowed",),
        "kw_gym": ("gym",),
        "kw_ev_charger": ("ev charger",),
        "kw_waterfront": ("waterfront",),
        "kw_beach_access": ("beach access",),
        "kw_patio_balcony": ("patio", "balcony"),
    }
    for col_name, keywords in keyword_map.items():
        df[col_name] = df["amenity_list"].map(
            lambda lst: int(any(kw in str(a).lower() for a in lst for kw in keywords))
        )
    kw_cols = ["is_shared_bath"] + list(keyword_map.keys())

    # 4. One-hot encode Top-K amenities
    all_amenities = pd.Series([a for lst in df["amenity_list"] for a in lst])
    top_amenities = all_amenities.value_counts().head(top_k_amenities).index.tolist()

    must_have = ["pool", "pets allowed"]
    for item in must_have:
        if item not in top_amenities:
            top_amenities.append(item)

    filtered_amens = df["amenity_list"].map(lambda lst: [a for a in lst if a in top_amenities])
    mlb = MultiLabelBinarizer(classes=top_amenities)
    amen_cols = [f"amen_{re.sub(r'[^a-z0-9]+', '_', a).strip('_')}" for a in top_amenities]
    amen_df = pd.DataFrame(mlb.fit_transform(filtered_amens), columns=amen_cols, index=df.index)

    # 5. Coerce numeric features to float (keep NaNs so imputation happens inside CV folds)
    num_cols = [
        "accommodates",
        "bedrooms",
        "beds",
        "bathrooms_num",
        "latitude",
        "longitude",
        "minimum_nights",
        "maximum_nights",
        "number_of_reviews",
        "review_scores_rating",
        "review_scores_cleanliness",
        "review_scores_location",
        "review_scores_value",
        "calculated_host_listings_count",
        "is_superhost",
    ]
    for col in num_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 6. One-hot encode categorical features (room_type, neighbourhood_cleansed)
    room_dummies = pd.get_dummies(df["room_type"], prefix="room", drop_first=True, dtype=int)
    neigh_dummies = pd.get_dummies(df["neighbourhood_cleansed"], prefix="neigh", drop_first=True, dtype=int)

    # 7. Combine metadata, targets, and all engineered features
    meta_cols = ["id", "snapshot", "neighbourhood_cleansed", "price_num", "log_price"]
    df["raw_rating"] = pd.to_numeric(raw_df.loc[df.index, "review_scores_rating"], errors="coerce")
    meta_cols.append("raw_rating")

    feature_df = pd.concat(
        [df[meta_cols], df[num_cols], df[kw_cols], room_dummies, neigh_dummies, amen_df],
        axis=1,
    )
    return feature_df


def save_features(snapshot: str = "latest") -> None:
    out_dir = config.PROCESSED_DIR / "price"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "features.parquet"

    feature_df = build_features(snapshot=snapshot)
    feature_df.to_parquet(out_path, index=False)
    print(f"[Done] Saved feature table to: {out_path}")
    print(f"       Shape: {feature_df.shape[0]:,} rows x {feature_df.shape[1]} cols")


if __name__ == "__main__":
    save_features("latest")