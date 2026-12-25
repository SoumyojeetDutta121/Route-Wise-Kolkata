// ==========================================
// 1. GET PREVIOUSLY CALCULATED ROUTE
// ==========================================

const savedData = sessionStorage.getItem("routeWiseData");

let routeData = null;

try {
    routeData = savedData ? JSON.parse(savedData) : null;
} catch (error) {
    console.error("Invalid saved route data:", error);
}

if (
    !routeData ||
    !Array.isArray(routeData.route) ||
    routeData.route.length < 2
) {
    alert("Please calculate a route first.");
    window.location.href = "/";
}


// ==========================================
// 2. INITIALIZE EXPLORE MAP
// ==========================================

const exploreMap = L.map("exploreMap").setView(
    [22.5726, 88.3639],
    13
);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19
}).addTo(exploreMap);

setTimeout(() => {
    exploreMap.invalidateSize();
}, 500);


// ==========================================
// 3. MAP LAYERS
// ==========================================

const routeLayer = L.layerGroup().addTo(exploreMap);
const placesLayer = L.layerGroup().addTo(exploreMap);


// ==========================================
// 4. DISPLAY SAVED ROUTE
// ==========================================

if (routeData) {

    const routeCoordinates = routeData.route.map(point => [
        point.lat,
        point.lon
    ]);

    const routeLine = L.polyline(routeCoordinates, {
        color: "#2563eb",
        weight: 6,
        opacity: 0.85
    }).addTo(routeLayer);

    // Starting point popup (safe DOM node)
    const startPopup = document.createElement("div");
    const startLabel = document.createElement("strong");
    startLabel.textContent = "Starting Point: ";
    startPopup.append(startLabel, document.createTextNode(routeData.source));

    L.marker(routeCoordinates[0])
        .addTo(routeLayer)
        .bindPopup(startPopup);

    // Destination popup (safe DOM node)
    const endPopup = document.createElement("div");
    const endLabel = document.createElement("strong");
    endLabel.textContent = "Destination: ";
    endPopup.append(endLabel, document.createTextNode(routeData.destination));

    L.marker(routeCoordinates[routeCoordinates.length - 1])
        .addTo(routeLayer)
        .bindPopup(endPopup);

    // Fit map to route
    exploreMap.fitBounds(routeLine.getBounds(), {
        padding: [40, 40]
    });

    // Display source and destination in sidebar
    document.getElementById("exploreSource").textContent =
        routeData.source;

    document.getElementById("exploreDestination").textContent =
        routeData.destination;
}


// ==========================================
// 5. CATEGORY CONFIG & HELPERS
// ==========================================

const categoryConfig = {
    restaurant: {
        icon: "🍽️",
        label: "Restaurant"
    },
    cafe: {
        icon: "☕",
        label: "Cafe"
    },
    hotel: {
        icon: "🏨",
        label: "Hotel"
    }
};

function getCategoryMeta(category) {
    return categoryConfig[category] || {
        icon: "📍",
        label: category ? category.charAt(0).toUpperCase() + category.slice(1) : "Place"
    };
}

function formatRadiusShort(metres) {
    const value = Number(metres);
    if (value >= 1000) {
        return `${(value / 1000).toFixed(2).replace(/\.?0+$/, "")} km`;
    }
    return `${value} m`;
}

function formatRadiusVerbose(metres) {
    const value = Number(metres);
    if (value >= 1000) {
        const km = (value / 1000).toFixed(2).replace(/\.?0+$/, "");
        return `${km} km (${value} m)`;
    }
    return `${value} metres`;
}

function formatCuisine(raw) {
    return String(raw)
        .split(";")
        .map(part =>
            part
                .trim()
                .replace(/_/g, " ")
                .replace(/\b\w/g, ch => ch.toUpperCase())
        )
        .filter(Boolean)
        .join(", ");
}

function formatStars(raw) {
    const text = String(raw).trim();
    const num = Number(text);
    if (text && Number.isFinite(num) && num > 0 && num <= 5) {
        return `${text}-star`;
    }
    return text;
}

