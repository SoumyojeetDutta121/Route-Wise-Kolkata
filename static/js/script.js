// ==========================================
// 1. INITIALIZE KOLKATA MAP
// ==========================================

const map = L.map("map").setView([22.5726, 88.3639], 12);

// OpenStreetMap tiles

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19
}).addTo(map);


// ==========================================
// 2. ROUTE LAYERS
// ==========================================

let routeLayer = null;
let sourceMarker = null;
let destinationMarker = null;


// ==========================================
// 3. HTML ELEMENTS
// ==========================================

const routeForm = document.getElementById("routeForm");

const sourceInput = document.getElementById("source");
const destinationInput = document.getElementById("destination");
const swapBtn = document.getElementById("swapBtn");

const findRouteBtn = document.getElementById("findRouteBtn");
const buttonText = document.getElementById("buttonText");

const statusBox = document.getElementById("status");
const routeResult = document.getElementById("routeResult");
const mapRouteExtras = document.getElementById("mapRouteExtras");

const resultTitle = document.getElementById("resultTitle");
const viaRoadsRow = document.getElementById("viaRoadsRow");
const resultViaRoads = document.getElementById("resultViaRoads");

const exploreNearbyBtn =
    document.getElementById("exploreNearbyBtn");

const routeLoadingOverlay = document.getElementById("routeLoadingOverlay");
const routeLoadingTitle = document.getElementById("routeLoadingTitle");

const gpsBtn = document.getElementById("gpsBtn");
const fuelCostValue = document.getElementById("fuelCostValue");
const fuelLitresValue = document.getElementById("fuelLitresValue");
const customMileageInput = document.getElementById("customMileageInput");
const resetMileageBtn = document.getElementById("resetMileageBtn");


// ==========================================
// 4. STORE CALCULATED ROUTE, MODE & FUEL LOGIC
// ==========================================

let calculatedRouteData = null;
let selectedMode = "fastest";
let userGpsCoords = null;
let selectedVehicle = "bike";

const KOLKATA_PETROL_PRICE = 113.51; // ₹ per litre
const VEHICLE_MILEAGE = {
    bike: 45,     // km/L
    scooter: 40,  // km/L
    car: 15       // km/L
};

function getActiveMileage() {
    if (!customMileageInput) {
        return VEHICLE_MILEAGE[selectedVehicle] || 45;
    }

    const parsed = parseFloat(customMileageInput.value);
    if (!Number.isFinite(parsed) || parsed <= 0) {
        return null;
    }

    return parsed;
}

function syncResetButtonState() {
    if (!resetMileageBtn || !customMileageInput) return;

    const defaultMileage = VEHICLE_MILEAGE[selectedVehicle] || 45;
    const current = parseFloat(customMileageInput.value);
    const isCustom = !Number.isFinite(current) || Math.abs(current - defaultMileage) > 0.001;

    resetMileageBtn.classList.toggle("is-custom", isCustom);
}

function updateFuelEstimate(distanceKm) {
    if (!fuelCostValue || !fuelLitresValue) return;

    const mileage = getActiveMileage();
    const defaultMileage = VEHICLE_MILEAGE[selectedVehicle] || 45;

    if (mileage === null) {
        fuelCostValue.textContent = "—";
        fuelLitresValue.textContent = "Enter valid mileage (> 0)";
        fuelLitresValue.classList.add("mileage-error");
        return;
    }

    fuelLitresValue.classList.remove("mileage-error");

    const litres = distanceKm / mileage;
    const cost = litres * KOLKATA_PETROL_PRICE;
    const isCustom = Math.abs(mileage - defaultMileage) > 0.001;
    const mileageTag = isCustom ? `${mileage} km/L · Custom` : `~${mileage} km/L`;

    fuelCostValue.textContent = `₹${cost.toFixed(2)}`;
    fuelLitresValue.textContent = `${litres.toFixed(2)} L (${mileageTag})`;
}


// ==========================================
// 5. DISPLAY STATUS
// ==========================================

function showStatus(message, type) {

    statusBox.textContent = message;

    statusBox.className = "status " + type;
}


// ==========================================
// 6. FORMAT ESTIMATED JOURNEY TIME
// ==========================================

