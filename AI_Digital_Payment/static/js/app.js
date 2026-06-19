function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
}

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".needs-validation").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!form.checkValidity()) {
                event.preventDefault();
                event.stopPropagation();
            }
            form.classList.add("was-validated");
        });
    });
});

async function postJson(url, payload) {
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify(payload)
    });
    return response.json();
}

function renderDashboardCharts(data) {
    if (!window.Chart || !data) {
        return;
    }

    const monthlyCanvas = document.getElementById("monthlyChart");
    if (monthlyCanvas) {
        new Chart(monthlyCanvas, {
            type: "line",
            data: {
                labels: data.monthly.map((item) => item.month),
                datasets: [{
                    label: "Spending",
                    data: data.monthly.map((item) => Number(item.amount)),
                    borderColor: "#0f766e",
                    backgroundColor: "rgba(15, 118, 110, .16)",
                    tension: .35,
                    fill: true
                }]
            },
            options: { responsive: true, plugins: { legend: { display: false } } }
        });
    }

    const categoryCanvas = document.getElementById("categoryChart");
    if (categoryCanvas) {
        new Chart(categoryCanvas, {
            type: "bar",
            data: {
                labels: data.categories.map((item) => item.category || "General"),
                datasets: [{
                    label: "Amount",
                    data: data.categories.map((item) => Number(item.amount)),
                    backgroundColor: ["#0f766e", "#c2410c", "#2563eb", "#7c3aed", "#475569"]
                }]
            },
            options: { responsive: true, plugins: { legend: { display: false } } }
        });
    }

    const fraudCanvas = document.getElementById("fraudChart");
    if (fraudCanvas) {
        new Chart(fraudCanvas, {
            type: "doughnut",
            data: {
                labels: data.fraud.map((item) => item.fraud_status),
                datasets: [{
                    data: data.fraud.map((item) => Number(item.count)),
                    backgroundColor: ["#16a34a", "#f59e0b", "#dc2626"]
                }]
            },
            options: { responsive: true }
        });
    }
}
