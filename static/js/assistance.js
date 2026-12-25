// ==========================================
// 1. GET FORM ELEMENTS
// ==========================================

const assistanceForm = document.getElementById("assistanceForm");

const getLocationBtn = document.getElementById("getLocationBtn");

const manualLocationInput = document.getElementById("manualLocation");

const locationStatus = document.getElementById("locationStatus");

const assistanceStatus = document.getElementById("assistanceStatus");

const submitRequestBtn = document.getElementById("submitRequestBtn");

const latitudeInput = document.getElementById("latitude");

const longitudeInput = document.getElementById("longitude");


// ==========================================
// 2. STATUS HELPERS
// ==========================================

function setLocationStatus(message, type = "") {
    locationStatus.textContent = message;
    locationStatus.className = type ? `location-note ${type}` : "location-note";
}

function setFormStatus(message, type = "") {
    assistanceStatus.textContent = message;
    assistanceStatus.className = type ? `form-status ${type}` : "form-status";
}


// ==========================================
// 3. GET & VERIFY CURRENT GPS LOCATION
// ==========================================

getLocationBtn.addEventListener("click", () => {

    if (!navigator.geolocation) {
        setLocationStatus(
            "⚠️ Your browser does not support GPS location. Please enter a Kolkata location manually.",
            "error"
        );
        return;
    }

    setLocationStatus("Fetching your GPS location and verifying Kolkata coverage...", "loading");
    getLocationBtn.disabled = true;

    navigator.geolocation.getCurrentPosition(

        async (position) => {

            const latitude = position.coords.latitude;
            const longitude = position.coords.longitude;

            try {

                const response = await fetch("/api/check-location", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        latitude: latitude,
                        longitude: longitude
                    })
                });

                const data = await response.json();

                if (!response.ok || !data.in_kolkata) {
                    // Clear GPS coordinates so out-of-area coords aren't submitted
                    latitudeInput.value = "";
                    longitudeInput.value = "";

                    setLocationStatus(
                        "⚠️ " + (
                            data.error ||
                            "Service is currently available only inside Kolkata. Your current GPS location is outside our Kolkata service area."
                        ),
                        "error"
                    );
                    return;
                }

                // Inside Kolkata — save coordinates
                latitudeInput.value = latitude;
                longitudeInput.value = longitude;

                setLocationStatus(
                    `✅ Kolkata GPS location captured! (${latitude.toFixed(5)}, ${longitude.toFixed(5)})`,
                    "success"
                );

            } catch (err) {

                console.error("Location check error:", err);
                latitudeInput.value = "";
                longitudeInput.value = "";

                setLocationStatus(
                    "⚠️ Could not verify your GPS location. Please enter a Kolkata address manually.",
                    "error"
                );

            } finally {

                getLocationBtn.disabled = false;

            }

        },

        (error) => {

            latitudeInput.value = "";
            longitudeInput.value = "";

            let message = "Unable to fetch your location.";

            if (error.code === error.PERMISSION_DENIED) {
                message = "Location permission denied. Please allow GPS access or enter a Kolkata location manually.";
            } else if (error.code === error.POSITION_UNAVAILABLE) {
                message = "Your current location is unavailable. Please enter a Kolkata location manually.";
            } else if (error.code === error.TIMEOUT) {
                message = "Location request timed out. Please try again or enter a Kolkata location manually.";
            }

            setLocationStatus("⚠️ " + message, "error");
            getLocationBtn.disabled = false;

        },

        {
            enableHighAccuracy: true,
            timeout: 15000,
            maximumAge: 0
        }

    );

});


// ==========================================
// 4. SUBMIT ASSISTANCE REQUEST
// ==========================================

assistanceForm.addEventListener("submit", async (event) => {

    event.preventDefault();

    setFormStatus("");

    const manualLocation = manualLocationInput.value.trim();
    const latitude = latitudeInput.value;
    const longitude = longitudeInput.value;

    if (!manualLocation && (!latitude || !longitude)) {
        setFormStatus(
            "⚠️ Please enter your Kolkata location or use GPS.",
            "error"
        );
        return;
    }

    const requestData = {

        fullName: document.getElementById("fullName").value.trim(),

        phone: document.getElementById("phone").value.trim(),

        email: document.getElementById("email").value.trim(),

        vehicleType: document.getElementById("vehicleType").value,

        vehicleModel: document.getElementById("vehicleModel").value.trim(),

        registrationNumber:
            document.getElementById("registrationNumber").value.trim(),

        problemCategory:
            document.getElementById("problemCategory").value,

        problemDescription:
            document.getElementById("problemDescription").value.trim(),

        manualLocation: manualLocation,

        latitude: latitude || null,

        longitude: longitude || null

    };

    submitRequestBtn.disabled = true;
    submitRequestBtn.textContent = "Submitting Request...";

    try {

        const response = await fetch("/api/assistance", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(requestData)

        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(
                result.error || "Unable to submit your request."
            );
        }

        setFormStatus(
            `✅ ${result.message} Your Request ID: #${result.request_id}`,
            "success"
        );

        assistanceForm.reset();

        latitudeInput.value = "";
        longitudeInput.value = "";

        setLocationStatus("You can enter a Kolkata location manually or use GPS.");

    } catch (error) {

        setFormStatus("⚠️ " + error.message, "error");

    } finally {

        submitRequestBtn.disabled = false;
        submitRequestBtn.textContent = "Submit Assistance Request →";

    }

});