function formatTravelTime(seconds) {

    const totalSeconds = Math.round(seconds);

    const hours = Math.floor(totalSeconds / 3600);

    const minutes = Math.floor((totalSeconds % 3600) / 60);

    const remainingSeconds = totalSeconds % 60;

    if (hours > 0) {
        return `${hours} hr ${minutes} min`;
    }

    if (minutes > 0) {
        return `${minutes} min ${remainingSeconds} sec`;
    }

    return `${remainingSeconds} sec`;
}


// ==========================================
// 7. CLEAR PREVIOUS ROUTE
// ==========================================

function clearPreviousRoute() {

    if (routeLayer) {

        map.removeLayer(routeLayer);

        routeLayer = null;
    }

    if (sourceMarker) {

        map.removeLayer(sourceMarker);

        sourceMarker = null;
    }

    if (destinationMarker) {

        map.removeLayer(destinationMarker);

        destinationMarker = null;
    }

    // Remove previous route data

    calculatedRouteData = null;

    sessionStorage.removeItem("routeWiseData");

    // Hide previous result

    routeResult.classList.add("hidden");
    if (mapRouteExtras) {
        mapRouteExtras.classList.add("hidden");
    }

    if (viaRoadsRow) {
        viaRoadsRow.classList.add("hidden");
    }
}


// ==========================================
// 8. QUICK LOCATION, SWAP, MODE, GPS & MILEAGE
// ==========================================

document.querySelectorAll(".quick-btn").forEach(button => {

    button.addEventListener("click", () => {

        destinationInput.value = button.dataset.location;

        destinationInput.focus();

    });

});

if (swapBtn) {

    swapBtn.addEventListener("click", () => {

        const temp = sourceInput.value;
        sourceInput.value = destinationInput.value;
        destinationInput.value = temp;

    });

}

document.querySelectorAll(".mode-btn").forEach(button => {

    button.addEventListener("click", () => {

        document.querySelectorAll(".mode-btn").forEach(btn => {
            btn.classList.remove("active");
        });

        button.classList.add("active");
        selectedMode = button.dataset.mode;

    });

});

// Clear stored GPS coordinates if user types a custom starting point
sourceInput.addEventListener("input", () => {
    if (sourceInput.value.trim() !== "My Current Location") {
        userGpsCoords = null;
    }
});

// Use My Current Location (GPS)
if (gpsBtn) {
    gpsBtn.addEventListener("click", () => {
        if (!navigator.geolocation) {
            showStatus("Geolocation is not supported by your browser.", "error");
            return;
        }

        gpsBtn.disabled = true;
        gpsBtn.textContent = "⏳";

        navigator.geolocation.getCurrentPosition(
            (position) => {
                userGpsCoords = {
                    lat: position.coords.latitude,
                    lon: position.coords.longitude
                };
                sourceInput.value = "My Current Location";
                showStatus("Current GPS location captured!", "success");

                gpsBtn.disabled = false;
                gpsBtn.textContent = "📍";
            },
            () => {
                showStatus("Unable to get your location. Please allow GPS access.", "error");
                gpsBtn.disabled = false;
                gpsBtn.textContent = "📍";
            },
            { enableHighAccuracy: true, timeout: 10000 }
        );
    });
}

// Vehicle selector for Fuel Cost Calculator
document.querySelectorAll(".vehicle-btn").forEach(button => {
    button.addEventListener("click", () => {
        document.querySelectorAll(".vehicle-btn").forEach(btn => {
            btn.classList.remove("active");
        });

        button.classList.add("active");
        selectedVehicle = button.dataset.vehicle;

        if (customMileageInput) {
            customMileageInput.value = VEHICLE_MILEAGE[selectedVehicle] || 45;
        }
        syncResetButtonState();

        if (calculatedRouteData) {
            updateFuelEstimate(Number(calculatedRouteData.distance_km));
        }
    });
});

// Live recalculation when user types a custom mileage
if (customMileageInput) {
    customMileageInput.addEventListener("input", () => {
        syncResetButtonState();

        if (calculatedRouteData) {
            updateFuelEstimate(Number(calculatedRouteData.distance_km));
        }
    });
}