function sanitizePhoneHref(raw) {
    if (!raw || typeof raw !== "string") {
        return null;
    }

    const first = raw.split(/[;,]/)[0].trim();
    const cleaned = first.replace(/[^\d+]/g, "");
    const digitCount = cleaned.replace(/\D/g, "").length;

    if (digitCount < 5) {
        return null;
    }

    return `tel:${cleaned}`;
}

function sanitizeWebsiteUrl(raw) {
    if (!raw || typeof raw !== "string") {
        return null;
    }

    let candidate = raw.trim();
    if (!candidate) {
        return null;
    }

    // Add https:// only when no explicit URL scheme is present
    // (blocks unsafe schemes such as javascript: or data:)
    if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(candidate)) {
        candidate = `https://${candidate}`;
    }

    try {
        const parsed = new URL(candidate);
        if (
            (parsed.protocol === "http:" || parsed.protocol === "https:") &&
            parsed.hostname.includes(".")
        ) {
            return parsed.href;
        }
    } catch {
        return null;
    }

    return null;
}

function createMetaRow(icon, contentNodeOrText) {
    const row = document.createElement("div");
    row.className = "rw-meta-row";

    const iconEl = document.createElement("span");
    iconEl.className = "rw-meta-icon";
    iconEl.textContent = icon;

    const valueEl = document.createElement("span");
    if (typeof contentNodeOrText === "string") {
        valueEl.textContent = contentNodeOrText;
    } else {
        valueEl.appendChild(contentNodeOrText);
    }

    row.append(iconEl, valueEl);
    return row;
}


// ==========================================
// 6. STATE & UI ELEMENTS
// ==========================================

const radiusSlider = document.getElementById("radiusSlider");
const radiusValue = document.getElementById("radiusValue");
const searchButton = document.getElementById("searchPlacesBtn");
const statusBox = document.getElementById("exploreStatus");
const placesResults = document.getElementById("placesResults");
const placesList = document.getElementById("placesList");
const placesCount = document.getElementById("placesCount");

let hasSearchedOnce = false;
let activeSearchController = null;
let radiusDebounceTimer = null;

function setStatus(message, type = "") {
    statusBox.textContent = message;
    statusBox.className = type ? `status ${type}` : "status";
}

function updateRadiusLabel() {
    if (radiusSlider && radiusValue) {
        radiusValue.textContent = formatRadiusShort(radiusSlider.value);
    }
}

updateRadiusLabel();


// ==========================================
// 7. CREATE DISTINCT PLACE MARKER & POPUP
// ==========================================

