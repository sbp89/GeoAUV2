/* ============================================================================
   GeoAuV2 — Motor Interactivo Frontend de Prospección Aurífera
   Mapas satelitales sin nubes HD, visualización de focos de oro con isolíneas,
   buscador inteligente, radar de 4 pilares, corte transversal A–B, exportación
   directa a GPS (.GPX / .KML), magnetometría 3D y persistencia en la nube.
   ============================================================================ */

const AUTH_TOKEN_KEY = "geoauv2_auth_token";
const AUTH_USER_KEY = "geoauv2_auth_user";
const LAST_GPS_STORAGE_KEY = "geoauv2_last_device_gps";

const state = {
  catalog: null,
  analysis: null,
  magResult: null,
  lang: "es",
  labelsVisible: true,
  sampleCaptureMode: false,
  measureMode: false,
  measurePts: [],
  customTransect: null, // [[latA, lonA], [latB, lonB]]
  userSamples: [],
  magRotYaw: -0.68,
  magRotPitch: 0.58,
  isDragging3d: false,
  dragLastX: 0,
  dragLastY: 0,
  isPeekingBase: false,
  activeMethodTab: "sources",
  mobileView: "map",
  simpleMode: true,
  areaMode: "square",
  isDrawingPoly: false,
  polyDrawPts: [],
  customPolygonGeoJson: null,
  fieldSamples: [],
  authToken: null,
  currentUser: null,
  appInitialized: false,
  userOverrodeGoldType: false,
  userMovedLocation: false,
  mobilePendingPin: null,
  lastSelectedPlaceLabel: "",
  loadingTimer: null,
  nominatimTimer: null,
  ctxMenu: { lat: null, lon: null, featureLayer: null, featureCtx: null },
};

const I18N = {
  es: {
    subtitle: "Detector Satelital de Depósitos de Oro por Escala de Colores",
    district: "Zona:",
    run_btn: "Estudiar Zona",
    s1: "Zona & Sat", s2: "Índices", s3: "Stack IA", s4: "IA Mineral",
    s5: "Modelo Au", s6: "Geofísica", s7: "Focos Au", s8: "Validación", s9: "Informes",
  },
  en: {
    subtitle: "Satellite Gold Deposit Detector with Color Scale",
    district: "Zone:",
    run_btn: "Analyze Gold",
    s1: "Zone & Sat", s2: "Indices", s3: "AI Stack", s4: "Mineral AI",
    s5: "Au Model", s6: "Geophysics", s7: "Au Hotspots", s8: "Validation", s9: "Reports",
  },
};

/* Base de conocimiento local de municipios, ríos y distritos auríferos para autocompletado instantáneo */
const MINING_PLACES_DB = [
  { name: "Segovia, Antioquia", sub: "Distrito Vetas Orogénicas Au-Ag", lat: 7.0792, lon: -74.6988, model: "orogenico_vetas" },
  { name: "Remedios, Antioquia", sub: "Cinturón Aurífero Nordeste Antioqueño", lat: 7.0275, lon: -74.6936, model: "orogenico_vetas" },
  { name: "Zaragoza, Antioquia", sub: "Placeres Aluviales y Vetas — Bajo Cauca", lat: 7.4892, lon: -74.8685, model: "aluvial_placer" },
  { name: "El Bagre (Río Nechí), Antioquia", sub: "Cuenca Aluvial Aurífera Principal", lat: 7.6042, lon: -74.8085, model: "aluvial_placer" },
  { name: "Nechí, Antioquia", sub: "Terrazas y Llanura Aluvial Río Cauca-Nechí", lat: 8.0961, lon: -74.7739, model: "aluvial_placer" },
  { name: "Caucasia, Antioquia", sub: "Distrito Aluvial Bajo Cauca", lat: 7.9865, lon: -75.1935, model: "aluvial_placer" },
  { name: "Cáceres, Antioquia", sub: "Terrazas Aluviales Río Cauca", lat: 7.5808, lon: -75.3483, model: "aluvial_placer" },
  { name: "Tarazá, Antioquia", sub: "Contacto Cauca-Romeral y Aluviones", lat: 7.5836, lon: -75.4006, model: "aluvial_placer" },
  { name: "Amalfi, Antioquia", sub: "Batolito Antioqueño — Vetas Cuarzo-Au", lat: 6.9092, lon: -75.0772, model: "orogenico_vetas" },
  { name: "Anorí, Antioquia", sub: "Vetas y Aluviones Auríferos Nordeste", lat: 7.0744, lon: -75.1481, model: "orogenico_vetas" },
  { name: "Buriticá, Antioquia", sub: "Sistema Epitermal-Porfídico de Alta Ley", lat: 6.7196, lon: -75.9082, model: "epitermal_bs" },
  { name: "Frontino, Antioquia", sub: "Cordillera Occidental — Vetas Auríferas", lat: 6.7667, lon: -76.1333, model: "orogenico_vetas" },
  { name: "Santa Rosa del Sur, Bolívar", sub: "Serranía de San Lucas — Vetas de Alta Ley", lat: 7.9644, lon: -74.0544, model: "orogenico_vetas" },
  { name: "Simití, Bolívar", sub: "Serranía de San Lucas Oriental", lat: 7.9542, lon: -73.9472, model: "orogenico_vetas" },
  { name: "Montecristo, Bolívar", sub: "Distrito Aurífero San Lucas", lat: 8.2972, lon: -74.4733, model: "orogenico_vetas" },
  { name: "Barranco de Loba / Norosí, Bolívar", sub: "Norte Serranía de San Lucas", lat: 8.5950, lon: -74.1150, model: "orogenico_vetas" },
  { name: "Marmato, Caldas", sub: "Pórfido y Vetas Epitermales Cauca Medio", lat: 5.4748, lon: -75.5986, model: "epitermal_bs" },
  { name: "Supía / Riosucio, Caldas", sub: "Corredor Metalogénico Río Cauca", lat: 5.4480, lon: -75.6500, model: "epitermal_bs" },
  { name: "Manizales / Villamaría (Gallinazo), Caldas", sub: "Epitermal Polimetálico Au-Ag", lat: 5.0250, lon: -75.4250, model: "epitermal_as" },
  { name: "California, Santander", sub: "Distrito Epitermal Alta Sulfuración Au-Ag", lat: 7.3512, lon: -72.9365, model: "epitermal_as" },
  { name: "Vetas, Santander", sub: "Filones Hidrotermales Macizo de Santander", lat: 7.3119, lon: -72.8719, model: "epitermal_as" },
  { name: "Cajamarca (La Colosa), Tolima", sub: "Pórfido Aurífero Cordillera Central", lat: 4.4552, lon: -75.4795, model: "porfido_au_cu" },
  { name: "Líbano / Santa Isabel, Tolima", sub: "Vetas Polimetálicas Au-Ag Cordillera Central", lat: 4.9217, lon: -75.0633, model: "orogenico_vetas" },
  { name: "Ataco (Río Saldaña), Tolima", sub: "Placeres Aluviales Sur del Tolima", lat: 3.5919, lon: -75.3822, model: "aluvial_placer" },
  { name: "Condoto, Chocó", sub: "Placeres Aluviales Au-Pt San Juan", lat: 5.0939, lon: -76.6497, model: "aluvial_placer" },
  { name: "Istmina, Chocó", sub: "Cuenca Aluvial Río San Juan", lat: 5.1606, lon: -76.6839, model: "aluvial_placer" },
  { name: "Río Quito (Paimadó), Chocó", sub: "Llanura Aluvial Aurífera Activa", lat: 5.5185, lon: -76.7265, model: "aluvial_placer" },
  { name: "Tadó, Chocó", sub: "Terrazas Aluviales Alto San Juan", lat: 5.2661, lon: -76.5650, model: "aluvial_placer" },
  { name: "Nóvita, Chocó", sub: "Distrito Histórico Aluvial Río Tamaná", lat: 4.9553, lon: -76.6053, model: "aluvial_placer" },
  { name: "Quibdó, Chocó", sub: "Cuenca Media del Río Atrato", lat: 5.6947, lon: -76.6611, model: "aluvial_placer" },
  { name: "Barbacoas (Río Telembí), Nariño", sub: "Distrito Aluvial Pacífico Sur", lat: 1.6717, lon: -78.1397, model: "aluvial_placer" },
  { name: "Cumbitara / Los Andes Sotomayor, Nariño", sub: "Vetas Auríferas Cordillera Occidental", lat: 1.6520, lon: -77.5810, model: "orogenico_vetas" },
  { name: "Suárez / Buenos Aires, Cauca", sub: "Distrito Aurífero Alto Cauca", lat: 2.9539, lon: -76.6964, model: "orogenico_vetas" },
  { name: "Guapi / Timbiquí, Cauca", sub: "Placeres Aluviales Llanura Pacífica", lat: 2.7710, lon: -77.6650, model: "aluvial_placer" },
  { name: "Mocoa, Putumayo", sub: "Sistema Pórfido Cu-Mo-Au Andino", lat: 1.1980, lon: -76.6650, model: "porfido" },
  { name: "Quebradona (Jericó), Antioquia", sub: "Pórfido Cu-Au Mioceno", lat: 5.7910, lon: -75.7360, model: "porfido" },
  { name: "Gramalote (San Roque), Antioquia", sub: "Sistema Intrusivo Orogénico Au", lat: 6.4850, lon: -74.9120, model: "orogenico_vetas" },
  { name: "Potosí (Cerro Rico), Bolivia", sub: "Domo Hidrotermal Ag-Sn-Au", lat: -19.6186, lon: -65.7497, model: "epitermal_as" },
  { name: "Yanacocha (Cajamarca), Perú", sub: "Epitermal Alta Sulfuración Au", lat: -6.9760, lon: -78.5160, model: "epitermal_as" },
  { name: "Madre de Dios (Inambari), Perú", sub: "Megaprovincia Aluvial Amazónica Au", lat: -12.8650, lon: -70.3650, model: "aluvial_placer" },
  { name: "Sabana de Bogotá (Control Negativo)", sub: "Cuenca Lacustre Estéril Q4", lat: 4.7110, lon: -74.0721, model: "epitermal_as" },
];

const LEGEND_CONFIGS = {
  paleo_subsurface: {
    title: "🌋 Paleocanales, Subsuelo y Oro (5 Sensores)",
    gradient: "linear-gradient(90deg, #3b0f70 0%, #7e2482 28%, #ec48b9 48%, #f57d15 70%, #fac228 86%, #fcfdbf 100%)",
    ticks: ["Fondo", "Terrazas", "Río JRC", "Paleocanal", "Núcleo Oro"],
  },
  gold_hotspots: {
    title: "🔥 Escala de Depósitos de Oro",
    gradient: "linear-gradient(90deg, rgba(16,185,129,0.08) 0%, #10b981 26%, #eab308 54%, #f97316 74%, #ef4444 88%, #fde047 100%)",
    ticks: ["Sin Evid.", "Baja 36%", "Media 55%", "Alta 68%", "Muy Alta >80%"],
  },
  prospectivity_thermal: {
    title: "🌈 Geofísica Térmica Aurífera",
    gradient: "linear-gradient(90deg, #0c2c6b 0%, #06b6d4 28%, #22c55e 52%, #facc15 76%, #ef4444 92%, #ffffff 100%)",
    ticks: ["Bajo (<26%)", "Moderado", "Alto 70%", "Pico >85%"],
  },
  prospectivity: {
    title: "🔮 Magma Aurífero de Alto Contraste",
    gradient: "linear-gradient(90deg, #2d113a 0%, #8e245c 34%, #e14b32 62%, #f9a822 84%, #fffccc 100%)",
    ticks: ["Fondo", "Anomalía", "Prioridad P2", "Prioridad P1"],
  },
  gold_classic: {
    title: "✨ Brillo Dorado de Vetas",
    gradient: "linear-gradient(90deg, rgba(180,95,12,0.12) 0%, #d97706 42%, #f59e0b 72%, #fef08a 100%)",
    ticks: ["Roca Caja", "Traza", "Filón", "Clavo Au"],
  },
  alluvial_placer: {
    title: "🌊 Placeres Aluviales, Gravas y Pozas",
    gradient: "linear-gradient(90deg, rgba(215,140,18,0.15) 0%, #eab308 48%, #fde047 74%, #0ed7ff 100%)",
    ticks: ["Llanura", "Terraza Q-al", "Barra Grava", "Poza Lavado"],
  },
  favorability: {
    title: "⚡ Favorabilidad Espectral Mineral",
    gradient: "linear-gradient(90deg, #2659c2 0%, #24c28e 35%, #d6db33 65%, #f5731a 85%, #a80d1e 100%)",
    ticks: ["Baja", "Media", "Alta", "Muy Alta"],
  },
  ml_clusters: {
    title: "🧠 Dominios de Alteración Clasificados (IA)",
    gradient: "linear-gradient(90deg, #5d6d7e 0%, #2ecc71 28%, #d35400 55%, #f39c12 78%, #e74c3c 100%)",
    ticks: ["Roca", "Propilítica", "Gossan", "Fílica/Argíl."],
  },
  ndvi: {
    title: "🌱 Vigor de Cobertura Vegetal (NDVI)",
    gradient: "linear-gradient(90deg, #8b5a2b 0%, #ccb86b 35%, #6bbf47 70%, #146624 100%)",
    ticks: ["Suelo/Roca", "Rastrojo", "Bosque", "Dosel Denso"],
  },
  subcanopy_corridors: {
    title: "🌲 Corredores Estructurales bajo Bosque",
    gradient: "linear-gradient(90deg, rgba(6,182,212,0.12) 0%, #06b6d4 55%, #38bdf8 100%)",
    ticks: ["Bosque Sano", "Fractura SGC", "Corredor bajo Dosel"],
  },
};

let map;
let baseLayersMap = {};
let activeBaseKey = "google_sat";
let cartoLabelsLayer = null;
let townLabelsGroup = null;
let roiLayer = null;
let centerCrosshair = null;
let deviceGpsMarker = null;
let rasterOverlay = null;
let targetsLayerGroup;
let fallasLayerGroup;
let depositosLayerGroup;
let anmLayerGroup;
let runapLayerGroup;
let customPolyLayer = null;
let polyDrawLayerGroup;
let fieldSamplesLayerGroup;
let samplesLayerGroup;
let magLayerGroup;
let measureLayerGroup;
let rubberBandLine = null;

const MOBILE_BREAKPOINT = 960;
let wasMobileViewport = typeof window !== "undefined" ? window.innerWidth <= MOBILE_BREAKPOINT : false;
let mobileResizeTimer = null;

function isMobileViewport() {
  return window.innerWidth <= MOBILE_BREAKPOINT;
}

function setLegendCollapsed(collapsed) {
  const legBody = document.getElementById("legendBody");
  const legBtn = document.getElementById("btnToggleLegend");
  if (!legBody || !legBtn) return;
  legBody.classList.toggle("hidden", collapsed);
  legBtn.textContent = collapsed ? "+" : "–";
}

function updateMobileVerdictPillVisibility() {
  const pill = document.getElementById("mobileVerdictPill");
  if (!pill) return;
  const shouldShow =
    isMobileViewport() &&
    Boolean(state.analysis) &&
    state.mobileView !== "right" &&
    !state.mobilePendingPin;
  pill.classList.toggle("hidden", !shouldShow);
}

function showMobilePinAnalyzeBar(lat, lng, subText = "") {
  const bar = document.getElementById("mobilePinAnalyzeBar");
  if (!bar || !isMobileViewport()) return;
  state.mobilePendingPin = { lat: Number(lat), lng: Number(lng) };
  const coordsEl = document.getElementById("mpabCoords");
  const subEl = document.getElementById("mpabSub");
  if (coordsEl) coordsEl.textContent = `📍 ${Number(lat).toFixed(5)}, ${Number(lng).toFixed(5)}`;
  if (subEl) subEl.textContent = subText || "Toque Analizar para evaluar este sector";
  bar.classList.remove("hidden");
  updateMobileVerdictPillVisibility();
}

function hideMobilePinAnalyzeBar() {
  state.mobilePendingPin = null;
  document.getElementById("mobilePinAnalyzeBar")?.classList.add("hidden");
  updateMobileVerdictPillVisibility();
}

function syncMobileBackdrop() {
  const backdrop = document.getElementById("mobileSheetBackdrop");
  if (!backdrop) return;
  const sheetOpen = state.mobileView === "left" || state.mobileView === "right";
  const showBackdrop = isMobileViewport() && sheetOpen;
  backdrop.classList.toggle("hidden", !showBackdrop);
  backdrop.setAttribute("aria-hidden", showBackdrop ? "false" : "true");
}

function syncSimpleHoverPlaceholder(forceReset = false) {
  const shBadge = document.getElementById("simpleHoverBadge");
  const shMsg = document.getElementById("simpleHoverMsg");
  const shCoords = document.getElementById("simpleHoverCoords");
  if (!shBadge || !shMsg || !shCoords) return;
  if (forceReset) shCoords.textContent = "--";
  if (shCoords.textContent !== "--") return;
  shBadge.className = "verdict-pill neutral";
  if (isMobileViewport()) {
    shBadge.textContent = state.analysis ? "👆 Toque la zona" : "Visor táctil listo";
    shMsg.textContent = state.analysis
      ? "Toque un punto dentro del recuadro para medir oro, paleocanal, HAND y elevación."
      : "Estudie una zona y toque el mapa para medir presencia de oro y elevación.";
  } else {
    shBadge.textContent = "Mueva el cursor sobre la zona";
    shMsg.textContent = "Pase el puntero dentro del área estudiada para medir presencia de oro y elevación exacta.";
  }
}

function resetMobileSheetTransforms() {
  ["simpleSidebar", "leftSidePanel", "execDrawer"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.style.transform = "";
    el.style.transition = "";
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  document.body.classList.toggle("simple-mode", state.simpleMode);
  initMap();
  bindUIEvents();
  bindAuthAndUserEvents();
  wasMobileViewport = isMobileViewport();
  if (wasMobileViewport) {
    setLegendCollapsed(true);
  }
  syncSimpleHoverPlaceholder();
  updateMobileVerdictPillVisibility();
  await checkAuthAndBoot();
});

function saveLastDeviceGps(lat, lon) {
  try {
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    localStorage.setItem(LAST_GPS_STORAGE_KEY, JSON.stringify({ lat, lon, ts: Date.now() }));
  } catch (_) {
    /* silencioso */
  }
}

function loadLastDeviceGps(maxAgeMs = 86400000) {
  try {
    const raw = localStorage.getItem(LAST_GPS_STORAGE_KEY);
    if (!raw) return null;
    const obj = JSON.parse(raw);
    if (
      obj &&
      Number.isFinite(Number(obj.lat)) &&
      Number.isFinite(Number(obj.lon)) &&
      Date.now() - Number(obj.ts || 0) <= maxAgeMs
    ) {
      return { lat: Number(obj.lat), lon: Number(obj.lon) };
    }
  } catch (_) {
    /* silencioso */
  }
  return null;
}

const _gpsBootTracker = {
  promise: null,
  resolvedPos: null,
  lateCallback: null,
  lateApplied: false,
};

function beginDeviceGpsCapture(onLateFix = null) {
  if (onLateFix) _gpsBootTracker.lateCallback = onLateFix;
  if (_gpsBootTracker.resolvedPos) return Promise.resolve(_gpsBootTracker.resolvedPos);
  if (_gpsBootTracker.promise) return _gpsBootTracker.promise;
  if (!navigator.geolocation) return Promise.resolve(null);

  _gpsBootTracker.promise = new Promise((resolve) => {
    let settled = false;
    const finish = (pos) => {
      if (pos) {
        saveLastDeviceGps(pos.lat, pos.lon);
        _gpsBootTracker.resolvedPos = pos;
        if (_gpsBootTracker.lateCallback && !_gpsBootTracker.lateApplied && !state.userMovedLocation) {
          _gpsBootTracker.lateApplied = true;
          try {
            _gpsBootTracker.lateCallback(pos);
          } catch (_) {
            /* silencioso */
          }
        }
      }
      if (settled) return;
      settled = true;
      resolve(pos || null);
    };

    const tryHighAccuracy = () => {
      try {
        navigator.geolocation.getCurrentPosition(
          (p) => finish({ lat: Number(p.coords.latitude.toFixed(6)), lon: Number(p.coords.longitude.toFixed(6)) }),
          () => finish(null),
          { enableHighAccuracy: true, timeout: 12000, maximumAge: 300000 }
        );
      } catch (_) {
        finish(null);
      }
    };

    try {
      navigator.geolocation.getCurrentPosition(
        (p) => finish({ lat: Number(p.coords.latitude.toFixed(6)), lon: Number(p.coords.longitude.toFixed(6)) }),
        (err) => {
          // Si no fue denegado explícitamente (code !== 1), reintentar con alta precisión GPS
          if (err && err.code !== 1) tryHighAccuracy();
          else finish(null);
        },
        { enableHighAccuracy: false, timeout: 7000, maximumAge: 180000 }
      );
    } catch (_) {
      finish(null);
    }
  });
  return _gpsBootTracker.promise;
}

async function fetchApproxIpLocation(timeoutMs = 1800) {
  try {
    const ac = new AbortController();
    const tm = setTimeout(() => ac.abort(), timeoutMs);
    const r = await fetch("/api/client-location", { signal: ac.signal });
    clearTimeout(tm);
    if (!r.ok) return null;
    const d = await r.json();
    if (d && d.found && Number.isFinite(Number(d.lat)) && Number.isFinite(Number(d.lon))) {
      return { lat: Number(d.lat), lon: Number(d.lon), city: d.city || "" };
    }
  } catch (_) {
    /* silencioso */
  }
  return null;
}

