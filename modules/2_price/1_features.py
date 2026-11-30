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

    # 1. Parse bathrooms (README: numeric `bathrooms` is empty in Sep 2026)
    df["bathrooms_num"] = df["bathrooms_text"].map(parse_bathrooms)

    # 2. Binary encode Superhost status ('t'/'f' -> 1/0)
    if "host_is_superhost" in df.columns:
        df["is_superhost"] = (df["host_is_superhost"] == "t").astype(int)
    else:
        df["is_superhost"] = 0

    # 3. One-hot encode Top-K amenities (ensure 'pool' and 'pets allowed' are included for DS extras)
    all_amenities = pd.Series([a for lst in df["amenity_list"] for a in lst])
    top_amenities = all_amenities.value_counts().head(top_k_amenities).index.tolist()

    # Explicitly include keywords required for hedonic regression (DS extras)
    must_have = ["pool", "pets allowed"]
    for item in must_have:
        if item not in top_amenities:
            top_amenities.append(item)

    filtered_amens = df["amenity_list"].map(lambda lst: [a for a in lst if a in top_amenities])
    mlb = MultiLabelBinarizer(classes=top_amenities)
    amen_cols = [f"amen_{re.sub(r'[^a-z0-9]+', '_', a).strip('_')}" for a in top_amenities]
    amen_df = pd.DataFrame(mlb.fit_transform(filtered_amens), columns=amen_cols, index=df.index)

    # 4. Clean numeric features and impute missing values with the median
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
        df[col] = df[col].fillna(df[col].median())

    # 5. One-hot encode categorical features (room_type, neighbourhood_cleansed)
    room_dummies = pd.get_dummies(df["room_type"], prefix="room", drop_first=True, dtype=int)
    neigh_dummies = pd.get_dummies(df["neighbourhood_cleansed"], prefix="neigh", drop_first=True, dtype=int)

    # 6. Combine metadata, targets, and all engineered features
    meta_cols = ["id", "snapshot", "neighbourhood_cleansed", "price_num", "log_price"]
    # Keep un-imputed rating separately because original missingness matters for Good Deal filtering (rating >= 4.7)
    df["raw_rating"] = pd.to_numeric(raw_df.loc[df.index, "review_scores_rating"], errors="coerce")
    meta_cols.append("raw_rating")

    feature_df = pd.concat(
        [df[meta_cols], df[num_cols], room_dummies, neigh_dummies, amen_df],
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