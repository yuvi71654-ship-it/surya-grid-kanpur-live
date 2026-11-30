let energyChartInstance = null;
let telemetryChartInstance = null;

export function renderEnergyTrendChart(dailySeries) {
  const canvas = document.getElementById("energyTrendChart");
  if (!canvas || typeof window.Chart === "undefined") {
    return;
  }

  const labels = (dailySeries || []).map((d) => d.reading_date);
  const values = (dailySeries || []).map((d) => d.total_kwh);

  if (energyChartInstance) {
    energyChartInstance.data.labels = labels;
    energyChartInstance.data.datasets[0].data = values;
    energyChartInstance.update();
    return;
  }

  energyChartInstance = new window.Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Daily Generation (kWh)",
          data: values,
          backgroundColor: "rgba(245, 158, 11, 0.72)",
          borderColor: "#f59e0b",
          borderWidth: 1,
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: "#cbd5e1" } },
      },
      scales: {
        x: {
          ticks: { color: "#94a3b8" },
          grid: { color: "rgba(148, 163, 184, 0.1)" },
        },
        y: {
          beginAtZero: true,
          ticks: { color: "#94a3b8" },
          grid: { color: "rgba(148, 163, 184, 0.1)" },
        },
      },
    },
  });
}

export function renderTelemetryChart(inverters) {
  const canvas = document.getElementById("telemetryChart");
  if (!canvas || typeof window.Chart === "undefined") {
    return;
  }

  const primary = (inverters && inverters[0] && inverters[0].telemetry) || {};
  const labels = ["AC Output (W)", "PV1 DC (W)", "PV2 DC (W)", "Feed-in (W)", "Battery (W)"];
  const values = [
    Number(primary.acpower || 0),
    Number(primary.powerdc1 || 0),
    Number(primary.powerdc2 || 0),
    Number(primary.feedinpower || 0),
    Number(primary.batPower || 0),
  ];

  if (telemetryChartInstance) {
    telemetryChartInstance.data.datasets[0].data = values;
    telemetryChartInstance.update();
    return;
  }

  telemetryChartInstance = new window.Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Instantaneous Inverter Power (W)",
          data: values,
          backgroundColor: [
            "rgba(16, 185, 129, 0.75)",
            "rgba(245, 158, 11, 0.75)",
            "rgba(251, 191, 36, 0.75)",
            "rgba(6, 182, 212, 0.75)",
            "rgba(139, 92, 246, 0.75)",
          ],
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: "#cbd5e1" } },
      },
      scales: {
        x: {
          ticks: { color: "#94a3b8" },
          grid: { color: "rgba(148, 163, 184, 0.1)" },
        },
        y: {
          ticks: { color: "#94a3b8" },
          grid: { color: "rgba(148, 163, 184, 0.1)" },
        },
      },
    },
  });
}