function markDeviceGpsOnMap(lat, lon) {
  if (!map || !Number.isFinite(lat) || !Number.isFinite(lon)) return;
  if (deviceGpsMarker) map.removeLayer(deviceGpsMarker);
  const icon = L.divIcon({
    className: "",
    html: '<div class="device-gps-dot-wrap"><span class="device-gps-pulse"></span><span class="device-gps-dot"></span></div>',
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
  deviceGpsMarker = L.marker([lat, lon], { icon, zIndexOffset: 900, interactive: false })
    .bindTooltip("📍 Tu ubicación GPS del dispositivo")
    .addTo(map);
}

function _applyBootCoordinatesToUi(lat, lon, labelText, markGps = true) {
  document.getElementById("inpLat").value = lat.toFixed(5);
  document.getElementById("inpLon").value = lon.toFixed(5);
  document.getElementById("inpDepositModel").value = "auto_dual";
  document.getElementById("inpDepositModelQuick").value = "auto_dual";
  updateDepositDescription();
  const hint = document.getElementById("simpleCoordsHint");
  if (hint) {
    hint.textContent = `${labelText}: ${lat.toFixed(4)}, ${lon.toFixed(4)} (clic en mapa para mover)`;
  }
  const mLbl = document.getElementById("mobileSearchLabel");
  if (mLbl) {
    mLbl.textContent = `📍 ${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    mLbl.classList.add("has-value");
  }
  map.setView([lat, lon], 14);
  if (markGps) markDeviceGpsOnMap(lat, lon);
  updateDmsTelemetry();
}

async function startGeoAuWorkspace() {
  if (state.appInitialized) {
    map.invalidateSize();
    return;
  }
  state.appInitialized = true;

  const waitForInitialGps = Promise.race([
    beginDeviceGpsCapture((latePos) => {
      if (!latePos || state.userMovedLocation) return;
      _applyBootCoordinatesToUi(latePos.lat, latePos.lon, "GPS del dispositivo", true);
      syncSimpleSelectorsFromTechnical();
      showToast("📍 GPS del dispositivo conectado: actualizando análisis a su ubicación actual...");
      runPipeline("Mi Ubicación GPS");
    }),
    new Promise((res) => setTimeout(() => res(null), 8500)),
  ]);

  const [, , livePos] = await Promise.all([
    checkHealth(),
    loadCatalog(),
    waitForInitialGps,
  ]);

  let bootLabel = null;
  if (livePos) {
    _gpsBootTracker.lateApplied = true;
    _applyBootCoordinatesToUi(livePos.lat, livePos.lon, "GPS del dispositivo", true);
    bootLabel = "Mi Ubicación GPS";
  } else {
    const cachedGps = loadLastDeviceGps();
    if (cachedGps) {
      _applyBootCoordinatesToUi(cachedGps.lat, cachedGps.lon, "GPS reciente", true);
      bootLabel = "Mi Ubicación GPS";
    } else {
      const ipLoc = await fetchApproxIpLocation(1800);
      if (ipLoc) {
        _applyBootCoordinatesToUi(ipLoc.lat, ipLoc.lon, ipLoc.city ? `Ubicación (${ipLoc.city})` : "Ubicación aproximada", false);
        bootLabel = ipLoc.city ? `Ubicación (${ipLoc.city})` : "Ubicación Aproximada";
      } else {
        showToast("Active el permiso de ubicación en su navegador o toque 📍 Mi GPS para estudiar su ubicación exacta.");
      }
    }
  }

  document.getElementById("inpDepositModel").value = "auto_dual";
  document.getElementById("inpDepositModelQuick").value = "auto_dual";
  updateDepositDescription();
  updateDmsTelemetry();
  syncSimpleSelectorsFromTechnical();
  await runPipeline(bootLabel);
  await runMagnetometry(true);
  setTimeout(() => map.invalidateSize(), 120);
}

/* ============================================================================
   1. Inicialización de Mapas Satelitales Libres de Nubes HD y Etiquetas
   ============================================================================ */
function initMap() {
  const googleSat = L.tileLayer("https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", {
    maxZoom: 20,
    maxNativeZoom: 20,
    attribution: "Imágenes Satelitales Sin Nubes HD &copy; Google Earth",
  });

  const googleHybrid = L.tileLayer("https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", {
    maxZoom: 20,
    maxNativeZoom: 20,
    attribution: "Híbrido Satélite + Vías &copy; Google",
  });

  const s2Cloudless2024 = L.tileLayer(
    "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
    {
      maxZoom: 20,
      maxNativeZoom: 15,
      attribution: "Sentinel-2 Cloudless 2024 &copy; EOX / Copernicus ESA",
    }
  );

  const esriSat = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 20, maxNativeZoom: 19, attribution: "World Imagery &copy; Esri" }
  );

  const openTopo = L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    maxNativeZoom: 17,
    attribution: "Curvas de Nivel SRTM &copy; OpenTopoMap",
  });

  const darkGeo = L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png", {
    maxZoom: 20,
    attribution: "&copy; CARTO Dark",
  });

  baseLayersMap = {
    google_sat: googleSat,
    google_hybrid: googleHybrid,
    s2_cloudless: s2Cloudless2024,
    esri_sat: esriSat,
    topo: openTopo,
    dark_geo: darkGeo,
  };

  const initGps = loadLastDeviceGps();
  map = L.map("map", {
    center: initGps ? [initGps.lat, initGps.lon] : [7.0792, -74.6988],
    zoom: 13,
    maxZoom: 20,
    layers: [googleSat],
    zoomControl: true,
  });

  // Panel superior dedicado para etiquetas cartográficas nítidas sobre cualquier capa ráster
  map.createPane("labelsPane");
  map.getPane("labelsPane").style.zIndex = 635;
  map.getPane("labelsPane").style.pointerEvents = "none";

  cartoLabelsLayer = L.tileLayer(
    "https://mt1.google.com/vt/lyrs=h&x={x}&y={y}&z={z}",
    {
      pane: "labelsPane",
      maxZoom: 20,
      opacity: 0.95,
    }
  ).addTo(map);

  townLabelsGroup = L.layerGroup().addTo(map);
  populateMiningTownLabels();

  targetsLayerGroup = L.layerGroup().addTo(map);
  fallasLayerGroup = L.layerGroup().addTo(map);
  depositosLayerGroup = L.layerGroup().addTo(map);
  anmLayerGroup = L.layerGroup().addTo(map);
  runapLayerGroup = L.layerGroup().addTo(map);
  polyDrawLayerGroup = L.layerGroup().addTo(map);
  fieldSamplesLayerGroup = L.layerGroup().addTo(map);
  samplesLayerGroup = L.layerGroup().addTo(map);
  magLayerGroup = L.layerGroup().addTo(map);
  measureLayerGroup = L.layerGroup().addTo(map);

  map.on("click", onMapClick);
  map.on("mousemove", onMapMouseMove);
  map.on("contextmenu", (ev) => {
    if (ev.originalEvent) L.DomEvent.preventDefault(ev.originalEvent);
    openMapContextMenu(ev, null);
  });
  map.on("movestart zoomstart click", () => {
    closeMapContextMenu();
    document.getElementById("mobileMoreMenu")?.classList.add("hidden");
  });
  map.on("movestart", () => {
    document.getElementById("simpleHoverBar")?.classList.remove("mobile-tap-open");
  });
}

function populateMiningTownLabels() {
  townLabelsGroup.clearLayers();
  MINING_PLACES_DB.forEach((pl) => {
    const shortName = pl.name.split(",")[0];
    const icon = L.divIcon({
      className: "",
      html: `<div class="town-label-pill" title="Analizar ${pl.name}">📍 ${shortName}</div>`,
      iconSize: null,
      iconAnchor: [42, -10],
    });
    const m = L.marker([pl.lat, pl.lon], { icon, zIndexOffset: -120 });
    m.on("click", (ev) => {
      L.DomEvent.stopPropagation(ev);
      jumpToLocation(pl.lat, pl.lon, pl.name, pl.model, true);
    });
    m.addTo(townLabelsGroup);
  });
}

function switchBaseMap(key) {
  if (!baseLayersMap[key] || key === activeBaseKey) return;
  if (baseLayersMap[activeBaseKey]) map.removeLayer(baseLayersMap[activeBaseKey]);
  baseLayersMap[key].addTo(map);
  activeBaseKey = key;

  // Si elige Google Hybrid que ya trae etiquetas propias, evitamos duplicar capa CARTO
  if (key === "google_hybrid") {
    if (map.hasLayer(cartoLabelsLayer)) map.removeLayer(cartoLabelsLayer);
  } else if (state.labelsVisible && !map.hasLayer(cartoLabelsLayer)) {
    cartoLabelsLayer.addTo(map);
  }
}

/* ============================================================================
   2. Eventos de Interfaz, Buscador Omnibox, Coordenadas GMS y Atajos
   ============================================================================ */
function bindUIEvents() {
  // Colapsar/Expandir Paneles Laterales
  document.getElementById("btnToggleLeftPanel").addEventListener("click", () => {
    document.getElementById("mainWorkspace").classList.toggle("left-collapsed");
    setTimeout(() => map.invalidateSize(), 200);
  });

  const toggleRightDrawer = () => {
    const ws = document.getElementById("mainWorkspace");
    ws.classList.toggle("right-collapsed");
    document.getElementById("btnToggleExecDrawer").classList.toggle("active-drawer-btn", !ws.classList.contains("right-collapsed"));
    setTimeout(() => {
      map.invalidateSize();
      if (state.analysis) {
        drawFourPillarRadar(state.analysis.prospectivity_summary?.component_scores);
        drawCrossSectionProfile();
      }
    }, 200);
  };
  document.getElementById("btnToggleExecDrawer").addEventListener("click", toggleRightDrawer);
  document.getElementById("btnCloseExecDrawer").addEventListener("click", () => {
    if (state.simpleMode) {
      if (window.innerWidth <= 960) {
        switchMobileView("map");
      } else {
        document.getElementById("execDrawer")?.classList.add("collapsed");
        document.getElementById("btnSimpleResult")?.classList.remove("active");
        setTimeout(() => map.invalidateSize(), 180);
      }
      return;
    }
    toggleRightDrawer();
  });

  // Riel de 9 Pasos
  document.querySelectorAll(".step-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("mainWorkspace").classList.remove("left-collapsed");
      activateStep(btn.dataset.step);
      setTimeout(() => map.invalidateSize(), 150);
    });
  });

  // Conmutador Modo Simple vs. Modo Técnico Completo
  document.getElementById("btnToggleSimpleMode")?.addEventListener("click", () => toggleSimpleExpertMode());
  document.getElementById("btnFooterOpenTechnical")?.addEventListener("click", () => toggleSimpleExpertMode(false));
  document.getElementById("btnFooterOpenMethod")?.addEventListener("click", () => openMethodologyModal("sources"));

  // Chips Rápidos de Distrito (Paso 1 y Modo Simple)
  document.querySelectorAll("#quickDistrictChips .chip-btn, #simpleZoneChips .chip-btn").forEach((chip) => {
    chip.addEventListener("click", () => {
      const pid = chip.dataset.preset;
      const sel = document.getElementById("presetSelect");
      sel.value = pid;
      sel.dispatchEvent(new Event("change"));
      syncQuickPresetChips(pid);
    });
  });

  // Selectores Simples en Panel Derecho sincronizados con Controles Técnicos
  document.getElementById("selSimpleRoiKm")?.addEventListener("change", (e) => {
    document.getElementById("inpRoiKm").value = e.target.value;
    syncSimpleSelectorsFromTechnical();
  });
  document.getElementById("inpRoiKm")?.addEventListener("change", () => syncSimpleSelectorsFromTechnical());

  document.getElementById("selSimpleGoldType")?.addEventListener("change", (e) => {
    const val = e.target.value;
    state.userOverrodeGoldType = val !== "auto_dual";
    document.getElementById("inpDepositModel").value = val;
    document.getElementById("inpDepositModelQuick").value = val;
    updateDepositDescription();
    if (val === "aluvial_placer" && state.analysis) {
      showToast("Buscando oro en cauces y terrazas aluviales (Placer Aluvial).");
    }
  });

  document.getElementById("btnSimpleRun")?.addEventListener("click", async () => {
    if (state.isDrawingPoly) {
      if (state.polyDrawPts.length >= 3) {
        finishPolygonDrawMode();
      } else {
        showToast("Marque al menos 3 puntos en el mapa para cerrar su lote.");
      }
      return;
    }

    if (state.areaMode === "polygon") {
      if (state.customPolygonGeoJson) {
        if (window.innerWidth <= 960) switchMobileView("map");
        runPipeline("Mi Lote / Finca");
        return;
      }
      const ptsRaw = (document.getElementById("inpPolyCoords")?.value || "").trim();
      if (ptsRaw) {
        await buildAndRunPolygonFromText(ptsRaw);
        return;
      }
      showToast("Dibuje su lote en el mapa, ingrese al menos 3 puntos o suba un archivo .KML/.GeoJSON/.CSV.");
      return;
    }

    const qVal = (document.getElementById("inpSimpleSearch")?.value || "").trim();
    if (qVal) {
      const parsed = await resolveCoordinateQueryAsync(qVal);
      if (parsed) {
        const curLat = Number(document.getElementById("inpLat").value);
        const curLon = Number(document.getElementById("inpLon").value);
        if (Math.abs(parsed.lat - curLat) > 0.0004 || Math.abs(parsed.lon - curLon) > 0.0004) {
          clearCustomPolygon();
          setSimpleAreaMode("square");
          jumpToLocation(parsed.lat, parsed.lon, `Coordenada ${parsed.format}`, null, true);
          return;
        }
      } else if (
        qVal.length >= 2 &&
        qVal !== state.lastSelectedPlaceLabel &&
        qVal !== (state.analysis?.metadata?.roi_name || "")
      ) {
        const firstHit = document.querySelector("#simpleSearchDropdown .search-item[data-lat]");
        if (firstHit) {
          firstHit.click();
          return;
        }
        try {
          const ctr = map ? map.getCenter() : { lat: 6.5, lng: -75.0 };
          const gr = await fetch(
            `/api/geocode?q=${encodeURIComponent(qVal)}&lat=${ctr.lat.toFixed(4)}&lon=${ctr.lng.toFixed(4)}&limit=5`
          );
          if (gr.ok) {
            const gd = await gr.json();
            const top = (gd.results || [])[0];
            if (top) {
              document.getElementById("simpleSearchDropdown")?.classList.add("hidden");
              clearCustomPolygon();
              setSimpleAreaMode("square");
              jumpToLocation(top.lat, top.lon, `${top.name}${top.sub ? ", " + top.sub : ""}`, null, true);
              return;
            }
          }
        } catch (_) {
          /* silencioso */
        }
      }
    }
    if (window.innerWidth <= 960) switchMobileView("map");
    runPipeline();
  });

  // Selector de Mapa Base, Capa Ráster, Pastillas Rápidas y Botón Peek Terreno Real
  document.getElementById("selBaseMap").addEventListener("change", (e) => switchBaseMap(e.target.value));
  document.getElementById("selRasterLayer").addEventListener("change", () => {
    const val = document.getElementById("selRasterLayer").value;
    syncQuickLayerPills(val);
    updateActiveRasterOverlay();
    updateLegendForLayer(val);
  });
  document.querySelectorAll("#quickLayerBar .ql-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      const lyr = pill.dataset.layer;
      const sel = document.getElementById("selRasterLayer");
      sel.value = lyr;
      syncQuickLayerPills(lyr);
      updateActiveRasterOverlay();
      updateLegendForLayer(lyr);
    });
  });

  bindPeekButton(document.getElementById("btnPeekBase"));

  document.getElementById("rngOpacity").addEventListener("input", () => {
    if (rasterOverlay && !state.isPeekingBase) {
      rasterOverlay.setOpacity(Number(document.getElementById("rngOpacity").value) / 100);
    }
  });

  // Botón de Nombres de Municipios y Ríos
  document.getElementById("btnToggleLabels").addEventListener("click", () => {
    state.labelsVisible = !state.labelsVisible;
    const btn = document.getElementById("btnToggleLabels");
    btn.textContent = state.labelsVisible ? "🏷️ Nombres: ON" : "🏷️ Nombres: OFF";
    btn.classList.toggle("btn-primary-outline", state.labelsVisible);
    document.getElementById("btnSimpleLabels")?.classList.toggle("active", state.labelsVisible);
    if (state.labelsVisible) {
      if (activeBaseKey !== "google_hybrid") cartoLabelsLayer.addTo(map);
      townLabelsGroup.addTo(map);
    } else {
      if (map.hasLayer(cartoLabelsLayer)) map.removeLayer(cartoLabelsLayer);
      if (map.hasLayer(townLabelsGroup)) map.removeLayer(townLabelsGroup);
    }
  });

  // Minimizar Leyenda e Inspector HUD
  document.getElementById("btnToggleLegend").addEventListener("click", () => {
    const body = document.getElementById("legendBody");
    body.classList.toggle("hidden");
    document.getElementById("btnToggleLegend").textContent = body.classList.contains("hidden") ? "+" : "–";
  });
  document.getElementById("btnToggleHud").addEventListener("click", () => {
    const body = document.getElementById("hudBody");
    body.classList.toggle("hidden");
    document.getElementById("btnToggleHud").textContent = body.classList.contains("hidden") ? "+" : "–";
  });

  // Toggles Vectoriales
  document.getElementById("chkVecTargets").addEventListener("change", (e) => toggleGroup(targetsLayerGroup, e.target.checked));
  document.getElementById("chkVecFallas").addEventListener("change", (e) => toggleGroup(fallasLayerGroup, e.target.checked));
  document.getElementById("chkVecDepositos").addEventListener("change", (e) => toggleGroup(depositosLayerGroup, e.target.checked));
  document.getElementById("chkVecAnm").addEventListener("change", (e) => toggleGroup(anmLayerGroup, e.target.checked));

  // Sincronización entre selectores de Modelo de Depósito (Paso 1 y Paso 5)
  const syncModelSelects = (sourceEl, targetEl) => {
    sourceEl.addEventListener("change", () => {
      state.userOverrodeGoldType = sourceEl.value !== "auto_dual";
      targetEl.value = sourceEl.value;
      updateDepositDescription();
      syncSimpleSelectorsFromTechnical();
      // Si selecciona placer aluvial, sugerir automáticamente capa aluvial o focos limpios
      if (sourceEl.value === "aluvial_placer" && state.analysis) {
        showToast("Modelo Placer Aluvial seleccionado: priorizando terrazas Q-al, gravas y pozas.");
      }
    });
  };
  syncModelSelects(document.getElementById("inpDepositModelQuick"), document.getElementById("inpDepositModel"));
  syncModelSelects(document.getElementById("inpDepositModel"), document.getElementById("inpDepositModelQuick"));

  // Selector de Distrito
  document.getElementById("presetSelect").addEventListener("change", (e) => {
    const p = (state.catalog?.presets || []).find((x) => x.id === e.target.value);
    if (!p) return;
    state.userMovedLocation = true;
    clearCustomPolygon();
    setSimpleAreaMode("square");
    document.getElementById("inpLat").value = p.lat;
    document.getElementById("inpLon").value = p.lon;
    document.getElementById("inpRoiKm").value = p.roi_size_km;
    const chosenModel = state.simpleMode && !state.userOverrodeGoldType ? "auto_dual" : p.deposit_model;
    if (!state.simpleMode) state.userOverrodeGoldType = chosenModel !== "auto_dual";
    document.getElementById("inpDepositModel").value = chosenModel;
    document.getElementById("inpDepositModelQuick").value = chosenModel;
    document.getElementById("inpSensorMode").value = p.sensor_mode;
    state.customTransect = null;
    updateDmsTelemetry();
    updateDepositDescription();
    syncSimpleSelectorsFromTechnical();
    syncQuickPresetChips(p.id);
    runPipeline();
    runMagnetometry(true);
  });

  // Coordenadas: soporte de pegado compuesto (ej. "7.0792, -74.6988" o GMS)
  ["inpLat", "inpLon"].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener("input", updateDmsTelemetry);
    el.addEventListener("paste", (ev) => {
      const txt = (ev.clipboardData || window.clipboardData).getData("text");
      const parsed = tryParseCoordinatePair(txt);
      if (parsed) {
        ev.preventDefault();
        document.getElementById("inpLat").value = parsed.lat.toFixed(6);
        document.getElementById("inpLon").value = parsed.lon.toFixed(6);
        updateDmsTelemetry();
        map.flyTo([parsed.lat, parsed.lon], 14, { duration: 0.7 });
        showToast(`Coordenadas aplicadas: ${parsed.lat.toFixed(5)}, ${parsed.lon.toFixed(5)}`);
      }
    });
  });

  document.getElementById("btnCopyCenterGps").addEventListener("click", () => {
    const lat = Number(document.getElementById("inpLat").value);
    const lon = Number(document.getElementById("inpLon").value);
    const dms = `${decimalToDms(lat, true)} ${decimalToDms(lon, false)}`;
    copyToClipboard(`${lat.toFixed(6)}, ${lon.toFixed(6)} (${dms})`, "Coordenada central copiada al portapapeles");
  });

  // Botón Mi Ubicación GPS real del dispositivo
  document.getElementById("btnMyGps").addEventListener("click", () => {
    if (!navigator.geolocation) {
      showToast("Su navegador no soporta geolocalización GPS.");
      return;
    }
    showToast("Obteniendo posición GPS del dispositivo...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lon = Number(pos.coords.longitude.toFixed(6));
        saveLastDeviceGps(lat, lon);
        clearCustomPolygon();
        setSimpleAreaMode("square");
        markDeviceGpsOnMap(lat, lon);
        jumpToLocation(lat, lon, "Mi Ubicación GPS", null, true);
      },
      (err) => {
        showToast("No se pudo acceder al GPS: verifique permisos de ubicación (" + err.message + ")");
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  // Buscador Inteligente Omnibox (Local + Nominatim OSM + Coordenadas)
  bindOmniboxSearch();

  document.getElementById("selIndexInspect").addEventListener("change", renderSelectedIndexStats);
  document.getElementById("btnRunPipeline").addEventListener("click", () => {
    if (state.isDrawingPoly) {
      if (state.polyDrawPts.length >= 3) {
        finishPolygonDrawMode();
      } else {
        showToast("Marque al menos 3 puntos en el mapa para cerrar su lote.");
      }
      return;
    }
    if (window.innerWidth <= 960) switchMobileView("map");
    if (state.areaMode === "polygon" && state.customPolygonGeoJson) {
      runPipeline("Mi Lote / Finca");
    } else {
      runPipeline();
    }
  });

  // Atajos de Teclado: Ctrl+R (Analizar), Enter (Cerrar Polígono), Espacio (Ver Roca Base), Escape (Cerrar Modales)
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "r") {
      e.preventDefault();
      if (state.isDrawingPoly && state.polyDrawPts.length >= 3) {
        finishPolygonDrawMode();
      } else if (state.areaMode === "polygon" && state.customPolygonGeoJson) {
        runPipeline("Mi Lote / Finca");
      } else {
        runPipeline();
      }
      return;
    }
    const tag = (document.activeElement?.tagName || "").toUpperCase();
    const authLocked = !document.getElementById("authLoginOverlay")?.classList.contains("hidden");
    const anyModalOpen = ["methodologyModal", "guideModal", "cloudModal", "usersModal"].some(
      (mid) => !document.getElementById(mid)?.classList.contains("hidden")
    );
    if (!authLocked && !anyModalOpen && state.isDrawingPoly && e.key === "Enter" && !["INPUT", "TEXTAREA"].includes(tag)) {
      e.preventDefault();
      finishPolygonDrawMode();
      return;
    }
    if (e.key === "Escape") {
      closeMapContextMenu();
      document.getElementById("mobileMoreMenu")?.classList.add("hidden");
      ["methodologyModal", "guideModal", "cloudModal", "usersModal", "reportPreviewModal"].forEach((mid) => {
        document.getElementById(mid)?.classList.add("hidden");
      });
      document.getElementById("simpleLayersPopover")?.classList.add("hidden");
      syncMobileBackdrop();
      if (state.isDrawingPoly) cancelPolygonDrawMode();
      if (state.measureMode) clearDistanceMeasurement();
      if (isMobileViewport() && state.mobileView !== "map") {
        switchMobileView("map");
      }
      return;
    }
    if (!authLocked && e.code === "Space" && !["INPUT", "TEXTAREA", "SELECT", "BUTTON"].includes(tag) && !anyModalOpen) {
      e.preventDefault();
      startPeekBase();
    }
  });
  document.addEventListener("keyup", (e) => {
    if (e.code === "Space") stopPeekBase();
  });

  // Tema e Idioma
  document.getElementById("btnTheme").addEventListener("click", () => {
    const html = document.documentElement;
    const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
    html.setAttribute("data-theme", next);
    const ico = next === "dark" ? "☀" : "🌙";
    document.getElementById("btnTheme").textContent = ico;
    const sThemeBtn = document.getElementById("btnSimpleTheme");
    if (sThemeBtn) sThemeBtn.textContent = ico;
    if (state.magResult) drawMagnetometry3D();
    if (state.analysis) {
      renderSelectedIndexStats();
      drawFourPillarRadar(state.analysis.prospectivity_summary?.component_scores);
      drawCrossSectionProfile();
    }
  });

  document.getElementById("btnLang").addEventListener("click", () => {
    state.lang = state.lang === "es" ? "en" : "es";
    document.getElementById("btnLang").textContent = state.lang.toUpperCase();
    const dict = I18N[state.lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
  });

  // Captura interactiva de muestras supervisadas
  document.getElementById("btnToggleSampleMode").addEventListener("click", () => {
    state.sampleCaptureMode = !state.sampleCaptureMode;
    if (state.sampleCaptureMode) state.measureMode = false;
    const btn = document.getElementById("btnToggleSampleMode");
    btn.textContent = state.sampleCaptureMode ? "🎯 Marcar Muestras: ON" : "🎯 Marcar Muestras: OFF";
    btn.classList.toggle("btn-primary-outline", state.sampleCaptureMode);
  });

  document.getElementById("btnClearSamples").addEventListener("click", () => {
    state.userSamples = [];
    samplesLayerGroup.clearLayers();
    document.getElementById("sampleCount").textContent = "0";
    showToast("Muestras supervisadas limpiadas.");
  });

  // Herramienta de Medición de Distancias Punto a Punto (Modo Simple y Técnico)
  document.getElementById("btnMeasureDist").addEventListener("click", () => {
    if (state.measureMode) {
      clearDistanceMeasurement();
    } else {
      startDistanceMeasureMode();
    }
  });
  document.getElementById("btnClearMeasure")?.addEventListener("click", clearDistanceMeasurement);
  document.getElementById("btnCardCloseMeasure")?.addEventListener("click", clearDistanceMeasurement);
  document.getElementById("btnMeasureCardClear")?.addEventListener("click", clearDistanceMeasurement);
  document.getElementById("btnMeasureAnother")?.addEventListener("click", () => startDistanceMeasureMode());

  // Magnetometría 3D interactiva (Ratón + Táctil Móvil)
  document.getElementById("btnRunMag").addEventListener("click", () => runMagnetometry(false));
  const magCanvas = document.getElementById("mag3dCanvas");
  magCanvas.addEventListener("mousedown", (e) => {
    state.isDragging3d = true;
    state.dragLastX = e.clientX;
    state.dragLastY = e.clientY;
  });
  magCanvas.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) {
      state.isDragging3d = true;
      state.dragLastX = e.touches[0].clientX;
      state.dragLastY = e.touches[0].clientY;
    }
  }, { passive: true });
  window.addEventListener("mouseup", () => { state.isDragging3d = false; });
  window.addEventListener("touchend", () => { state.isDragging3d = false; });
  window.addEventListener("mousemove", (e) => {
    if (!state.isDragging3d || !state.magResult) return;
    const dx = e.clientX - state.dragLastX;
    const dy = e.clientY - state.dragLastY;
    state.dragLastX = e.clientX;
    state.dragLastY = e.clientY;
    state.magRotYaw += dx * 0.012;
    state.magRotPitch = Math.max(0.2, Math.min(1.25, state.magRotPitch + dy * 0.01));
    drawMagnetometry3D();
  });
  magCanvas.addEventListener("touchmove", (e) => {
    if (!state.isDragging3d || !state.magResult || e.touches.length !== 1) return;
    if (e.cancelable) e.preventDefault();
    const dx = e.touches[0].clientX - state.dragLastX;
    const dy = e.touches[0].clientY - state.dragLastY;
    state.dragLastX = e.touches[0].clientX;
    state.dragLastY = e.touches[0].clientY;
    state.magRotYaw += dx * 0.014;
    state.magRotPitch = Math.max(0.2, Math.min(1.25, state.magRotPitch + dy * 0.012));
    drawMagnetometry3D();
  }, { passive: false });

  // Exportaciones Directas a Campo (.GPX, .KML, .GeoJSON, .CSV, .geoau, PDF/HTML)
  document.getElementById("btnExportGpx").addEventListener("click", exportTargetsGpx);
  document.getElementById("btnQuickGpx").addEventListener("click", exportTargetsGpx);
  document.getElementById("btnExportKml").addEventListener("click", exportTargetsKml);
  document.getElementById("btnQuickKml").addEventListener("click", exportTargetsKml);

  document.getElementById("btnExportGeojson").addEventListener("click", () => {
    if (!state.analysis) return;
    downloadTextFile(
      JSON.stringify(state.analysis.targets_geojson, null, 2),
      "focos_oro_geoauv2.geojson",
      "application/geo+json"
    );
    showToast("Archivo GeoJSON exportado.");
  });

  document.getElementById("btnExportCsv").addEventListener("click", () => {
    if (!state.analysis) return;
    downloadTextFile(state.analysis.targets_csv, "focos_oro_geoauv2.csv", "text/csv;charset=utf-8");
    showToast("Tabla CSV exportada.");
  });

  document.getElementById("btnOpenHtmlReport").addEventListener("click", () => openPrintableReport());
  document.getElementById("btnQuickPdf").addEventListener("click", () => openPrintableReport());
  document.getElementById("btnDrawerFullPdf")?.addEventListener("click", () => openPrintableReport());

  document.getElementById("btnExportGeoau").addEventListener("click", () => {
    const cfg = buildAnalysisPayload();
    downloadTextFile(JSON.stringify(cfg, null, 2), "proyecto_exploracion.geoau", "application/json");
    showToast("Configuración .geoau descargada.");
  });

  document.getElementById("btnSaveCloudProject").addEventListener("click", saveProjectToSupabase);
  document.getElementById("selGeeTemplate").addEventListener("change", fetchGeeTemplate);
  document.getElementById("btnCopyGee").addEventListener("click", async () => {
    const code = document.getElementById("geeCodeBox").textContent;
    await copyToClipboard(code, "Código Google Earth Engine copiado");
  });
  document.getElementById("btnDownloadGee").addEventListener("click", () => {
    const code = document.getElementById("geeCodeBox").textContent;
    const tpl = document.getElementById("selGeeTemplate").value;
    downloadTextFile(code, `geoauv2_${tpl}.js`, "application/javascript");
  });

  // Modales: Transparencia Metodológica ('¿Qué se usa?'), Guía y Nube + Navegación Móvil
  ["btnOpenMethodology", "btnOpenMethodFromStep1", "btnOpenMethodFromDrawer"].forEach((bid) => {
    document.getElementById(bid)?.addEventListener("click", () => openMethodologyModal("sources"));
  });
  document.getElementById("btnCloseMethodology")?.addEventListener("click", () => {
    document.getElementById("methodologyModal").classList.add("hidden");
  });
  document.querySelectorAll("#methodTabsBar .mtab-btn").forEach((tb) => {
    tb.addEventListener("click", () => {
      state.activeMethodTab = tb.dataset.mtab;
      document.querySelectorAll("#methodTabsBar .mtab-btn").forEach((b) => b.classList.toggle("active", b === tb));
      renderMethodologyTab(state.activeMethodTab);
    });
  });

  document.getElementById("btnOpenGuide").addEventListener("click", () => {
    document.getElementById("guideModal").classList.remove("hidden");
  });
  document.getElementById("btnCloseGuide").addEventListener("click", () => {
    document.getElementById("guideModal").classList.add("hidden");
  });
  document.getElementById("btnCloudHistory").addEventListener("click", openCloudModal);
  document.getElementById("btnCloseModal").addEventListener("click", () => {
    document.getElementById("cloudModal").classList.add("hidden");
  });

  // Cerrar cualquier modal haciendo clic en el fondo oscuro exterior
  ["methodologyModal", "guideModal", "cloudModal", "usersModal"].forEach((mid) => {
    const el = document.getElementById(mid);
    el?.addEventListener("click", (ev) => {
      if (ev.target === el) el.classList.add("hidden");
    });
  });

  // Barra Inferior Móvil, Backdrop, Pill de Veredicto, Gestos y Resize
  document.querySelectorAll("#mobileBottomNav .mnav-btn").forEach((mb) => {
    mb.addEventListener("click", () => {
      const vw = mb.dataset.mview;
      if (vw === "method") {
        openMethodologyModal("sources");
      } else {
        switchMobileView(vw);
      }
    });
  });
  document.getElementById("btnCloseLeftMobile")?.addEventListener("click", () => switchMobileView("map"));
  document.getElementById("mobileSheetBackdrop")?.addEventListener("click", () => {
    document.getElementById("simpleLayersPopover")?.classList.add("hidden");
    switchMobileView("map");
  });
  document.getElementById("mobileVerdictPill")?.addEventListener("click", () => switchMobileView("right"));

  bindMobileSwipeGestures();
  bindMobileResizeHandlers();
  bindCleanSimpleUIEvents(bindPeekButton);
  bindMobileMinimalUI();
  bindMapContextMenuEvents();
}

function formatRoiSizeLabel(kmVal) {
  const num = Number(kmVal);
  if (!Number.isFinite(num) || num <= 0) return "4×4 km";
  if (num < 1) {
    const m = Math.round(num * 1000);
    return `${m}×${m} m`;
  }
  const clean = Number.isInteger(num) ? String(num) : String(Number(num.toFixed(2)));
  return `${clean}×${clean} km`;
}

function formatHaLabel(haVal) {
  const num = Number(haVal);
  if (!Number.isFinite(num) || num <= 0) return "Lote";
  if (num < 1) {
    return `${num.toFixed(2)} ha (${Math.round(num * 10000).toLocaleString("es-CO")} m²)`;
  }
  return `${num.toFixed(1)} ha`;
}

function setSimpleAreaMode(mode) {
  state.areaMode = mode === "polygon" ? "polygon" : "square";
  const isPoly = state.areaMode === "polygon";
  document.getElementById("btnAreaSquare")?.classList.toggle("active", !isPoly);
  document.getElementById("btnAreaPolygon")?.classList.toggle("active", isPoly);
  document.getElementById("areaSquareControls")?.classList.toggle("hidden", isPoly);
  document.getElementById("areaPolygonControls")?.classList.toggle("hidden", !isPoly);
  if (isPoly) {
    document.querySelectorAll("#mobileSizePills .msp-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.msize === "polygon");
    });
  } else {
    document.getElementById("polyCoordsPanel")?.classList.add("hidden");
    cancelPolygonDrawMode();
    clearCustomPolygon();
    syncSimpleSelectorsFromTechnical();
  }
}

function computePolygonAreaHa(latLngs) {
  if (!latLngs || latLngs.length < 3) return 0;
  let meanLat = 0;
  latLngs.forEach((p) => { meanLat += p[0]; });
  meanLat /= latLngs.length;
  const kx = 111320 * Math.cos((meanLat * Math.PI) / 180);
  const ky = 110574;
  let areaM2 = 0;
  for (let i = 0; i < latLngs.length; i++) {
    const j = (i + 1) % latLngs.length;
    const xi = latLngs[i][1] * kx;
    const yi = latLngs[i][0] * ky;
    const xj = latLngs[j][1] * kx;
    const yj = latLngs[j][0] * ky;
    areaM2 += xi * yj - xj * yi;
  }
  return Math.max(0.05, Math.abs(areaM2) * 0.5 / 10000);
}

function computeGeoJsonFeatureAreaHa(geojsonObj) {
  if (!geojsonObj || typeof geojsonObj !== "object") return 0;
  if (geojsonObj.type === "FeatureCollection") {
    return (geojsonObj.features || []).reduce((acc, f) => acc + computeGeoJsonFeatureAreaHa(f), 0);
  }
  const geom = geojsonObj.type === "Feature" ? geojsonObj.geometry : geojsonObj;
  if (!geom || !geom.coordinates) return 0;
  if (geom.type === "Polygon") {
    const ring = (geom.coordinates[0] || []).map((pt) => [pt[1], pt[0]]);
    return computePolygonAreaHa(ring);
  }
  if (geom.type === "MultiPolygon") {
    return (geom.coordinates || []).reduce((acc, polyCoords) => {
      const ring = (polyCoords?.[0] || []).map((pt) => [pt[1], pt[0]]);
      return acc + computePolygonAreaHa(ring);
    }, 0);
  }
  return 0;
}

function applyCustomPolygon(geojsonFeature, label = "Lote Personalizado") {
  state.userMovedLocation = true;
  state.customPolygonGeoJson = geojsonFeature;
  if (customPolyLayer) {
    map.removeLayer(customPolyLayer);
    customPolyLayer = null;
  }
  customPolyLayer = L.geoJSON(geojsonFeature, {
    style: { color: "#10b981", weight: 2.5, fillColor: "#10b981", fillOpacity: 0.14, dashArray: "5,4" },
  }).addTo(map);
  attachContextMenuToLayer(customPolyLayer, { kind: "lot", label: `🏡 ${label}` });
  const b = customPolyLayer.getBounds();
  if (b.isValid()) {
    map.fitBounds(b, { padding: [36, 36] });
    const ctr = b.getCenter();
    document.getElementById("inpLat").value = ctr.lat.toFixed(5);
    document.getElementById("inpLon").value = ctr.lng.toFixed(5);
    updateDmsTelemetry();
    const hint = document.getElementById("simpleCoordsHint");
    if (hint) {
      hint.textContent = `Centro lote: ${ctr.lat.toFixed(4)}, ${ctr.lng.toFixed(4)}`;
    }
  }
  const estHa = computeGeoJsonFeatureAreaHa(geojsonFeature);
  const chip = document.getElementById("polyStatusChip");
  if (chip) {
    chip.textContent = `✅ ${label} (~${formatHaLabel(estHa)})`;
    chip.classList.add("ready");
  }
  document.getElementById("btnClearPoly")?.classList.remove("hidden");
  setSimpleAreaMode("polygon");
}

function clearCustomPolygon() {
  state.customPolygonGeoJson = null;
  if (customPolyLayer) {
    map.removeLayer(customPolyLayer);
    customPolyLayer = null;
  }
  const chip = document.getElementById("polyStatusChip");
  if (chip) {
    chip.textContent = "Sin lote dibujado aún";
    chip.classList.remove("ready");
  }
  document.getElementById("btnClearPoly")?.classList.add("hidden");
}

function renderPolyDrawPreview() {
  polyDrawLayerGroup.clearLayers();
  state.polyDrawPts.forEach((pt, idx) => {
    L.circleMarker(pt, {
      radius: 5,
      color: "#fde047",
      weight: 2,
      fillColor: "#10b981",
      fillOpacity: 1,
      interactive: false,
    })
      .bindTooltip(`V${idx + 1}`, { direction: "top" })
      .addTo(polyDrawLayerGroup);
  });
  if (state.polyDrawPts.length >= 2) {
    L.polyline(state.polyDrawPts, {
      color: "#10b981",
      weight: 2.5,
      dashArray: "5,4",
      interactive: false,
    }).addTo(polyDrawLayerGroup);
  }
  if (state.polyDrawPts.length >= 3) {
    const closed = [...state.polyDrawPts, state.polyDrawPts[0]];
    L.polygon(closed, {
      color: "#10b981",
      weight: 1.8,
      fillColor: "#10b981",
      fillOpacity: 0.16,
      interactive: false,
    }).addTo(polyDrawLayerGroup);
  }
  const cntEl = document.getElementById("polyVertCount");
  if (cntEl) cntEl.textContent = String(state.polyDrawPts.length);
  const areaEl = document.getElementById("polyDrawAreaLive");
  if (areaEl) {
    if (state.polyDrawPts.length >= 3) {
      const ha = computePolygonAreaHa(state.polyDrawPts);
      areaEl.textContent = ` · ~${formatHaLabel(ha)}`;
    } else {
      areaEl.textContent = "";
    }
  }
}

function undoPolyDrawVertex() {
  if (!state.isDrawingPoly || state.polyDrawPts.length === 0) return;
  state.polyDrawPts.pop();
  renderPolyDrawPreview();
}

function startPolygonDrawMode() {
  if (state.measureMode) clearDistanceMeasurement();
  state.sampleCaptureMode = false;
  state.isDrawingPoly = true;
  state.polyDrawPts = [];
  polyDrawLayerGroup.clearLayers();
  setSimpleAreaMode("polygon");
  document.getElementById("polyCoordsPanel")?.classList.add("hidden");
  document.getElementById("polyVertCount").textContent = "0";
  const areaEl = document.getElementById("polyDrawAreaLive");
  if (areaEl) areaEl.textContent = "";
  document.getElementById("polyDrawBanner")?.classList.remove("hidden");
  document.getElementById("btnSimpleDrawPoly")?.classList.add("active");
  const mapEl = document.getElementById("map");
  mapEl?.classList.add("measuring-cursor");
  mapEl?.classList.add("poly-drawing-active");
  if (isMobileViewport() && state.mobileView !== "map") {
    switchMobileView("map");
  }
  showToast("Haga clic en el mapa para trazar los vértices de su lote (mínimo 3 puntos).");
}

function cancelPolygonDrawMode() {
  state.isDrawingPoly = false;
  state.polyDrawPts = [];
  polyDrawLayerGroup.clearLayers();
  document.getElementById("polyDrawBanner")?.classList.add("hidden");
  document.getElementById("btnSimpleDrawPoly")?.classList.remove("active");
  const mapEl = document.getElementById("map");
  mapEl?.classList.remove("poly-drawing-active");
  if (!state.measureMode) {
    mapEl?.classList.remove("measuring-cursor");
  }
}

function finishPolygonDrawMode() {
  if (state.polyDrawPts.length < 3) {
    showToast("Marque al menos 3 puntos en el mapa para cerrar su lote.");
    return;
  }
  const coords = state.polyDrawPts.map((p) => [Number(p[1].toFixed(6)), Number(p[0].toFixed(6))]);
  coords.push(coords[0]);
  const feature = {
    type: "Feature",
    properties: { name: "Mi Lote Dibujado" },
    geometry: { type: "Polygon", coordinates: [coords] },
  };
  cancelPolygonDrawMode();
  applyCustomPolygon(feature, "Lote Dibujado");
  runPipeline("Mi Lote / Finca");
}

async function parseVertexLinesToPolygonFeature(rawText, label = "Lote por Puntos") {
  const lines = String(rawText || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#") && !l.startsWith("//"));

  const pts = [];
  for (const line of lines) {
    let coord = await resolveCoordinateQueryAsync(line);
    if (!coord) {
      let stripped = line.replace(
        /^(?:(?:v[eé]rtice|punto|pt|estaci[oó]n|mojon|moj[oó]n|v|p)\s*#?\s*\d*|\d{1,3}\s*[\)\.])\s*[:;,\-]?\s*/i,
        ""
      ).trim();
      if (stripped && stripped !== line) {
        coord = await resolveCoordinateQueryAsync(stripped);
      }
      if (!coord) {
        const csvCols = line.split(/[,\t;]+/).map((c) => c.trim()).filter(Boolean);
        if (csvCols.length >= 3 && Number.isNaN(Number(csvCols[0].replace(",", ".")))) {
          coord = await resolveCoordinateQueryAsync(csvCols.slice(1).join(", "));
        }
      }
    }
    if (coord && Number.isFinite(coord.lat) && Number.isFinite(coord.lon)) {
      const pair = [Number(coord.lon.toFixed(6)), Number(coord.lat.toFixed(6))];
      const prev = pts[pts.length - 1];
      if (!prev || Math.abs(prev[0] - pair[0]) > 1e-6 || Math.abs(prev[1] - pair[1]) > 1e-6) {
        pts.push(pair);
      }
    }
  }

  if (pts.length > 2) {
    const f = pts[0];
    const l = pts[pts.length - 1];
    if (Math.abs(f[0] - l[0]) < 1e-6 && Math.abs(f[1] - l[1]) < 1e-6) {
      pts.pop();
    }
  }
  if (pts.length < 3) return null;
  pts.push([...pts[0]]);
  return {
    type: "Feature",
    properties: { name: label },
    geometry: { type: "Polygon", coordinates: [pts] },
  };
}

async function buildAndRunPolygonFromText(rawText) {
  const feat = await parseVertexLinesToPolygonFeature(rawText, "Lote por Puntos");
  if (!feat) {
    showToast("Ingrese al menos 3 coordenadas válidas (una por línea) para formar el polígono.");
    return false;
  }
  document.getElementById("polyCoordsPanel")?.classList.add("hidden");
  applyCustomPolygon(feat, "Lote por Puntos");
  if (window.innerWidth <= 960) switchMobileView("map");
  runPipeline("Mi Lote / Finca");
  return true;
}

function parseKmlPolygonText(xmlText) {
  const doc = new DOMParser().parseFromString(xmlText, "text/xml");
  const polyNodes = doc.querySelectorAll("Polygon coordinates, LinearRing coordinates, LineString coordinates");
  for (const node of polyNodes) {
    const raw = (node.textContent || "").trim();
    const pts = raw
      .split(/\s+/)
      .map((t) => t.split(",").map(Number))
      .filter((a) => a.length >= 2 && Number.isFinite(a[0]) && Number.isFinite(a[1]))
      .map((a) => [a[0], a[1]]);
    if (pts.length >= 3) {
      const first = pts[0];
      const last = pts[pts.length - 1];
      if (first[0] !== last[0] || first[1] !== last[1]) pts.push([...first]);
      return { type: "Feature", properties: { name: "Lote KML" }, geometry: { type: "Polygon", coordinates: [pts] } };
    }
  }
  // Respaldo: múltiples Placemarks Point formando el perímetro del lote
  const pointCoords = [];
  doc.querySelectorAll("Point coordinates, coordinates").forEach((node) => {
    const raw = (node.textContent || "").trim();
    const parts = raw.split(/\s+/);
    parts.forEach((tok) => {
      const a = tok.split(",").map(Number);
      if (a.length >= 2 && Number.isFinite(a[0]) && Number.isFinite(a[1])) {
        pointCoords.push([a[0], a[1]]);
      }
    });
  });
  if (pointCoords.length >= 3) {
    const first = pointCoords[0];
    const last = pointCoords[pointCoords.length - 1];
    if (first[0] !== last[0] || first[1] !== last[1]) pointCoords.push([...first]);
    return { type: "Feature", properties: { name: "Lote KML (Puntos)" }, geometry: { type: "Polygon", coordinates: [pointCoords] } };
  }
  return null;
}

function parseGeoJsonToPolygonFeature(js) {
  if (!js || typeof js !== "object") return null;
  if (js.type === "FeatureCollection") {
    const feats = js.features || [];
    const polyFeat = feats.find((f) => /Polygon/i.test(f.geometry?.type || ""));
    if (polyFeat) return polyFeat;
    const lineFeat = feats.find((f) => f.geometry?.type === "LineString" && (f.geometry.coordinates || []).length >= 3);
    if (lineFeat) {
      const pts = lineFeat.geometry.coordinates.map((c) => [c[0], c[1]]);
      if (pts[0][0] !== pts[pts.length - 1][0] || pts[0][1] !== pts[pts.length - 1][1]) pts.push([...pts[0]]);
      return { type: "Feature", properties: lineFeat.properties || {}, geometry: { type: "Polygon", coordinates: [pts] } };
    }
    const ptFeats = feats.filter((f) => f.geometry?.type === "Point" && (f.geometry.coordinates || []).length >= 2);
    if (ptFeats.length >= 3) {
      const pts = ptFeats.map((f) => [f.geometry.coordinates[0], f.geometry.coordinates[1]]);
      pts.push([...pts[0]]);
      return { type: "Feature", properties: { name: "Lote GeoJSON (Puntos)" }, geometry: { type: "Polygon", coordinates: [pts] } };
    }
    return null;
  }
  if (js.type === "Feature") {
    if (/Polygon/i.test(js.geometry?.type || "")) return js;
    if (js.geometry?.type === "LineString" && (js.geometry.coordinates || []).length >= 3) {
      const pts = js.geometry.coordinates.map((c) => [c[0], c[1]]);
      if (pts[0][0] !== pts[pts.length - 1][0] || pts[0][1] !== pts[pts.length - 1][1]) pts.push([...pts[0]]);
      return { type: "Feature", properties: js.properties || {}, geometry: { type: "Polygon", coordinates: [pts] } };
    }
    return null;
  }
  if (/Polygon/i.test(js.type || "")) return { type: "Feature", properties: {}, geometry: js };
  return null;
}

function bindCleanSimpleUIEvents(bindPeekButton) {
  // Sidebar Colapsable
  document.getElementById("btnToggleSimpleSidebar")?.addEventListener("click", () => {
    document.getElementById("simpleSidebar")?.classList.toggle("collapsed");
    setTimeout(() => map.invalidateSize(), 180);
  });
  document.getElementById("btnCloseSimpleSidebar")?.addEventListener("click", () => {
    if (window.innerWidth <= 960) {
      switchMobileView("map");
    } else {
      document.getElementById("simpleSidebar")?.classList.add("collapsed");
      setTimeout(() => map.invalidateSize(), 180);
    }
  });

  // GPS y Selector Cuadrante vs Mi Lote
  document.getElementById("btnSimpleGps")?.addEventListener("click", () => {
    document.getElementById("btnMyGps")?.click();
  });
  document.getElementById("btnAreaSquare")?.addEventListener("click", () => setSimpleAreaMode("square"));
  document.getElementById("btnAreaPolygon")?.addEventListener("click", () => setSimpleAreaMode("polygon"));

  document.getElementById("btnDrawPolygon")?.addEventListener("click", startPolygonDrawMode);
  document.getElementById("btnSimpleDrawPoly")?.addEventListener("click", () => {
    if (state.isDrawingPoly) cancelPolygonDrawMode();
    else startPolygonDrawMode();
  });
  document.getElementById("btnPolyUndo")?.addEventListener("click", undoPolyDrawVertex);
  document.getElementById("btnPolyFinish")?.addEventListener("click", finishPolygonDrawMode);
  document.getElementById("btnPolyCancel")?.addEventListener("click", cancelPolygonDrawMode);
  document.getElementById("btnClearPoly")?.addEventListener("click", clearCustomPolygon);

  document.getElementById("btnTogglePolyCoords")?.addEventListener("click", () => {
    setSimpleAreaMode("polygon");
    const panel = document.getElementById("polyCoordsPanel");
    if (panel) {
      panel.classList.toggle("hidden");
      if (!panel.classList.contains("hidden")) {
        document.getElementById("inpPolyCoords")?.focus();
      }
    }
  });
  document.getElementById("btnBuildPolyFromCoords")?.addEventListener("click", async () => {
    const raw = document.getElementById("inpPolyCoords")?.value || "";
    await buildAndRunPolygonFromText(raw);
  });

  // Subida .KML / .GeoJSON / .CSV (Puntos)
  document.getElementById("btnUploadPoly")?.addEventListener("click", () => {
    document.getElementById("inpPolyFile")?.click();
  });
  document.getElementById("inpPolyFile")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const txt = await file.text();
      const lower = file.name.toLowerCase();
      let feat = null;
      if (lower.endsWith(".kml") || txt.trim().startsWith("<")) {
        feat = parseKmlPolygonText(txt);
      } else if (lower.endsWith(".csv") || lower.endsWith(".txt")) {
        feat = await parseVertexLinesToPolygonFeature(txt, file.name.slice(0, 22));
      } else {
        try {
          const js = JSON.parse(txt);
          feat = parseGeoJsonToPolygonFeature(js);
        } catch (_) {
          feat = await parseVertexLinesToPolygonFeature(txt, file.name.slice(0, 22));
        }
      }
      if (!feat) throw new Error("No se encontró un polígono válido o mínimo 3 vértices en el archivo.");
      applyCustomPolygon(feat, file.name.slice(0, 22));
      if (window.innerWidth <= 960) switchMobileView("map");
      runPipeline(`Lote: ${file.name.replace(/\.[^.]+$/, "")}`);
    } catch (err) {
      showToast("Error leyendo polígono: " + err.message);
    } finally {
      e.target.value = "";
    }
  });

  // Opciones Avanzadas en Acordeón (Urbano, NDVI, Muestras CSV)
  const urbanSimple = document.getElementById("chkSimpleMaskUrban");
  const urbanTech = document.getElementById("chkMaskUrban");
  if (urbanSimple && urbanTech) {
    urbanSimple.addEventListener("change", () => { urbanTech.checked = urbanSimple.checked; });
    urbanTech.addEventListener("change", () => { urbanSimple.checked = urbanTech.checked; });
  }

  const ndviSimple = document.getElementById("rngSimpleNdvi");
  const ndviTech = document.getElementById("inpNdviThr");
  const ndviLbl = document.getElementById("lblSimpleNdvi");
  if (ndviSimple && ndviTech) {
    ndviSimple.addEventListener("input", () => {
      ndviTech.value = ndviSimple.value;
      if (ndviLbl) ndviLbl.textContent = Number(ndviSimple.value).toFixed(2);
    });
    ndviTech.addEventListener("input", () => {
      ndviSimple.value = ndviTech.value;
      if (ndviLbl) ndviLbl.textContent = Number(ndviTech.value).toFixed(2);
    });
  }

  document.getElementById("btnUploadSamples")?.addEventListener("click", () => {
    document.getElementById("inpSamplesFile")?.click();
  });
  document.getElementById("inpSamplesFile")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const lines = (await file.text()).split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      const parsed = [];
      fieldSamplesLayerGroup.clearLayers();
      lines.forEach((ln, idx) => {
        const parts = ln.split(/[,;\t]+/).map((p) => p.trim());
        if (parts.length < 2) return;
        const lat = Number(parts[0]);
        const lon = Number(parts[1]);
        if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return;
        const gradeVal = parts[2] !== undefined && parts[2] !== "" ? Number(parts[2]) : null;
        const gradeGt = Number.isFinite(gradeVal) ? gradeVal : null;
        const label = parts[3] || `M-${parsed.length + 1}`;
        const stype = gradeGt !== null && gradeGt <= 0 ? "esteril" : "positivo";
        parsed.push({ lat, lon, grade_gt: gradeGt, label, sample_type: stype });
        L.circleMarker([lat, lon], {
          radius: 5,
          color: "#ffffff",
          weight: 1.5,
          fillColor: stype === "esteril" ? "#64748b" : "#fde047",
          fillOpacity: 0.95,
        }).bindPopup(`🧪 ${label}${gradeGt !== null ? ` · ${gradeGt} g/t Au` : ""}`).addTo(fieldSamplesLayerGroup);
      });
      state.fieldSamples = parsed;
      document.getElementById("samplesCountChip").textContent = `${parsed.length} muestra(s) cargadas`;
      document.getElementById("btnClearFieldSamples")?.classList.toggle("hidden", parsed.length === 0);
      showToast(`Se cargaron ${parsed.length} muestras de campo para calibrar el estudio.`);
    } catch (err) {
      showToast("Error leyendo CSV de muestras: " + err.message);
    } finally {
      e.target.value = "";
    }
  });

  document.getElementById("btnClearFieldSamples")?.addEventListener("click", () => {
    state.fieldSamples = [];
    fieldSamplesLayerGroup.clearLayers();
    document.getElementById("samplesCountChip").textContent = "0 muestras cargadas (lat, lon, ley_gt)";
    document.getElementById("btnClearFieldSamples")?.classList.add("hidden");
  });

  document.getElementById("btnSimpleMethodInfo")?.addEventListener("click", () => openMethodologyModal("sources"));
  document.getElementById("btnSimpleToTechnical")?.addEventListener("click", () => toggleSimpleExpertMode(false));

  // Barra Flotante Única (#cleanMapBar)
  const simpleBaseSel = document.getElementById("selSimpleBaseMap");
  const techBaseSel = document.getElementById("selBaseMap");
  if (simpleBaseSel && techBaseSel) {
    simpleBaseSel.addEventListener("change", () => {
      techBaseSel.value = simpleBaseSel.value;
      switchBaseMap(simpleBaseSel.value);
    });
    techBaseSel.addEventListener("change", () => {
      if (Array.from(simpleBaseSel.options).some((o) => o.value === techBaseSel.value)) {
        simpleBaseSel.value = techBaseSel.value;
      }
    });
  }

  document.getElementById("btnSimpleMeasure")?.addEventListener("click", () => {
    if (state.isDrawingPoly) cancelPolygonDrawMode();
    if (state.measureMode) clearDistanceMeasurement();
    else startDistanceMeasureMode();
  });

  bindPeekButton(document.getElementById("btnSimplePeek"));

  document.getElementById("btnSimpleLabels")?.addEventListener("click", () => {
    document.getElementById("btnToggleLabels")?.click();
  });

  // Popover de Capas Limpio
  const btnLayers = document.getElementById("btnSimpleLayers");
  const popLayers = document.getElementById("simpleLayersPopover");
  btnLayers?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    popLayers?.classList.toggle("hidden");
    syncMobileBackdrop();
  });
  const closeLayersIfOutside = (ev) => {
    if (
      popLayers &&
      !popLayers.classList.contains("hidden") &&
      !popLayers.contains(ev.target) &&
      !btnLayers?.contains(ev.target)
    ) {
      popLayers.classList.add("hidden");
      syncMobileBackdrop();
    }
  };
  document.addEventListener("click", closeLayersIfOutside);
  document.addEventListener("touchstart", closeLayersIfOutside, { passive: true });

  document.querySelectorAll("#simpleLayersPopover .slp-opt").forEach((optBtn) => {
    optBtn.addEventListener("click", () => {
      const lyr = optBtn.dataset.layer;
      const sel = document.getElementById("selRasterLayer");
      if (sel) sel.value = lyr;
      document.querySelectorAll("#simpleLayersPopover .slp-opt").forEach((b) => b.classList.toggle("active", b === optBtn));
      syncQuickLayerPills(lyr);
      updateActiveRasterOverlay();
      updateLegendForLayer(lyr);
    });
  });

  const opSimple = document.getElementById("rngSimpleOpacity");
  const opTech = document.getElementById("rngOpacity");
  const opLbl = document.getElementById("lblSimpleOpacity");
  if (opSimple && opTech) {
    opSimple.addEventListener("input", () => {
      opTech.value = opSimple.value;
      if (opLbl) opLbl.textContent = `${opSimple.value}%`;
      if (rasterOverlay && !state.isPeekingBase) rasterOverlay.setOpacity(Number(opSimple.value) / 100);
    });
  }

  [
    ["chkSimpleTargets", "chkVecTargets"],
    ["chkSimpleFallas", "chkVecFallas"],
    ["chkSimpleAnm", "chkVecAnm"],
  ].forEach(([sid, tid]) => {
    const sEl = document.getElementById(sid);
    const tEl = document.getElementById(tid);
    if (sEl && tEl) {
      sEl.addEventListener("change", () => {
        tEl.checked = sEl.checked;
        tEl.dispatchEvent(new Event("change"));
      });
    }
  });
  document.getElementById("chkSimpleRunap")?.addEventListener("change", (e) => {
    toggleGroup(runapLayerGroup, e.target.checked);
  });

  document.getElementById("btnSimpleResult")?.addEventListener("click", () => {
    if (window.innerWidth <= 960) {
      switchMobileView("right");
      return;
    }
    const dr = document.getElementById("execDrawer");
    const isNowCollapsed = dr?.classList.toggle("collapsed");
    document.getElementById("btnSimpleResult")?.classList.toggle("active", !isNowCollapsed);
    setTimeout(() => map.invalidateSize(), 180);
  });

  document.getElementById("btnSimpleUsers")?.addEventListener("click", () => document.getElementById("btnOpenUsersModal")?.click());
  document.getElementById("btnSimpleTheme")?.addEventListener("click", () => document.getElementById("btnTheme")?.click());
  document.getElementById("btnSimpleLogout")?.addEventListener("click", () => document.getElementById("btnLogout")?.click());
}

function switchMobileView(view) {
  const targetView = view === "left" || view === "right" ? view : "map";
  state.mobileView = targetView;
  if (targetView !== "map") {
    hideMobilePinAnalyzeBar();
  }
  resetMobileSheetTransforms();
  document.getElementById("simpleLayersPopover")?.classList.add("hidden");
  document.getElementById("mobileMoreMenu")?.classList.add("hidden");

  const ws = document.getElementById("mainWorkspace");
  if (ws) {
    ws.classList.remove("mview-left", "mview-right");
    if (targetView === "left") ws.classList.add("mview-left");
    else if (targetView === "right") ws.classList.add("mview-right");
  }

  syncMobileBackdrop();

  document.querySelectorAll("#mobileBottomNav .mnav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mview === targetView);
  });

  updateMobileVerdictPillVisibility();

  setTimeout(() => {
    map?.invalidateSize();
    if (targetView === "right" && state.analysis) {
      drawFourPillarRadar(state.analysis.prospectivity_summary?.component_scores);
      drawCrossSectionProfile();
    } else if (targetView === "left") {
      if (state.analysis) renderSelectedIndexStats();
      if (state.magResult) drawMagnetometry3D();
    }
  }, 120);

  setTimeout(() => {
    map?.invalidateSize();
  }, 320);
}

function bindMobileSwipeGestures() {
  const sheetConfigs = [
    {
      sheetId: "simpleSidebar",
      bodySelector: ".simple-sb-body",
      handleSelector: ".mobile-sheet-handle, .simple-sb-head",
    },
    {
      sheetId: "leftSidePanel",
      bodySelector: null,
      handleSelector: ".mobile-sheet-handle, .mobile-sheet-bar",
    },
    {
      sheetId: "execDrawer",
      bodySelector: null,
      handleSelector: ".mobile-sheet-handle, .drawer-head, .drawer-header",
    },
  ];

  sheetConfigs.forEach(({ sheetId, bodySelector, handleSelector }) => {
    const sheetEl = document.getElementById(sheetId);
    if (!sheetEl) return;
    const handles = sheetEl.querySelectorAll(handleSelector);
    if (!handles.length) return;

    let startY = 0;
    let startX = 0;
    let currentDy = 0;
    let canDrag = false;
    let isDragging = false;
    let snapResetTimer = null;

    const getScrollTop = () => {
      const bodyEl = bodySelector ? sheetEl.querySelector(bodySelector) : null;
      return Math.max(sheetEl.scrollTop || 0, bodyEl ? bodyEl.scrollTop || 0 : 0);
    };

    handles.forEach((handleEl) => {
      handleEl.addEventListener(
        "touchstart",
        (ev) => {
          if (!isMobileViewport() || ev.touches.length !== 1) return;
          if (ev.target.closest("button, a, input, select, textarea")) {
            canDrag = false;
            return;
          }
          clearTimeout(snapResetTimer);
          const fromHandle = Boolean(ev.target.closest(".mobile-sheet-handle"));
          canDrag = fromHandle || getScrollTop() <= 0;
          if (!canDrag) return;
          startY = ev.touches[0].clientY;
          startX = ev.touches[0].clientX;
          currentDy = 0;
          isDragging = false;
        },
        { passive: true }
      );

      handleEl.addEventListener(
        "touchmove",
        (ev) => {
          if (!canDrag || !isMobileViewport() || ev.touches.length !== 1) return;
          const dy = ev.touches[0].clientY - startY;
          const dx = ev.touches[0].clientX - startX;
          if (!isDragging) {
            if (Math.abs(dy) < 6 && Math.abs(dx) < 6) return;
            if (dy <= 0 || Math.abs(dx) > Math.abs(dy)) {
              canDrag = false;
              return;
            }
            isDragging = true;
          }
          if (ev.cancelable) ev.preventDefault();
          currentDy = Math.max(0, dy);
          sheetEl.style.transition = "none";
          sheetEl.style.transform = `translate3d(0, ${currentDy}px, 0)`;
        },
        { passive: false }
      );

      const finishSwipe = (cancelled) => {
        if (!canDrag && !isDragging) return;
        canDrag = false;
        if (!isDragging) return;
        isDragging = false;
        if (!cancelled && currentDy > 70) {
          switchMobileView("map");
          return;
        }
        sheetEl.style.transition = "transform 0.22s cubic-bezier(0.22, 1, 0.36, 1)";
        sheetEl.style.transform = "translate3d(0, 0, 0)";
        snapResetTimer = setTimeout(() => {
          sheetEl.style.transform = "";
          sheetEl.style.transition = "";
        }, 230);
      };

      handleEl.addEventListener("touchend", () => finishSwipe(false), { passive: true });
      handleEl.addEventListener("touchcancel", () => finishSwipe(true), { passive: true });
    });
  });
}

function bindMobileResizeHandlers() {
  const handleViewportChange = () => {
    clearTimeout(mobileResizeTimer);
    mobileResizeTimer = setTimeout(() => {
      const isMobileNow = isMobileViewport();
      if (isMobileNow && !wasMobileViewport) {
        setLegendCollapsed(true);
      } else if (!isMobileNow && wasMobileViewport) {
        setLegendCollapsed(false);
        resetMobileSheetTransforms();
      }
      wasMobileViewport = isMobileNow;
      syncMobileBackdrop();
      syncSimpleHoverPlaceholder();
      updateMobileVerdictPillVisibility();
      map?.invalidateSize();
    }, 180);
  };
  window.addEventListener("resize", handleViewportChange);
  window.addEventListener("orientationchange", handleViewportChange);
}

function syncQuickLayerPills(layerKey) {
  document.querySelectorAll("#quickLayerBar .ql-pill").forEach((p) => {
    p.classList.toggle("active", p.dataset.layer === layerKey);
  });
}

function syncQuickPresetChips(presetId) {
  document.querySelectorAll("#quickDistrictChips .chip-btn, #simpleZoneChips .chip-btn").forEach((c) => {
    c.classList.toggle("active", Boolean(presetId) && c.dataset.preset === presetId);
  });
}

function syncSimpleSelectorsFromTechnical() {
  const roiInp = document.getElementById("inpRoiKm");
  const roiSel = document.getElementById("selSimpleRoiKm");
  if (roiInp && roiSel) {
    const valNum = Number(roiInp.value) || 4;
    const matchOpt = Array.from(roiSel.options).find((o) => Math.abs(Number(o.value) - valNum) < 1e-4);
    if (matchOpt) {
      roiSel.value = matchOpt.value;
    } else {
      const opt = document.createElement("option");
      const valStr = String(valNum);
      opt.value = valStr;
      opt.textContent = formatRoiSizeLabel(valNum);
      roiSel.appendChild(opt);
      roiSel.value = valStr;
    }
    document.querySelectorAll("#mobileSizePills .msp-btn").forEach((b) => {
      if (state.areaMode === "polygon") {
        b.classList.toggle("active", b.dataset.msize === "polygon");
      } else {
        b.classList.toggle("active", b.dataset.msize !== "polygon" && Math.abs(Number(b.dataset.msize) - valNum) < 1e-4);
      }
    });
  }

  const depInp = document.getElementById("inpDepositModel");
  const depSimple = document.getElementById("selSimpleGoldType");
  if (depInp && depSimple) {
    const hasDepOpt = Array.from(depSimple.options).some((o) => o.value === depInp.value);
    if (hasDepOpt) depSimple.value = depInp.value;
  }

  const ndviTech = document.getElementById("inpNdviThr");
  const ndviSimple = document.getElementById("rngSimpleNdvi");
  const ndviLbl = document.getElementById("lblSimpleNdvi");
  if (ndviTech && ndviSimple) {
    ndviSimple.value = ndviTech.value;
    if (ndviLbl) ndviLbl.textContent = Number(ndviTech.value).toFixed(2);
  }
}

function toggleSimpleExpertMode(forceSimple = null) {
  state.simpleMode = forceSimple !== null ? Boolean(forceSimple) : !state.simpleMode;
  document.body.classList.toggle("simple-mode", state.simpleMode);

  const btn = document.getElementById("btnToggleSimpleMode");
  if (btn) {
    btn.innerHTML = state.simpleMode
      ? "<span>🔧 Modo Técnico</span>"
      : "<span>✨ Volver a Modo Simple</span>";
    btn.classList.toggle("btn-primary-outline", !state.simpleMode);
  }

  if (state.simpleMode && state.mobileView === "left") {
    switchMobileView("map");
  }

  setTimeout(() => {
    map.invalidateSize();
    if (!state.simpleMode && state.analysis) {
      drawFourPillarRadar(state.analysis.prospectivity_summary?.component_scores);
      drawCrossSectionProfile();
      renderSelectedIndexStats();
    }
  }, 150);
}

/* ============================================================================
   3. Buscador Inteligente de Lugares y Conversor Decimal <-> GMS (DMS)
   ============================================================================ */
function renderCoordinateSearchDropdown(coord, dd, inp) {
  const dmsTxt = `${decimalToDms(coord.lat, true)} ${decimalToDms(coord.lon, false)}`;
  const fmtLbl = escapeHtmlStr(coord.format || "Coordenada GPS");
  const detTxt = coord.detail ? ` · ${escapeHtmlStr(coord.detail)}` : "";
  dd.innerHTML = `<div class="search-item" data-lat="${coord.lat}" data-lon="${coord.lon}" data-name="${coord.lat.toFixed(5)}, ${coord.lon.toFixed(5)}">
    <div><strong>📍 Coordenada (${fmtLbl})</strong><br><small>${coord.lat.toFixed(6)}, ${coord.lon.toFixed(6)} · ${dmsTxt}${detTxt}</small></div>
    <span class="pill">Analizar</span>
  </div>`;
  dd.classList.remove("hidden");
  attachSearchItemClicks(dd, inp);
}

function looksLikeProjectedCoordinateQuery(q) {
  if (/(?:epsg|magna|sirgas|ctm12|3116|9377|utm)/i.test(q)) return true;
  const nums = q.replace(/\.(?=\d{3}(?:\D|$))/g, "").match(/\d{6,9}/g);
  return Boolean(nums && nums.length >= 2 && !/[°º'"]/.test(q));
}

async function resolveCoordinateQueryAsync(rawText) {
  const localCoord = tryParseCoordinatePair(rawText);
  if (localCoord) return localCoord;
  const q = (rawText || "").trim();
  if (!q || !looksLikeProjectedCoordinateQuery(q)) return null;
  try {
    const r = await fetch(`/api/parse-coordinates?q=${encodeURIComponent(q)}`);
    if (!r.ok) return null;
    const out = await r.json();
    if (out && out.found && Number.isFinite(Number(out.lat)) && Number.isFinite(Number(out.lon))) {
      return {
        lat: Number(out.lat),
        lon: Number(out.lon),
        format: out.format || "Proyectada",
        detail: out.detail || "",
      };
    }
  } catch (_) {
    /* silencioso */
  }
  return null;
}

function normalizeSearchStr(val) {
  return String(val || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function attachPlaceSearchInput(inpId, ddId) {
  const inp = document.getElementById(inpId);
  const dd = document.getElementById(ddId);
  if (!inp || !dd) return;

  let projTimer = null;
  let geoAbort = null;

  inp.addEventListener("input", () => {
    const q = inp.value.trim();
    clearTimeout(projTimer);
    if (geoAbort) {
      geoAbort.abort();
      geoAbort = null;
    }
    if (q.length < 2) {
      dd.classList.add("hidden");
      return;
    }

    const coord = tryParseCoordinatePair(q);
    if (coord) {
      renderCoordinateSearchDropdown(coord, dd, inp);
      return;
    }

    if (looksLikeProjectedCoordinateQuery(q)) {
      projTimer = setTimeout(async () => {
        const resolved = await resolveCoordinateQueryAsync(q);
        if (resolved && inp.value.trim() === q) {
          renderCoordinateSearchDropdown(resolved, dd, inp);
        }
      }, 200);
      return;
    }

    const ql = normalizeSearchStr(q);
    const qTokens = ql.split(" ").filter((t) => t.length >= 2);
    const localHits = MINING_PLACES_DB.filter((p) => {
      const hay = normalizeSearchStr(`${p.name} ${p.sub}`);
      return hay.includes(ql) || (qTokens.length > 0 && qTokens.every((t) => hay.includes(t)));
    }).slice(0, 6);

    if (localHits.length) {
      renderSearchDropdown(localHits, [], dd, inp);
    } else {
      dd.innerHTML = `<div class="search-item is-loading-hint"><div><strong>🔎 Buscando "${escapeHtmlStr(q)}"...</strong><br><small>Consultando municipios, veredas y sectores de Colombia</small></div></div>`;
      dd.classList.remove("hidden");
    }

    clearTimeout(state.nominatimTimer);
    state.nominatimTimer = setTimeout(async () => {
      try {
        geoAbort = new AbortController();
        const ctr = map ? map.getCenter() : { lat: 6.5, lng: -75.0 };
        const url = `/api/geocode?q=${encodeURIComponent(q)}&lat=${ctr.lat.toFixed(4)}&lon=${ctr.lng.toFixed(4)}&limit=10`;
        const r = await fetch(url, { signal: geoAbort.signal });
        if (!r.ok || inp.value.trim() !== q) return;
        const payload = await r.json();
        const remoteHits = (payload.results || []).map((it) => ({
          name: it.name,
          sub: it.sub || "Colombia",
          lat: Number(it.lat),
          lon: Number(it.lon),
          category: it.category || "Lugar",
          model: null,
        }));
        renderSearchDropdown(localHits, remoteHits, dd, inp);
      } catch (err) {
        if (err?.name !== "AbortError" && !localHits.length) {
          dd.classList.add("hidden");
        }
      }
    }, 220);
  });

  inp.addEventListener("keydown", async (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const first = dd.querySelector(".search-item[data-lat]");
      if (first) {
        first.click();
        return;
      }
      const qRaw = inp.value.trim();
      const coord = await resolveCoordinateQueryAsync(qRaw);
      if (coord) {
        dd.classList.add("hidden");
        clearCustomPolygon();
        setSimpleAreaMode("square");
        jumpToLocation(coord.lat, coord.lon, `${coord.lat.toFixed(5)}, ${coord.lon.toFixed(5)}`, null, true);
        return;
      }
      if (qRaw.length >= 2) {
        try {
          const ctr = map ? map.getCenter() : { lat: 6.5, lng: -75.0 };
          const r = await fetch(`/api/geocode?q=${encodeURIComponent(qRaw)}&lat=${ctr.lat.toFixed(4)}&lon=${ctr.lng.toFixed(4)}&limit=5`);
          if (r.ok) {
            const payload = await r.json();
            const top = (payload.results || [])[0];
            if (top) {
              dd.classList.add("hidden");
              const lbl = top.sub ? `${top.name}, ${top.sub}` : top.name;
              inp.value = lbl;
              clearCustomPolygon();
              setSimpleAreaMode("square");
              jumpToLocation(top.lat, top.lon, lbl, null, true);
              return;
            }
          }
          showToast(`No se encontró "${qRaw}". Pruebe incluyendo municipio o coordenada.`);
        } catch (_) {
          /* silencioso */
        }
      }
    }
  });

  document.addEventListener("click", (e) => {
    if (!inp.contains(e.target) && !dd.contains(e.target)) {
      dd.classList.add("hidden");
    }
  });
}

function bindOmniboxSearch() {
  attachPlaceSearchInput("inpPlaceSearch", "searchDropdown");
  attachPlaceSearchInput("inpSimpleSearch", "simpleSearchDropdown");
}

function renderSearchDropdown(localHits, remoteHits, ddEl = null, inpEl = null) {
  const dd = ddEl || document.getElementById("searchDropdown");
  const combined = [...localHits];
  remoteHits.forEach((o) => {
    if (!combined.some((c) => Math.abs(c.lat - o.lat) < 0.008 && Math.abs(c.lon - o.lon) < 0.008)) {
      combined.push(o);
    }
  });

  if (!combined.length) {
    dd.innerHTML = `<div class="search-item is-loading-hint"><div><strong>Sin coincidencias directas</strong><br><small>Pruebe otro nombre, municipio + sector o pegue coordenadas GPS</small></div></div>`;
    dd.classList.remove("hidden");
    return;
  }

  dd.innerHTML = combined
    .slice(0, 10)
    .map((item) => {
      const catBadge = item.model === "aluvial_placer"
        ? "🌊 Aluvial"
        : (item.model ? "⛏️ Distrito Au" : `📍 ${escapeHtmlStr(item.category || "Mapa")}`);
      const fullLabel = item.sub && !item.name.includes(",") ? `${item.name}, ${item.sub}` : item.name;
      return `<div class="search-item" data-lat="${item.lat}" data-lon="${item.lon}" data-name="${escapeHtmlStr(fullLabel)}" data-model="${item.model || ""}">
        <div><strong>${escapeHtmlStr(item.name)}</strong><br><small>${escapeHtmlStr(item.sub || "")}</small></div>
        <span class="pill">${catBadge}</span>
      </div>`;
    })
    .join("");
  dd.classList.remove("hidden");
  attachSearchItemClicks(dd, inpEl);
}

function attachSearchItemClicks(dd, inpEl = null) {
  dd.querySelectorAll(".search-item[data-lat]").forEach((el) => {
    el.addEventListener("click", () => {
      const lat = Number(el.dataset.lat);
      const lon = Number(el.dataset.lon);
      const nm = el.dataset.name;
      const mdl = el.dataset.model || null;
      dd.classList.add("hidden");
      state.lastSelectedPlaceLabel = nm;
      if (inpEl) inpEl.value = nm;
      const omni = document.getElementById("inpPlaceSearch");
      if (omni) omni.value = nm;
      jumpToLocation(lat, lon, nm, mdl, true);
    });
  });
}

function jumpToLocation(lat, lon, labelName, modelOverride, autoRun = true) {
  state.userMovedLocation = true;
  if (labelName) state.lastSelectedPlaceLabel = labelName;
  document.getElementById("inpLat").value = lat.toFixed(5);
  document.getElementById("inpLon").value = lon.toFixed(5);
  // Mantener Tipo de Oro siempre automático salvo cambio manual explícito en Opciones Avanzadas
  const effectiveModel = state.userOverrodeGoldType
    ? (document.getElementById("inpDepositModel").value || "auto_dual")
    : "auto_dual";
  document.getElementById("inpDepositModel").value = effectiveModel;
  document.getElementById("inpDepositModelQuick").value = effectiveModel;
  updateDepositDescription();
  syncSimpleSelectorsFromTechnical();
  state.customTransect = null;
  updateDmsTelemetry();
  if (window.innerWidth <= 960) {
    switchMobileView("map");
  }
  map.flyTo([lat, lon], 14, { duration: 0.75 });
  if (autoRun) {
    runPipeline(labelName);
    runMagnetometry(true);
  }
}

function utmToLatLon(zone, isNorth, easting, northing) {
  if (!Number.isFinite(zone) || zone < 1 || zone > 60) return null;
  if (!Number.isFinite(easting) || !Number.isFinite(northing)) return null;
  const a = 6378137.0;
  const f = 1 / 298.257223563;
  const e2 = 2 * f - f * f;
  const ePrime2 = e2 / (1 - e2);
  const k0 = 0.9996;
  const x = easting - 500000.0;
  const y = isNorth ? northing : northing - 10000000.0;
  const lon0 = ((zone - 1) * 6 - 180 + 3) * (Math.PI / 180);

  const M = y / k0;
  const mu = M / (a * (1 - e2 / 4 - (3 * e2 * e2) / 64 - (5 * e2 * e2 * e2) / 256));
  const e1 = (1 - Math.sqrt(1 - e2)) / (1 + Math.sqrt(1 - e2));
  const phi1 =
    mu +
    ((3 * e1) / 2 - (27 * Math.pow(e1, 3)) / 32) * Math.sin(2 * mu) +
    ((21 * e1 * e1) / 16 - (55 * Math.pow(e1, 4)) / 32) * Math.sin(4 * mu) +
    ((151 * Math.pow(e1, 3)) / 96) * Math.sin(6 * mu) +
    ((1097 * Math.pow(e1, 4)) / 512) * Math.sin(8 * mu);

  const sinP = Math.sin(phi1);
  const cosP = Math.cos(phi1);
  const tanP = Math.tan(phi1);
  const N1 = a / Math.sqrt(1 - e2 * sinP * sinP);
  const T1 = tanP * tanP;
  const C1 = ePrime2 * cosP * cosP;
  const R1 = (a * (1 - e2)) / Math.pow(1 - e2 * sinP * sinP, 1.5);
  const D = x / (N1 * k0);

  const latRad =
    phi1 -
    ((N1 * tanP) / R1) *
      ((D * D) / 2 -
        ((5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * ePrime2) * Math.pow(D, 4)) / 24 +
        ((61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * ePrime2 - 3 * C1 * C1) * Math.pow(D, 6)) / 720);

  const lonRad =
    lon0 +
    (D -
      ((1 + 2 * T1 + C1) * Math.pow(D, 3)) / 6 +
      ((5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * ePrime2 + 24 * T1 * T1) * Math.pow(D, 5)) / 120) /
      cosP;

  const lat = (latRad * 180) / Math.PI;
  const lon = (lonRad * 180) / Math.PI;
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)) };
}

function cleanNumericCoordToken(raw) {
  let s = String(raw || "").trim().replace(/\s+/g, "");
  if (!s) return NaN;
  if (/^-?\d{1,3}(?:\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  else if (/^-?\d{1,3}(?:,\d{3})+$/.test(s)) s = s.replace(/,/g, "");
  else if (s.includes(",") && !s.includes(".")) s = s.replace(",", ".");
  else if (s.includes(",") && s.includes(".")) s = s.replace(/,/g, "");
  return Number(s);
}

function tryParseCoordinatePair(str) {
  if (!str || typeof str !== "string") return null;
  const text = str.trim();
  if (text.length < 5) return null;

  // 1. Enlaces Google Maps / OSM / geo:
  const urlPatterns = [
    ["Google Maps", /@(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)/i],
    ["Google Maps", /[?&](?:q|ll|query|center)=(-?\d{1,2}\.\d+)\s*(?:,|%2C)\s*(-?\d{1,3}\.\d+)/i],
    ["OpenStreetMap", /#map=\d+\/(-?\d{1,2}\.\d+)\/(-?\d{1,3}\.\d+)/i],
    ["Geo URI", /^geo:\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)/i],
  ];
  for (const [fmt, rx] of urlPatterns) {
    const m = text.match(rx);
    if (m) {
      const la = Number(m[1]);
      const lo = Number(m[2]);
      if (Math.abs(la) <= 90 && Math.abs(lo) <= 180) {
        return { lat: Number(la.toFixed(6)), lon: Number(lo.toFixed(6)), format: fmt };
      }
    }
  }

  // 2. UTM WGS84: "18N 533200 782500", "18P 533200E 782500N", "UTM 18N E:533200 N:782500"
  const mUtm = text.match(
    /(?:utm\s*)?(\d{1,2})\s*([C-HJ-NP-X])\b(?:\s*(?:m|metros|zone|zona))?[\s,:;/]+(?:([EN])\s*[:=]?\s*)?([\d.,]+)\s*([EN])?[\s,;/]+(?:([EN])\s*[:=]?\s*)?([\d.,]+)\s*([EN])?/i
  );
  if (mUtm) {
    const zone = Number(mUtm[1]);
    const band = mUtm[2].toUpperCase();
    const v1 = cleanNumericCoordToken(mUtm[4]);
    const v2 = cleanNumericCoordToken(mUtm[7]);
    const lbl1 = (mUtm[3] || mUtm[5] || "").toUpperCase().slice(0, 1);
    const lbl2 = (mUtm[6] || mUtm[8] || "").toUpperCase().slice(0, 1);
    if (zone >= 1 && zone <= 60 && Number.isFinite(v1) && Number.isFinite(v2)) {
      const swap = lbl1 === "N" || lbl2 === "E";
      const easting = swap ? v2 : v1;
      const northing = swap ? v1 : v2;
      const isNorth = band === "N" ? true : (band === "S" ? false : band >= "N");
      if (easting >= 100000 && easting <= 950000 && northing >= 0 && northing <= 10000000) {
        const conv = utmToLatLon(zone, isNorth, easting, northing);
        if (conv) return { ...conv, format: `UTM ${zone}${band}`, detail: `E=${Math.round(easting)}, N=${Math.round(northing)}` };
      }
    }
  }

  // 3. GMS / DMS: 7°04'45"N 74°41'55"W, N 7 04 45 W 74 41 55, etc.
  const dmsRegex = /(?:([NSEWO])\s*)?(-?\d{1,3})\s*[°º\s:]+\s*(\d{1,2})\s*['’`\s:]+\s*(\d{1,2}(?:[.,]\d+)?)\s*(?:["”″]\s*)?([NSEWO])?/gi;
  const dmsParts = [...text.matchAll(dmsRegex)];
  if (dmsParts.length >= 2) {
    const vals = [];
    let validDms = true;
    for (const m of dmsParts.slice(0, 2)) {
      const hem = (m[1] || m[5] || "").toUpperCase();
      const deg = Number(m[2]);
      const mins = Number(m[3]);
      const secs = Number(m[4].replace(",", "."));
      if (mins >= 60 || secs >= 60) {
        validDms = false;
        break;
      }
      const sign = deg < 0 || hem === "S" || hem === "W" || hem === "O" ? -1 : 1;
      vals.push({ dec: sign * (Math.abs(deg) + mins / 60 + secs / 3600), hem });
    }
    if (validDms && vals.length === 2) {
      const [p1, p2] = vals;
      const swap = ["E", "W", "O"].includes(p1.hem) || ["N", "S"].includes(p2.hem);
      const lat = swap ? p2.dec : p1.dec;
      const lon = swap ? p1.dec : p2.dec;
      if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
        return { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)), format: "GMS (DMS)" };
      }
    }
  }

  // 4. Grados y Minutos Decimales (DDM): 7° 04.752' N, 74° 41.928' W
  const ddmRegex = /(?:([NSEWO])\s*)?(-?\d{1,3})\s*[°º\s:]+\s*(\d{1,2}(?:[.,]\d+)?)\s*['’`]?\s*([NSEWO])?/gi;
  const ddmParts = [...text.matchAll(ddmRegex)];
  if (ddmParts.length >= 2 && /[°º'’`NSEWO]/i.test(text)) {
    const vals = [];
    let validDdm = true;
    for (const m of ddmParts.slice(0, 2)) {
      const hem = (m[1] || m[4] || "").toUpperCase();
      const deg = Number(m[2]);
      const mins = Number(m[3].replace(",", "."));
      if (mins >= 60) {
        validDdm = false;
        break;
      }
      const sign = deg < 0 || hem === "S" || hem === "W" || hem === "O" ? -1 : 1;
      vals.push({ dec: sign * (Math.abs(deg) + mins / 60), hem });
    }
    if (validDdm && vals.length === 2) {
      const [p1, p2] = vals;
      const swap = ["E", "W", "O"].includes(p1.hem) || ["N", "S"].includes(p2.hem);
      const lat = swap ? p2.dec : p1.dec;
      const lon = swap ? p1.dec : p2.dec;
      if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
        return { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)), format: "DDM" };
      }
    }
  }

  // 5A. Grados Decimales con coma: "7,945; -75,205" o "7,945 -75,205"
  const mComma = text.match(
    /^\s*(?:lat(?:itud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3},\d+)\s*[°º]?\s*([NSEWO])?\s*[;/\s]+\s*(?:lon(?:gitud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3},\d+)\s*[°º]?\s*([NSEWO])?\s*$/i
  );
  if (mComma) {
    const h1 = (mComma[1] || mComma[3] || "").toUpperCase();
    const h2 = (mComma[4] || mComma[6] || "").toUpperCase();
    let v1 = Number(mComma[2].replace(",", "."));
    let v2 = Number(mComma[5].replace(",", "."));
    if (["S", "W", "O"].includes(h1)) v1 = -Math.abs(v1);
    if (["S", "W", "O"].includes(h2)) v2 = -Math.abs(v2);
    const swap = ["E", "W", "O"].includes(h1) || ["N", "S"].includes(h2);
    const lat = swap ? v2 : v1;
    const lon = swap ? v1 : v2;
    if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
      return { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)), format: "Decimal (coma)" };
    }
  }

  // 5B. Grados Decimales estándar (incluye prefijos lat/lon o hemisferios N/S/E/W/O)
  const mDec = text.match(
    /^\s*(?:lat(?:itud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3}(?:\.\d+)?)\s*[°º]?\s*([NSEWO])?\s*[,;/\s]+\s*(?:lon(?:gitud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3}(?:\.\d+)?)\s*[°º]?\s*([NSEWO])?\s*$/i
  );
  if (mDec && (mDec[2].includes(".") || mDec[5].includes(".") || mDec[1] || mDec[3] || mDec[4] || mDec[6])) {
    const h1 = (mDec[1] || mDec[3] || "").toUpperCase();
    const h2 = (mDec[4] || mDec[6] || "").toUpperCase();
    let v1 = Number(mDec[2]);
    let v2 = Number(mDec[5]);
    if (["S", "W", "O"].includes(h1)) v1 = -Math.abs(v1);
    if (["S", "W", "O"].includes(h2)) v2 = -Math.abs(v2);
    const swap = ["E", "W", "O"].includes(h1) || ["N", "S"].includes(h2);
    const lat = swap ? v2 : v1;
    const lon = swap ? v1 : v2;
    if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
      return { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)), format: "Decimal WGS84" };
    }
  }

  return null;
}

