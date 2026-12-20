const analysisForm = document.getElementById("analysis-form");
const analyzeButton = document.getElementById("analyze-button");
const statusMessage = document.getElementById("analysis-status");
const errorMessage = document.getElementById("analysis-error");
const resultsSection = document.getElementById("analysis-results");
const chartInstances = [];
const thresholds = ["12", "14", "16"];

function addCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.appendChild(cell);
    return cell;
}

function formatNumber(value, digits = 2) {
    return value === null || value === undefined
        ? "—"
        : Number(value).toFixed(digits);
}

function formatRangeStats(stats, digits = 2) {
    return [
        formatNumber(stats.min, digits),
        formatNumber(stats.max, digits),
        formatNumber(stats.mean, digits),
    ].join(" / ");
}

function formatThreshold(stats, threshold) {
    const value = stats.thresholds[threshold];
    if (value.percentage === null) {
        return `${value.count} (—)`;
    }
    return `${value.count} (${value.percentage.toFixed(1)}%)`;
}

function clearCharts() {
    chartInstances.forEach((chart) => chart.destroy());
    chartInstances.length = 0;
}

function createLineChart(canvasId, labels, datasets, yTitle, yOptions = {}) {
    const canvas = document.getElementById(canvasId);
    const chart = new Chart(canvas, {
        type: "line",
        data: { labels, datasets: datasets.map((dataset) => ({
            ...dataset,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 5,
            tension: 0.25,
            spanGaps: false,
        })) },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { intersect: false, mode: "index" },
            scales: {
                x: {
                    ticks: { maxTicksLimit: 12, maxRotation: 0 },
                    title: { display: true, text: "Date / time (Europe/Lisbon)" },
                },
                y: {
                    title: { display: true, text: yTitle },
                    ...yOptions,
                },
            },
        },
    });
    chartInstances.push(chart);
}

function renderStatistics(summary) {
    const tbody = document.getElementById("period-statistics");
    tbody.replaceChildren();

    [
        ["Swell period", summary.swell_wave_period],
        ["Swell peak period", summary.swell_wave_peak_period],
    ].forEach(([label, stats]) => {
        const row = document.createElement("tr");
        addCell(row, label);
        addCell(row, String(stats.valid_count));
        addCell(row, formatNumber(stats.min));
        addCell(row, formatNumber(stats.max));
        addCell(row, formatNumber(stats.mean));
        thresholds.forEach((threshold) => {
            addCell(row, formatThreshold(stats, threshold));
        });
        tbody.appendChild(row);
    });

    const difference = summary.paired_difference;
    document.getElementById("paired-statistics").textContent =
        `Paired difference (peak minus regular): ${difference.valid_count} pairs; ` +
        `min ${formatNumber(difference.min)} s, max ${formatNumber(difference.max)} s, ` +
        `mean ${formatNumber(difference.mean)} s.`;
}

function renderDailySummary(days) {
    const tbody = document.getElementById("daily-summary");
    tbody.replaceChildren();

    days.forEach((day) => {
        const row = document.createElement("tr");
        addCell(row, day.date);
        addCell(row, String(day.record_count));
        addCell(row, formatRangeStats(day.swell_wave_height));
        addCell(row, formatRangeStats(day.swell_wave_period));
        addCell(row, formatRangeStats(day.swell_wave_peak_period));
        addCell(row, formatNumber(day.paired_difference.mean));
        thresholds.forEach((threshold) => {
            const regular = day.swell_wave_period.thresholds[threshold].count;
            const peak = day.swell_wave_peak_period.thresholds[threshold].count;
            addCell(row, `${regular} / ${peak}`);
        });
        tbody.appendChild(row);
    });
}

function renderCharts(hourly) {
    if (!window.Chart) {
        throw new Error("Chart.js could not be loaded.");
    }
    clearCharts();
    const labels = hourly.map((record) => record.time);
    createLineChart("period-chart", labels, [
        {
            label: "Swell period",
            data: hourly.map((record) => record.swell_wave_period),
            borderColor: "#0891b2",
            backgroundColor: "#0891b220",
        },
        {
            label: "Swell peak period",
            data: hourly.map((record) => record.swell_wave_peak_period),
            borderColor: "#7c3aed",
            backgroundColor: "#7c3aed20",
        },
    ], "Period (s)");
    createLineChart("height-chart", labels, [{
        label: "Swell height",
        data: hourly.map((record) => record.swell_wave_height),
        borderColor: "#2563eb",
        backgroundColor: "#2563eb20",
    }], "Height (m)", { beginAtZero: true });
    createLineChart("direction-chart", labels, [{
        label: "Swell direction",
        data: hourly.map((record) => record.swell_wave_direction),
        borderColor: "#d97706",
        backgroundColor: "#d9770620",
    }], "Direction (degrees)", { min: 0, max: 360 });
}

function renderResults(data) {
    renderStatistics(data.summary);
    renderDailySummary(data.daily);
    document.getElementById("result-source").textContent =
        `${data.source.label} Location: ${data.location.name} ` +
        `(${data.location.latitude}, ${data.location.longitude}).`;
    document.getElementById("available-window").textContent =
        `Returned forecast window: ${data.available_forecast_window.start} ` +
        `through ${data.available_forecast_window.end}.`;
    resultsSection.hidden = false;
    renderCharts(data.hourly);
}

analysisForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorMessage.hidden = true;
    resultsSection.hidden = true;
    clearCharts();
    statusMessage.textContent = "Loading forecast and calculating analysis…";
    analyzeButton.disabled = true;

    const query = new URLSearchParams(new FormData(analysisForm));
    try {
        const response = await fetch(`${analysisForm.dataset.apiUrl}?${query}`, {
            headers: { Accept: "application/json" },
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error?.message || "Analysis request failed.");
        }
        renderResults(data);
        statusMessage.textContent = "Analysis complete.";
    } catch (error) {
        errorMessage.textContent = error.message || "Unable to run the analysis.";
        errorMessage.hidden = false;
        statusMessage.textContent = "";
    } finally {
        analyzeButton.disabled = false;
    }
});
