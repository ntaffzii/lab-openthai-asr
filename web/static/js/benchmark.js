// Draws the benchmark charts from the JSON embedded in the page; colours come from the CSS variables of the theme.
(() => {
  const data = JSON.parse(document.getElementById('chart-data').textContent);
  const charts = [];
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function draw() {
    charts.splice(0).forEach((c) => c.destroy());
    const text = css('--foreground'), grid = css('--border');
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = text;
    for (const spec of data) {
      const el = document.getElementById(spec.id);
      if (!el) continue;
      charts.push(new Chart(el, {
        type: spec.type || 'bar',
        data: {
          labels: spec.labels,
          datasets: spec.series.map((s) => ({
            label: s.label, data: s.values, backgroundColor: css(s.color), borderColor: css(s.color), borderWidth: 2, borderRadius: 3,
          })),
        },
        options: {
          responsive: true, maintainAspectRatio: false, animation: false,
          plugins: { legend: { labels: { boxWidth: 12, boxHeight: 12 } } },
          scales: {
            x: { grid: { display: false }, ticks: { color: text } },
            y: { beginAtZero: true, grid: { color: grid }, ticks: { color: text }, title: { display: true, text: spec.unit, color: text } },
          },
        },
      }));
    }
  }

  document.fonts.ready.then(draw);
  addEventListener('themechange', draw);
})();