function decimalToDms(deg, isLat) {
  const abs = Math.abs(Number(deg) || 0);
  const d = Math.floor(abs);
  const mFloat = (abs - d) * 60;
  const m = Math.floor(mFloat);
  const s = ((mFloat - m) * 60).toFixed(1);
  const hem = isLat ? (deg >= 0 ? "N" : "S") : (deg >= 0 ? "E" : "W");
  return `${d}°${String(m).padStart(2, "0")}'${String(s).padStart(4, "0")}"${hem}`;
}

function updateDmsTelemetry() {
  const lat = Number(document.getElementById("inpLat").value);
  const lon = Number(document.getElementById("inpLon").value);
  const el = document.getElementById("dmsTelemetryBar");
  if (el && !isNaN(lat) && !isNaN(lon)) {
    el.textContent = `${decimalToDms(lat, true)} · ${decimalToDms(lon, false)}`;
  }
}

/* ============================================================================
   4. Ejecución del Motor Analítico y Renderizado de Resultados
   ============================================================================ */
function activateStep(stepNum) {
  document.querySelectorAll(".step-btn").forEach((b) => b.classList.toggle("active", b.dataset.step === String(stepNum)));
  document.querySelectorAll(".step-pane").forEach((p) => p.classList.toggle("active", p.id === `step-${stepNum}`));

  const sel = document.getElementById("selRasterLayer");
  if (stepNum === "2") sel.value = "idx_arcilla";
  else if (stepNum === "4") sel.value = "ml_clusters";
  else if (stepNum === "5") sel.value = "favorability";
  else if (stepNum === "6" || stepNum === "7") sel.value = "gold_hotspots";
  syncQuickLayerPills(sel.value);
  updateActiveRasterOverlay();
  updateLegendForLayer(sel.value);
}