// Reset mileage back to selected vehicle's default
if (resetMileageBtn) {
    resetMileageBtn.addEventListener("click", () => {
        if (customMileageInput) {
            customMileageInput.value = VEHICLE_MILEAGE[selectedVehicle] || 45;
        }
        syncResetButtonState();

        if (calculatedRouteData) {
            updateFuelEstimate(Number(calculatedRouteData.distance_km));
        }
    });
}

syncResetButtonState();


// ==========================================
// 9. SEND ROUTE REQUEST TO FLASK
// ==========================================

routeForm.addEventListener("submit", async function(event) {

    event.preventDefault();

    const source = sourceInput.value.trim();

    const destination = destinationInput.value.trim();


    // Validate inputs

    if (!source || !destination) {

        showStatus("Please enter both locations.", "error");

        return;
    }


    // Loading state

    findRouteBtn.disabled = true;

    buttonText.textContent = "Calculating route...";

    statusBox.classList.add("hidden");

    clearPreviousRoute();

    // Show loading animation overlay
    if (routeLoadingOverlay && routeLoadingTitle) {
        const modeLabel = selectedMode === "shortest" ? "shortest" : "fastest";
        routeLoadingTitle.textContent = `Calculating ${modeLabel} route...`;
        routeLoadingOverlay.classList.remove("hidden");
    }


    try {

        // ==================================
        // SEND REQUEST TO FLASK
        // ==================================

        const response = await fetch("/api/route", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                source: source,
                destination: destination,
                mode: selectedMode,
                source_coords: source === "My Current Location" ? userGpsCoords : null
            })

        });


        const data = await response.json();


        // Check API errors

        if (!response.ok) {

            throw new Error(
                data.error || "Unable to calculate route."
            );

        }


        // ==================================
        // 10. EXTRACT ROUTE COORDINATES
        // ==================================

        const coordinates = data.route.map(point => [

            point.lat,
            point.lon

        ]);


        if (coordinates.length === 0) {

            throw new Error("No route coordinates received.");

        }


        // ==================================
        // 11. DRAW ROUTE ON MAP
        // ==================================

        routeLayer = L.polyline(coordinates, {

            color: "#2864F0",

            weight: 6,

            opacity: 0.85,

            lineCap: "round",

            lineJoin: "round"

        }).addTo(map);


        // ==================================
        // 12. SOURCE MARKER
        // ==================================

        const startPoint = coordinates[0];

        sourceMarker = L.circleMarker(startPoint, {

            radius: 9,

            color: "#ffffff",

            weight: 3,

            fillColor: "#13b995",

            fillOpacity: 1

        }).addTo(map);


        const sourcePopup = document.createElement("div");

        sourcePopup.textContent = "Starting point: " + data.source;

        sourceMarker.bindPopup(sourcePopup);


        // ==================================
        // 13. DESTINATION MARKER
        // ==================================

        const endPoint = coordinates[coordinates.length - 1];

        destinationMarker = L.circleMarker(endPoint, {

            radius: 9,

            color: "#ffffff",

            weight: 3,

            fillColor: "#f06c7c",

            fillOpacity: 1

        }).addTo(map);


        const destinationPopup = document.createElement("div");

        destinationPopup.textContent =
            "Destination: " + data.destination;

        destinationMarker.bindPopup(destinationPopup);


        // ==================================
        // 14. FIT MAP TO ROUTE
        // ==================================

        map.fitBounds(routeLayer.getBounds(), {

            padding: [45, 45]

        });


        // ==================================
        // 15. DISPLAY ROUTE INFORMATION
        // ==================================

        if (resultTitle) {
            const label = data.mode === "shortest" ? "Shortest" : "Fastest";
            resultTitle.textContent = `${label} route calculated!`;
        }

        document.getElementById("distanceValue").textContent =

            Number(data.distance_km).toFixed(2) + " km";

        updateFuelEstimate(Number(data.distance_km));

        document.getElementById("estimatedTimeValue").textContent =

            formatTravelTime(data.travel_time_seconds);


        document.getElementById("nodesValue").textContent =

            data.total_nodes;


        document.getElementById("resultSource").textContent =

            data.source;


        document.getElementById("resultDestination").textContent =

            data.destination;


        if (
            viaRoadsRow &&
            resultViaRoads &&
            Array.isArray(data.via_roads) &&
            data.via_roads.length > 0
        ) {
            resultViaRoads.textContent = data.via_roads.join(" → ");
            viaRoadsRow.classList.remove("hidden");
        }


        // ==================================
        // 16. SAVE ROUTE DATA
        // ==================================

        calculatedRouteData = {

            source: data.source,

            destination: data.destination,

            mode: data.mode,

            via_roads: data.via_roads || [],

            route: data.route,

            distance_km: data.distance_km,

            travel_time_seconds: data.travel_time_seconds,

            total_nodes: data.total_nodes

        };


        // Save route for the next page

        sessionStorage.setItem(
            "routeWiseData",
            JSON.stringify(calculatedRouteData)
        );


        // Show route result

        routeResult.classList.remove("hidden");
        if (mapRouteExtras) {
            mapRouteExtras.classList.remove("hidden");
        }


        showStatus(
            "Your Kolkata route is ready!",
            "success"
        );


    }

    catch(error) {

        showStatus(error.message, "error");

        console.error("Route error:", error);

    }

    finally {

        findRouteBtn.disabled = false;

        buttonText.textContent = "Find My Route";

        // Hide loading animation overlay
        if (routeLoadingOverlay) {
            routeLoadingOverlay.classList.add("hidden");
        }

    }

});


