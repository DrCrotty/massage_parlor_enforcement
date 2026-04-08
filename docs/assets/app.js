const DATA_URL = "./data/map-data.json";
const INITIAL_MODE = "city";

const state = {
  data: null,
  mode: INITIAL_MODE,
  layerGroup: null,
};

const modeLabels = {
  city: "City",
  county: "County",
  zip: "ZIP Code",
};

const ordersCountEl = document.getElementById("orders-count");
const unitsCountEl = document.getElementById("units-count");
const largestUnitEl = document.getElementById("largest-unit");
const mapTitleEl = document.getElementById("map-title");
const legendEl = document.getElementById("legend");

const map = L.map("map", {
  zoomControl: true,
  minZoom: 4,
});

const defaultBounds = L.latLngBounds(
  L.latLng(24.5, -107.5),
  L.latLng(37.6, -88.5),
);

L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>',
  subdomains: "abcd",
  maxZoom: 19,
}).addTo(map);

map.fitBounds(defaultBounds);

function radiusScale(value, maxValue) {
  const minRadius = 8;
  const maxRadius = 34;
  if (maxValue <= 1) {
    return minRadius;
  }
  const t = Math.sqrt(value / maxValue);
  return minRadius + (maxRadius - minRadius) * t;
}

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderLegend(units) {
  const maxCount = Math.max(...units.map((unit) => unit.orderCount));
  const midCount = Math.max(1, Math.round(maxCount / 2));
  const samples = [1, midCount, maxCount]
    .filter((value, index, array) => array.indexOf(value) === index)
    .sort((a, b) => a - b);

  legendEl.innerHTML = samples
    .map((value) => {
      const radius = radiusScale(value, maxCount);
      return `
        <div class="legend-item">
          <div class="legend-symbol" style="width:${radius * 2}px;height:${radius * 2}px"></div>
          <div class="legend-label">${value}</div>
        </div>
      `;
    })
    .join("");
}

function formatPopup(unit) {
  const casesHtml = unit.cases
    .map((item) => {
      const title = item.name || item.company || item.complaintNumber;
      return `
        <article class="case-card">
          <p class="case-meta">${escapeHtml(item.date)} | ${escapeHtml(item.complaintNumber)}</p>
          <p class="case-title">${escapeHtml(title)}</p>
          ${item.company ? `<p class="case-company"><span class="case-label">Company:</span> ${escapeHtml(item.company)}</p>` : ""}
          ${item.locationSummary ? `<p class="case-location"><span class="case-label">Location:</span> ${escapeHtml(item.locationSummary)}</p>` : ""}
          ${item.licenseNumber ? `<p class="case-location"><span class="case-label">License:</span> ${escapeHtml(item.licenseNumber)}</p>` : ""}
          <p class="case-order"><span class="case-label">Order:</span> ${escapeHtml(item.order)}</p>
          <p class="case-basis"><span class="case-label">Basis:</span> ${escapeHtml(item.basisForOrder)}</p>
        </article>
      `;
    })
    .join("");

  return `
    <div class="popup">
      <h3 class="popup-title">${escapeHtml(unit.name)}</h3>
      <p class="popup-subtitle">${unit.orderCount} order${unit.orderCount === 1 ? "" : "s"} in this ${modeLabels[state.mode].toLowerCase()}</p>
      <div class="popup-cases">${casesHtml}</div>
    </div>
  `;
}

function updateStats(units) {
  const largest = units[0];
  ordersCountEl.textContent = state.data.summary.orders.toLocaleString();
  unitsCountEl.textContent = units.length.toLocaleString();
  largestUnitEl.textContent = largest ? `${largest.name} (${largest.orderCount})` : "-";
  mapTitleEl.textContent = `Orders by ${modeLabels[state.mode]}`;
}

function renderMode(mode) {
  state.mode = mode;
  const units = state.data.units[mode];
  const maxCount = Math.max(...units.map((unit) => unit.orderCount));

  if (state.layerGroup) {
    state.layerGroup.remove();
  }

  state.layerGroup = L.layerGroup(
    units.map((unit) => {
      const marker = L.circleMarker([unit.lat, unit.lon], {
        radius: radiusScale(unit.orderCount, maxCount),
        color: "#7a2618",
        weight: 2,
        fillColor: "#b84a35",
        fillOpacity: 0.38,
      });

      marker.bindTooltip(
        `<div class="symbol-tooltip">${escapeHtml(unit.name)}<br>${unit.orderCount} order${unit.orderCount === 1 ? "" : "s"}</div>`,
        { direction: "top", offset: [0, -4] }
      );
      marker.bindPopup(formatPopup(unit), {
        maxWidth: 460,
        autoPanPadding: [30, 30],
      });
      return marker;
    })
  ).addTo(map);

  const bounds = L.latLngBounds(units.map((unit) => [unit.lat, unit.lon]));
  if (bounds.isValid()) {
    map.fitBounds(bounds.pad(0.18));
  } else {
    map.fitBounds(defaultBounds);
  }

  updateStats(units);
  renderLegend(units);

  document.querySelectorAll(".toggle").forEach((button) => {
    const isActive = button.dataset.mode === mode;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-checked", isActive ? "true" : "false");
  });
}

async function init() {
  const response = await fetch(DATA_URL);
  state.data = await response.json();

  document.querySelectorAll(".toggle").forEach((button) => {
    button.addEventListener("click", () => renderMode(button.dataset.mode));
  });

  document.getElementById("reset-view").addEventListener("click", () => {
    renderMode(state.mode);
  });

  renderMode(INITIAL_MODE);
}

init().catch((error) => {
  console.error(error);
  mapTitleEl.textContent = "Unable to load map data";
});