function toggleGroup(group, visible) {
  if (visible) {
    if (!map.hasLayer(group)) map.addLayer(group);
  } else {
    if (map.hasLayer(group)) map.removeLayer(group);
  }
}

async function checkHealth() {
  try {
    const r = await fetch("/api/health");
    const data = await r.json();
    const dot = document.getElementById("cloudStatusDot");
    if (data.supabase?.connected) {
      dot.classList.remove("offline");
      dot.classList.add("online");
    }
  } catch (err) {
    console.warn("Verificación de salud API:", err);
  }
}

async function loadCatalog() {
  const r = await fetch("/api/catalog");
  state.catalog = await r.json();

  const presetSel = document.getElementById("presetSelect");
  presetSel.innerHTML = (state.catalog.presets || [])
    .map((p) => `<option value="${p.id}">${p.name}</option>`)
    .join("");

  const modelHtml = Object.entries(state.catalog.deposit_models || {})
    .map(([k, v]) => `<option value="${k}">${v.label}</option>`)
    .join("");

  const depSel = document.getElementById("inpDepositModel");
  const depQuick = document.getElementById("inpDepositModelQuick");
  depSel.innerHTML = modelHtml;
  depQuick.innerHTML = modelHtml;
  depSel.value = "auto_dual";
  depQuick.value = "auto_dual";
  updateDepositDescription();

  const yoloEl = document.getElementById("yoloCatalogList");
  yoloEl.innerHTML = (state.catalog.yolo_models || [])
    .map(
      (y) => `<div class="cluster-card">
        <div class="row-between"><strong>${y.model}</strong><span class="pill">mAP ${y.precision_map}</span></div>
        <div style="margin-top:3px;color:var(--text-muted);">${y.use_case}</div>
      </div>`
    )
    .join("");
}

function updateDepositDescription() {
  const k = document.getElementById("inpDepositModel").value;
  const cfg = state.catalog?.deposit_models?.[k];
  document.getElementById("depositModelDesc").textContent = cfg ? cfg.description : "";
}

function getSelectedStackKeys() {
  const checked = Array.from(document.querySelectorAll(".chk-stack-band:checked")).map((c) => c.value);
  return checked.length >= 2 ? checked : null;
}

function buildAnalysisPayload(customProjectName = null) {
  const presetId = document.getElementById("presetSelect").value;
  const presetObj = (state.catalog?.presets || []).find((p) => p.id === presetId);
  const lat = Number(document.getElementById("inpLat").value);
  const lon = Number(document.getElementById("inpLon").value);
  const sameAsPreset = presetObj && Math.abs(presetObj.lat - lat) < 0.01 && Math.abs(presetObj.lon - lon) < 0.01;

  return {
    preset_id: sameAsPreset ? presetId : null,
    project_name: customProjectName || (sameAsPreset ? presetObj.name : null),
    lat,
    lon,
    roi_size_km: Number(document.getElementById("inpRoiKm").value),
    sensor_mode: document.getElementById("inpSensorMode").value,
    start_date: document.getElementById("inpStartDate").value,
    end_date: document.getElementById("inpEndDate").value,
    cloud_cover_max: Number(document.getElementById("inpCloudMax").value),
    mask_vegetation: document.getElementById("chkMaskVeg").checked,
    ndvi_threshold: Number(document.getElementById("inpNdviThr").value),
    mask_water: document.getElementById("chkMaskWater").checked,
    mask_shadows: document.getElementById("chkMaskShadow").checked,
    mask_urban: document.getElementById("chkMaskUrban")?.checked ?? true,
    norm_method: document.getElementById("inpNormMethod").value,
    selected_stack_keys: getSelectedStackKeys(),
    ml_method: document.getElementById("inpMlMethod").value,
    n_clusters: Number(document.getElementById("inpClusters").value),
    apply_majority_filter: document.getElementById("chkMajority").checked,
    majority_window: Number(document.getElementById("inpMajorityWin").value),
    apply_sieve_filter: document.getElementById("chkSieve").checked,
    sieve_min_pixels: Number(document.getElementById("inpSievePx").value),
    training_samples: state.userSamples,
    deposit_model: state.userOverrodeGoldType ? (document.getElementById("inpDepositModel").value || "auto_dual") : "auto_dual",
    polygon_geojson: state.customPolygonGeoJson || null,
    greenfield_mode: document.getElementById("chkGreenfield")?.checked ?? false,
    field_samples: state.fieldSamples || [],
    strict_nan: document.getElementById("chkStrictNan").checked,
    strict_evidence_mask: document.getElementById("chkStrictEvidence")?.checked ?? true,
    target_threshold: Number(document.getElementById("inpTargetThr").value),
    min_target_area_ha: Number(document.getElementById("inpMinAreaHa").value),
    validation_buffer_m: Number(document.getElementById("inpValBuffer").value),
    save_to_cloud: true,
  };
}

function startLoadingProgress() {
  const loader = document.getElementById("loadingOverlay");
  const txt = document.getElementById("loadingStepText");
  const bar = document.getElementById("loadingProgressBar");
  loader.classList.remove("hidden");

  const steps = [
    [24, "Leyendo reflectancia orbital real de 16 bits (Sentinel-2 L2A COG BOA + máscara SCL)..."],
    [50, "Descargando DEM radar Copernicus GLO-30 (30 m) y consultando SGC / ANM..."],
    [74, "Calculando cocientes mineralógicos con compuerta física y clasificación IA..."],
    [92, "Delimitando focos de oro en afloramientos reales y auditando trazabilidad..."],
  ];
  let idx = 0;
  bar.style.width = "16%";
  txt.textContent = steps[0][1];
  clearInterval(state.loadingTimer);
  state.loadingTimer = setInterval(() => {
    if (idx < steps.length) {
      bar.style.width = `${steps[idx][0]}%`;
      txt.textContent = steps[idx][1];
      idx++;
    }
  }, 420);
}

function stopLoadingProgress() {
  clearInterval(state.loadingTimer);
  document.getElementById("loadingProgressBar").style.width = "100%";
  setTimeout(() => {
    document.getElementById("loadingOverlay").classList.add("hidden");
  }, 140);
}

async function runPipeline(customName = null) {
  hideMobilePinAnalyzeBar();
  if (isMobileViewport() && state.mobileView !== "map") {
    switchMobileView("map");
  }
  startLoadingProgress();
  try {
    const cleanName = typeof customName === "string" ? customName : null;
    const payload = buildAnalysisPayload(cleanName);
    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    state.analysis = data;
    renderAllAnalysisViews(data);
  } catch (err) {
    console.error("Error ejecutando análisis GeoAuV2:", err);
    showToast("Error procesando el cuadrante: " + err.message);
  } finally {
    stopLoadingProgress();
  }
}