// ==========================================
// 17. EXPLORE NEARBY PLACES BUTTON
// ==========================================

if (exploreNearbyBtn) {

    exploreNearbyBtn.addEventListener("click", function() {

        // Check whether route exists

        if (!calculatedRouteData) {

            showStatus(
                "Please calculate a route first.",
                "error"
            );

            return;
        }

        // Save latest route data

        sessionStorage.setItem(
            "routeWiseData",
            JSON.stringify(calculatedRouteData)
        );

        // Navigate to second page

        window.location.href = "/explore";

    });

}


// ==========================================
// 18. NAVBAR LOCATION SEARCH
// ==========================================

const mapSearchForm = document.getElementById("mapSearchForm");
const mapSearchInput = document.getElementById("mapSearchInput");
const mapSearchBtn = document.getElementById("mapSearchBtn");
const mapSearchBtnText = document.getElementById("mapSearchBtnText");
const mapSearchStatus = document.getElementById("mapSearchStatus");

let searchedLocationMarker = null;


function showMapSearchStatus(message, type) {

    mapSearchStatus.textContent = message;
    mapSearchStatus.className = "map-search-status " + type;

}


if (mapSearchForm) {

    mapSearchForm.addEventListener("submit", async function(event) {

        event.preventDefault();

        const location = mapSearchInput.value.trim();

        if (!location) {
            showMapSearchStatus("Please enter a location.", "error");
            return;
        }

        mapSearchBtn.disabled = true;
        mapSearchBtnText.textContent = "Searching...";

        mapSearchStatus.classList.add("hidden");

        try {

            const response = await fetch(
                `/api/location-search?location=${encodeURIComponent(location)}`
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Location search failed.");
            }

            const latitude = Number(data.lat);
            const longitude = Number(data.lon);

            if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
                throw new Error("Invalid coordinates received.");
            }

            // Remove the previous search marker.
            if (searchedLocationMarker) {
                map.removeLayer(searchedLocationMarker);
            }

            // Move the map to the searched location.
            map.flyTo([latitude, longitude], 16, {
                animate: true,
                duration: 1.5
            });

            // Add a marker for the searched location.
            searchedLocationMarker = L.marker([
                latitude,
                longitude
            ]).addTo(map);

            // Safely display the location name.
            const popupContent = document.createElement("div");
            popupContent.textContent = data.name;

            searchedLocationMarker
                .bindPopup(popupContent)
                .openPopup();

            showMapSearchStatus(
                `Showing ${data.name} on the map.`,
                "success"
            );

        }

        catch(error) {

            showMapSearchStatus(error.message, "error");

            console.error("Location search error:", error);

        }

        finally {

            mapSearchBtn.disabled = false;
            mapSearchBtnText.textContent = "Search";

        }

    });

}
