const data = window.RENT_DATA;
const euro = (value) => "€" + Math.round(value).toLocaleString("en-IE");
const pct = (value) => (value * 100).toFixed(1) + "%";
const yoy = (value) => (value > 0 ? "+" : "") + Number(value).toFixed(1) + "%";

const state = {
  county: "Dublin",
  rank: "rent",
};

function quartersFrom(rows, key) {
  return [...new Set(rows.map((row) => row[key]))].sort();
}

function lineChart(svg, series, options = {}) {
  const width = 720;
  const height = Number(svg.viewBox.baseVal.height) || 280;
  const pad = { l: 68, r: 16, t: 16, b: 36 };
  const labels = options.labels;
  const values = series.flatMap((item) => item.values.filter((value) => value != null));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const x = (index) => pad.l + (index * (width - pad.l - pad.r)) / Math.max(labels.length - 1, 1);
  const y = (value) => pad.t + ((max - value) * (height - pad.t - pad.b)) / span;
  const ticks = [min, min + span / 2, max];
  const parts = [];
  ticks.forEach((tick) => {
    const yy = y(tick);
    parts.push(`<line x1="${pad.l}" x2="${width - pad.r}" y1="${yy}" y2="${yy}" stroke="#e6dccb" />`);
    parts.push(`<text x="${pad.l - 8}" y="${yy + 4}" text-anchor="end" font-size="11" fill="#5d675f">${options.format(tick)}</text>`);
  });
  labels.forEach((label, index) => {
    const step = Math.ceil(labels.length / 6);
    const last = labels.length - 1;
    if (index !== last && (index % step !== 0 || last - index < step)) return;
    parts.push(`<text x="${x(index)}" y="${height - 10}" text-anchor="middle" font-size="11" fill="#5d675f">${label}</text>`);
  });
  series.forEach((item) => {
    const points = item.values
      .map((value, index) => (value == null ? null : `${x(index)},${y(value)}`))
      .filter(Boolean)
      .join(" ");
    parts.push(`<polyline fill="none" stroke="${item.color}" stroke-width="2.5" points="${points}" />`);
  });
  svg.innerHTML = parts.join("");
}

function barChart(svg, rows) {
  const width = 720;
  const height = 260;
  const pad = { l: 48, r: 12, t: 12, b: 36 };
  const max = Math.max(...rows.map((row) => row.value));
  const gap = 4;
  const barW = (width - pad.l - pad.r) / rows.length - gap;
  const parts = [];
  [0, max / 2, max].forEach((tick) => {
    const yy = pad.t + ((max - tick) * (height - pad.t - pad.b)) / max;
    parts.push(`<line x1="${pad.l}" x2="${width - pad.r}" y1="${yy}" y2="${yy}" stroke="#e6dccb" />`);
    parts.push(`<text x="${pad.l - 8}" y="${yy + 4}" text-anchor="end" font-size="11" fill="#5d675f">${Math.round(tick).toLocaleString("en-IE")}</text>`);
  });
  rows.forEach((row, index) => {
    const h = ((height - pad.t - pad.b) * row.value) / max;
    const x = pad.l + index * (barW + gap);
    const y = height - pad.b - h;
    parts.push(`<rect x="${x}" y="${y}" width="${Math.max(barW, 2)}" height="${h}" fill="#3f6b4a" />`);
    if (index % 4 === 0 || index === rows.length - 1) {
      parts.push(`<text x="${x + barW / 2}" y="${height - 12}" text-anchor="middle" font-size="10" fill="#5d675f">${row.label}</text>`);
    }
  });
  svg.innerHTML = parts.join("");
}

function renderKpis() {
  const s = data.summary;
  const items = [
    ["New tenancy rent", euro(s.nationalNewRent), yoy(s.nationalNewYoy) + " on the year"],
    ["Existing tenancy rent", euro(s.nationalExistingRent), yoy(s.nationalExistingYoy) + " on the year"],
    ["New rent share of pay", pct(s.nationalNewShare), "of average monthly earnings"],
    ["Homes completed, Q3", s.completions.toLocaleString("en-IE"), "Dublin " + Math.round(s.dublinCompletionShare * 100) + "% of the total"],
  ];
  document.getElementById("kpis").innerHTML = items
    .map(([label, value, note]) => `<article class="kpi"><span>${label}</span><strong>${value}</strong><em>${note}</em></article>`)
    .join("");
}

function rankedCounties() {
  const rows = [...data.countyLatest];
  if (state.rank === "yoy") rows.sort((a, b) => b.new_yoy_pct - a.new_yoy_pct);
  else if (state.rank === "share") rows.sort((a, b) => b.new_rent_share - a.new_rent_share);
  else rows.sort((a, b) => b.new_rent_eur - a.new_rent_eur);
  return rows;
}

function rankValue(row) {
  if (state.rank === "yoy") return yoy(row.new_yoy_pct);
  if (state.rank === "share") return pct(row.new_rent_share);
  return euro(row.new_rent_eur);
}

function rankWidth(row, rows) {
  const values = rows.map((item) => (state.rank === "yoy" ? item.new_yoy_pct : state.rank === "share" ? item.new_rent_share : item.new_rent_eur));
  const max = Math.max(...values);
  const current = state.rank === "yoy" ? row.new_yoy_pct : state.rank === "share" ? row.new_rent_share : row.new_rent_eur;
  return Math.max(6, (current / max) * 100);
}

