
// ==========================================
// ROUTEWISE INDIA - GLOBAL THEME MANAGER
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    // Read saved theme
    const savedTheme = localStorage.getItem("routewise-theme");

    // Apply saved theme
    if (savedTheme === "dark") {
        document.body.classList.add("dark-mode");
    }

    // Create theme toggle button
    const toggleButton = document.createElement("button");

    toggleButton.className = "theme-toggle";
    toggleButton.type = "button";
    toggleButton.setAttribute("aria-label", "Toggle dark mode");

    // Update button icon
    function updateIcon() {
        const isDark = document.body.classList.contains("dark-mode");

        toggleButton.textContent = isDark ? "☀️" : "🌙";
        toggleButton.title = isDark ? "Switch to Light Mode" : "Switch to Dark Mode";
    }

    updateIcon();

    // Toggle theme
    toggleButton.addEventListener("click", function () {

        document.body.classList.toggle("dark-mode");

        const isDark = document.body.classList.contains("dark-mode");

        localStorage.setItem(
            "routewise-theme",
            isDark ? "dark" : "light"
        );

        updateIcon();
    });

    // Add button to page
    document.body.appendChild(toggleButton);

});