function createPlaceMarker(place) {

    const meta = getCategoryMeta(place.category);
    const pinClass = categoryConfig[place.category] ? place.category : "hotel";

    const pinElement = document.createElement("div");
    pinElement.className = `place-pin ${pinClass}`;
    pinElement.textContent = meta.icon;

    const icon = L.divIcon({
        className: "custom-place-marker",
        html: pinElement.outerHTML,
        iconSize: [34, 42],
        iconAnchor: [17, 42],
        popupAnchor: [0, -38]
    });

    const marker = L.marker(
        [place.lat, place.lon],
        { icon: icon }
    );

    // Build rich popup safely using DOM nodes
    const popupContent = document.createElement("div");
    popupContent.className = "rw-popup";

    // Top row: category pill + distance
    const topRow = document.createElement("div");
    topRow.className = "rw-popup-top";

    const catBadge = document.createElement("span");
    catBadge.className = `rw-cat-badge ${pinClass}`;
    catBadge.textContent = `${meta.icon} ${meta.label}`;

    const distBadge = document.createElement("span");
    distBadge.className = "rw-dist-badge";
    distBadge.textContent = `${place.distance_from_route_m} m away`;

    topRow.append(catBadge, distBadge);

    // Place name
    const title = document.createElement("div");
    title.className = "rw-popup-title";
    title.textContent = place.name;

    // Optional metadata rows
    const metaList = document.createElement("div");
    metaList.className = "rw-popup-meta";

    if (place.stars) {
        metaList.appendChild(createMetaRow("⭐", formatStars(place.stars)));
    }

    if (place.cuisine) {
        metaList.appendChild(createMetaRow("🍴", formatCuisine(place.cuisine)));
    }

    if (place.opening_hours) {
        metaList.appendChild(createMetaRow("🕒", place.opening_hours));
    }

    if (place.phone) {
        const phoneHref = sanitizePhoneHref(place.phone);
        if (phoneHref) {
            const phoneLink = document.createElement("a");
            phoneLink.className = "rw-popup-link";
            phoneLink.href = phoneHref;
            phoneLink.textContent = place.phone;
            metaList.appendChild(createMetaRow("📞", phoneLink));
        } else {
            metaList.appendChild(createMetaRow("📞", place.phone));
        }
    }

    if (place.website) {
        const safeUrl = sanitizeWebsiteUrl(place.website);
        if (safeUrl) {
            const webLink = document.createElement("a");
            webLink.className = "rw-popup-link";
            webLink.href = safeUrl;
            webLink.target = "_blank";
            webLink.rel = "noopener noreferrer";
            webLink.textContent = "Visit website ↗";
            metaList.appendChild(createMetaRow("🌐", webLink));
        }
    }

    popupContent.append(topRow, title);
    if (metaList.childElementCount > 0) {
        popupContent.appendChild(metaList);
    }

    marker.bindPopup(popupContent, { maxWidth: 280 });

    return marker;
}


// ==========================================
// 8. DISPLAY PLACES IN SIDEBAR
// ==========================================

function displayPlaces(places, radiusM) {

    placesList.replaceChildren();
    placesCount.textContent = places.length;
    placesResults.classList.remove("hidden");

    if (places.length === 0) {
        const message = document.createElement("p");
        message.textContent =
            `No places found within ${formatRadiusVerbose(radiusM)} of this route. Try increasing the radius or selecting other categories.`;
        placesList.appendChild(message);
        return;
    }

    places.forEach(place => {

        const meta = getCategoryMeta(place.category);
        const catKey = categoryConfig[place.category] ? place.category : "hotel";

        const card = document.createElement("div");
        card.className = `place-card category-${catKey}`;

        // Top badge + distance
        const topRow = document.createElement("div");
        topRow.className = "place-card-top";

        const badge = document.createElement("span");
        badge.className = `rw-cat-badge ${catKey}`;
        badge.textContent = `${meta.icon} ${meta.label}`;

        const distance = document.createElement("span");
        distance.className = "rw-dist-badge";
        distance.textContent = `📍 ${place.distance_from_route_m} m`;

        topRow.append(badge, distance);

        // Title
        const title = document.createElement("h3");
        title.textContent = place.name;

        card.append(topRow, title);

        // Metadata rows
        const metaBlock = document.createElement("div");
        metaBlock.className = "place-card-meta";

        if (place.stars) {
            metaBlock.appendChild(createMetaRow("⭐", formatStars(place.stars)));
        }

        if (place.cuisine) {
            metaBlock.appendChild(createMetaRow("🍴", formatCuisine(place.cuisine)));
        }

        if (place.opening_hours) {
            metaBlock.appendChild(createMetaRow("🕒", place.opening_hours));
        }

        if (metaBlock.childElementCount > 0) {
            card.appendChild(metaBlock);
        }

        // Action links (Call / Website) — stopPropagation prevents card hijack
        const actions = document.createElement("div");
        actions.className = "place-card-actions";

        if (place.phone) {
            const phoneHref = sanitizePhoneHref(place.phone);
            if (phoneHref) {
                const callBtn = document.createElement("a");
                callBtn.className = "place-action-link";
                callBtn.href = phoneHref;
                callBtn.textContent = `📞 ${place.phone}`;
                callBtn.addEventListener("click", event => event.stopPropagation());
                actions.appendChild(callBtn);
            }
        }

        if (place.website) {
            const safeUrl = sanitizeWebsiteUrl(place.website);
            if (safeUrl) {
                const webBtn = document.createElement("a");
                webBtn.className = "place-action-link";
                webBtn.href = safeUrl;
                webBtn.target = "_blank";
                webBtn.rel = "noopener noreferrer";
                webBtn.textContent = "🌐 Website ↗";
                webBtn.addEventListener("click", event => event.stopPropagation());
                actions.appendChild(webBtn);
            }
        }

        if (actions.childElementCount > 0) {
            card.appendChild(actions);
        }

        // Clicking card focuses its map marker and opens its popup
        card.addEventListener("click", () => {
            exploreMap.setView([place.lat, place.lon], 17);
            if (place.marker) {
                place.marker.openPopup();
            }
        });

        placesList.appendChild(card);

    });

}