function renderAllAnalysisViews(data) {
  const prosp = data.prospectivity_summary;
  const val = data.validation;
  const diag = data.diagnostics;
  const targets = data.targets || [];
  const p1Count = targets.filter((t) => t.priority_code === "P1").length;
  const freeCount = targets.filter((t) => t.is_free_area !== false).length;

  // 1. KPIs Izquierdos
  const kpiMpi = document.getElementById("kpiMpi");
  kpiMpi.textContent = `${prosp.mpi} (${prosp.classification_code})`;
  kpiMpi.style.color = prosp.classification_color;
  document.getElementById("kpiClass").textContent = prosp.classification_label;
  document.getElementById("kpiTargets").textContent = `${targets.length} (${p1Count} P1)`;
  document.getElementById("kpiAreaPct").textContent = `${freeCount} en Área Libre ANM`;
  document.getElementById("kpiKappa").textContent = `κ ${val.kappa}`;
  document.getElementById("kpiGain").textContent = `Ganancia ${val.spatial_gain}×`;

  // 2. Drawer Derecho: Resumen Ejecutivo Hero + Radar 4 Pilares + Corte A–B
  const areaLabel = data.metadata.is_custom_polygon
    ? `Lote (${formatHaLabel(data.metadata.roi_area_ha)})`
    : `${formatRoiSizeLabel(data.metadata.roi_size_km)} (${data.metadata.roi_area_ha || ""} ha)`;
  document.getElementById("execZoneSubtitle").textContent = `${data.metadata.roi_name} · ${areaLabel}`;
  const mSearchLbl = document.getElementById("mobileSearchLabel");
  if (mSearchLbl && data.metadata) {
    const rName = data.metadata.roi_name || "";
    mSearchLbl.textContent = rName === "Coordenada GPS"
      ? `${Number(data.metadata.center_lat).toFixed(4)}, ${Number(data.metadata.center_lon).toFixed(4)}`
      : rName;
    mSearchLbl.classList.add("has-value");
  }
  const coordsHint = document.getElementById("simpleCoordsHint");
  if (coordsHint) {
    coordsHint.textContent = `Centro actual: ${Number(data.metadata.center_lat).toFixed(4)}, ${Number(data.metadata.center_lon).toFixed(4)} (clic en mapa para mover)`;
  }
  const heroVal = document.getElementById("heroMpiVal");
  heroVal.textContent = Math.round(prosp.mpi);
  heroVal.style.color = prosp.classification_color;
  const qBadge = document.getElementById("heroClassBadge");
  qBadge.textContent = `Categoría ${prosp.classification_code} · Confianza ${prosp.confidence}`;
  qBadge.style.borderColor = prosp.classification_color;
  qBadge.style.color = prosp.classification_color;
  document.getElementById("heroClassLabel").textContent = prosp.classification_label;

  const aluvBadge = diag.alluvial_mining_active_pct >= 0.4
    ? `<span class="pill">🌊 Aluvial Activo ${diag.alluvial_mining_active_pct}%</span>`
    : "";
  document.getElementById("heroQuickTags").innerHTML = `
    <span class="pill">🎯 ${targets.length} Focos (${p1Count} P1)</span>
    <span class="legal-pill free">🟢 ${freeCount} Libres</span>
    ${aluvBadge}
  `;
  document.getElementById("opticalSourceBadge").textContent = (diag.optical_source || "Sin Nubes HD").slice(0, 26);

  drawFourPillarRadar(prosp.component_scores);
  drawCrossSectionProfile();
  renderSimpleVerdictAndColorScale(data);
  syncSimpleHoverPlaceholder(true);
  syncSimpleSelectorsFromTechnical();
  syncQuickPresetChips(data.metadata?.preset_id || null);
  renderTargetCardsList(targets, "execHotspotsList", 6);
  renderTargetCardsList(targets, "targetsList", 25);

  // 3. Paso 1 + Drawer Derecho: Apartados Informativos '¿Qué se está usando?' y Cobertura Observable
  renderTransparencySections(data);

  const ms = diag.mask_stats || {};
  document.getElementById("cascadeBadges").innerHTML = `
    <span class="pill">${diag.cog_real ? "🟢 COG 16-bit Real" : "🟡 Respaldo Óptico"}</span>
    <span class="pill">SWIR: ${diag.aster_swir_available ? "Archivo ASTER 14B" : "Sentinel-2 L2A Real"}</span>
    <span class="pill">Roca Observable: ${ms.valid_rock_soil_pct || 0}%</span>
  `;
  document.getElementById("cascadeLogs").innerHTML = (diag.cascade_logs || [])
    .map((l) => `<li>${l}</li>`)
    .join("");

  // 4. Paso 2: Índices e Histograma
  const idxSel = document.getElementById("selIndexInspect");
  const prevVal = idxSel.value;
  const idxKeys = Object.keys(data.indices_stats || {});
  idxSel.innerHTML = idxKeys
    .map((k) => `<option value="${k}">${data.indices_stats[k].name} (${k})</option>`)
    .join("");
  if (idxKeys.includes(prevVal)) idxSel.value = prevVal;
  renderSelectedIndexStats();

  // 5. Paso 3: Stack Multibanda IA
  const stInfo = data.stack_info;
  document.getElementById("stackMetaBox").textContent =
    `Matriz activa: ${stInfo.dimensions.join(" × ")} (${stInfo.bands_count} capas · ${stInfo.memory_kb} KB)`;
  document.getElementById("stackCheckList").innerHTML = idxKeys
    .filter((k) => k !== "ndwi")
    .map((k) => {
      const checked = stInfo.selected_keys.includes(k) ? "checked" : "";
      const st = data.indices_stats[k];
      return `<label class="stack-item">
        <span><input type="checkbox" class="chk-stack-band" value="${k}" ${checked}/> <strong>${st.name}</strong></span>
        <span class="pill">${st.sensor}</span>
      </label>`;
    })
    .join("");

  // 6. Paso 4: IA / Machine Learning
  const ml = data.ml_summary;
  const sim = ml.spectral_similarity || {};
  document.getElementById("spectralSimBox").innerHTML =
    `<strong>Similitud Espectral con Minas Ancla:</strong> Coherencia LOO <code>${sim.loo_coherence ?? "--"}</code> · Δ Fondo <code>${sim.discrimination_delta ?? "--"}</code><br><small>${sim.verdict || ""}</small>`;

  const accBox = document.getElementById("mlAccuracyBox");
  if (ml.accuracy_metrics) {
    const am = ml.accuracy_metrics;
    accBox.innerHTML = `<div class="mini-stats-grid" style="margin-top:6px;">
      <div class="mini-stat"><span>Precisión OA</span><strong>${(am.overall_accuracy * 100).toFixed(1)}%</strong></div>
      <div class="mini-stat"><span>Kappa IA</span><strong>${am.kappa}</strong></div>
      <div class="mini-stat"><span>Entrenamiento</span><strong>${am.training_samples} px</strong></div>
    </div>`;
  } else {
    accBox.innerHTML = "";
  }

  document.getElementById("mlClustersList").innerHTML = (ml.clusters || [])
    .map(
      (c) => `<div class="cluster-card" style="border-left:4px solid ${c.color};">
        <div class="row-between">
          <strong>#${c.cluster_id} · ${c.geological_zone}</strong>
          <span>${c.area_pct}%</span>
        </div>
        <div style="color:var(--text-muted);margin-top:2px;">Confianza: ${c.confidence} · ${c.pixel_count} píxeles</div>
      </div>`
    )
    .join("");

  // 7. Paso 5: Favorabilidad Mineral
  document.getElementById("weightSourceLbl").textContent = data.favorability_info.weight_source;
  document.getElementById("activeWeightsBars").innerHTML = Object.entries(data.favorability_info.weights_normalized || {})
    .map(([k, w]) => {
      const pct = Math.round(w * 100);
      const nm = data.indices_stats[k]?.name || k;
      return `<div class="bar-row">
        <div class="row-between"><span>${nm}</span><strong>${pct}%</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
      </div>`;
    })
    .join("");

  // 8. Paso 6: Pilares + SGC/ANM
  const cs = prosp.component_scores || {};
  const compMap = [
    ["Alteración Espectral / Aluvial", cs.spectral || 0],
    ["Control Estructural & Relieve DEM", cs.structural || 0],
    ["Geología y Metalogenia SGC", cs.geological_sgc || 0],
    ["Respuesta Geofísica Regional", cs.geophysical || 0],
  ];
  document.getElementById("componentScoresBars").innerHTML = compMap
    .map(
      ([lbl, valNum]) => `<div class="bar-row">
        <div class="row-between"><span>${lbl}</span><strong>${valNum}/100</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, valNum)}%"></div></div>
      </div>`
    )
    .join("");

  const stStats = prosp.structural_stats || {};
  document.getElementById("structuralSummaryBox").innerHTML = `
    <div class="mini-stat"><span>Elevación</span><strong>${stStats.elevation_min_m}–${stStats.elevation_max_m} m</strong></div>
    <div class="mini-stat"><span>Pendiente Media</span><strong>${stStats.slope_mean_deg}°</strong></div>
    <div class="mini-stat"><span>Densidad Estruct.</span><strong>${stStats.lineament_density_mean}</strong></div>
  `;

  const sgc = data.sgc_metrics || {};
  const leg = data.legal_status || {};
  document.getElementById("sgcAnmSummary").innerHTML = `
    <p class="muted-note"><strong>Fallas SGC:</strong> ${sgc.fault_count} trazas (más cercana: ${sgc.nearest_fault_km} km · densidad ${sgc.fault_density_km_km2} km/km²)</p>
    <p class="muted-note"><strong>Referencia Aurífera:</strong> ${sgc.nearest_deposit_name || "Área de exploración"} ${sgc.known_gold_grade_gt ? `(${sgc.known_gold_grade_gt} g/t Au)` : ""}</p>
    <p class="muted-note"><strong>Ambiente Geológico:</strong> ${sgc.deposit_type_detected}</p>
    <p class="muted-note"><strong>Catastro Minero ANM:</strong> <span style="color:var(--accent);">${leg.status_summary}</span></p>
  `;

  // 9. Paso 8: Validación Estadística
  document.getElementById("valLandisBadge").innerHTML =
    `<strong>Concordancia Kappa = ${val.kappa}:</strong> ${val.kappa_interpretation}<br><small>Proyección métrica: EPSG:${val.utm_epsg} · ${val.validation_mode}</small>`;
  document.getElementById("valMetricsGrid").innerHTML = `
    <div class="mini-stat"><span>Precisión OA</span><strong>${(val.overall_accuracy * 100).toFixed(1)}%</strong></div>
    <div class="mini-stat"><span>F1-Score</span><strong>${val.f1_score}</strong></div>
    <div class="mini-stat"><span>Ganancia Espacial</span><strong>${val.spatial_gain}×</strong></div>
    <div class="mini-stat"><span>Tasa Captura</span><strong>${val.capture_rate_pct}%</strong></div>
    <div class="mini-stat"><span>Precisión Pos.</span><strong>${(val.precision * 100).toFixed(1)}%</strong></div>
    <div class="mini-stat"><span>Área Blanca</span><strong>${val.target_area_pct_of_roi}%</strong></div>
  `;
  const cm = val.confusion_matrix || {};
  document.getElementById("valConfusionTable").innerHTML = `
    <table class="data-table">
      <thead><tr><th>Real \\ Predicho</th><th>En Foco Aurífero</th><th>Fondo Estéril</th></tr></thead>
      <tbody>
        <tr><td><strong>Yacimiento / Control (+)</strong></td><td>TP = <b>${cm.tp}</b></td><td>FN = ${cm.fn}</td></tr>
        <tr><td><strong>Fondo Aleatorio (–)</strong></td><td>FP = ${cm.fp}</td><td>TN = <b>${cm.tn}</b></td></tr>
      </tbody>
    </table>
  `;
  document.getElementById("valControlPoints").innerHTML = (val.control_points || [])
    .map(
      (cp) => `<div class="cluster-card">
        <div class="row-between">
          <strong>${cp.name}</strong>
          <span style="color:${cp.captured ? "var(--success)" : "#ef4444"};font-weight:700;">
            ${cp.captured ? "✓ Capturado" : "✕ Fuera"} (${cp.distance_to_target_m} m)
          </span>
        </div>
        <small style="color:var(--text-muted);">${cp.source} · (${cp.lat}, ${cp.lon})</small>
      </div>`
    )
    .join("");

  // 10. Paso 9: Plan Operativo & GEE
  document.getElementById("geoaiPlanBox").innerHTML = (data.geoai_plan?.phases || [])
    .map(
      (ph) => `<div class="cluster-card">
        <strong style="color:var(--accent);">${ph.phase}</strong>
        <ul class="diag-list">${ph.actions.map((a) => `<li>${a}</li>`).join("")}</ul>
      </div>`
    )
    .join("");
  if (data.gee_script_default?.code) {
    document.getElementById("geeCodeBox").textContent = data.gee_script_default.code;
  }

  // 11. Renderizar Geometrías, Pines Pulsantes y Capas Ráster en el Mapa
  renderMapLayers(data);
}

function renderSimpleVerdictAndColorScale(data) {
  const prosp = data.prospectivity_summary || {};
  const gv = prosp.gold_verdict || {};
  const lvl = (gv.level_code || "SIN_EVIDENCIA").toLowerCase();

  const headlineEl = document.getElementById("verdictHeadline");
  if (headlineEl) {
    headlineEl.textContent = gv.headline || "Resultado no disponible";
    headlineEl.className = `verdict-banner ${lvl}`;
  }

  const pctVal = Number(gv.score_pct ?? prosp.mpi ?? 0);
  const pctStr = `${pctVal.toFixed(0)}%`;
  const scorePctEl = document.getElementById("verdictScorePct");
  if (scorePctEl) scorePctEl.textContent = pctStr;

  const meterEl = document.getElementById("verdictMeterFill");
  if (meterEl) {
    meterEl.style.width = `${Math.min(100, Math.max(3, pctVal))}%`;
    meterEl.className = `verdict-meter-fill ${lvl}`;
  }

  const plainEl = document.getElementById("verdictPlainText");
  if (plainEl) {
    plainEl.textContent = gv.plain_explanation || prosp.classification_label || "";
  }

  // Insignia de conteo en barra inferior y píldora flotante móvil
  const targets = data.targets || [];
  const resBadge = document.getElementById("mnavResultBadge");
  if (resBadge) {
    if (targets.length > 0) {
      resBadge.textContent = String(targets.length);
      resBadge.classList.remove("hidden");
    } else {
      resBadge.textContent = "0";
      resBadge.classList.add("hidden");
    }
  }
  const mvpDot = document.getElementById("mvpDot");
  const mvpText = document.getElementById("mvpText");
  const focosTxt = targets.length === 1 ? "1 foco" : `${targets.length} focos`;
  const isSinEvid = lvl === "sin_evidencia" || (!gv.has_gold_evidence && pctVal < 25 && targets.length === 0);
  if (mvpDot) {
    mvpDot.style.background = gv.semaphore_color || prosp.classification_color || (isSinEvid ? "#64748b" : "#f59e0b");
  }
  if (mvpText) {
    mvpText.textContent = isSinEvid
      ? `Sin evidencia · ${focosTxt}`
      : `${pctStr} · ${focosTxt}`;
  }
  updateMobileVerdictPillVisibility();

  // Tarjeta Hero Minimalista + Acordeón de Detalle para Mobile (#mobileResultHero)
  const leg = data.legal_status || {};
  const subM = prosp.subsurface_summary || {};
  const sgcM = data.sgc_metrics || {};
  const nRunapAll = Number(leg.environmental_restrictions_count || 0) + Number(leg.ethnic_restricted_count || 0);
  const mrhScore = document.getElementById("mrhScore");
  const mrhTitle = document.getElementById("mrhTitle");
  const mrhChips = document.getElementById("mrhChips");
  const mDetailBody = document.getElementById("mobileDetailBody");

  const shortTitles = {
    muy_alta: "Evidencia Muy Alta de Oro",
    alta: "Evidencia Alta de Oro",
    moderada: "Evidencia Moderada de Oro",
    baja: "Indicios Bajos de Oro",
    sin_evidencia: "Sin Evidencia de Oro",
  };
  if (mrhScore) {
    mrhScore.textContent = pctStr;
    const scColor = gv.semaphore_color || prosp.classification_color || (isSinEvid ? "#64748b" : "#f59e0b");
    mrhScore.style.borderColor = scColor;
  }
  if (mrhTitle) {
    mrhTitle.textContent = shortTitles[lvl] || (gv.headline || prosp.classification_label || "Estudio completado");
  }
  if (mrhChips) {
    const sMpiVal = Math.round(Number(subM.subsurface_mpi || 0));
    const chipsArr = [`<span class="mrh-chip">🎯 ${focosTxt}</span>`];
    if (sMpiVal > 0) chipsArr.push(`<span class="mrh-chip">🧭 Subsuelo ${sMpiVal}%</span>`);
    chipsArr.push(
      nRunapAll > 0
        ? `<span class="mrh-chip warn">⛔ Alerta RUNAP</span>`
        : `<span class="mrh-chip ok">🟢 Libre RUNAP</span>`
    );
    mrhChips.innerHTML = chipsArr.join("");
  }
  if (mDetailBody) {
    const parts = [];
    if (gv.plain_explanation) parts.push(`<div>${escapeHtmlStr(gv.plain_explanation)}</div>`);
    if (subM.subsurface_verdict_label) {
      parts.push(`<div><strong>Subsuelo:</strong> ${escapeHtmlStr(subM.subsurface_verdict_label)} · ${subM.paleochannel_area_ha ?? 0} ha · Terraza +${subM.hand_mean_m ?? "--"} m</div>`);
    }
    if (sgcM.dominant_lithology) {
      parts.push(`<div><strong>Roca Caja (SGC):</strong> ${escapeHtmlStr(sgcM.dominant_lithology)} (${escapeHtmlStr(sgcM.lithology_class || "Moderada")})</div>`);
    }
    if (leg.status_summary) {
      parts.push(`<div><strong>Catastro ANM:</strong> ${escapeHtmlStr(leg.status_summary)}</div>`);
    }
    mDetailBody.innerHTML = parts.join("") || "<div>Sin observaciones adicionales.</div>";
  }

  // Píldora Subsuelo & Paleocanales (JRC + HAND + SAR)
  const subPill = document.getElementById("verdictSubsurfacePill");
  if (subPill) {
    if (subM.subsurface_verdict_label) {
      const sMpi = Number(subM.subsurface_mpi || 0);
      const sCls = sMpi >= 55 ? "favorable" : (sMpi < 30 ? "desfavorable" : "");
      const sensorsTag = [
        subM.jrc_available ? "JRC 1984–2020" : null,
        "HAND Terrazas",
        subM.sar_available ? "Radar SAR S1" : null,
      ].filter(Boolean).join(" + ");
      subPill.className = `verdict-subpill ${sCls}`;
      subPill.innerHTML = `🧭 <strong>Subsuelo y Paleocanales (${sensorsTag}):</strong> ${subM.subsurface_verdict_label} · <strong>${subM.paleochannel_area_ha ?? 0} ha</strong> (MPI Subsuelo: ${sMpi.toFixed(0)}%)`;
      subPill.classList.remove("hidden");
    } else {
      subPill.classList.add("hidden");
    }
  }

  const depModelUsed = data.favorability_info?.deposit_model || "";
  const aluvActive = Number(data.diagnostics?.alluvial_mining_active_pct || 0);
  const needsDualHint =
    !["auto_dual", "aluvial_placer"].includes(depModelUsed) &&
    (aluvActive >= 3.0 || Boolean(sgcM.alluvial_geology_present));
  const lithoPill = document.getElementById("verdictLithoPill");
  if (lithoPill) {
    if (sgcM.dominant_lithology) {
      const lc = (sgcM.lithology_class || "Moderada").toLowerCase();
      const cls = lc.includes("favorable") && !lc.includes("desfavorable")
        ? "favorable"
        : ((lc.includes("desfavorable") || lc.includes("estéril")) ? "desfavorable" : "");
      lithoPill.className = `verdict-subpill ${cls}`;
      const hintBtn = needsDualHint
        ? `<div style="margin-top:6px;"><button type="button" class="btn-xs" onclick="window.switchToAutoDual()">🌊 Zona aluvial detectada → Cambiar a Automático Dual</button></div>`
        : "";
      lithoPill.innerHTML = `🪨 <strong>Roca Caja (SGC):</strong> ${sgcM.dominant_lithology} · <em>${sgcM.lithology_class || "Moderada"}</em>${hintBtn}`;
      lithoPill.classList.remove("hidden");
    } else {
      lithoPill.classList.add("hidden");
    }
  }

  const envEl = document.getElementById("verdictEnvAlert");
  if (envEl) {
    const nRunap = Number(leg.environmental_restrictions_count || 0);
    const nEth = Number(leg.ethnic_restricted_count || 0);
    if (nRunap > 0 || nEth > 0) {
      envEl.className = "verdict-env-alert";
      envEl.innerHTML = `⛔ <strong>Restricción Legal / Ambiental:</strong> ${leg.environmental_alert || "Traslape con área protegida RUNAP o zona restringida."}`;
      envEl.classList.remove("hidden");
    } else {
      envEl.className = "verdict-env-alert clear";
      envEl.innerHTML = `🟢 <strong>Estado Ambiental (RUNAP):</strong> Sin áreas protegidas nacionales superpuestas en esta zona.`;
      envEl.classList.remove("hidden");
    }
  }

  const rowsWrap = document.getElementById("colorScaleRowsWrap");
  if (rowsWrap) {
    const tiers = prosp.color_scale_tiers || [];
    rowsWrap.innerHTML = tiers
      .map((t) => {
        const wBar = t.pct_of_roi > 0 ? Math.min(100, Math.max(3, Number(t.pct_of_roi))) : 0;
        const borderStyle = t.tier_id === "muy_alta" ? "border:1.5px solid #fde047;" : "";
        const isEmptyRow = Number(t.area_ha || 0) <= 0;
        return `<div class="color-tier-row" data-tier-id="${t.tier_id || ""}" data-empty="${isEmptyRow}">
          <div class="color-tier-top">
            <span class="color-swatch-pill">
              <i class="swatch-dot" style="background:${t.color_hex};${borderStyle}"></i>
              <span>${t.label}</span>
            </span>
            <span class="color-tier-pct">${t.area_ha} ha (${Number(t.pct_of_roi).toFixed(1)}%)</span>
          </div>
          <div class="color-tier-bar-track">
            <div class="color-tier-bar-fill" style="width:${wBar}%;background:${t.color_hex};"></div>
          </div>
          <div class="color-tier-sub">
            <span>Escala ${t.range_label} · ${t.meaning}</span>
          </div>
        </div>`;
      })
      .join("");
  }
}

function renderTargetCardsList(targets, containerId, maxCount) {
  const wrap = document.getElementById(containerId);
  if (!wrap) return;
  if (!targets || targets.length === 0) {
    wrap.innerHTML = `<div class="info-banner">No se delimitaron puntos críticos de oro sobre el umbral en esta zona (terreno sin evidencia mineral continua).</div>`;
    return;
  }

  wrap.innerHTML = targets
    .slice(0, maxCount)
    .map((t) => {
      const pkLat = t.peak_lat ?? t.lat;
      const pkLon = t.peak_lon ?? t.lon;
      const pct = Math.round(t.score_max * 100);
      const isEnvRestr = Boolean(t.is_env_restricted);
      const isFree = !isEnvRestr && t.is_free_area !== false;
      const legClass = isEnvRestr ? "restricted" : (isFree ? "free" : "titled");
      const legIcon = isEnvRestr ? "⛔" : (isFree ? "🟢" : "🔵");
      const gmaps = `https://www.google.com/maps?q=${pkLat},${pkLon}`;
      const tierBadge = pct >= 80 ? "🔴 Muy Alta" : (pct >= 68 ? "🟠 Alta" : (pct >= 55 ? "🟡 Media" : "🟢 Baja"));
      return `<div class="target-card" style="border-left-color:${t.color}" onclick="zoomToTarget(${pkLat}, ${pkLon})">
        <div class="row-between">
          <strong>🎯 ${t.id || "#" + t.rank} · ${tierBadge} (${pct}%)</strong>
          <span class="pill">${t.area_ha} ha</span>
        </div>
        <div class="row-between" style="margin-top:4px;">
          <span style="color:var(--text-muted);font-size:10.5px;">${t.dominant_alteration}</span>
          <span class="legal-pill ${legClass}">${legIcon} ${t.legal_state || "Área Libre"}</span>
        </div>
        <div class="mono" style="font-size:10.5px;color:var(--accent);margin-top:4px;">
          GPS: ${pkLat.toFixed(5)}, ${pkLon.toFixed(5)}
        </div>
        <div class="target-actions" onclick="event.stopPropagation();">
          <button type="button" class="btn-xs" onclick="zoomToTarget(${pkLat}, ${pkLon})">🔍 Ver</button>
          <button type="button" class="btn-xs" onclick="copyGpsPair(${pkLat}, ${pkLon}, '${t.id || t.rank}')">📋 Copiar GPS</button>
          <button type="button" class="btn-xs expert-only" onclick="profileAcrossPoint(${pkLat}, ${pkLon}, '${t.id || t.rank}')">📈 Corte A–B</button>
          <a href="${gmaps}" target="_blank" rel="noopener" class="btn-xs" style="text-decoration:none;">🧭 Maps ↗</a>
        </div>
      </div>`;
    })
    .join("");
}

window.zoomToTarget = function (lat, lon) {
  if (window.innerWidth <= 960) {
    switchMobileView("map");
  }
  setTimeout(() => {
    map.flyTo([lat, lon], 16, { duration: 0.75 });
  }, 80);
};

window.switchToAutoDual = function () {
  document.getElementById("inpDepositModel").value = "auto_dual";
  document.getElementById("inpDepositModelQuick").value = "auto_dual";
  updateDepositDescription();
  syncSimpleSelectorsFromTechnical();
  runPipeline();
};

/* ============================================================================
   4B. Transparencia Metodológica en Vivo ('¿Qué se está usando?')
   ============================================================================ */
function renderCoverageStackedBarHtml(surf) {
  const s = surf || {};
  const rock = Math.max(0, Number(s.valid_rock_soil_pct || 0));
  const veg = Math.max(0, Number(s.vegetation_masked_pct || 0));
  const cloud = Math.max(0, Number(s.cloud_nodata_pct || 0));
  const urban = Math.max(0, Number(s.urban_masked_pct || 0));
  const water = Math.max(0, Number(s.water_masked_pct || 0) + Number(s.shadow_masked_pct || 0));
  const sum = Math.max(rock + veg + cloud + urban + water, 1);

  const wRock = ((rock / sum) * 100).toFixed(1);
  const wVeg = ((veg / sum) * 100).toFixed(1);
  const wCloud = ((cloud / sum) * 100).toFixed(1);
  const wUrb = (((urban + water) / sum) * 100).toFixed(1);

  const relaxWarn = s.veg_relaxed_warning
    ? `<div style="margin-top:4px;font-size:10px;color:#fbbf24;">⚠️ Dosel muy denso: umbral NDVI adaptado a ${s.effective_ndvi_threshold} para captar claros expuestos.</div>`
    : "";

  return `
    <div class="cov-bar-track" title="Desglose físico de superficie del cuadrante">
      <div class="cov-seg" style="width:${wRock}%;background:#f59e0b;" title="Roca/Suelo Observable: ${rock}%"></div>
      <div class="cov-seg" style="width:${wVeg}%;background:#10b981;" title="Vegetación Enmascarada: ${veg}%"></div>
      <div class="cov-seg" style="width:${wCloud}%;background:#64748b;" title="Nubes/Sombra SCL: ${cloud}%"></div>
      <div class="cov-seg" style="width:${wUrb}%;background:#38bdf8;" title="Agua/Urbano/Sombra: ${(urban + water).toFixed(1)}%"></div>
    </div>
    <div class="cov-legend">
      <span><i class="cov-dot" style="background:#f59e0b;"></i>Roca/Suelo <b>${rock}%</b></span>
      <span><i class="cov-dot" style="background:#10b981;"></i>Bosque <b>${veg}%</b></span>
      <span><i class="cov-dot" style="background:#64748b;"></i>Nubes <b>${cloud}%</b></span>
      ${urban > 0 ? `<span><i class="cov-dot" style="background:#a855f7;"></i>Urbano <b>${urban}%</b></span>` : ""}
    </div>
    ${relaxWarn}
  `;
}

function renderTransparencySections(data) {
  const audit = data.methodology_audit || {};
  const diag = data.diagnostics || {};
  const surf = audit.surface_breakdown || diag.mask_stats || {};
  const isCog = Boolean(audit.cog_real ?? diag.cog_real);

  const dotPill = document.getElementById("tierMiniPill");
  if (dotPill) {
    dotPill.textContent = isCog ? "16b" : "Alt";
    dotPill.classList.toggle("fallback", !isCog);
  }

  const tierBanner = document.getElementById("execTierBanner");
  if (tierBanner) {
    tierBanner.className = "tier-banner" + (isCog ? "" : " fallback");
    const stac = diag.stac_scene || {};
    tierBanner.innerHTML = isCog
      ? `🟢 <strong>Reflectancia Orbital 16-bit Real (COG BOA)</strong><br><span style="font-weight:500;opacity:0.92;">Escena ${stac.scene_id || "Sentinel-2 L2A"} (${stac.date || ""}) + DEM Radar 30m</span>`
      : `🟡 <strong>${audit.data_authenticity_tier || "Mosaico Multitemporal Calibrado"}</strong>`;
  }

  const covHtml = renderCoverageStackedBarHtml(surf);
  const execCov = document.getElementById("execCoverageBarWrap");
  const step1Cov = document.getElementById("step1CoverageBarWrap");
  if (execCov) execCov.innerHTML = covHtml;
  if (step1Cov) step1Cov.innerHTML = covHtml;

  const miniWrap = document.getElementById("execActiveSourcesMini");
  if (miniWrap && audit.sources_active) {
    miniWrap.innerHTML = audit.sources_active
      .slice(0, 5)
      .map(
        (s) => `<div class="source-mini-row">
          <span>${s.category}: <strong style="color:var(--text-main);">${s.name.split("(")[0].trim()}</strong></span>
          <span class="status-chip ${s.status}">${s.badge}</span>
        </div>`
      )
      .join("");
  }

  const step2Strip = document.getElementById("step2UsingStrip");
  if (step2Strip) {
    const eqCount = Object.keys(data.indices_stats || {}).length;
    step2Strip.innerHTML = `<strong>🔬 En uso ahora:</strong> ${eqCount} índices calculados con división segura <code>sdiv</code>, escalamiento <code>${audit.active_filters?.norm_method || "p2_p98"}</code> y compuerta física P90 sobre el <strong>${surf.valid_rock_soil_pct ?? 0}%</strong> de roca/suelo expuesto.`;
  }

  const step5Strip = document.getElementById("step5UsingStrip");
  if (step5Strip) {
    const strictOn = audit.active_filters?.strict_evidence_mask !== false;
    step5Strip.innerHTML = `<strong>⚖️ En uso (${audit.deposit_model_label || ""}):</strong> ${
      strictOn
        ? "Evidencia Estricta ACTIVA — los píxeles bajo bosque denso, nubes SCL o cascos urbanos se conservan como <code>NaN</code> sin inventar blancos."
        : "Modo Extrapolación Estructural activo — proyecta lineamientos bajo cobertura vegetal (menor certeza)."
    }`;
  }

  const optBadge = document.getElementById("opticalSourceBadge");
  if (optBadge) {
    optBadge.textContent = isCog ? "COG 16-bit + DEM 30m" : "Respaldo Óptico";
  }

  if (!document.getElementById("methodologyModal")?.classList.contains("hidden")) {
    renderMethodologyTab(state.activeMethodTab);
  }
}

function openMethodologyModal(defaultTab = "sources") {
  state.activeMethodTab = defaultTab;
  document.querySelectorAll("#methodTabsBar .mtab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mtab === defaultTab);
  });
  renderMethodologyTab(defaultTab);
  document.getElementById("methodologyModal")?.classList.remove("hidden");
}

function renderMethodologyTab(tab) {
  const body = document.getElementById("methodologyModalBody");
  if (!body) return;
  const audit = state.analysis?.methodology_audit;
  const diag = state.analysis?.diagnostics || {};

  if (!audit) {
    body.innerHTML = `<div class="info-banner">Ejecute o espere la finalización del análisis para inspeccionar las fuentes activas en el cuadrante.</div>`;
    return;
  }

  if (tab === "sources") {
    const cards = (audit.sources_active || [])
      .map(
        (s) => `<div class="method-source-card">
          <div class="row-between" style="margin-bottom:5px;">
            <span style="font-size:10.5px;text-transform:uppercase;color:var(--accent);font-weight:800;">${s.category}</span>
            <span class="status-chip ${s.status}">${s.badge}</span>
          </div>
          <div style="font-weight:800;font-size:13px;margin-bottom:4px;">${s.name}</div>
          <div style="color:var(--text-muted);font-size:11.5px;">${s.detail}</div>
        </div>`
      )
      .join("");

    body.innerHTML = `
      <div class="tier-banner ${audit.cog_real ? "" : "fallback"}" style="margin-bottom:10px;">
        <strong>Nivel de Autenticidad Activo:</strong> ${audit.data_authenticity_tier}
      </div>
      ${renderCoverageStackedBarHtml(audit.surface_breakdown)}
      <div class="method-source-grid">${cards}</div>
    `;
    return;
  }

  if (tab === "equations") {
    const eqRows = (audit.active_equations || [])
      .map(
        (eq) => `<tr>
          <td><strong>${eq.name}</strong><br><small style="color:var(--text-muted);">${eq.key}</small></td>
          <td><span class="pill">${eq.sensor}</span></td>
          <td><code class="formula-pill">${eq.formula}</code></td>
          <td>${eq.mineral}</td>
          <td><strong>${eq.weight_pct}%</strong></td>
        </tr>`
      )
      .join("");

    body.innerHTML = `
      <p class="muted-note">
        <strong>Fuente de Ponderación Activa:</strong> ${audit.weight_source}. Todos los cocientes emplean división segura
        <code>sdiv(num, den)</code> (<code>|den| &le; 1e-6 &rarr; NaN</code>) y una <strong>Compuerta Física de Amplitud Mineralógica (P90)</strong>
        que evita inflar terrenos estériles durante el estiramiento por percentiles.
      </p>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>Índice Activo</th><th>Sensor</th><th>Ecuación Física</th><th>Mineral / Ensamblaje</th><th>Peso</th></tr>
          </thead>
          <tbody>${eqRows || "<tr><td colspan='5'>Sin ecuaciones activas</td></tr>"}</tbody>
        </table>
      </div>
    `;
    return;
  }

  if (tab === "ai") {
    const ml = state.analysis?.ml_summary || {};
    const pil = audit.integrated_pillars_pct || {};
    const flt = audit.active_filters || {};
    body.innerHTML = `
      <div class="method-source-grid">
        <div class="method-source-card">
          <div style="font-weight:800;color:var(--accent);margin-bottom:5px;">1. Clasificador IA en Uso</div>
          <p class="muted-note" style="margin:0;">
            <strong>Algoritmo:</strong> ${ml.method || "K-Means++"}<br>
            <strong>Bandas de Entrada:</strong> ${(ml.stack_keys || []).join(", ")}<br>
            <strong>Limpieza Espacial:</strong> Filtro Modal (${flt.mask_vegetation ? "NDVI &le; " + flt.ndvi_threshold : "Sin filtro NDVI"}) + Tamizado Sieve.<br>
            <strong>No Extrapolación:</strong> Los píxeles sin medición mineral válida permanecen en clase <code>0</code> (transparente) o vegetación (<code>6</code>).
          </p>
        </div>
        <div class="method-source-card">
          <div style="font-weight:800;color:var(--accent);margin-bottom:5px;">2. Fusión Difusa–Lineal de 4 Pilares (MPI)</div>
          <p class="muted-note" style="margin:0;">
            • Favorabilidad Espectral Mineral: <strong>${pil.spectral}%</strong><br>
            • Control Morfoestructural DEM 30m: <strong>${pil.structural}%</strong><br>
            • Contexto Geológico y Fallas SGC: <strong>${pil.geological_sgc}%</strong><br>
            • Respuesta Geofísica / Lineamientos Mag.: <strong>${pil.geophysical}%</strong><br>
            <em>Compuerta espectral activa: la topografía nunca genera anomalías por sí sola en roca espectralmente estéril.</em>
          </p>
        </div>
        <div class="method-source-card">
          <div style="font-weight:800;color:var(--accent);margin-bottom:5px;">3. Aislamiento Estricto Veta vs. Aluvial</div>
          <p class="muted-note" style="margin:0;">
            El índice de barras de grava y pozas (<code>ALLUVIAL_POWER</code>, restringido a pendientes &le; 9.5°)
            sólo interviene cuando el modelo seleccionado es <strong>Placeres Aluviales</strong>. En modelos de veta, epitermal o pórfido su aporte es exactamente <strong>0%</strong>.
          </p>
        </div>
        <div class="method-source-card">
          <div style="font-weight:800;color:var(--accent);margin-bottom:5px;">4. Filtro Urbano y Convolución Normalizada</div>
          <p class="muted-note" style="margin:0;">
            Filtro Urbano: <strong>${flt.mask_urban ? "ACTIVO" : "Inactivo"}</strong> · Evidencia Estricta NaN: <strong>${flt.strict_evidence_mask ? "ACTIVA" : "Inactiva"}</strong>.<br>
            Las capas visuales se remuestrean con <code>resample(val&middot;mask)/resample(mask)</code> para no difuminar vetas angostas ni sangrar bordes sobre bosque.
          </p>
        </div>
      </div>
    `;
    return;
  }

  // tab === "scope"
  const sc = audit.prefeasibility_scope || {};
  const directList = (sc.measures_directly || []).map((x) => `<li>${x}</li>`).join("");
  const groundList = (sc.requires_ground_verification || []).map((x) => `<li>${x}</li>`).join("");
  body.innerHTML = `
    <div class="using-strip" style="margin-bottom:10px;">
      <strong>Etapa del Estudio:</strong> ${sc.stage || "Prefactibilidad Temprana y Selección de Blancos"}
    </div>
    <div class="scope-cols">
      <div class="method-source-card" style="border-color:rgba(16,185,129,0.4);">
        <strong style="color:#34d399;font-size:13px;">✅ Lo que el satélite mide directamente con alta fiabilidad</strong>
        <ul class="diag-list" style="margin-top:8px;">${directList}</ul>
      </div>
      <div class="method-source-card" style="border-color:rgba(245,158,11,0.45);">
        <strong style="color:var(--accent-bright);font-size:13px;">🛠️ Lo que exige verificación terrestre obligatoria</strong>
        <ul class="diag-list" style="margin-top:8px;">${groundList}</ul>
      </div>
    </div>
    <p class="muted-note" style="margin-top:12px;padding:9px 11px;background:var(--bg-card);border-radius:8px;border-left:3px solid var(--accent);">
      <strong>Nota de Rigor Geocientífico:</strong> ${sc.disclaimer || ""}
    </p>
  `;
}

