
/* =========================================
   PUBLIC LANDING NAVBAR
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const toggle = document.getElementById("landingMenuToggle");
    const menu = document.getElementById("landingNavbarMenu");

    if (!toggle || !menu) return;

    const icon = toggle.querySelector("i");

    function closeLandingMenu() {
        menu.classList.remove("show");
        toggle.setAttribute("aria-expanded", "false");

        if (icon) {
            icon.classList.replace("bi-x-lg", "bi-list");
        }
    }

    toggle.addEventListener("click", function () {

        const isOpen = menu.classList.toggle("show");

        toggle.setAttribute("aria-expanded", String(isOpen));

        if (icon) {
            icon.classList.toggle("bi-list", !isOpen);
            icon.classList.toggle("bi-x-lg", isOpen);
        }

    });

    // Close when clicking a navigation link
    menu.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", closeLandingMenu);
    });

    // Close when clicking outside
    document.addEventListener("click", function (event) {

        if (
            !menu.contains(event.target) &&
            !toggle.contains(event.target)
        ) {
            closeLandingMenu();
        }

    });

    // Close with Escape
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeLandingMenu();
        }
    });

    // Close when switching to desktop
    window.addEventListener("resize", function () {
        if (window.innerWidth > 850) {
            closeLandingMenu();
        }
    });

});


/* ==========================================
   RESPONSIVE DASHBOARD SIDEBAR
========================================== */

document.addEventListener("DOMContentLoaded", function () {

    const toggle = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("dashboardSidebar");

    if (!toggle || !sidebar) return;

    const icon = toggle.querySelector("i");

    function openSidebar() {
        document.body.classList.add("sidebar-open");
        toggle.setAttribute("aria-expanded", "true");
        toggle.setAttribute("aria-label", "Close navigation");

        if (icon) {
            icon.classList.replace("bi-list", "bi-x-lg");
        }
    }

    function closeSidebar() {
        document.body.classList.remove("sidebar-open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Open navigation");

        if (icon) {
            icon.classList.replace("bi-x-lg", "bi-list");
        }
    }

    toggle.addEventListener("click", function () {
        if (document.body.classList.contains("sidebar-open")) {
            closeSidebar();
        } else {
            openSidebar();
        }
    });

    // Close when clicking outside
    document.addEventListener("click", function (event) {

        if (!document.body.classList.contains("sidebar-open")) return;

        if (
            !sidebar.contains(event.target) &&
            !toggle.contains(event.target)
        ) {
            closeSidebar();
        }

    });

    // Close after selecting a sidebar link
    sidebar.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", closeSidebar);
    });

    // Close using Escape
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeSidebar();
        }
    });

    // Reset sidebar on desktop
    window.addEventListener("resize", function () {
        if (window.innerWidth >= 992) {
            closeSidebar();
        }
    });

});
