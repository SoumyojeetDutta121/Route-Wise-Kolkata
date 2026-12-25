
import os
import osmnx as ox
import geopandas as gpd
import pandas as pd

# ==========================================
# 1. LOAD EXISTING RESTAURANTS AND CAFES
# ==========================================

print("Loading existing restaurants and cafes...")

restaurants = gpd.read_file(
    "data/restaurants_kolkata.geojson"
)

print("Restaurants and cafes:", len(restaurants))


# ==========================================
# 2. FETCH HOTELS
# ==========================================

print("\nFetching Kolkata hotels from OpenStreetMap...")

boundary = ox.geocode_to_gdf(
    "Kolkata, West Bengal, India"
).geometry.iloc[0]

hotels = ox.features_from_polygon(
    boundary,
    tags={"tourism": "hotel"}
)

print("Hotels found:", len(hotels))


# ==========================================
# 3. COMBINE ALL PLACES
# ==========================================

print("\nCombining all places...")

combined = gpd.GeoDataFrame(
    pd.concat(
        [restaurants, hotels],
        ignore_index=True
    ),
    geometry="geometry",
    crs=restaurants.crs
)

# Remove duplicate records if present
combined = combined.drop_duplicates(
    subset=["name", "geometry"]
)

# ==========================================
# 4. SAVE COMBINED DATASET
# ==========================================

os.makedirs("data", exist_ok=True)

output_path = "data/kolkata_places.geojson"

combined.to_file(
    output_path,
    driver="GeoJSON"
)

print("\nCombined dataset saved successfully!")
print("Total places:", len(combined))
print("\nCategory breakdown:")

if "amenity" in combined.columns:
    print("Restaurants and cafes:",
          combined["amenity"].isin(["restaurant", "cafe"]).sum())

if "tourism" in combined.columns:
    print("Hotels:",
          (combined["tourism"] == "hotel").sum())

print("\nFile:", output_path)