window.copyGpsPair = function (lat, lon, label) {
  const dms = `${decimalToDms(lat, true)} ${decimalToDms(lon, false)}`;
  copyToClipboard(`${lat.toFixed(6)}, ${lon.toFixed(6)} (${dms})`, `GPS de ${label} copiado`);
};

window.profileAcrossPoint = function (lat, lon, label) {
  const spanDeg = 0.008; // ~1.8 km sección WSW-ENE perpendicular a estructuras andinas típicas
  state.customTransect = [
    [lat - spanDeg * 0.38, lon - spanDeg * 0.92],
    [lat + spanDeg * 0.38, lon + spanDeg * 0.92],
  ];
  document.getElementById("profileSourceLbl").textContent = `Sección: ${label}`;
  drawCrossSectionProfile();
  drawTransectLineOnMap(state.customTransect[0], state.customTransect[1], `Corte ${label}`);
  showToast(`Corte Topográfico–Aurífero trazado sobre ${label}`);
};

/* ============================================================================
   5. Visualización Cartográfica de Alta Nitidez (Pines 🎯 Pulsantes + Fondo Limpio)
   ============================================================================ */
function renderMapLayers(data) {
  const [minLon, minLat, maxLon, maxLat] = data.metadata.bbox;
  const bounds = [[minLat, minLon], [maxLat, maxLon]];

  if (roiLayer) map.removeLayer(roiLayer);
  if (data.metadata.is_custom_polygon && data.metadata.roi_geojson) {
    if (customPolyLayer) {
      map.removeLayer(customPolyLayer);
      customPolyLayer = null;
    }
    roiLayer = L.geoJSON(data.metadata.roi_geojson, {
      style: { color: "#10b981", weight: 2.8, fillOpacity: 0.03, dashArray: "6,4" },
      interactive: false,
    }).addTo(map);
  } else {
    roiLayer = L.rectangle(bounds, {
      color: "#fde047",
      weight: 2,
      fillOpacity: 0.0,
      dashArray: "7,5",
      interactive: false,
    }).addTo(map);
  }

  if (centerCrosshair) map.removeLayer(centerCrosshair);
  centerCrosshair = L.circleMarker([data.metadata.center_lat, data.metadata.center_lon], {
    radius: 4,
    color: "#fde047",
    weight: 1.5,
    fillColor: "#0b0f17",
    fillOpacity: 0.8,
    interactive: false,
  }).bindTooltip(data.metadata.is_custom_polygon ? "Centro del Lote" : "Centro del Cuadrante").addTo(map);

  const fitTargetBounds =
    data.metadata.is_custom_polygon && roiLayer && typeof roiLayer.getBounds === "function" && roiLayer.getBounds().isValid()
      ? roiLayer.getBounds()
      : bounds;
  map.fitBounds(fitTargetBounds, { padding: [36, 36] });
  updateActiveRasterOverlay();
  updateLegendForLayer(document.getElementById("selRasterLayer").value);

  // 1. Blancos Auríferos: Polígonos Translúcidos + Pines Bullseye Pulsantes en el Pico Exacto
  targetsLayerGroup.clearLayers();
  if (data.targets_geojson?.features?.length) {
    L.geoJSON(data.targets_geojson, {
      style: (feat) => {
        const isP1 = feat.properties.priority_code === "P1";
        return {
          color: isP1 ? "#fde047" : (feat.properties.color || "#f59e0b"),
          weight: isP1 ? 2.6 : 2.0,
          fillColor: feat.properties.color || "#ef4444",
          fillOpacity: 0.14,
          dashArray: isP1 ? null : "4,3",
        };
      },
      onEachFeature: (feat, layer) => {
        layer.bindPopup(buildTargetPopupHtml(feat.properties));
        const pct = Math.round((feat.properties.score_max || 0) * 100);
        attachContextMenuToLayer(layer, {
          kind: "target",
          label: `🎯 Foco ${feat.properties.id || "#" + feat.properties.rank} (${pct}%)`,
        });
      },
    }).addTo(targetsLayerGroup);
  }

  // Pines numerados pulsantes exactamente en (peak_lat, peak_lon)
  (data.targets || []).slice(0, 12).forEach((t) => {
    const pkLat = t.peak_lat ?? t.lat;
    const pkLon = t.peak_lon ?? t.lon;
    const pct = Math.round(t.score_max * 100);
    const pCls = t.priority_code === "P1" ? "p1" : (t.priority_code === "P2" ? "p2" : "p3");

    const pinIcon = L.divIcon({
      className: "",
      html: `<div class="au-hotspot-pin">
        ${t.priority_code !== "P3" ? `<span class="au-pin-pulse ${pCls}"></span>` : ""}
        <span class="au-pin-badge ${pCls}"><span class="au-pin-num"><span class="au-pin-detail">🎯 #</span>${t.rank}</span><span class="au-pin-detail"> · ${pct}%</span></span>
      </div>`,
      iconSize: isMobileViewport() ? [26, 26] : [86, 26],
      iconAnchor: isMobileViewport() ? [13, 13] : [43, 13],
    });

    const targetPin = L.marker([pkLat, pkLon], { icon: pinIcon, zIndexOffset: 650 - t.rank * 10 })
      .bindPopup(buildTargetPopupHtml(t))
      .addTo(targetsLayerGroup);
    attachContextMenuToLayer(targetPin, {
      kind: "target",
      label: `🎯 Foco #${t.rank} · ${pct}%`,
    });
  });

  // 2. Fallas Estructurales SGC
  fallasLayerGroup.clearLayers();
  if (data.vector_layers?.fallas?.features?.length) {
    L.geoJSON(data.vector_layers.fallas, {
      style: { color: "#00e5ff", weight: 2.3, dashArray: "6,4", opacity: 0.9 },
      onEachFeature: (f, l) => {
        const pr = f.properties || {};
        l.bindPopup(
          `<div class="popup-card"><div class="popup-head">⚡ Estructura / Falla SGC</div>` +
          `<div>${pr.NOMBRE || pr.TIPO || "Traza estructural cartografiada"}</div></div>`
        );
        attachContextMenuToLayer(l, {
          kind: "fault",
          label: `⚡ ${pr.NOMBRE || pr.TIPO || "Falla SGC"}`,
        });
      },
    }).addTo(fallasLayerGroup);
  }

  // 3. Minas Conocidas y Yacimientos Oficiales SGC (Distintivo 🪙)
  depositosLayerGroup.clearLayers();
  (data.validation?.control_points || []).forEach((cp) => {
    const isCrossCheck = (cp.source || "").includes("Cross-Check");
    if (isCrossCheck) return; // No duplicar pines sobre anomalías auto-generadas en áreas sin catálogo
    const mineIcon = L.divIcon({
      className: "",
      html: `<div class="mine-ref-pin">🪙 ${cp.name.slice(0, 18)}</div>`,
      iconSize: null,
      iconAnchor: [45, 12],
    });
    const mineMk = L.marker([cp.lat, cp.lon], { icon: mineIcon, zIndexOffset: 300 })
      .bindPopup(
        `<div class="popup-card">
          <div class="popup-head">🪙 ${cp.name}</div>
          <div><strong>Fuente:</strong> ${cp.source}</div>
          <div><strong>Distancia a Blanco IA:</strong> ${cp.distance_to_target_m} m</div>
          <div class="popup-gps">${cp.lat.toFixed(5)}, ${cp.lon.toFixed(5)}</div>
        </div>`
      )
      .addTo(depositosLayerGroup);
    attachContextMenuToLayer(mineMk, {
      kind: "deposit",
      label: `🪙 ${cp.name}`,
    });
  });

  // 4. Títulos Mineros ANM (incluye títulos en alrededores con trazo punteado; clic izquierdo libre)
  anmLayerGroup.clearLayers();
  if (data.vector_layers?.titulos_vigentes?.features?.length) {
    L.geoJSON(data.vector_layers.titulos_vigentes, {
      bubblingMouseEvents: true,
      style: (feat) => {
        const isNearby = (feat?.properties || {})._geoau_scope === "nearby";
        return isNearby
          ? { color: "#c084fc", weight: 1.5, fillColor: "#a855f7", fillOpacity: 0.04, dashArray: "5,4" }
          : { color: "#a855f7", weight: 2.0, fillColor: "#a855f7", fillOpacity: 0.10 };
      },
      onEachFeature: (f, l) => {
        const pr = f.properties || {};
        const isNearby = pr._geoau_scope === "nearby";
        const exp = pr.CODIGO_EXPEDIENTE || pr.NUMERO_EXPEDIENTE || pr.EXPEDIENTE || "Vigente";
        const tit = pr.NOMBRE_DE_TITULAR || pr.TITULAR || "Concesión Minera Registrada";
        const tagScope = isNearby ? " (Aledaño al sector)" : "";
        const popupHtml =
          `<div class="popup-card">` +
          `<div class="popup-head" style="color:#c084fc;">📜 Título Minero ANM${tagScope}</div>` +
          `<div><strong>Expediente:</strong> ${exp}</div>` +
          `<div><strong>Titular:</strong> ${tit}</div>` +
          `<div><strong>Mineral:</strong> ${pr.MINERALES || "Metales Preciosos"}</div>` +
          `</div>`;
        l.on("click", () => {
          state._clickedOverlayLabel = isNearby ? `📜 Título Aledaño ${exp}` : `📜 Título ANM ${exp}`;
        });
        attachContextMenuToLayer(l, {
          kind: "anm",
          label: isNearby ? `📜 Título Aledaño: ${exp}` : `📜 Título ANM: ${exp}`,
          detail: tit,
          popupHtml,
        });
      },
    }).addTo(anmLayerGroup);
  }

  // 5. Áreas Protegidas RUNAP y Zonas Étnicas Restringidas (clic izquierdo libre; clic derecho abre ficha)
  runapLayerGroup.clearLayers();
  if (data.vector_layers?.areas_protegidas_runap?.features?.length) {
    L.geoJSON(data.vector_layers.areas_protegidas_runap, {
      bubblingMouseEvents: true,
      style: { color: "#ef4444", weight: 2.0, fillColor: "#ef4444", fillOpacity: 0.16, dashArray: "5,4" },
      onEachFeature: (f, l) => {
        const pr = f.properties || {};
        const apNom = pr.ap_nombre || pr.NOMBRE || "Área Protegida";
        const popupHtml =
          `<div class="popup-card"><div class="popup-head" style="color:#f87171;">⛔ Área Protegida RUNAP</div>` +
          `<div><strong>Nombre:</strong> ${apNom}</div>` +
          `<div><strong>Categoría:</strong> ${pr.ap_categoria || pr.CATEGORIA || "PNN / Reserva"}</div></div>`;
        l.on("click", () => {
          state._clickedOverlayLabel = `⛔ RUNAP: ${apNom}`;
        });
        attachContextMenuToLayer(l, {
          kind: "runap",
          label: `⛔ RUNAP: ${apNom}`,
          popupHtml,
        });
      },
    }).addTo(runapLayerGroup);
  }
  if (data.vector_layers?.zonas_restringidas?.features?.length) {
    L.geoJSON(data.vector_layers.zonas_restringidas, {
      bubblingMouseEvents: true,
      style: { color: "#f97316", weight: 1.8, fillColor: "#f97316", fillOpacity: 0.12, dashArray: "4,4" },
      onEachFeature: (f, l) => {
        const pr = f.properties || {};
        const zrNom = pr.NOMBRE || pr.TIPO || "Resguardo o Zona Especial";
        const popupHtml =
          `<div class="popup-card"><div class="popup-head" style="color:#fb923c;">🚧 Zona Minera Restringida</div>` +
          `<div>${zrNom}</div></div>`;
        l.on("click", () => {
          state._clickedOverlayLabel = `🚧 Zona Restringida: ${zrNom}`;
        });
        attachContextMenuToLayer(l, {
          kind: "restricted",
          label: `🚧 Zona Restringida: ${zrNom}`,
          popupHtml,
        });
      },
    }).addTo(runapLayerGroup);
  }
}

function buildTargetPopupHtml(p) {
  const pkLat = Number(p.peak_lat ?? p.lat);
  const pkLon = Number(p.peak_lon ?? p.lon);
  const dms = `${decimalToDms(pkLat, true)}<br>${decimalToDms(pkLon, false)}`;
  const pct = Math.round(Number(p.score_max) * 100);
  const isEnvRestr = Boolean(p.is_env_restricted);
  const isFree = !isEnvRestr && p.is_free_area !== false;
  const legColor = isEnvRestr ? "#f87171" : (isFree ? "#34d399" : "#60a5fa");
  const gmaps = `https://www.google.com/maps?q=${pkLat},${pkLon}`;

  return `<div class="popup-card">
    <div class="popup-head">
      <span>🎯 Foco ${p.id || "#" + p.rank} (${p.priority_code})</span>
      <span>${pct}% Au</span>
    </div>
    <div><strong>Dominio:</strong> ${p.dominant_alteration}</div>
    <div><strong>Extensión:</strong> ${p.area_ha} ha · Media: ${Math.round(Number(p.score_mean) * 100)}%</div>
    <div><strong>Catastro ANM:</strong> <span style="color:${legColor};font-weight:700;">${p.legal_state || "Área Libre"}</span></div>
    <div class="popup-gps">
      <strong>Foco Pico Exacto (WGS84):</strong><br>
      ${pkLat.toFixed(6)}, ${pkLon.toFixed(6)}<br>
      <span style="color:#94a3b8;">${dms}</span>
    </div>
    <div class="popup-btns">
      <button type="button" class="popup-btn" onclick="copyGpsPair(${pkLat}, ${pkLon}, '${p.id || p.rank}')">📋 Copiar GPS</button>
      <a href="${gmaps}" target="_blank" rel="noopener" class="popup-btn">🧭 Google Maps</a>
    </div>
  </div>`;
}

function updateActiveRasterOverlay() {
  if (rasterOverlay) {
    map.removeLayer(rasterOverlay);
    rasterOverlay = null;
  }
  if (!state.analysis) return;
  const key = document.getElementById("selRasterLayer").value;
  if (key === "none") return;

  const uri = state.analysis.raster_overlays?.[key];
  if (!uri) return;
  const [minLon, minLat, maxLon, maxLat] = state.analysis.metadata.bbox;
  const op = state.isPeekingBase ? 0.03 : Number(document.getElementById("rngOpacity").value) / 100;
  rasterOverlay = L.imageOverlay(uri, [[minLat, minLon], [maxLat, maxLon]], {
    opacity: op,
    interactive: false,
  }).addTo(map);
}

function updateLegendForLayer(layerKey) {
  const cfg = LEGEND_CONFIGS[layerKey] || {
    title: "🛰️ Capa Satelital / Índice Mineralógico",
    gradient: "linear-gradient(90deg, #1e293b 0%, #38bdf8 50%, #fde047 100%)",
    ticks: ["Mín (P2)", "Bajo", "Medio", "Máx (P98)"],
  };
  document.getElementById("legendTitle").textContent = cfg.title;
  document.getElementById("legendGradientBar").style.background = cfg.gradient;
  document.getElementById("legendTicks").innerHTML = cfg.ticks.map((t) => `<span>${t}</span>`).join("");

  const scaleList = document.getElementById("simpleColorScaleLegend");
  if (scaleList) {
    scaleList.classList.toggle("hidden", layerKey !== "gold_hotspots");
  }
}

/* ============================================================================
   6. Gráfico Radar Retina de 4 Pilares & Corte Transversal Topográfico-Aurífero A–B
   ============================================================================ */