function renderCounty() {
  const rows = rankedCounties();
  const selected = data.countyLatest.find((row) => row.county === state.county);
  document.getElementById("countyBars").innerHTML = rows
    .map((row) => `<button class="bar" type="button" data-county="${row.county}" aria-pressed="${row.county === state.county}">
      <span>${row.county}</span>
      <span class="track"><i style="width:${rankWidth(row, rows)}%"></i></span>
      <b>${rankValue(row)}</b>
    </button>`)
    .join("");
  document.getElementById("countyDetail").innerHTML = `
    <h3>${selected.county}</h3>
    <dl>
      <div><dt>New rent</dt><dd>${euro(selected.new_rent_eur)}</dd></div>
      <div><dt>Yearly change</dt><dd>${yoy(selected.new_yoy_pct)}</dd></div>
      <div><dt>Existing rent</dt><dd>${euro(selected.existing_rent_eur)}</dd></div>
      <div><dt>Gap, new minus existing</dt><dd>${euro(selected.new_existing_gap_eur)}</dd></div>
      <div><dt>New rent share of pay</dt><dd>${pct(selected.new_rent_share)}</dd></div>
      <div><dt>Existing rent share of pay</dt><dd>${pct(selected.existing_rent_share)}</dd></div>
    </dl>
    <p>The pay figure is the national average for 2026 Q2, ${euro(selected.monthly_earnings_eur)} a month. It is the same benchmark in every county.</p>
  `;
  document.getElementById("countySelect").value = state.county;
  document.querySelectorAll("#countyTable tr").forEach((row) => {
    row.setAttribute("aria-selected", row.dataset.county === state.county ? "true" : "false");
  });
  renderCountyTrend();
}

function renderCountyTrend() {
  const rows = data.countySeries.filter((row) => row.county === state.county && row.quarter >= "2022Q2");
  const labels = quartersFrom(rows, "quarter");
  const pick = (type) => labels.map((quarter) => {
    const found = rows.find((row) => row.quarter === quarter && row.tenancy_type === type);
    return found ? found.standardised_rent_eur : null;
  });
  document.getElementById("trendTitle").textContent = state.county + " new and existing rents";
  lineChart(document.getElementById("countyChart"), [
    { color: "#9c3f2d", values: pick("new") },
    { color: "#1f4e5f", values: pick("existing") },
  ], { labels, format: (value) => "€" + Math.round(value) });
}

function renderNational() {
  const rows = data.national.filter((row) => row.quarter >= "2022Q2");
  const labels = quartersFrom(rows, "quarter");
  const pick = (type) => labels.map((quarter) => rows.find((row) => row.quarter === quarter && row.tenancy_type === type).standardised_rent_eur);
  lineChart(document.getElementById("nationalChart"), [
    { color: "#9c3f2d", values: pick("new") },
    { color: "#1f4e5f", values: pick("existing") },
  ], { labels, format: (value) => "€" + Math.round(value) });
}

function renderRegion() {
  const rows = data.region.filter((row) => row.tenancy_type === "new" && row.quarter >= "2019Q1");
  const labels = quartersFrom(rows, "quarter");
  const pick = (region) => labels.map((quarter) => rows.find((row) => row.quarter === quarter && row.region === region).standardised_rent_eur);
  lineChart(document.getElementById("regionChart"), [
    { color: "#9c3f2d", values: pick("Dublin") },
    { color: "#b86b2a", values: pick("GDA excluding Dublin") },
    { color: "#3f6b4a", values: pick("Outside GDA") },
  ], { labels, format: (value) => "€" + Math.round(value) });
}

function renderSupply() {
  const rows = data.completions.filter((row) => row.quarter >= "2019Q1");
  barChart(document.getElementById("supplyChart"), rows.map((row) => ({
    label: row.quarter.replace("20", ""),
    value: row.completions,
  })));
  const s = data.summary;
  const change = ((s.completions - s.completionsYoyBase) / s.completionsYoyBase) * 100;
  document.getElementById("supplyNote").textContent =
    `${s.completions.toLocaleString("en-IE")} homes were completed in 2026 Q3, ${change.toFixed(1)}% more than in 2025 Q3. The four Dublin authorities accounted for ${s.dublinCompletions.toLocaleString("en-IE")} of them.`;
}

function renderTable() {
  const rows = [...data.countyLatest].sort((a, b) => b.new_rent_eur - a.new_rent_eur);
  document.getElementById("countyTable").innerHTML = rows
    .map((row) => `<tr data-county="${row.county}">
      <td>${row.county}</td>
      <td>${euro(row.new_rent_eur)}</td>
      <td>${yoy(row.new_yoy_pct)}</td>
      <td>${euro(row.existing_rent_eur)}</td>
      <td>${pct(row.new_rent_share)}</td>
    </tr>`)
    .join("");
}

function fillSelect() {
  const select = document.getElementById("countySelect");
  select.innerHTML = [...data.countyLatest]
    .sort((a, b) => a.county.localeCompare(b.county))
    .map((row) => `<option value="${row.county}">${row.county}</option>`)
    .join("");
}

function setCounty(county) {
  state.county = county;
  renderCounty();
}

fillSelect();
renderKpis();
renderTable();
renderCounty();
renderNational();
renderRegion();
renderSupply();

document.getElementById("countySelect").addEventListener("change", (event) => setCounty(event.target.value));
document.getElementById("countyBars").addEventListener("click", (event) => {
  const button = event.target.closest("[data-county]");
  if (button) setCounty(button.dataset.county);
});
document.getElementById("countyTable").addEventListener("click", (event) => {
  const row = event.target.closest("[data-county]");
  if (row) setCounty(row.dataset.county);
});
document.querySelectorAll("[data-rank]").forEach((button) => {
  button.addEventListener("click", () => {
    state.rank = button.dataset.rank;
    document.querySelectorAll("[data-rank]").forEach((chip) => chip.setAttribute("aria-pressed", chip === button ? "true" : "false"));
    renderCounty();
  });
});
