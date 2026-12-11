// Dashboard charts (Chart.js). Colours come from palettes validated for both themes:
// priority is ordinal, so one hue from light (low) to strong (urgent).
(function () {
  "use strict";
  if (!window.Chart) return;

  var THEME = {
    light: {
      priority: ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"], // low → urgent
      series: "#257de0",
      text: "#52525b", // zinc-600
      grid: "rgba(24, 24, 27, 0.06)",
      surface: "#ffffff",
    },
    dark: {
      priority: ["#1757ac", "#2370cd", "#519ced", "#9dc8f7"],
      series: "#338ced",
      text: "#a1a1aa", // zinc-400
      grid: "rgba(255, 255, 255, 0.07)",
      surface: "#18181b",
    },
  };
  var charts = [];

  function data(id) {
    var node = document.getElementById(id);
    return node ? JSON.parse(node.textContent) : null;
  }

  function palette() {
    return THEME[document.documentElement.classList.contains("dark") ? "dark" : "light"];
  }

  function baseOptions(t) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 600, easing: "easeOutQuart" },
      font: { family: "Inter Variable, system-ui, sans-serif" },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          labels: { color: t.text, boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 2 },
        },
        tooltip: {
          backgroundColor: t.surface === "#ffffff" ? "#18181b" : "#f4f4f5",
          titleColor: t.surface === "#ffffff" ? "#fafafa" : "#18181b",
          bodyColor: t.surface === "#ffffff" ? "#e4e4e7" : "#27272a",
          padding: 10,
          cornerRadius: 8,
          boxPadding: 4,
        },
      },
    };
  }

  function workloadChart(t) {
    var d = data("workload-data");
    var canvas = document.getElementById("workload-chart");
    if (!d || !canvas || !d.labels.length) return;
    var options = baseOptions(t);
    options.indexAxis = "y";
    options.scales = {
      x: { stacked: true, beginAtZero: true, ticks: { color: t.text, precision: 0 }, grid: { color: t.grid }, border: { display: false } },
      y: { stacked: true, ticks: { color: t.text, autoSkip: false }, grid: { display: false }, border: { display: false } },
    };
    options.plugins.legend.position = "top";
    options.plugins.legend.align = "start";
    options.plugins.tooltip.callbacks = {
      footer: function (items) {
        var sum = items.reduce(function (acc, item) { return acc + item.parsed.x; }, 0);
        return "Total: " + sum;
      },
    };
    charts.push(new Chart(canvas, {
      type: "bar",
      data: {
        labels: d.labels,
        datasets: d.series.map(function (s, i) {
          return {
            label: s.label,
            data: s.data,
            backgroundColor: t.priority[i],
            borderColor: t.surface, // 2px surface gap between stacked segments
            borderWidth: { right: 2 },
            borderSkipped: false,
            // Round only the end of the whole bar (the last non-empty segment).
            borderRadius: function (ctx) {
              var datasets = ctx.chart.data.datasets;
              for (var j = datasets.length - 1; j > ctx.datasetIndex; j--) {
                if (datasets[j].data[ctx.dataIndex]) return 0;
              }
              return { topRight: 4, bottomRight: 4 };
            },
            barThickness: 16,
          };
        }),
      },
      options: options,
    }));
  }

  function trendChart(t) {
    var d = data("trend-data");
    var canvas = document.getElementById("trend-chart");
    if (!d || !canvas) return;
    var options = baseOptions(t);
    options.plugins.legend.display = false; // one series: the title names it
    options.scales = {
      x: { ticks: { color: t.text, maxRotation: 0, autoSkip: true, maxTicksLimit: 7 }, grid: { display: false }, border: { display: false } },
      y: { beginAtZero: true, ticks: { color: t.text, precision: 0 }, grid: { color: t.grid }, border: { display: false } },
    };
    charts.push(new Chart(canvas, {
      type: "bar",
      data: {
        labels: d.labels,
        datasets: [{ label: "Completed", data: d.data, backgroundColor: t.series, borderRadius: 4, maxBarThickness: 18 }],
      },
      options: options,
    }));
  }

  function render() {
    charts.forEach(function (chart) { chart.destroy(); });
    charts = [];
    var t = palette();
    workloadChart(t);
    trendChart(t);
  }

  document.addEventListener("DOMContentLoaded", render);
  document.addEventListener("themechange", render);
})();