function drawFourPillarRadar(scores) {
  const canvas = document.getElementById("radarChartCanvas");
  if (!canvas || !scores) return;
  const dpr = window.devicePixelRatio || 1;
  const cssW = 320;
  const cssH = 205;
  canvas.width = cssW * dpr;
  canvas.height = cssH * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, cssW, cssH);

  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  const gridCol = isLight ? "rgba(15, 23, 42, 0.14)" : "rgba(148, 163, 184, 0.2)";
  const txtCol = isLight ? "#0f172a" : "#e2e8f0";

  const cx = cssW / 2;
  const cy = cssH / 2 + 4;
  const R = 68;
  const axes = [
    { label: `Espectral (${Math.round(scores.spectral || 0)})`, val: (scores.spectral || 0) / 100, ang: -Math.PI / 2 },
    { label: `Estructural (${Math.round(scores.structural || 0)})`, val: (scores.structural || 0) / 100, ang: 0 },
    { label: `Geología SGC (${Math.round(scores.geological_sgc || 0)})`, val: (scores.geological_sgc || 0) / 100, ang: Math.PI / 2 },
    { label: `Geofísica (${Math.round(scores.geophysical || 0)})`, val: (scores.geophysical || 0) / 100, ang: Math.PI },
  ];

  // Anillos concéntricos (25%, 50%, 75%, 100%)
  ctx.strokeStyle = gridCol;
  ctx.lineWidth = 1;
  [0.25, 0.5, 0.75, 1.0].forEach((lvl) => {
    ctx.beginPath();
    axes.forEach((ax, idx) => {
      const x = cx + Math.cos(ax.ang) * R * lvl;
      const y = cy + Math.sin(ax.ang) * R * lvl;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.stroke();
  });

  // Ejes
  axes.forEach((ax) => {
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(ax.ang) * R, cy + Math.sin(ax.ang) * R);
    ctx.stroke();
  });

  // Polígono Aurífero
  ctx.beginPath();
  axes.forEach((ax, idx) => {
    const rVal = Math.max(0.06, Math.min(1.0, ax.val)) * R;
    const x = cx + Math.cos(ax.ang) * rVal;
    const y = cy + Math.sin(ax.ang) * rVal;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.closePath();
  ctx.fillStyle = "rgba(245, 158, 11, 0.30)";
  ctx.fill();
  ctx.strokeStyle = "#fde047";
  ctx.lineWidth = 2.2;
  ctx.stroke();

  // Nodos y etiquetas
  ctx.font = "700 10.5px Inter";
  ctx.fillStyle = txtCol;
  axes.forEach((ax, idx) => {
    const rVal = Math.max(0.06, Math.min(1.0, ax.val)) * R;
    const px = cx + Math.cos(ax.ang) * rVal;
    const py = cy + Math.sin(ax.ang) * rVal;
    ctx.beginPath();
    ctx.arc(px, py, 3.5, 0, Math.PI * 2);
    ctx.fillStyle = "#fde047";
    ctx.fill();

    ctx.fillStyle = txtCol;
    ctx.textAlign = idx === 1 ? "left" : (idx === 3 ? "right" : "center");
    const lx = cx + Math.cos(ax.ang) * (R + 12);
    const ly = cy + Math.sin(ax.ang) * (R + 14) + (idx === 2 ? 6 : 0);
    ctx.fillText(ax.label, lx, ly);
  });
  ctx.textAlign = "left";
}

function drawCrossSectionProfile() {
  const canvas = document.getElementById("profileCanvas");
  const pi = state.analysis?.pixel_inspector;
  if (!canvas || !pi?.elevation_m || !state.analysis?.metadata?.bbox) return;

  const dpr = window.devicePixelRatio || 1;
  const W = 320;
  const H = 145;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, W, H);

  const [minLon, minLat, maxLon, maxLat] = state.analysis.metadata.bbox;
  let ptA, ptB;

  if (state.customTransect && state.customTransect.length === 2) {
    [ptA, ptB] = state.customTransect;
  } else if (state.analysis.targets?.length > 0) {
    const t1 = state.analysis.targets[0];
    const cLat = t1.peak_lat ?? t1.lat;
    const cLon = t1.peak_lon ?? t1.lon;
    const dLon = (maxLon - minLon) * 0.34;
    const dLat = (maxLat - minLat) * 0.16;
    ptA = [cLat - dLat, cLon - dLon];
    ptB = [cLat + dLat, cLon + dLon];
    document.getElementById("profileSourceLbl").textContent = `Auto: Foco ${t1.id || "#1"}`;
  } else {
    const cLat = 0.5 * (minLat + maxLat);
    ptA = [cLat, minLon + 0.12 * (maxLon - minLon)];
    ptB = [cLat, maxLon - 0.12 * (maxLon - minLon)];
    document.getElementById("profileSourceLbl").textContent = "Sección O–E";
  }

  const N = 46;
  const g = pi.grid_size;
  const elevs = [];
  const prosps = [];
  const alters = [];
  const isAlluvial = document.getElementById("inpDepositModel").value === "aluvial_placer";

  for (let i = 0; i < N; i++) {
    const t = i / (N - 1);
    const la = ptA[0] + t * (ptB[0] - ptA[0]);
    const lo = ptA[1] + t * (ptB[1] - ptA[1]);
    const col = Math.min(g - 1, Math.max(0, Math.floor(((lo - minLon) / Math.max(maxLon - minLon, 1e-6)) * g)));
    const row = Math.min(g - 1, Math.max(0, Math.floor(((maxLat - la) / Math.max(maxLat - minLat, 1e-6)) * g)));

    elevs.push(Math.max(0, pi.elevation_m?.[row]?.[col] ?? 1000));
    prosps.push(Math.max(0, pi.prospectivity?.[row]?.[col] ?? 0));
    const altVal = isAlluvial
      ? Math.max(0, pi.alluvial_power?.[row]?.[col] ?? 0)
      : Math.max(0, pi.clay_index?.[row]?.[col] ?? 0);
    alters.push(altVal);
  }

  const eMin = Math.min(...elevs);
  const eMax = Math.max(...elevs, eMin + 12);
  const padL = 32, padR = 28, padT = 16, padB = 20;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  // Área sombreada de Relieve Topográfico (gris pizarra)
  ctx.beginPath();
  elevs.forEach((ev, i) => {
    const x = padL + (i / (N - 1)) * plotW;
    const y = padT + plotH - ((ev - eMin) / (eMax - eMin)) * plotH * 0.86;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.lineTo(padL + plotW, padT + plotH);
  ctx.lineTo(padL, padT + plotH);
  ctx.closePath();
  ctx.fillStyle = "rgba(100, 116, 139, 0.34)";
  ctx.fill();

  // Curva de Alteración / Potencial Aluvial (Cian punteada)
  ctx.beginPath();
  ctx.setLineDash([3, 3]);
  alters.forEach((av, i) => {
    const x = padL + (i / (N - 1)) * plotW;
    const y = padT + plotH - Math.min(1, av) * plotH;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 1.4;
  ctx.stroke();
  ctx.setLineDash([]);

  // Curva Principal de Potencial Aurífero (Oro brillante)
  let peakIdx = 0;
  prosps.forEach((pv, i) => { if (pv > prosps[peakIdx]) peakIdx = i; });

  ctx.beginPath();
  prosps.forEach((pv, i) => {
    const x = padL + (i / (N - 1)) * plotW;
    const y = padT + plotH - Math.min(1, pv) * plotH;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#fde047";
  ctx.lineWidth = 2.3;
  ctx.stroke();

  // Marcador del Pico de Oro sobre la sección A–B
  if (prosps[peakIdx] >= 0.45) {
    const px = padL + (peakIdx / (N - 1)) * plotW;
    const py = padT + plotH - Math.min(1, prosps[peakIdx]) * plotH;
    ctx.beginPath();
    ctx.arc(px, py, 4, 0, Math.PI * 2);
    ctx.fillStyle = "#ef4444";
    ctx.fill();
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  // Etiquetas de ejes
  const distKm = calculateHaversineKm(ptA[0], ptA[1], ptB[0], ptB[1]);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "9.5px JetBrains Mono";
  ctx.fillText(`${Math.round(eMax)}m`, 2, padT + 8);
  ctx.fillText(`${Math.round(eMin)}m`, 2, padT + plotH);
  ctx.fillStyle = "#fde047";
  ctx.fillText("100%", W - 26, padT + 8);
  ctx.fillText("0%", W - 20, padT + plotH);
  ctx.fillStyle = "#cbd5e1";
  ctx.fillText("A", padL, H - 5);
  ctx.fillText(`Sección ${distKm.toFixed(2)} km`, W / 2 - 42, H - 5);
  ctx.fillText("B", padL + plotW - 6, H - 5);
}

/* ============================================================================
   7. Interacción en el Mapa: Rumbo/Azimut, Muestras e Inspector en Vivo
   ============================================================================ */
function calculateBearingAndStrike(lat1, lon1, lat2, lon2) {
  const toRad = (d) => (d * Math.PI) / 180;
  const toDeg = (r) => (r * 180) / Math.PI;
  const dLon = toRad(lon2 - lon1);
  const y = Math.sin(dLon) * Math.cos(toRad(lat2));
  const x =
    Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
    Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(dLon);
  const az = (toDeg(Math.atan2(y, x)) + 360) % 360;

  let strike;
  if (az <= 90) strike = `N${az.toFixed(1)}°E`;
  else if (az <= 180) strike = `S${(180 - az).toFixed(1)}°E`;
  else if (az <= 270) strike = `S${(az - 180).toFixed(1)}°W`;
  else strike = `N${(360 - az).toFixed(1)}°W`;

  return { azimuth: az.toFixed(1), strike };
}

function calculateHaversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371.0;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) * Math.cos((lat2 * Math.PI) / 180) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
}

function formatDistanceMetric(distM) {
  const mRound = Math.round(distM);
  const km = distM / 1000.0;
  if (km >= 1.0) {
    return `${km.toFixed(2)} km (${mRound.toLocaleString("es-CO")} m)`;
  }
  return `${mRound.toLocaleString("es-CO")} m (${km.toFixed(3)} km)`;
}

function sampleElevationAt(lat, lng) {
  const pi = state.analysis?.pixel_inspector;
  const bbox = state.analysis?.metadata?.bbox;
  if (!pi?.elevation_m || !bbox) return null;
  const [minLon, minLat, maxLon, maxLat] = bbox;
  if (lng < minLon || lng > maxLon || lat < minLat || lat > maxLat) return null;
  const g = pi.grid_size;
  const col = Math.min(g - 1, Math.max(0, Math.floor(((lng - minLon) / (maxLon - minLon)) * g)));
  const row = Math.min(g - 1, Math.max(0, Math.floor(((maxLat - lat) / (maxLat - minLat)) * g)));
  const v = pi.elevation_m?.[row]?.[col];
  return typeof v === "number" && v >= 0 ? Math.round(v) : null;
}

function startDistanceMeasureMode() {
  state.measureMode = true;
  state.sampleCaptureMode = false;
  state.measurePts = [];
  if (rubberBandLine) {
    map.removeLayer(rubberBandLine);
    rubberBandLine = null;
  }
  measureLayerGroup.clearLayers();
  document.getElementById("map")?.classList.add("measuring-cursor");

  const btn = document.getElementById("btnMeasureDist");
  if (btn) {
    btn.classList.add("btn-primary-outline");
    btn.textContent = "📏 Clic Punto A (Cancelar)";
  }
  document.getElementById("btnSimpleMeasure")?.classList.add("active");
  document.getElementById("btnMobileFabMeasure")?.classList.add("active");
  document.getElementById("btnClearMeasure")?.classList.add("hidden");

  const card = document.getElementById("measureReadoutCard");
  const body = document.getElementById("measureCardBody");
  const actions = document.getElementById("measureCardActions");
  if (card && body && actions) {
    body.innerHTML = `Haga clic en el <strong>Punto A (inicio)</strong> sobre el mapa.`;
    actions.classList.add("hidden");
    card.classList.remove("hidden");
  }
  showToast("Modo medición activo: haga clic en el Punto A y luego en el Punto B.");
}

function clearDistanceMeasurement() {
  state.measureMode = false;
  state.measurePts = [];
  if (rubberBandLine) {
    map.removeLayer(rubberBandLine);
    rubberBandLine = null;
  }
  measureLayerGroup.clearLayers();
  document.getElementById("map")?.classList.remove("measuring-cursor");

  const btn = document.getElementById("btnMeasureDist");
  if (btn) {
    btn.classList.remove("btn-primary-outline");
    btn.textContent = "📏 Medir Distancia";
  }
  document.getElementById("btnSimpleMeasure")?.classList.remove("active");
  document.getElementById("btnMobileFabMeasure")?.classList.remove("active");
  document.getElementById("btnClearMeasure")?.classList.add("hidden");
  document.getElementById("measureReadoutCard")?.classList.add("hidden");
}

function drawTransectLineOnMap(p1, p2, labelText) {
  measureLayerGroup.clearLayers();
  L.circleMarker(p1, { radius: 6, color: "#00e5ff", weight: 2, fillColor: "#0b0f17", fillOpacity: 1 })
    .bindTooltip("A", { permanent: true, direction: "left", className: "measure-tooltip-perm" })
    .addTo(measureLayerGroup);
  L.circleMarker(p2, { radius: 6, color: "#00e5ff", weight: 2, fillColor: "#ef4444", fillOpacity: 1 })
    .bindTooltip("B", { permanent: true, direction: "right", className: "measure-tooltip-perm" })
    .addTo(measureLayerGroup);
  L.polyline([p1, p2], { color: "#00e5ff", weight: 3.2, dashArray: "7,5" })
    .bindTooltip(labelText, { permanent: true, direction: "center", className: "measure-tooltip-perm" })
    .addTo(measureLayerGroup);
}

function applySelectedCenterPoint(lat, lng, areaNote = null, suppressToast = false) {
  state.userMovedLocation = true;
  const latStr = Number(lat).toFixed(5);
  const lonStr = Number(lng).toFixed(5);
  const coordStr = `${latStr}, ${lonStr}`;
  state.lastSelectedPlaceLabel = coordStr;

  const inpLat = document.getElementById("inpLat");
  const inpLon = document.getElementById("inpLon");
  if (inpLat) inpLat.value = latStr;
  if (inpLon) inpLon.value = lonStr;
  updateDmsTelemetry();

  const s1 = document.getElementById("inpSimpleSearch");
  const s2 = document.getElementById("inpPlaceSearch");
  if (s1) s1.value = coordStr;
  if (s2) s2.value = coordStr;

  const hint = document.getElementById("simpleCoordsHint");
  if (hint) {
    hint.textContent = `Centro actual: ${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)} (clic en mapa para mover)`;
  }

  const mLbl = document.getElementById("mobileSearchLabel");
  if (mLbl) {
    mLbl.textContent = `${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)}`;
    mLbl.classList.add("has-value");
  }

  if (centerCrosshair) {
    centerCrosshair.setLatLng([lat, lng]);
    if (typeof centerCrosshair.bringToFront === "function") centerCrosshair.bringToFront();
  } else if (map) {
    centerCrosshair = L.circleMarker([lat, lng], {
      radius: 6,
      color: "#fde047",
      weight: 2.2,
      fillColor: "#0f172a",
      fillOpacity: 0.92,
      interactive: false,
    }).bindTooltip("Punto GPS seleccionado").addTo(map);
  }

  if (suppressToast) return;

  if (areaNote) {
    showToast(`📍 Punto GPS fijado (${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)}) · Sobre ${areaNote} — Clic derecho para ver ficha.`);
  } else {
    showToast(`📍 Punto GPS fijado en (${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)}) — Presione 'Estudiar Depósitos de Oro'`);
  }
}

function onMapClick(e) {
  const { lat, lng } = e.latlng;
  const areaNote = state._clickedOverlayLabel || null;
  state._clickedOverlayLabel = null;

  const popLayers = document.getElementById("simpleLayersPopover");
  if (popLayers && !popLayers.classList.contains("hidden")) {
    popLayers.classList.add("hidden");
    syncMobileBackdrop();
  }

  if (state.isDrawingPoly) {
    addPolyDrawVertex(lat, lng);
    return;
  }

  if (state.measureMode) {
    placeMeasurePoint(lat, lng);
    return;
  }

  if (state.sampleCaptureMode) {
    const [cidStr, cname, ccol] = document.getElementById("selSampleClass").value.split("|");
    const smp = {
      class_id: Number(cidStr),
      class_name: cname,
      class_color: ccol,
      lat: Number(lat.toFixed(6)),
      lon: Number(lng.toFixed(6)),
    };
    state.userSamples.push(smp);
    document.getElementById("sampleCount").textContent = String(state.userSamples.length);
    L.circleMarker([lat, lng], {
      radius: 6,
      color: "#fff",
      weight: 1.5,
      fillColor: ccol,
      fillOpacity: 0.95,
    })
      .bindPopup(`Muestra de Entrenamiento: <b>${cname}</b>`)
      .addTo(samplesLayerGroup);
    return;
  }

  if (state.areaMode === "polygon" && state.customPolygonGeoJson) {
    inspectPixelAtLatLng(lat, lng);
    showToast("Modo Lote activo: usando el polígono actual (use 'Cuadrante' o dibuje un nuevo lote para mover).");
    return;
  }

  if (isMobileViewport()) {
    applySelectedCenterPoint(lat, lng, areaNote, true);
    const quickSample = getQuickContextSample(lat, lng);
    const subTxt = areaNote || quickSample || "Toque ⚡ Analizar para estudiar aquí";
    showMobilePinAnalyzeBar(lat, lng, subTxt);
    return;
  }

  // Clic estándar escritorio: mover centro del cuadrante (incluso sobre títulos ANM o zonas RUNAP)
  applySelectedCenterPoint(lat, lng, areaNote);
}

function onMapMouseMove(e) {
  const { lat, lng } = e.latlng;

  // Línea elástica y distancia en vivo mientras mide Punto A -> Punto B
  if (state.measureMode && state.measurePts.length === 1) {
    const p1 = state.measurePts[0];
    const liveDistM = map.distance(p1, [lat, lng]);
    const liveTxt = formatDistanceMetric(liveDistM);
    if (!rubberBandLine) {
      rubberBandLine = L.polyline([p1, [lat, lng]], { color: "#00e5ff", weight: 2.5, dashArray: "5,5" })
        .bindTooltip(`📏 ${liveTxt}`, { permanent: true, direction: "center", className: "measure-tooltip-perm" })
        .addTo(map);
    } else {
      rubberBandLine.setLatLngs([p1, [lat, lng]]);
      rubberBandLine.setTooltipContent(`📏 ${liveTxt}`);
    }
    const body = document.getElementById("measureCardBody");
    if (body) {
      body.innerHTML = `Distancia parcial: <div class="measure-big-dist">📏 ${liveTxt}</div><small style="color:var(--text-muted);">Haga clic para fijar el Punto B</small>`;
    }
  }

  inspectPixelAtLatLng(lat, lng);
}

function inspectPixelAtLatLng(lat, lng) {
  if (!state.analysis?.pixel_inspector) return false;
  const [minLon, minLat, maxLon, maxLat] = state.analysis.metadata.bbox;
  if (lng < minLon || lng > maxLon || lat < minLat || lat > maxLat) return false;

  const pi = state.analysis.pixel_inspector;
  const g = pi.grid_size;
  const col = Math.min(g - 1, Math.max(0, Math.floor(((lng - minLon) / (maxLon - minLon)) * g)));
  const row = Math.min(g - 1, Math.max(0, Math.floor(((maxLat - lat) / (maxLat - minLat)) * g)));

  document.getElementById("hudCoords").textContent = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  const elevVal = pi.elevation_m?.[row]?.[col] ?? -1;
  document.getElementById("hudElev").textContent = elevVal >= 0 ? `Elev: ${Math.round(elevVal)} msnm` : "Elev: --";

  const pVal = pi.prospectivity?.[row]?.[col] ?? -1;
  const subVal = pi.subsurface_prospectivity?.[row]?.[col] ?? -1;
  const handVal = pi.hand_m?.[row]?.[col] ?? -1;
  const jrcOcc = pi.jrc_occurrence?.[row]?.[col] ?? 0;
  const cVal = pi.clay_index?.[row]?.[col] ?? -1;
  const fVal = pi.feox_index?.[row]?.[col] ?? -1;
  const aVal = pi.alluvial_power?.[row]?.[col] ?? 0;
  const nVal = pi.ndvi?.[row]?.[col] ?? -1;

  // Diagnóstico claro bajo el cursor (Modo Simple + Técnico, incluyendo Subsuelo y Paleocanales)
  const vBadge = document.getElementById("hudVerdictBadge");
  const simpleCursorEl = document.getElementById("simpleCursorCard");
  const pPct = pVal >= 0 ? Math.round(pVal * 100) : 0;
  const sPct = subVal >= 0 ? Math.round(subVal * 100) : 0;
  const handStr = handVal >= 0 ? `+${Math.round(handVal)} m` : "";

  if (pVal >= 0.80) {
    vBadge.className = "verdict-pill core";
    vBadge.textContent = `🔴 MUY ALTA (${pPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🔴 <strong>${pPct}% — Evidencia Muy Alta de Oro</strong><br><small>Núcleo prioritario en la escala de colores.</small>`;
    }
  } else if (pVal >= 0.68) {
    vBadge.className = "verdict-pill halo";
    vBadge.textContent = `🟠 ALTA (${pPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🟠 <strong>${pPct}% — Evidencia Alta de Oro</strong><br><small>Zona probable de depósito o veta.</small>`;
    }
  } else if (aVal >= 0.45) {
    vBadge.className = "verdict-pill alluvial";
    vBadge.textContent = `🌊 ALUVIAL (${Math.round(aVal * 100)}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🌊 <strong>${Math.round(aVal * 100)}% — Grava / Placer Aluvial</strong><br><small>Cauce o terraza fluvial favorable para oro de río.</small>`;
    }
  } else if (pVal >= 0.55) {
    vBadge.className = "verdict-pill halo";
    vBadge.textContent = `🟡 MEDIA (${pPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🟡 <strong>${pPct}% — Evidencia Media de Oro</strong><br><small>Zona con indicios minerales moderados.</small>`;
    }
  } else if (jrcOcc >= 78) {
    vBadge.className = "verdict-pill alluvial";
    vBadge.textContent = `🌊 CAUCE ACTUAL RÍO (JRC)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🌊 <strong>Cauce Activo de Río (JRC ${Math.round(jrcOcc)}%)</strong><br><small>Cuerpo fluvial activo en serie histórica 1984–2020.</small>`;
    }
  } else if (jrcOcc >= 1 && jrcOcc < 78 && subVal >= 0.40) {
    vBadge.className = "verdict-pill halo";
    vBadge.textContent = `🟡 PALEOCANAL HISTÓRICO (${sPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🟡 <strong>${sPct}% — Paleocanal / Meandro Antiguo</strong><br><small>Agua en ${Math.round(jrcOcc)}% de 1984–2020 · HAND ${handStr}.</small>`;
    }
  } else if (subVal >= 0.65) {
    vBadge.className = "verdict-pill core";
    vBadge.textContent = `🧭 SUBSUELO ALTO (${sPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🧭 <strong>${sPct}% — Terraza / Corredor bajo Bosque</strong><br><small>HAND ${handStr} · SAR/SGC favorable (sin lectura óptica superficial por vegetación).</small>`;
    }
  } else if (subVal >= 0.42) {
    vBadge.className = "verdict-pill alluvial";
    vBadge.textContent = `🧭 SUBSUELO MODERADO (${sPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🧭 <strong>${sPct}% — Subsuelo Moderado bajo Dosel</strong><br><small>HAND ${handStr} · Señal estructural/geomorfológica.</small>`;
    }
  } else if (pVal >= 0.36) {
    vBadge.className = "verdict-pill veg";
    vBadge.textContent = `🟢 BAJA (${pPct}%)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🟢 <strong>${pPct}% — Indicio Débil</strong><br><small>Borde externo o señal mineral leve.</small>`;
    }
  } else if (nVal >= 0.48) {
    vBadge.className = "verdict-pill veg";
    vBadge.textContent = `🌿 BOSQUE (Sin lectura)`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `🌿 <strong>Sin Evidencia (Vegetación Densa)</strong><br><small>El dosel vegetal cubre el suelo sin anomalía profunda relevante.</small>`;
    }
  } else {
    vBadge.className = "verdict-pill neutral";
    vBadge.textContent = `⬜ SIN EVIDENCIA (${pVal >= 0 ? pPct + "%" : "--"})`;
    if (simpleCursorEl) {
      simpleCursorEl.innerHTML = `⬜ <strong>Sin Evidencia de Oro (${pVal >= 0 ? pPct + "%" : "Limpio"})</strong><br><small>Terreno estéril sin señales significativas.</small>`;
    }
  }

  document.getElementById("hudReadout").innerHTML = `
    <span>Oro: <b>${pVal >= 0 ? Math.round(pVal * 100) + "%" : "--"}</b></span>
    <span>Subsuelo: <b>${subVal >= 0 ? sPct + "%" : "--"}</b></span>
    <span>Arcilla: <b>${cVal >= 0 ? cVal.toFixed(2) : "Mask"}</b></span>
    <span>Aluvial: <b>${aVal > 0.05 ? Math.round(aVal * 100) + "%" : "0%"}</b></span>
  `;

  // Barra Horizontal de 1 Línea (Modo Simple)
  const shBadge = document.getElementById("simpleHoverBadge");
  const shMsg = document.getElementById("simpleHoverMsg");
  const shCoords = document.getElementById("simpleHoverCoords");
  if (shBadge && shMsg && shCoords) {
    shBadge.className = vBadge.className;
    shBadge.textContent = vBadge.textContent;
    if (pVal >= 0.80) shMsg.textContent = "Núcleo prioritario de depósito aurífero";
    else if (pVal >= 0.68) shMsg.textContent = "Veta o concentración aurífera probable";
    else if (aVal >= 0.45) shMsg.textContent = "Cauce o terraza fluvial favorable para oro";
    else if (pVal >= 0.55) shMsg.textContent = "Indicios minerales moderados en superficie";
    else if (jrcOcc >= 78) shMsg.textContent = "Cauce activo del río (JRC 1984–2020)";
    else if (jrcOcc >= 1 && jrcOcc < 78 && subVal >= 0.40) shMsg.textContent = `Paleocanal histórico (agua en ${Math.round(jrcOcc)}% de 1984–2020 · HAND ${handStr})`;
    else if (subVal >= 0.65) shMsg.textContent = `Terraza/Corredor favorable bajo bosque (HAND ${handStr} · SAR/SGC)`;
    else if (subVal >= 0.42) shMsg.textContent = `Subsuelo moderado bajo vegetación (HAND ${handStr})`;
    else if (pVal >= 0.36) shMsg.textContent = "Indicio mineral débil de transición";
    else if (nVal >= 0.48) shMsg.textContent = "Cubierto por vegetación densa sin anomalía de subsuelo";
    else shMsg.textContent = "Sin señales significativas de alteración o paleocanal";
    const elevTxt = elevVal >= 0 ? ` · ${Math.round(elevVal)} msnm` : "";
    shCoords.textContent = `${lat.toFixed(4)}, ${lng.toFixed(4)}${elevTxt}`;
  }

  drawSpectralCurve(pi, row, col);
  return true;
}

function drawSpectralCurve(pi, row, col) {
  const canvas = document.getElementById("specCurveCanvas");
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const waves = pi.wavelengths || [];
  const pts = [];
  waves.forEach((wObj, i) => {
    const grid = pi.bands?.[wObj.band];
    if (!grid) return;
    const v = grid[row]?.[col];
    if (v !== undefined && v >= 0) {
      pts.push({ idx: i, label: wObj.band.replace("AST_", "A").replace("S2_", ""), val: v });
    }
  });
  if (pts.length < 2) return;

  const padL = 22, padR = 10, padT = 8, padB = 16;
  ctx.strokeStyle = "rgba(245, 158, 11, 0.18)";
  ctx.beginPath();
  pts.forEach((p, k) => {
    const x = padL + (k / (pts.length - 1)) * (w - padL - padR);
    ctx.moveTo(x, padT);
    ctx.lineTo(x, h - padB);
  });
  ctx.stroke();

  ctx.strokeStyle = "#fde047";
  ctx.lineWidth = 2;
  ctx.beginPath();
  pts.forEach((p, k) => {
    const x = padL + (k / (pts.length - 1)) * (w - padL - padR);
    const normV = Math.min(1, Math.max(0, p.val));
    const y = h - padB - normV * (h - padT - padB);
    if (k === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  pts.forEach((p, k) => {
    const x = padL + (k / (pts.length - 1)) * (w - padL - padR);
    const normV = Math.min(1, Math.max(0, p.val));
    const y = h - padB - normV * (h - padT - padB);
    ctx.fillStyle = "#f59e0b";
    ctx.beginPath();
    ctx.arc(x, y, 2.4, 0, Math.PI * 2);
    ctx.fill();

    if (k % 2 === 0 || k === pts.length - 1) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "8.5px JetBrains Mono";
      ctx.fillText(p.label, x - 9, h - 3);
    }
  });
}

function renderSelectedIndexStats() {
  if (!state.analysis) return;
  const k = document.getElementById("selIndexInspect").value;
  const st = state.analysis.indices_stats?.[k];
  if (!st) return;

  document.getElementById("idxTitle").textContent = st.name;
  document.getElementById("idxFormula").textContent = st.formula;
  document.getElementById("idxMetricsGrid").innerHTML = `
    <div class="mini-stat"><span>Mínimo</span><strong>${st.min}</strong></div>
    <div class="mini-stat"><span>Percentil P2</span><strong>${st.p2}</strong></div>
    <div class="mini-stat"><span>Mediana</span><strong>${st.median}</strong></div>
    <div class="mini-stat"><span>Percentil P98</span><strong>${st.p98}</strong></div>
    <div class="mini-stat"><span>Máximo</span><strong>${st.max}</strong></div>
    <div class="mini-stat"><span>Enmascarado</span><strong>${st.nodata_pct}%</strong></div>
  `;

  const canvas = document.getElementById("histCanvas");
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const counts = st.histogram?.counts || [];
  if (!counts.length) return;
  const maxC = Math.max(...counts, 1);
  const pad = 16;
  const barW = (w - pad * 2) / counts.length;

  counts.forEach((c, i) => {
    const bh = ((h - 28) * c) / maxC;
    const x = pad + i * barW;
    const y = h - 18 - bh;
    ctx.fillStyle = i >= 18 ? "#ef4444" : "#f59e0b";
    ctx.fillRect(x + 1, y, Math.max(barW - 2, 2), bh);
  });

  ctx.fillStyle = "#94a3b8";
  ctx.font = "10px Inter";
  ctx.fillText("0.0 (Fondo)", pad, h - 4);
  ctx.fillText("0.5", w / 2 - 8, h - 4);
  ctx.fillText("1.0 (Anomalía P98)", w - 102, h - 4);
}

/* ============================================================================
   8. Exportación Directa a Dispositivos GPS de Campo (.GPX y .KML)
   ============================================================================ */
function exportTargetsGpx() {
  const targets = state.analysis?.targets || [];
  if (!targets.length) {
    showToast("No hay focos de oro activos para exportar a GPX.");
    return;
  }
  const roiName = escapeXml(state.analysis.metadata.roi_name || "GeoAuV2");
  const wpts = targets
    .map((t) => {
      const la = t.peak_lat ?? t.lat;
      const lo = t.peak_lon ?? t.lon;
      const pct = Math.round(t.score_max * 100);
      const nm = escapeXml(`${t.id || "AU-" + t.rank} (${pct}% Au - ${t.priority_code})`);
      const desc = escapeXml(`${t.dominant_alteration} | Área: ${t.area_ha} ha | ANM: ${t.legal_state}`);
      return `  <wpt lat="${la}" lon="${lo}">
    <name>${nm}</name>
    <desc>${desc}</desc>
    <sym>Flag, Red</sym>
  </wpt>`;
    })
    .join("\n");

  const gpx = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="GeoAuV2 Prospeccion Aurifera" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata>
    <name>Focos Auriferos — ${roiName}</name>
    <time>${new Date().toISOString()}</time>
  </metadata>
${wpts}
</gpx>`;

  downloadTextFile(gpx, `focos_oro_${roiName.replace(/\s+/g, "_")}.gpx`, "application/gpx+xml");
  showToast(`Exportados ${targets.length} waypoints .GPX listos para Garmin / GPS móvil`);
}

function exportTargetsKml() {
  const targets = state.analysis?.targets || [];
  if (!targets.length) {
    showToast("No hay focos de oro activos para exportar a KML.");
    return;
  }
  const roiName = escapeXml(state.analysis.metadata.roi_name || "GeoAuV2");
  const placemarks = targets
    .map((t) => {
      const la = t.peak_lat ?? t.lat;
      const lo = t.peak_lon ?? t.lon;
      const pct = Math.round(t.score_max * 100);
      const nm = escapeXml(`${t.id || "AU-" + t.rank} · ${pct}% Au (${t.priority_code})`);
      const desc = escapeXml(
        `Prioridad: ${t.priority} | Dominio: ${t.dominant_alteration} | Área: ${t.area_ha} ha | Catastro ANM: ${t.legal_state}`
      );
      let polyXml = "";
      const geom = t.geometry;
      if (geom?.type === "Polygon" && geom.coordinates?.[0]) {
        const ring = geom.coordinates[0].map((c) => `${c[0]},${c[1]},0`).join(" ");
        polyXml = `
      <Polygon>
        <outerBoundaryIs><LinearRing><coordinates>${ring}</coordinates></LinearRing></outerBoundaryIs>
      </Polygon>`;
      }
      return `    <Placemark>
      <name>${nm}</name>
      <description>${desc}</description>
      <styleUrl>#${t.priority_code === "P1" ? "styleP1" : "styleP2"}</styleUrl>
      <MultiGeometry>
        <Point><coordinates>${lo},${la},0</coordinates></Point>${polyXml}
      </MultiGeometry>
    </Placemark>`;
    })
    .join("\n");

  const kml = `<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>GeoAuV2 — ${roiName}</name>
    <Style id="styleP1">
      <LineStyle><color>ff47e0fd</color><width>2.5</width></LineStyle>
      <PolyStyle><color>55303bff</color></PolyStyle>
    </Style>
    <Style id="styleP2">
      <LineStyle><color>ff0b9ef5</color><width>2.0</width></LineStyle>
      <PolyStyle><color>44129cf3</color></PolyStyle>
    </Style>
${placemarks}
  </Document>
</kml>`;

  downloadTextFile(kml, `focos_oro_${roiName.replace(/\s+/g, "_")}.kml`, "application/vnd.google-earth.kml+xml");
  showToast(`Archivo .KML exportado para Google Earth 3D`);
}

function escapeXml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ============================================================================
   9. Laboratorio de Magnetometría 3D, Scripts GEE y Persistencia Cloud
   ============================================================================ */
async function runMagnetometry(forceDemo = false) {
  const lat = Number(document.getElementById("inpLat").value);
  const lon = Number(document.getElementById("inpLon").value);
  const csvTxt = document.getElementById("txtMagCsv").value.trim();

  let customPts = null;
  if (!forceDemo && csvTxt.length > 10) {
    customPts = [];
    csvTxt.split(/\r?\n/).forEach((line, idx) => {
      const parts = line.split(",").map((s) => s.trim());
      if (parts.length >= 5 && !isNaN(Number(parts[0]))) {
        customPts.push({
          station_id: `CSV-${idx + 1}`,
          lat: Number(parts[0]),
          lon: Number(parts[1]),
          bx: Number(parts[2]),
          by: Number(parts[3]),
          bz: Number(parts[4]),
        });
      }
    });
  }

  try {
    const resp = await fetch("/api/magnetometry/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        survey_name: `Magnetometría ${document.getElementById("presetSelect").value}`,
        center_lat: lat,
        center_lon: lon,
        use_demo_dataset: !customPts || customPts.length < 4,
        points: customPts,
        save_to_cloud: !forceDemo,
      }),
    });
    const res = await resp.json();
    state.magResult = res;

    document.getElementById("magMetricsBar").innerHTML = `
      <div class="mini-stat"><span>Base Regional</span><strong>${res.regional_baseline_ut} µT</strong></div>
      <div class="mini-stat"><span>Rango B Total</span><strong>${res.min_b_ut}–${res.max_b_ut} µT</strong></div>
      <div class="mini-stat"><span>Vacíos Hidro.</span><strong style="color:#38bdf8;">${res.void_zones_count} corredor(es)</strong></div>
    `;
    document.getElementById("magInterpText").textContent = res.interpretation;
    drawMagnetometry3D();

    magLayerGroup.clearLayers();
    if (!forceDemo) {
      (res.points || []).forEach((pt) => {
        const isVoid = pt.zone_class.includes("Vacío");
        L.circleMarker([pt.lat, pt.lon], {
          radius: isVoid ? 5.5 : 3.5,
          color: isVoid ? "#0284c7" : "#f97316",
          fillColor: isVoid ? "#38bdf8" : "#fb923c",
          fillOpacity: 0.85,
        })
          .bindPopup(`<strong>${pt.station_id}</strong>: ${pt.b_total_ut} µT (${pt.residual_nt} nT)<br>${pt.zone_class}`)
          .addTo(magLayerGroup);
      });
      showToast("Malla de magnetometría 3D procesada y proyectada.");
    }
  } catch (err) {
    console.warn("Error en magnetometría:", err);
  }
}

function drawMagnetometry3D() {
  const res = state.magResult;
  if (!res?.grid_3d) return;
  const canvas = document.getElementById("mag3dCanvas");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  const zGrid = res.grid_3d.b_total_ut;
  const N = zGrid.length;
  const zMin = res.min_b_ut;
  const zMax = Math.max(res.max_b_ut, zMin + 0.5);
  const voidThr = res.void_threshold_ut;

  const cosY = Math.cos(state.magRotYaw);
  const sinY = Math.sin(state.magRotYaw);
  const cosP = Math.cos(state.magRotPitch);
  const sinP = Math.sin(state.magRotPitch);
  const scale = Math.min(W, H) * 0.56;

  function project(r, c, bVal) {
    const nx = c / (N - 1) - 0.5;
    const ny = r / (N - 1) - 0.5;
    const nz = ((bVal - zMin) / (zMax - zMin) - 0.5) * 0.68;

    const rx = nx * cosY - ny * sinY;
    const ry = nx * sinY + ny * cosY;
    const py = ry * cosP - nz * sinP;
    return {
      x: W * 0.5 + rx * scale,
      y: H * 0.54 + py * scale,
      depth: ry * sinP + nz * cosP,
    };
  }

  const quads = [];
  for (let r = 0; r < N - 1; r++) {
    for (let c = 0; c < N - 1; c++) {
      const z00 = zGrid[r][c];
      const z01 = zGrid[r][c + 1];
      const z11 = zGrid[r + 1][c + 1];
      const z10 = zGrid[r + 1][c];
      const zAvg = 0.25 * (z00 + z01 + z11 + z10);
      const p0 = project(r, c, z00);
      const p1 = project(r, c + 1, z01);
      const p2 = project(r + 1, c + 1, z11);
      const p3 = project(r + 1, c, z10);
      quads.push({
        pts: [p0, p1, p2, p3],
        depth: 0.25 * (p0.depth + p1.depth + p2.depth + p3.depth),
        zAvg,
      });
    }
  }
  quads.sort((a, b) => a.depth - b.depth);

  quads.forEach((q) => {
    const t = (q.zAvg - zMin) / (zMax - zMin);
    let fill;
    if (q.zAvg <= voidThr) fill = "rgba(14, 165, 233, 0.88)";
    else if (t > 0.72) fill = "rgba(239, 68, 68, 0.85)";
    else if (t > 0.48) fill = "rgba(245, 158, 11, 0.80)";
    else fill = "rgba(52, 211, 153, 0.76)";

    ctx.beginPath();
    ctx.moveTo(q.pts[0].x, q.pts[0].y);
    ctx.lineTo(q.pts[1].x, q.pts[1].y);
    ctx.lineTo(q.pts[2].x, q.pts[2].y);
    ctx.lineTo(q.pts[3].x, q.pts[3].y);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = "rgba(15, 23, 42, 0.28)";
    ctx.lineWidth = 0.6;
    ctx.stroke();
  });

  ctx.fillStyle = "#38bdf8";
  ctx.font = "600 10px Inter";
  ctx.fillText("■ Azul: Vacío Magnético Hidrotermal (Zona Pirita/Cuarzo)", 8, 14);
}

async function fetchGeeTemplate() {
  if (!state.analysis) return;
  const tpl = document.getElementById("selGeeTemplate").value;
  const resp = await fetch("/api/gee-script", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      template_type: tpl,
      roi_name: state.analysis.metadata.roi_name,
      bbox: state.analysis.metadata.bbox,
      start_date: document.getElementById("inpStartDate").value,
      end_date: document.getElementById("inpEndDate").value,
      cloud_cover_max: Number(document.getElementById("inpCloudMax").value),
      ndvi_threshold: Number(document.getElementById("inpNdviThr").value),
      deposit_model: state.userOverrodeGoldType ? (document.getElementById("inpDepositModel").value || "auto_dual") : "auto_dual",
    }),
  });
  const data = await resp.json();
  document.getElementById("geeCodeBox").textContent = data.code || "";
}

async function saveProjectToSupabase() {
  if (!state.analysis) return;
  const name = prompt("Nombre del proyecto exploratorio para guardar en la nube:", state.analysis.metadata.roi_name);
  if (!name) return;
  const cfg = buildAnalysisPayload(name);
  const resp = await fetch("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name,
      district_code: document.getElementById("presetSelect").value,
      sensor_mode: cfg.sensor_mode,
      deposit_model: cfg.deposit_model,
      center_lat: cfg.lat,
      center_lon: cfg.lon,
      roi_size_km: cfg.roi_size_km,
      bbox: state.analysis.metadata.bbox,
      config_json: cfg,
    }),
  });
  const out = await resp.json();
  if (out.saved) {
    showToast("Proyecto guardado en la base de datos Cloud.");
  } else {
    showToast("Aviso al guardar proyecto: verifique conexión.");
  }
}

async function openCloudModal() {
  const modal = document.getElementById("cloudModal");
  const wrap = document.getElementById("cloudRunsTableWrap");
  modal.classList.remove("hidden");
  wrap.innerHTML = "<p>Consultando corridas guardadas...</p>";

  try {
    const [rRuns, rProjs] = await Promise.all([fetch("/api/runs?limit=15"), fetch("/api/projects?limit=10")]);
    const runsData = await rRuns.json();
    const projsData = await rProjs.json();

    const rowsHtml = (runsData.runs || [])
      .map(
        (r) => `<tr style="cursor:pointer;" onclick="loadCloudRun(${r.center_lat}, ${r.center_lon}, '${(r.district_name || "").replace(/'/g, "")}', '${r.deposit_model || "orogenico_vetas"}')">
          <td>${(r.created_at || "").slice(0, 16).replace("T", " ")}</td>
          <td><strong>${r.district_name || r.quadrant_key}</strong></td>
          <td>${r.sensor_mode}</td>
          <td><b>${r.mpi_score}</b> (${r.classification_code})</td>
          <td>${r.targets_count} (${r.p1_targets_count} P1)</td>
          <td>${r.validation_kappa ?? "--"}</td>
        </tr>`
      )
      .join("");

    wrap.innerHTML = `
      <h3 style="margin:6px 0;">Últimas Corridas Analíticas (${runsData.count}) — <small style="color:var(--accent);">Clic en una fila para reabrir zona</small></h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>Fecha UTC</th><th>Zona Explorada</th><th>Sensor</th><th>MPI</th><th>Focos Au</th><th>Kappa</th></tr>
          </thead>
          <tbody>${rowsHtml || "<tr><td colspan='6'>Sin registros aún</td></tr>"}</tbody>
        </table>
      </div>
      <p class="muted-note" style="margin-top:10px;">Proyectos guardados: <strong>${projsData.count}</strong></p>
    `;
  } catch (err) {
    wrap.innerHTML = `<p>Error consultando historial: ${err.message}</p>`;
  }
}

window.loadCloudRun = function (lat, lon, name, model) {
  document.getElementById("cloudModal").classList.add("hidden");
  jumpToLocation(Number(lat), Number(lon), name || "Zona Recuperada", model || null, true);
};

async function copyToClipboard(text, msg) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(msg || "Copiado al portapapeles");
  } catch (_) {
    showToast("No se pudo copiar automáticamente");
  }
}

function showToast(message) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3400);
}

function downloadTextFile(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/* ============================================================================
   10. Control de Acceso (Login Seguro) y Creación / Gestión de Usuarios
   ============================================================================ */
function escapeHtmlStr(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getStoredAuthToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY) || sessionStorage.getItem(AUTH_TOKEN_KEY) || null;
}

function saveAuthSession(token, user, remember = true) {
  state.authToken = token;
  state.currentUser = user;
  const store = remember ? localStorage : sessionStorage;
  const other = remember ? sessionStorage : localStorage;
  other.removeItem(AUTH_TOKEN_KEY);
  other.removeItem(AUTH_USER_KEY);
  store.setItem(AUTH_TOKEN_KEY, token);
  store.setItem(AUTH_USER_KEY, JSON.stringify(user || {}));
  updateActiveUserUi();
}

function clearAuthSession() {
  state.authToken = null;
  state.currentUser = null;
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
  sessionStorage.removeItem(AUTH_TOKEN_KEY);
  sessionStorage.removeItem(AUTH_USER_KEY);
  const passEl = document.getElementById("inpLoginPass");
  if (passEl) passEl.value = "";
  const errEl = document.getElementById("loginErrorBox");
  if (errEl) {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }
  document.getElementById("authLoginOverlay")?.classList.remove("hidden");
}

function updateActiveUserUi() {
  const lbl = document.getElementById("activeUserLabel");
  if (lbl && state.currentUser?.username) {
    lbl.textContent = state.currentUser.username;
  }
}

async function checkAuthAndBoot() {
  const tok = getStoredAuthToken();
  if (!tok) {
    clearAuthSession();
    return;
  }
  try {
    const r = await fetch("/api/auth/me", {
      headers: { Authorization: `Bearer ${tok}` },
    });
    if (!r.ok) {
      clearAuthSession();
      return;
    }
    const data = await r.json();
    state.authToken = tok;
    state.currentUser = data.user || { username: "Momentum", role: "admin" };
    updateActiveUserUi();
    document.getElementById("authLoginOverlay")?.classList.add("hidden");
    await startGeoAuWorkspace();
  } catch (_) {
    clearAuthSession();
  }
}

function bindAuthAndUserEvents() {
  document.getElementById("loginForm")?.addEventListener("submit", handleLoginSubmit);

  document.getElementById("btnTogglePassVis")?.addEventListener("click", () => {
    const inp = document.getElementById("inpLoginPass");
    if (!inp) return;
    inp.type = inp.type === "password" ? "text" : "password";
  });

  document.getElementById("btnLogout")?.addEventListener("click", handleLogout);
  document.getElementById("btnOpenUsersModal")?.addEventListener("click", openUsersModal);
  document.getElementById("btnCloseUsersModal")?.addEventListener("click", () => {
    document.getElementById("usersModal")?.classList.add("hidden");
  });
  document.getElementById("createUserForm")?.addEventListener("submit", handleCreateUser);
}

async function handleLoginSubmit(ev) {
  ev.preventDefault();
  // Iniciar captura GPS dentro del gesto de clic del usuario para compatibilidad móvil iOS/Android
  beginDeviceGpsCapture();
  const username = (document.getElementById("inpLoginUser")?.value || "").trim();
  const password = document.getElementById("inpLoginPass")?.value || "";
  const remember = document.getElementById("chkRememberSession")?.checked ?? true;
  const errBox = document.getElementById("loginErrorBox");
  const btn = document.getElementById("btnSubmitLogin");

  if (errBox) {
    errBox.classList.add("hidden");
    errBox.textContent = "";
  }
  if (btn) btn.disabled = true;

  try {
    const r = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const out = await r.json();
    if (!r.ok || !out.authenticated) {
      if (errBox) {
        errBox.textContent = out.detail || "Usuario o clave incorrectos.";
        errBox.classList.remove("hidden");
      }
      return;
    }

    saveAuthSession(out.token, out.user, remember);
    document.getElementById("authLoginOverlay")?.classList.add("hidden");
    showToast(`Bienvenido, ${out.user.username}`);
    await startGeoAuWorkspace();
  } catch (err) {
    if (errBox) {
      errBox.textContent = "Error de conexión al validar credenciales.";
      errBox.classList.remove("hidden");
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}

function handleLogout() {
  ["usersModal", "methodologyModal", "guideModal", "cloudModal", "reportPreviewModal"].forEach((mid) => {
    document.getElementById(mid)?.classList.add("hidden");
  });
  clearDistanceMeasurement();
  if (isMobileViewport() && state.mobileView !== "map") {
    switchMobileView("map");
  }
  clearAuthSession();
  showToast("Sesión cerrada correctamente.");
}

async function openUsersModal() {
  if (!state.authToken) {
    clearAuthSession();
    return;
  }
  document.getElementById("usersModal")?.classList.remove("hidden");
  const msg = document.getElementById("userCreateMsg");
  if (msg) msg.classList.add("hidden");
  await loadUsersList();
}

async function loadUsersList() {
  const wrap = document.getElementById("usersTableWrap");
  const countBadge = document.getElementById("usersCountBadge");
  if (!wrap) return;
  wrap.innerHTML = "<p class='muted-note'>Cargando usuarios...</p>";

  try {
    const r = await fetch("/api/auth/users", {
      headers: { Authorization: `Bearer ${state.authToken}` },
    });
    if (r.status === 401) {
      clearAuthSession();
      return;
    }
    const data = await r.json();
    const users = data.users || [];
    if (countBadge) countBadge.textContent = `${users.length} cuenta(s)`;

    const roleLabels = {
      admin: "Administrador",
      geologo: "Geólogo",
      operador: "Campo",
      lector: "Lectura",
    };

    const rowsHtml = users
      .map((u) => {
        const uname = escapeHtmlStr(u.username);
        const fname = escapeHtmlStr(u.full_name || u.username);
        const rLbl = roleLabels[u.role] || escapeHtmlStr(u.role);
        const cby = escapeHtmlStr(u.created_by || "Sistema");
        const safeJsUser = JSON.stringify(String(u.username));
        const actionCell = u.is_primary
          ? `<span class="status-chip activo">Principal</span>`
          : `<button type="button" class="btn-xs" style="color:#fca5a5;border-color:rgba(239,68,68,0.5);" onclick='deleteAppUser(${safeJsUser})'>🗑 Eliminar</button>`;
        return `<tr>
          <td><strong>${uname}</strong></td>
          <td>${fname}</td>
          <td><span class="pill">${rLbl}</span></td>
          <td>${cby}</td>
          <td>${actionCell}</td>
        </tr>`;
      })
      .join("");

    wrap.innerHTML = `
      <table class="data-table">
        <thead>
          <tr><th>Usuario</th><th>Nombre</th><th>Perfil</th><th>Creado por</th><th>Estado</th></tr>
        </thead>
        <tbody>${rowsHtml || "<tr><td colspan='5'>Sin usuarios registrados</td></tr>"}</tbody>
      </table>
    `;
  } catch (err) {
    wrap.innerHTML = `<p class="muted-note">Error cargando usuarios: ${escapeHtmlStr(err.message)}</p>`;
  }
}

async function handleCreateUser(ev) {
  ev.preventDefault();
  const username = (document.getElementById("inpNewUsername")?.value || "").trim();
  const fullName = (document.getElementById("inpNewFullName")?.value || "").trim();
  const password = document.getElementById("inpNewPassword")?.value || "";
  const role = document.getElementById("selNewUserRole")?.value || "admin";
  const msgEl = document.getElementById("userCreateMsg");
  const btn = document.getElementById("btnCreateUser");

  if (msgEl) msgEl.classList.add("hidden");
  if (btn) btn.disabled = true;

  try {
    const r = await fetch("/api/auth/users", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${state.authToken}`,
      },
      body: JSON.stringify({ username, password, full_name: fullName, role }),
    });
    const out = await r.json();
    if (!r.ok || !out.created) {
      if (msgEl) {
        msgEl.textContent = out.detail || "No se pudo crear el usuario.";
        msgEl.className = "user-create-msg err";
      }
      return;
    }

    if (msgEl) {
      msgEl.textContent = `Usuario "${out.user.username}" creado. Ya puede ingresar a GeoAuV2.`;
      msgEl.className = "user-create-msg ok";
    }
    document.getElementById("createUserForm")?.reset();
    await loadUsersList();
    showToast(`Usuario ${out.user.username} habilitado`);
  } catch (err) {
    if (msgEl) {
      msgEl.textContent = "Error de red al crear el usuario.";
      msgEl.className = "user-create-msg err";
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}

window.deleteAppUser = async function (username) {
  if (!username || username.toLowerCase() === "momentum") return;
  try {
    const r = await fetch(`/api/auth/users/${encodeURIComponent(username)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${state.authToken}` },
    });
    if (r.ok) {
      showToast(`Usuario ${username} eliminado`);
      await loadUsersList();
    } else {
      const out = await r.json();
      showToast(out.detail || "No se pudo eliminar el usuario");
    }
  } catch (_) {
    showToast("Error eliminando usuario");
  }
};

