
import osmnx as ox

# Define Kolkata's boundary
place = "Kolkata, West Bengal, India"

print("Fetching Kolkata boundary...")
boundary = ox.geocode_to_gdf(place).geometry.iloc[0]

# Fetch restaurants and cafes
tags = {
    "amenity": ["restaurant", "cafe"]
}

print("Fetching restaurants and cafes from OpenStreetMap...")

places = ox.features_from_polygon(
    boundary,
    tags=tags
)

print("\nTotal places found:", len(places))

# Display useful information
columns = [
    column for column in [
        "name",
        "amenity",
        "cuisine",
        "opening_hours",
        "geometry"
    ]
    if column in places.columns
]

print("\nSample results:")

print(places[columns].head(10).to_string())
# Save the fetched data locally
output_path = "data/restaurants_kolkata.geojson"

places.to_file(output_path, driver="GeoJSON")

print(f"\nRestaurant data saved successfully: {output_path}")