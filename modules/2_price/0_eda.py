import pandas as pd
from airbnb import config, evaluate
from airbnb.load import list_snapshots, load_listings, short_stay_with_price

# 1. Check available data snapshots
print("Available snapshots:", list_snapshots())

# 2. Load the latest dataset and filter for short-stay listings
raw_df = load_listings("latest")
df = short_stay_with_price(raw_df)
print(f"Total rows: {len(raw_df):,} -> Modeling target (short-stay + valid price): {len(df):,}")

# 3. Print all column names (inspect useful columns among 70+ features)
print("\n[All Columns]")
print(df.columns.tolist())

# 4. Inspect data types and missing values for core features specified in Module 2 README
target_features = [
    "room_type", "accommodates", "bedrooms", "beds", "bathrooms_text",
    "amenity_list", "latitude", "longitude", "neighbourhood_cleansed",
    "review_scores_rating", "review_scores_cleanliness", "review_scores_location",
    "review_scores_value", "number_of_reviews", "calculated_host_listings_count",
    "host_is_superhost", "property_type", "minimum_nights", "maximum_nights"
]

summary = pd.DataFrame({
    "dtype": df[target_features].dtypes,
    "missing_cnt": df[target_features].isna().sum(),
    "missing_pct": (df[target_features].isna().mean() * 100).round(2),
    "sample_val": [df[c].dropna().iloc[0] if df[c].notna().any() else None for c in target_features]
})
print("\n[Core Features: Missing Values & Sample Summary]")
print(summary.to_string())

# 5. Check Top 30 most frequent amenities
all_amens = pd.Series([a for lst in df["amenity_list"] for a in lst])
print("\n[Top 30 Amenities]")
print(all_amens.value_counts().head(30))