/* ============================================================================
   12. Utilidades Globales Compartidas: Terreno, Medición, Polígono, PDF y Menú Clic Derecho
   ============================================================================ */
function startPeekBase(ev) {
  if (ev && ev.cancelable) ev.preventDefault();
  if (state.isPeekingBase) return;
  state.isPeekingBase = true;
  const btn = document.getElementById("btnPeekBase");
  if (btn) {
    btn.classList.add("peeking");
    btn.textContent = "👁️ Viendo Terreno...";
  }
  document.getElementById("btnSimplePeek")?.classList.add("active");
  document.getElementById("btnMobileFabPeek")?.classList.add("active");
  if (rasterOverlay) rasterOverlay.setOpacity(0.03);
}

function stopPeekBase() {
  if (!state.isPeekingBase) return;
  state.isPeekingBase = false;
  const btn = document.getElementById("btnPeekBase");
  if (btn) {
    btn.classList.remove("peeking");
    btn.textContent = "👁️ Ver Terreno Real";
  }
  document.getElementById("btnSimplePeek")?.classList.remove("active");
  document.getElementById("btnMobileFabPeek")?.classList.remove("active");
  if (rasterOverlay) {
    rasterOverlay.setOpacity(Number(document.getElementById("rngOpacity").value) / 100);
  }
}

function togglePeekBase() {
  if (state.isPeekingBase) stopPeekBase();
  else startPeekBase();
}

function bindPeekButton(btn) {
  if (!btn) return;
  let touchStartTs = 0;
  let wasPeekingAtStart = false;
  btn.addEventListener("mousedown", startPeekBase);
  ["mouseup", "mouseleave"].forEach((evtName) => {
    btn.addEventListener(evtName, stopPeekBase);
  });
  btn.addEventListener("contextmenu", (ev) => ev.preventDefault());
  btn.addEventListener("selectstart", (ev) => ev.preventDefault());
  btn.addEventListener(
    "touchstart",
    (ev) => {
      if (ev.cancelable) ev.preventDefault();
      touchStartTs = Date.now();
      wasPeekingAtStart = state.isPeekingBase;
      if (!state.isPeekingBase) startPeekBase(ev);
    },
    { passive: false }
  );
  btn.addEventListener(
    "touchend",
    (ev) => {
      if (ev.cancelable) ev.preventDefault();
      const elapsed = Date.now() - touchStartTs;
      if (wasPeekingAtStart || elapsed >= 260) {
        stopPeekBase();
      }
    },
    { passive: false }
  );
  btn.addEventListener("touchcancel", () => stopPeekBase());
}

async function openPrintableReport() {
  const analysis = state.analysis;
  const rawHtml = analysis?.standalone_report_html;
  if (!rawHtml) {
    showToast("Primero ejecute un estudio de zona para generar el informe PDF con mapa.");
    return false;
  }

  let finalHtml = rawHtml;
  const overlayKey = document.getElementById("selRasterLayer")?.value || "paleo_subsurface";
  const basemapKey = document.getElementById("selBaseMap")?.value || (typeof activeBaseKey === "string" ? activeBaseKey : "google_sat");
  const opacity = Number(document.getElementById("rngOpacity")?.value ?? 84) / 100;
  const showLabels = Boolean(state.labelsVisible);
  const showAnm = Boolean(document.getElementById("chkVecAnm")?.checked ?? true);
  const showFallas = Boolean(document.getElementById("chkVecFallas")?.checked ?? true);
  const showRunap = Boolean(document.getElementById("chkSimpleRunap")?.checked ?? true);
  const showTargets = Boolean(document.getElementById("chkVecTargets")?.checked ?? true);

  const isDefaultView =
    overlayKey === "paleo_subsurface" &&
    ["google_sat", "google_hybrid", ""].includes(basemapKey) &&
    Math.abs(opacity - 0.84) < 0.06 &&
    showLabels &&
    showAnm &&
    showFallas &&
    showRunap &&
    showTargets;

  if (!isDefaultView) {
    showToast("Sincronizando mapa HD del informe con su vista actual...");
    try {
      const resp = await fetch("/api/report/render-map", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          metadata: analysis.metadata,
          targets: analysis.targets || [],
          targets_geojson: analysis.targets_geojson || {},
          vector_layers: analysis.vector_layers || {},
          overlay_uri: overlayKey !== "none" ? (analysis.raster_overlays?.[overlayKey] || null) : null,
          rgb_fallback_uri: analysis.raster_overlays?.rgb_natural_432 || null,
          overlay_key: overlayKey,
          basemap_key: basemapKey,
          opacity,
          show_labels: showLabels,
          show_anm: showAnm,
          show_fallas: showFallas,
          show_runap: showRunap,
          show_targets: showTargets,
        }),
      });
      if (resp.ok) {
        const rendered = await resp.json();
        const doc = new DOMParser().parseFromString(rawHtml, "text/html");
        const imgEl = doc.getElementById("reportMainMapImg");
        const capEl = doc.getElementById("reportMainMapCap");
        const legEl = doc.getElementById("reportMainMapLegend");
        if (imgEl && rendered.map_jpeg_uri) imgEl.setAttribute("src", rendered.map_jpeg_uri);
        if (capEl && rendered.caption_html) capEl.innerHTML = rendered.caption_html;
        if (legEl && rendered.legend_html) legEl.innerHTML = rendered.legend_html;
        finalHtml = "<!DOCTYPE html>\n" + doc.documentElement.outerHTML;
      }
    } catch (err) {
      console.warn("No se pudo re-renderizar vista personalizada del mapa:", err);
    }
  }

  state.latestSyncedReportHtml = finalHtml;

  const modal = document.getElementById("reportPreviewModal");
  const frame = document.getElementById("reportPreviewFrame");
  if (modal && frame) {
    const embeddedHtml = finalHtml.replace(
      "</head>",
      "<style>.no-print.action-bar{display:none!important;}</style></head>"
    );
    frame.srcdoc = embeddedHtml;
    modal.classList.remove("hidden");
    return true;
  }

  const nameSlug = String(analysis?.metadata?.roi_name || "GeoAuV2").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 42);
  downloadTextFile(finalHtml, `Informe_GeoAuV2_${nameSlug}.html`, "text/html;charset=utf-8");
  return true;
}

function addPolyDrawVertex(lat, lng) {
  state.polyDrawPts.push([lat, lng]);
  renderPolyDrawPreview();
}

function placeMeasurePoint(lat, lng) {
  state.measurePts.push([lat, lng]);
  if (state.measurePts.length === 1) {
    measureLayerGroup.clearLayers();
    L.circleMarker([lat, lng], { radius: 6, color: "#00e5ff", weight: 2, fillColor: "#0b0f17", fillOpacity: 1 })
      .bindTooltip("A", { permanent: true, direction: "left", className: "measure-tooltip-perm" })
      .addTo(measureLayerGroup);

    const btn = document.getElementById("btnMeasureDist");
    if (btn) btn.textContent = "📏 Clic Punto B (Cancelar)";
    const body = document.getElementById("measureCardBody");
    if (body) {
      body.innerHTML = `<strong>Punto A fijado</strong> (${lat.toFixed(5)}, ${lng.toFixed(5)}).<br>Mueva el cursor y haga clic en el <strong>Punto B (destino)</strong>.`;
    }
    showToast("Punto A fijado. Ahora haga clic en el Punto B para medir la distancia.");
    return;
  }

  const p1 = state.measurePts[state.measurePts.length - 2];
  const p2 = state.measurePts[state.measurePts.length - 1];
  if (rubberBandLine) {
    map.removeLayer(rubberBandLine);
    rubberBandLine = null;
  }
  const distM = map.distance(p1, p2);
  const distFull = formatDistanceMetric(distM);
  const distMain = distM >= 1000 ? `${(distM / 1000).toFixed(2)} km` : `${Math.round(distM).toLocaleString("es-CO")} m`;
  const { azimuth, strike } = calculateBearingAndStrike(p1[0], p1[1], p2[0], p2[1]);

  const e1 = sampleElevationAt(p1[0], p1[1]);
  const e2 = sampleElevationAt(p2[0], p2[1]);
  const elevStr = e1 !== null && e2 !== null
    ? `<br><span>⛰️ Desnivel A → B: <strong>${e2 - e1 >= 0 ? "+" : ""}${e2 - e1} m</strong> (${e1} → ${e2} msnm)</span>`
    : "";

  drawTransectLineOnMap(p1, p2, `📏 ${distFull}`);
  state.customTransect = [p1, p2];
  document.getElementById("profileSourceLbl").textContent = `${distMain} · ${strike}`;
  drawCrossSectionProfile();

  const body = document.getElementById("measureCardBody");
  const actions = document.getElementById("measureCardActions");
  if (body && actions) {
    body.innerHTML = `
      <div class="measure-big-dist">📏 ${distFull}</div>
      <div style="margin-top:3px;color:var(--text-muted);font-size:11px;">
        Rumbo: <strong>${strike}</strong> (Azimut ${azimuth}°)
        ${elevStr}
      </div>
    `;
    actions.classList.remove("hidden");
  }

  state.measureMode = false;
  state.measurePts = [];
  document.getElementById("map")?.classList.remove("measuring-cursor");
  const btn = document.getElementById("btnMeasureDist");
  if (btn) {
    btn.classList.remove("btn-primary-outline");
    btn.textContent = "📏 Medir Distancia";
  }
  document.getElementById("btnSimpleMeasure")?.classList.remove("active");
  document.getElementById("btnMobileFabMeasure")?.classList.remove("active");
  document.getElementById("btnClearMeasure")?.classList.remove("hidden");
  showToast(`Distancia medida: ${distFull}`);
}

function bindMobileMinimalUI() {
  document.getElementById("btnMobileSearchTrigger")?.addEventListener("click", () => {
    switchMobileView("left");
    setTimeout(() => document.getElementById("inpSimpleSearch")?.focus(), 220);
  });

  document.getElementById("btnMobileQuickGps")?.addEventListener("click", () => {
    document.getElementById("btnMyGps")?.click();
  });

  const moreBtn = document.getElementById("btnMobileMoreMenu");
  const moreMenu = document.getElementById("mobileMoreMenu");
  moreBtn?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    document.getElementById("simpleLayersPopover")?.classList.add("hidden");
    moreMenu?.classList.toggle("hidden");
  });

  moreMenu?.querySelectorAll("[data-mmenu]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.mmenu;
      moreMenu.classList.add("hidden");
      if (act === "users") document.getElementById("btnOpenUsersModal")?.click();
      else if (act === "theme") document.getElementById("btnTheme")?.click();
      else if (act === "sources") openMethodologyModal("sources");
      else if (act === "guide") document.getElementById("guideModal")?.classList.remove("hidden");
      else if (act === "logout") document.getElementById("btnLogout")?.click();
    });
  });

  const closeMoreOutside = (ev) => {
    if (
      moreMenu &&
      !moreMenu.classList.contains("hidden") &&
      !moreMenu.contains(ev.target) &&
      !moreBtn?.contains(ev.target)
    ) {
      moreMenu.classList.add("hidden");
    }
  };
  document.addEventListener("click", closeMoreOutside);
  document.addEventListener("touchstart", closeMoreOutside, { passive: true });

  document.getElementById("btnMobileFabLayers")?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    moreMenu?.classList.add("hidden");
    document.getElementById("simpleLayersPopover")?.classList.toggle("hidden");
    syncMobileBackdrop();
  });

  document.getElementById("btnMobileFabPeek")?.addEventListener("click", () => {
    togglePeekBase();
  });

  document.getElementById("btnMobileFabMeasure")?.addEventListener("click", () => {
    if (state.isDrawingPoly) cancelPolygonDrawMode();
    if (state.measureMode) clearDistanceMeasurement();
    else startDistanceMeasureMode();
  });

  document.getElementById("btnCloseMobileHover")?.addEventListener("click", () => {
    document.getElementById("simpleHoverBar")?.classList.remove("mobile-tap-open");
  });

  document.getElementById("btnMobileAnalyzePin")?.addEventListener("click", () => {
    hideMobilePinAnalyzeBar();
    runPipeline();
  });
  document.getElementById("btnMobileCancelPin")?.addEventListener("click", () => {
    hideMobilePinAnalyzeBar();
  });

  document.querySelectorAll("#mobileSizePills .msp-btn").forEach((pill) => {
    pill.addEventListener("click", () => {
      const sz = pill.dataset.msize;
      document.querySelectorAll("#mobileSizePills .msp-btn").forEach((b) => b.classList.toggle("active", b === pill));
      if (sz === "polygon") {
        setSimpleAreaMode("polygon");
      } else {
        const roiInp = document.getElementById("inpRoiKm");
        if (roiInp) roiInp.value = sz;
        setSimpleAreaMode("square");
        syncSimpleSelectorsFromTechnical();
      }
    });
  });
}

function attachContextMenuToLayer(layer, featureCtx) {
  if (!layer || typeof layer.on !== "function") return;
  layer.on("contextmenu", (ev) => {
    L.DomEvent.stopPropagation(ev);
    if (ev.originalEvent) L.DomEvent.preventDefault(ev.originalEvent);
    openMapContextMenu(ev, { ...featureCtx, layer });
  });
}

function getQuickContextSample(lat, lng) {
  const pi = state.analysis?.pixel_inspector;
  const bbox = state.analysis?.metadata?.bbox;
  if (!pi || !bbox) return "";
  const [minLon, minLat, maxLon, maxLat] = bbox;
  if (lng < minLon || lng > maxLon || lat < minLat || lat > maxLat) return "";
  const g = pi.grid_size;
  const col = Math.min(g - 1, Math.max(0, Math.floor(((lng - minLon) / (maxLon - minLon)) * g)));
  const row = Math.min(g - 1, Math.max(0, Math.floor(((maxLat - lat) / (maxLat - minLat)) * g)));
  const pVal = pi.prospectivity?.[row]?.[col];
  const subVal = pi.subsurface_prospectivity?.[row]?.[col];
  const elev = pi.elevation_m?.[row]?.[col];
  const parts = [];
  if (typeof pVal === "number" && pVal >= 0) parts.push(`Oro ${Math.round(pVal * 100)}%`);
  if (typeof subVal === "number" && subVal >= 0) parts.push(`Subsuelo ${Math.round(subVal * 100)}%`);
  if (typeof elev === "number" && elev >= 0) parts.push(`${Math.round(elev)} msnm`);
  return parts.join(" · ");
}

function closeMapContextMenu() {
  const menu = document.getElementById("mapContextMenu");
  if (menu && !menu.classList.contains("hidden")) {
    menu.classList.add("hidden");
  }
}

function openMapContextMenu(ev, featureCtx = null) {
  const menu = document.getElementById("mapContextMenu");
  if (!menu || !ev?.latlng) return;

  document.getElementById("simpleLayersPopover")?.classList.add("hidden");

  const { lat, lng } = ev.latlng;
  state.ctxMenu = {
    lat: Number(lat.toFixed(6)),
    lon: Number(lng.toFixed(6)),
    featureLayer: featureCtx?.layer || null,
    featureCtx: featureCtx || null,
  };

  const coordsEl = document.getElementById("mcmCoords");
  if (coordsEl) coordsEl.textContent = `📍 ${lat.toFixed(5)}, ${lng.toFixed(5)}`;

  const metaEl = document.getElementById("mcmMeta");
  const sampleTxt = getQuickContextSample(lat, lng);
  const metaParts = [];
  if (featureCtx?.label) {
    metaParts.push(featureCtx.detail ? `${featureCtx.label} (${featureCtx.detail})` : featureCtx.label);
  }
  if (sampleTxt) metaParts.push(sampleTxt);
  if (metaEl) {
    if (metaParts.length) {
      metaEl.textContent = metaParts.join(" · ");
      metaEl.classList.remove("hidden");
    } else {
      metaEl.textContent = "";
      metaEl.classList.add("hidden");
    }
  }

  const featBtn = document.getElementById("mcmFeatureInfoBtn");
  const featLbl = document.getElementById("mcmFeatureInfoLbl");
  const hasPopup = Boolean(
    featureCtx?.popupHtml ||
    (featureCtx?.layer && typeof featureCtx.layer.getPopup === "function" && featureCtx.layer.getPopup())
  );
  if (featBtn) featBtn.classList.toggle("hidden", !hasPopup);
  if (featLbl && hasPopup) {
    featLbl.textContent = featureCtx.kind === "anm"
      ? "Ver ficha de licencia ANM"
      : `Ver ficha (${featureCtx.label || "elemento"})`;
  }

  const hasAnalysis = Boolean(state.analysis?.standalone_report_html);
  menu.querySelectorAll('[data-ctx-action="download_pdf"], [data-ctx-action="export_gpx"]').forEach((btn) => {
    btn.classList.toggle("mcm-muted", !hasAnalysis);
  });

  // Medir tamaño tras hacer visible pero invisible brevemente para clampear dentro del viewport
  menu.style.visibility = "hidden";
  menu.classList.remove("hidden");

  const orig = ev.originalEvent;
  let clientX = orig?.clientX;
  let clientY = orig?.clientY;
  if (!Number.isFinite(clientX) || !Number.isFinite(clientY)) {
    const pt = map.latLngToContainerPoint(ev.latlng);
    const rect = document.getElementById("map").getBoundingClientRect();
    clientX = rect.left + pt.x;
    clientY = rect.top + pt.y;
  }

  const mw = menu.offsetWidth || 290;
  const mh = menu.offsetHeight || 340;
  const pad = 10;
  const left = Math.max(pad, Math.min(window.innerWidth - mw - pad, clientX));
  const top = Math.max(pad, Math.min(window.innerHeight - mh - pad, clientY));
  menu.style.left = `${Math.round(left)}px`;
  menu.style.top = `${Math.round(top)}px`;
  menu.style.visibility = "visible";
}

function handleMapContextAction(action) {
  const { lat, lon, featureLayer, featureCtx } = state.ctxMenu || {};
  closeMapContextMenu();
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

  const coordStr = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;

  if (action === "study_here" || action === "study_detail" || action === "study_micro") {
    clearCustomPolygon();
    setSimpleAreaMode("square");
    if (action === "study_detail" || action === "study_micro") {
      const roiInp = document.getElementById("inpRoiKm");
      if (roiInp) roiInp.value = action === "study_micro" ? "0.5" : "1";
      syncSimpleSelectorsFromTechnical();
    }
    const s1 = document.getElementById("inpSimpleSearch");
    const s2 = document.getElementById("inpPlaceSearch");
    if (s1) s1.value = coordStr;
    if (s2) s2.value = coordStr;
    jumpToLocation(lat, lon, `Punto (${lat.toFixed(4)}, ${lon.toFixed(4)})`, null, true);
    return;
  }

  if (action === "set_center") {
    clearCustomPolygon();
    setSimpleAreaMode("square");
    applySelectedCenterPoint(lat, lon, featureCtx?.label || null);
    return;
  }

  if (action === "measure_from_here") {
    if (state.isDrawingPoly) cancelPolygonDrawMode();
    clearDistanceMeasurement();
    startDistanceMeasureMode();
    placeMeasurePoint(lat, lon);
    return;
  }

  if (action === "draw_lot_from_here") {
    startPolygonDrawMode();
    addPolyDrawVertex(lat, lon);
    showToast("Vértice V1 fijado. Haga clic para añadir los demás vértices de su lote.");
    return;
  }

  if (action === "toggle_peek") {
    togglePeekBase();
    return;
  }

  if (action === "download_pdf") {
    openPrintableReport();
    return;
  }

  if (action === "export_gpx") {
    if (!state.analysis) {
      showToast("Primero ejecute un estudio de zona para exportar puntos GPX.");
      return;
    }
    exportTargetsGpx();
    return;
  }

  if (action === "open_feature_popup") {
    if (featureCtx?.popupHtml && map) {
      L.popup().setLatLng([lat, lon]).setContent(featureCtx.popupHtml).openOn(map);
    } else if (featureLayer && typeof featureLayer.openPopup === "function") {
      featureLayer.openPopup(L.latLng(lat, lon));
    }
    return;
  }

  if (action === "copy_coords") {
    copyToClipboard(`${lat.toFixed(6)}, ${lon.toFixed(6)}`, "Coordenadas GPS copiadas");
    return;
  }

  if (action === "open_gmaps") {
    window.open(`https://www.google.com/maps?q=${lat.toFixed(6)},${lon.toFixed(6)}`, "_blank", "noopener");
  }
}

function bindMapContextMenuEvents() {
  const menu = document.getElementById("mapContextMenu");
  if (!menu) return;

  menu.addEventListener("contextmenu", (ev) => ev.preventDefault());
  menu.querySelectorAll("[data-ctx-action]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      handleMapContextAction(btn.dataset.ctxAction);
    });
  });

  document.addEventListener("mousedown", (ev) => {
    if (ev.button === 2) return;
    if (!menu.classList.contains("hidden") && !menu.contains(ev.target)) {
      closeMapContextMenu();
    }
  });

  const reportModal = document.getElementById("reportPreviewModal");
  const closeReportModal = () => reportModal?.classList.add("hidden");
  document.getElementById("btnCloseReportModal")?.addEventListener("click", closeReportModal);
  reportModal?.addEventListener("click", (ev) => {
    if (ev.target === reportModal) closeReportModal();
  });
  document.getElementById("btnPrintReportFrame")?.addEventListener("click", () => {
    const frame = document.getElementById("reportPreviewFrame");
    if (frame?.contentWindow) {
      frame.contentWindow.focus();
      frame.contentWindow.print();
    }
  });
  document.getElementById("btnDownloadReportHtml")?.addEventListener("click", () => {
    const rawHtml = state.latestSyncedReportHtml || state.analysis?.standalone_report_html;
    if (!rawHtml) return;
    const slug = String(state.analysis?.metadata?.roi_name || "GeoAuV2").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 42);
    downloadTextFile(rawHtml, `Informe_GeoAuV2_${slug}.html`, "text/html;charset=utf-8");
    showToast("Informe .HTML con mapas descargado.");
  });
}