// ==========================================
// 9. SEARCH NEARBY PLACES
// ==========================================

async function searchNearbyPlaces() {

    if (!routeData) {
        return;
    }

    const selectedCategories = Array.from(
        document.querySelectorAll('input[name="placeCategory"]:checked')
    ).map(checkbox => checkbox.value);

    const selectedRadius = radiusSlider ? Number(radiusSlider.value) : 500;

    // Cancel any previous in-flight request
    if (activeSearchController) {
        activeSearchController.abort();
        activeSearchController = null;
    }

    if (selectedCategories.length === 0) {
        placesLayer.clearLayers();
        placesResults.classList.add("hidden");
        placesList.replaceChildren();
        placesCount.textContent = "0";
        setStatus("Please select at least one category.", "error");
        return;
    }

    hasSearchedOnce = true;

    const controller = new AbortController();
    activeSearchController = controller;

    searchButton.disabled = true;
    setStatus(
        `Searching places within ${formatRadiusVerbose(selectedRadius)}...`
    );

    placesLayer.clearLayers();
    placesResults.classList.add("hidden");
    placesList.replaceChildren();
    placesCount.textContent = "0";

    try {

        const response = await fetch("/api/nearby", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                route: routeData.route,
                categories: selectedCategories,
                radius: selectedRadius
            }),
            signal: controller.signal
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Unable to find nearby places."
            );
        }

        const effectiveRadius = Number(data.radius_m) || selectedRadius;

        // Add distinct markers to map
        data.places.forEach(place => {
            const marker = createPlaceMarker(place);
            marker.addTo(placesLayer);
            place.marker = marker;
        });

        // Display sidebar results
        displayPlaces(data.places, effectiveRadius);

        // Update status
        const noun = data.total_places === 1 ? "place" : "places";
        setStatus(
            `${data.total_places} ${noun} found within ${formatRadiusVerbose(effectiveRadius)} of your route.`,
            "success"
        );

    }

    catch (error) {

        if (error.name === "AbortError") {
            return;
        }

        console.error("Nearby places error:", error);
        setStatus(error.message, "error");
        placesResults.classList.add("hidden");
        placesList.replaceChildren();
        placesCount.textContent = "0";

    }

    finally {

        if (activeSearchController === controller) {
            activeSearchController = null;
            searchButton.disabled = false;
        }

    }

}


// ==========================================
// 10. EVENT LISTENERS
// ==========================================

searchButton.addEventListener("click", () => {
    clearTimeout(radiusDebounceTimer);
    searchNearbyPlaces();
});

if (radiusSlider) {
    radiusSlider.addEventListener("input", () => {
        updateRadiusLabel();

        if (!hasSearchedOnce) {
            return;
        }

        clearTimeout(radiusDebounceTimer);
        radiusDebounceTimer = setTimeout(() => {
            searchNearbyPlaces();
        }, 350);
    });
}


// ==========================================
// 11. INITIAL MESSAGE
// ==========================================

setStatus(
    "Select categories, adjust the search radius, and click Explore Places."
);
