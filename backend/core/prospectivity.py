"""
Favorabilidad Mineral Ponderada, Prospectividad Aurífera Integrada y Plan Exploratorio — GeoAuV2
- Suma ponderada normalizada Σ(wi*xi)/Σ(wi) con compuerta física de amplitud mineralógica (`physical_gate`)
  para evitar que escenas estériles se inflen artificialmente por estiramiento local P2-P98.
- Aislamiento estricto del modo aluvial (`alluvial_power` actúa exclusivamente en `aluvial_placer`).
- Preservación estricta de evidencia observable (`strict_evidence_mask=True` mantiene `NaN` bajo bosque denso,
  nubes SCL e infraestructura urbana sin inventar polígonos estructurales bajo dosel).
- Rechazo automático de cuerpos marinos abiertos (0% potencial aurífero).
"""
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

from backend.config import DEPOSIT_MODELS
from backend.services.sgc_service import SGCService


# Rangos empíricos de percentil P90 de cocientes crudos (estéril -> mineralizado)
# que calibran la amplitud real de absorción mineral antes de aceptar percentiles locales estirados.
PHYSICAL_AMPLITUDE_RANGES: Dict[str, Tuple[float, float]] = {
    "s2_arcilla_cai": (1.36, 1.92),
    "s2_feox": (1.58, 2.30),
    "s2_gossan": (3.70, 6.20),
    "s2_pai": (0.82, 1.28),
    "s2_ferroso": (1.25, 1.85),
    "s2_aluvial_turbidez": (1.05, 1.48),
    "l8_arcilla": (1.22, 1.76),
    "l8_feox": (1.28, 2.22),
    "l8_hidrotermal": (1.60, 3.60),
    "alunita": (1.04, 1.32),
    "aaa_rbd5": (1.02, 1.18),
    "caolinita": (1.04, 1.32),
    "sericita": (1.03, 1.22),
    "ohi": (1.04, 1.34),
    "mgoh_co3": (1.02, 1.18),
    "clorita": (1.02, 1.18),
    "calcita": (1.03, 1.25),
    "fe3": (1.20, 2.05),
    "fe2": (1.35, 2.10),
    "gossan": (1.35, 2.45),
    "cuarzo": (1.005, 1.055),
    "silice": (1.005, 1.045),
}


def _compute_index_physical_gate(index_key: str, raw_arr: np.ndarray | None) -> float:
    """
    Evalúa la amplitud física real (P90 del cociente sin normalizar) para impedir que terrenos
    litológicamente planos reciban puntajes de 1.0 tras normalización local.
    Retorna un factor multiplicativo en [0.28, 1.00].
    """
    if raw_arr is None or index_key not in PHYSICAL_AMPLITUDE_RANGES:
        return 1.0
    valid = raw_arr[np.isfinite(raw_arr)]
    if valid.size < 8:
        return 0.45
    raw_p90 = float(np.percentile(valid, 90))
    lo_thr, hi_thr = PHYSICAL_AMPLITUDE_RANGES[index_key]
    t = float(np.clip((raw_p90 - lo_thr) / max(hi_thr - lo_thr, 1e-6), 0.0, 1.0))
    return round(0.28 + 0.72 * t, 4)


def compute_mineral_favorability(
    norm_indices: Dict[str, np.ndarray],
    deposit_model: str = "orogenico_vetas",
    aster_swir_available: bool = True,
    custom_weights: Dict[str, float] | None = None,
    strict_nan: bool = False,
    raw_indices: Dict[str, np.ndarray] | None = None,
) -> Tuple[np.ndarray, Dict[str, float], str]:
    """
    Calcula el mapa de Favorabilidad Espectral Mineral [0, 1] evitando doble normalización
    y aplicando compuerta física de amplitud real cuando `raw_indices` está disponible.
    """
    if deposit_model == "porfido_au_cu":
        deposit_model = "porfido"
    model_cfg = DEPOSIT_MODELS.get(deposit_model, DEPOSIT_MODELS["orogenico_vetas"])

    if custom_weights:
        raw_weights = {k: float(v) for k, v in custom_weights.items() if v is not None and float(v) > 0}
        weight_source = "Pesos Personalizados por el Usuario"
    elif aster_swir_available and any(k in norm_indices for k in model_cfg["aster_weights"]):
        raw_weights = dict(model_cfg["aster_weights"])
        weight_source = f"Modelo {model_cfg['label']} (Fusión Completa ASTER SWIR/TIR + Sentinel-2)"
    else:
        raw_weights = dict(model_cfg["fallback_weights"])
        weight_source = f"Cascada Multisensor {model_cfg['label']} (Pesos Redistribuidos S2 + Respaldo 30m)"

    active_weights = {k: w for k, w in raw_weights.items() if k in norm_indices and w > 0}
    if not active_weights:
        for k in ("s2_arcilla_cai", "s2_feox", "fe3"):
            if k in norm_indices:
                active_weights[k] = 1.0

    total_w = sum(active_weights.values()) or 1.0
    norm_w = {k: round(w / total_w, 4) for k, w in active_weights.items()}
    gates = {
        k: (_compute_index_physical_gate(k, raw_indices.get(k)) if raw_indices is not None else 1.0)
        for k in norm_w
    }

    sample_arr = next(iter(norm_indices.values()))
    h, w_px = sample_arr.shape

    if strict_nan:
        fav = np.zeros((h, w_px), dtype=np.float64)
        for k, weight in norm_w.items():
            fav = fav + weight * (norm_indices[k] * gates[k])
    else:
        weighted_sum = np.zeros((h, w_px), dtype=np.float64)
        weight_mask_sum = np.zeros((h, w_px), dtype=np.float64)
        for k, weight in norm_w.items():
            arr = norm_indices[k] * gates[k]
            valid = np.isfinite(arr)
            weighted_sum[valid] += weight * arr[valid]
            weight_mask_sum[valid] += weight
        fav = np.full((h, w_px), np.nan, dtype=np.float64)
        ok = weight_mask_sum > 1e-6
        fav[ok] = weighted_sum[ok] / weight_mask_sum[ok]

    return np.clip(fav, 0.0, 1.0), norm_w, weight_source


def rasterize_sgc_spatial_fields(
    bbox: List[float],
    grid_size: int,
    sgc_vectors: Dict[str, Any] | None,
    deposit_model: str = "orogenico_vetas",
    default_litho_fertility: float = 0.50,
) -> Dict[str, np.ndarray]:
    """
    Rasteriza espacialmente las capas vectoriales oficiales del SGC píxel a píxel:
    - `fault_prox`: decaimiento métrico desde fallas SGC (`exp(-d_m / 650)`).
    - `fault_intersection`: cruces o ramales entre >= 2 fallas distintas (< 450 m).
    - `mag_prox`: proximidad a lineamientos magnéticos SGC.
    - `geochem_prox`: proximidad a anomalías geoquímicas SGC.
    - `litho_fertility`: fertilidad real de roca caja según polígonos litológicos SGC.
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    lon_span = max(max_lon - min_lon, 1e-6)
    lat_span = max(max_lat - min_lat, 1e-6)
    mid_lat = 0.5 * (min_lat + max_lat)
    px_w_m = (lon_span * 111320.0 * max(math.cos(math.radians(mid_lat)), 0.1)) / max(grid_size, 1)
    px_h_m = (lat_span * 111320.0) / max(grid_size, 1)
    px_m = 0.5 * (px_w_m + px_h_m)

    def _to_px(lon_v: float, lat_v: float) -> Tuple[float, float]:
        x = ((lon_v - min_lon) / lon_span) * (grid_size - 1)
        y = ((max_lat - lat_v) / lat_span) * (grid_size - 1)
        return x, y

    vecs = sgc_vectors or {}

    # 1. Fallas e Intersecciones Estructurales
    fallas = (vecs.get("fallas") or {}).get("features") or []
    min_fault_dist_m = np.full((grid_size, grid_size), 1e6, dtype=np.float64)
    near_fault_count = np.zeros((grid_size, grid_size), dtype=np.int32)
    any_fault_drawn = False

    for feat in fallas[:45]:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])
        img_tr = Image.new("L", (grid_size, grid_size), 0)
        draw_tr = ImageDraw.Draw(img_tr)
        drawn_here = False
        for line in lines:
            if len(line) < 2:
                continue
            pts_px = [_to_px(float(p[0]), float(p[1])) for p in line if len(p) >= 2]
            if len(pts_px) >= 2:
                draw_tr.line(pts_px, fill=1, width=1)
                drawn_here = True
        if drawn_here:
            tr_mask = np.asarray(img_tr, dtype=bool)
            if np.any(tr_mask):
                any_fault_drawn = True
                d_m = distance_transform_edt(~tr_mask) * px_m
                min_fault_dist_m = np.minimum(min_fault_dist_m, d_m)
                near_fault_count += (d_m <= 450.0).astype(np.int32)

    if any_fault_drawn:
        fault_prox = np.exp(-min_fault_dist_m / 650.0)
        inter_raw = np.clip((near_fault_count - 1.0) / 2.0, 0.0, 1.0)
        fault_intersection = np.clip(gaussian_filter(inter_raw, sigma=0.8), 0.0, 1.0)
    else:
        fault_prox = np.zeros((grid_size, grid_size), dtype=np.float64)
        fault_intersection = np.zeros((grid_size, grid_size), dtype=np.float64)

    # 2. Lineamientos Magnéticos SGC
    mags = (vecs.get("lineamientos_magneticos") or {}).get("features") or []
    img_mag = Image.new("L", (grid_size, grid_size), 0)
    draw_mag = ImageDraw.Draw(img_mag)
    has_mag = False
    for feat in mags[:40]:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])
        for line in lines:
            pts_px = [_to_px(float(p[0]), float(p[1])) for p in line if len(p) >= 2]
            if len(pts_px) >= 2:
                draw_mag.line(pts_px, fill=1, width=1)
                has_mag = True
    if has_mag and np.any(np.asarray(img_mag, dtype=bool)):
        d_mag_m = distance_transform_edt(~np.asarray(img_mag, dtype=bool)) * px_m
        mag_prox = np.exp(-d_mag_m / 900.0)
    else:
        mag_prox = np.zeros((grid_size, grid_size), dtype=np.float64)

    # 3. Anomalías Geoquímicas SGC
    anoms = (vecs.get("anomalias") or {}).get("features") or []
    anom_mask = np.zeros((grid_size, grid_size), dtype=bool)
    has_anom = False
    for feat in anoms[:60]:
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if geom.get("type") == "Point" and len(coords) >= 2:
            x, y = _to_px(float(coords[0]), float(coords[1]))
            ix, iy = int(round(x)), int(round(y))
            if 0 <= ix < grid_size and 0 <= iy < grid_size:
                anom_mask[iy, ix] = True
                has_anom = True
    if has_anom:
        d_anom_m = distance_transform_edt(~anom_mask) * px_m
        geochem_prox = np.exp(-d_anom_m / 950.0)
    else:
        geochem_prox = np.zeros((grid_size, grid_size), dtype=np.float64)

    # 4. Fertilidad Litológica Real por Polígono SGC
    lito_feats = (vecs.get("litologia") or {}).get("features") or []
    init_val = int(round(np.clip(default_litho_fertility, 0.05, 0.98) * 255.0))
    img_lito = Image.new("L", (grid_size, grid_size), init_val)
    draw_lito = ImageDraw.Draw(img_lito)
    # Ordenar ascendente para que unidades ígneas/metamórficas o aluviones mapeados prevalezcan donde se traslapan
    scored_polys: List[Tuple[float, Any]] = []
    for feat in lito_feats:
        props = feat.get("properties") or {}
        f_score = props.get("fertility_score")
        if f_score is None:
            uc = str(props.get("SimboloUC") or props.get("SIMBOLO") or "")
            desc = str(props.get("Descripcion") or props.get("DESCRIPCION") or "")
            f_score, _ = SGCService.classify_lithology_fertility(uc, desc, deposit_model)
        scored_polys.append((float(f_score), feat.get("geometry") or {}))

    scored_polys.sort(key=lambda item: item[0])
    for f_score, geom in scored_polys:
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        polys = [coords] if gtype == "Polygon" else (coords if gtype == "MultiPolygon" else [])
        fill_v = int(round(np.clip(f_score, 0.05, 0.98) * 255.0))
        for poly_rings in polys:
            if not poly_rings:
                continue
            outer = [_to_px(float(p[0]), float(p[1])) for p in poly_rings[0] if len(p) >= 2]
            if len(outer) >= 3:
                draw_lito.polygon(outer, fill=fill_v)

    litho_fertility = np.clip(np.asarray(img_lito, dtype=np.float64) / 255.0, 0.05, 0.98)

    return {
        "fault_prox": fault_prox,
        "fault_intersection": fault_intersection,
        "mag_prox": mag_prox,
        "geochem_prox": geochem_prox,
        "litho_fertility": litho_fertility,
    }


def _build_color_scale_and_verdict(
    prosp_grid: np.ndarray,
    evidence_mask: np.ndarray,
    mpi: float,
    roi_area_ha: float,
    is_open_ocean: bool = False,
    is_negative_control: bool = False,
    roi_polygon_mask: np.ndarray | None = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Traduce la matriz técnica de prospectividad [0..1] y el índice MPI [0..100] a:
    1) Escala visual unificada de 5 colores (Rojo, Naranja, Amarillo, Verde, Transparente) con % y hectáreas.
    2) Veredicto directo en lenguaje cotidiano sobre si existe o no evidencia de depósitos de oro.
    """
    domain = roi_polygon_mask if roi_polygon_mask is not None else np.ones(prosp_grid.shape, dtype=bool)
    total_px = max(int(np.sum(domain)), 1)
    obs_px = int(np.sum(evidence_mask & domain))
    valid = np.isfinite(prosp_grid) & domain

    if is_open_ocean:
        m_muy = np.zeros_like(valid, dtype=bool)
        m_alta = np.zeros_like(valid, dtype=bool)
        m_media = np.zeros_like(valid, dtype=bool)
        m_baja = np.zeros_like(valid, dtype=bool)
        m_sin = domain.copy()
    else:
        m_muy = valid & (prosp_grid >= 0.80)
        m_alta = valid & (prosp_grid >= 0.68) & (prosp_grid < 0.80)
        m_media = valid & (prosp_grid >= 0.55) & (prosp_grid < 0.68)
        m_baja = valid & (prosp_grid >= 0.36) & (prosp_grid < 0.55)
        m_sin = domain & (~(m_muy | m_alta | m_media | m_baja))

    specs = [
        (
            "muy_alta",
            "🔴 Muy Alta — Núcleo de Depósito de Oro 🎯",
            "Muy Alta (Núcleo)",
            "80% – 100%",
            "#ef4444",
            "Máxima concentración de evidencia aurífera; punto prioritario.",
            m_muy,
        ),
        (
            "alta",
            "🟠 Alta — Depósito / Veta Probable",
            "Alta (Depósito)",
            "68% – 80%",
            "#f97316",
            "Fuerte señal mineral y estructural compatible con mineralización de oro.",
            m_alta,
        ),
        (
            "media",
            "🟡 Media — Zona con Indicios",
            "Media (Indicios)",
            "55% – 68%",
            "#eab308",
            "Alteración mineral moderada alrededor de las zonas principales.",
            m_media,
        ),
        (
            "baja",
            "🟢 Baja — Indicio Débil",
            "Baja (Indicio Débil)",
            "36% – 55%",
            "#10b981",
            "Transición externa o roca con alteración leve.",
            m_baja,
        ),
        (
            "sin_evidencia",
            "⬜ Sin Evidencia / Bosque (Transparente)",
            "Sin Evidencia",
            "0% – 36%",
            "#475569",
            "Terreno estéril o cubierto por vegetación/nubes (se deja transparente en el mapa).",
            m_sin,
        ),
    ]

    tiers: List[Dict[str, Any]] = []
    area_by_id: Dict[str, float] = {}
    for tid, lbl, short_lbl, rng_lbl, col_hex, meaning, mask_arr in specs:
        cnt = int(np.sum(mask_arr))
        pct_roi = round(100.0 * cnt / total_px, 2)
        if obs_px > 0:
            if tid == "sin_evidencia":
                obs_sin = int(np.sum(mask_arr & evidence_mask))
                pct_obs = round(100.0 * obs_sin / obs_px, 1)
            else:
                pct_obs = round(min(100.0, 100.0 * cnt / obs_px), 1)
        else:
            pct_obs = 100.0 if tid == "sin_evidencia" else 0.0

        area_ha = round(float(roi_area_ha) * cnt / total_px, 1)
        area_by_id[tid] = area_ha
        tiers.append({
            "tier_id": tid,
            "label": lbl,
            "short_label": short_lbl,
            "range_label": rng_lbl,
            "color_hex": col_hex,
            "meaning": meaning,
            "pct_of_roi": pct_roi,
            "pct_of_observable": pct_obs,
            "area_ha": area_ha,
        })

    has_gold = bool((not is_open_ocean) and (not is_negative_control) and (mpi >= 45.0))
    if is_open_ocean or is_negative_control or mpi < 32.0:
        lvl = "SIN_EVIDENCIA"
    elif mpi >= 75.0:
        lvl = "MUY_ALTA"
    elif mpi >= 58.0:
        lvl = "ALTA"
    elif mpi >= 45.0:
        lvl = "MODERADA"
    else:
        lvl = "BAJA"

    semaphore_map = {
        "MUY_ALTA": "#10b981",
        "ALTA": "#10b981",
        "MODERADA": "#f59e0b",
        "BAJA": "#94a3b8",
        "SIN_EVIDENCIA": "#94a3b8",
    }
    headline_map = {
        "MUY_ALTA": "✅ SÍ HAY EVIDENCIA MUY ALTA DE DEPÓSITOS DE ORO",
        "ALTA": "✅ SÍ HAY EVIDENCIA ALTA DE DEPÓSITOS DE ORO",
        "MODERADA": "⚠️ EVIDENCIA MODERADA DE ORO (POR CONFIRMAR)",
        "BAJA": "🟡 INDICIOS BAJOS Y AISLADOS DE ORO",
        "SIN_EVIDENCIA": "❌ NO SE DETECTA EVIDENCIA DE DEPÓSITOS DE ORO",
    }

    high_ha = round(area_by_id["muy_alta"] + area_by_id["alta"], 1)
    med_ha = area_by_id["media"]
    baja_ha = area_by_id["baja"]

    if is_open_ocean:
        plain_exp = (
            "La coordenada seleccionada corresponde a mar abierto o cuerpo de agua profundo. "
            "No existen afloramientos ni depósitos auríferos aprovechables (100% sin evidencia)."
        )
    elif lvl == "SIN_EVIDENCIA":
        plain_exp = (
            "Los sensores satelitales no detectan señales minerales ni estructurales compatibles con "
            "depósitos de oro en esta zona; el mapa permanece limpio (transparente) o con valores de fondo estéril."
        )
    elif lvl in ("MUY_ALTA", "ALTA"):
        plain_exp = (
            f"Se identifican {high_ha:.1f} hectáreas en colores Rojo y Naranja (evidencia Alta a Muy Alta de oro) "
            f"y {med_ha:.1f} ha en Amarillo alrededor. Revise en el mapa los núcleos rojos/dorados prioritarios."
        )
    elif lvl == "MODERADA":
        plain_exp = (
            f"Se detectan {high_ha + med_ha:.1f} hectáreas con indicios moderados (Amarillo a Naranja) "
            "sobre roca o sedimento expuesto. Se recomienda verificar estos puntos directamente en terreno."
        )
    else:
        plain_exp = (
            f"Solo aparecen señales débiles y dispersas en Verde/Amarillo ({round(med_ha + baja_ha, 1):.1f} ha), "
            "insuficientes por sí solas para evidenciar un depósito de oro económico."
        )

    verdict = {
        "has_gold_evidence": has_gold,
        "level_code": lvl,
        "semaphore_color": semaphore_map[lvl],
        "headline": headline_map[lvl],
        "score_pct": round(float(mpi), 1),
        "plain_explanation": plain_exp,
    }
    return tiers, verdict


def compute_integrated_prospectivity(
    favorability_01: np.ndarray,
    slope_deg: np.ndarray,
    lineament_01: np.ndarray,
    deposit_model: str,
    sgc_metrics: Dict[str, Any],
    integrated_weights: Dict[str, float] | None = None,
    is_negative_control: bool = False,
    is_open_ocean: bool = False,
    alluvial_power: np.ndarray | None = None,
    alluvial_active_pct: float = 0.0,
    strict_evidence_mask: bool = True,
    roi_area_ha: float = 1600.0,
    sgc_spatial: Dict[str, np.ndarray] | None = None,
    greenfield_mode: bool = False,
    roi_polygon_mask: np.ndarray | None = None,
    field_samples_prox: np.ndarray | None = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Combina Favorabilidad Espectral + Control Morfoestructural DEM + Evidencia Espacial SGC + Geofísica
    en el Mapa de Prospectividad Aurífera Integrada y puntaje MPI [0..100].
    - `alluvial_power` sólo se integra en `deposit_model == 'aluvial_placer'` (cero contaminación en roca dura).
    - `strict_evidence_mask=True` conserva `NaN` en zonas sin roca/sedimento observable (bosque denso, nubes, techos).
    - `greenfield_mode=True` elimina el sesgo de cercanía a minas ya registradas para exploración virgen.
    """
    h, w = favorability_01.shape
    if deposit_model == "porfido_au_cu":
        deposit_model = "porfido"
    model_cfg = DEPOSIT_MODELS.get(deposit_model, DEPOSIT_MODELS["orogenico_vetas"])
    if integrated_weights:
        iw = integrated_weights
    elif greenfield_mode:
        iw = {"favorability": 0.54, "structural": 0.30, "geological_sgc": 0.06, "geophysical": 0.10}
    else:
        iw = model_cfg["integrated_weights"]
    w_sum = sum(iw.values()) or 1.0
    w_fav = iw.get("favorability", 0.42) / w_sum
    w_str = iw.get("structural", 0.26) / w_sum
    w_sgc = iw.get("geological_sgc", 0.20) / w_sum
    w_geo = iw.get("geophysical", 0.12) / w_sum

    # Rechazo estricto de océano abierto / cuerpo marino profundo
    if is_open_ocean:
        marine_grid = np.full((h, w), 0.02, dtype=np.float64)
        tiers, verdict = _build_color_scale_and_verdict(
            prosp_grid=marine_grid,
            evidence_mask=np.zeros((h, w), dtype=bool),
            mpi=2.0,
            roi_area_ha=roi_area_ha,
            is_open_ocean=True,
            is_negative_control=False,
            roi_polygon_mask=roi_polygon_mask,
        )
        return marine_grid, {
            "mpi": 2.0,
            "classification_code": "Q4",
            "classification_label": "Cuerpo de Agua Marino / Estéril (Sin Potencial Aurífero)",
            "classification_color": "#3b82f6",
            "confidence": "Alta",
            "favorability_mean": 0.02,
            "prospectivity_mean": 0.02,
            "prospectivity_p90": 0.03,
            "observable_coverage_pct": 0.0,
            "strict_evidence_mask": strict_evidence_mask,
            "greenfield_mode": greenfield_mode,
            "lithology_class": "Marino / Estéril",
            "dominant_lithology": "Cuerpo de Agua Oceánico",
            "color_scale_tiers": tiers,
            "gold_verdict": verdict,
            "component_scores": {
                "spectral": 2.0,
                "structural": 1.0,
                "geological_sgc": 0.0,
                "geophysical": 2.0,
            },
            "integrated_weights_normalized": {
                "favorability": round(w_fav, 3),
                "structural": round(w_str, 3),
                "geological_sgc": round(w_sgc, 3),
                "geophysical": round(w_geo, 3),
            },
        }

    # Aislamiento estricto: el régimen geomorfológico de baja pendiente sólo aplica a placeres aluviales o modo auto_dual
    is_alluvial_model = deposit_model == "aluvial_placer"
    is_auto_dual = deposit_model == "auto_dual"
    fault_prox = sgc_spatial.get("fault_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    fault_inter = sgc_spatial.get("fault_intersection") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    mag_prox = sgc_spatial.get("mag_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    geochem_prox = sgc_spatial.get("geochem_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    default_lito = float(sgc_metrics.get("lithology_fertility_score", 0.50))
    litho_fert = sgc_spatial.get("litho_fertility") if sgc_spatial else np.full((h, w), default_lito, dtype=np.float64)

    litho_class = str(sgc_metrics.get("lithology_class", "Moderada"))
    is_sterile_basin = (not is_alluvial_model) and ("Lacustre" in litho_class or "Estéril" in litho_class)

    aluv_clean_pre = (
        np.nan_to_num(alluvial_power, nan=0.0)
        if (alluvial_power is not None and not is_negative_control and not is_sterile_basin)
        else np.zeros((h, w), dtype=np.float64)
    )

    if is_alluvial_model:
        slope_factor = np.clip(1.0 - (slope_deg / 14.0), 0.06, 1.0)
        structural_grid = 0.70 * slope_factor + 0.30 * lineament_01
    elif is_auto_dual:
        slope_hard = np.clip(slope_deg / 32.0, 0.10, 1.0)
        slope_aluv = np.clip(1.0 - (slope_deg / 14.0), 0.06, 1.0)
        has_aluv_zone = (aluv_clean_pre >= 0.26) | (
            (slope_deg <= 9.5) & bool(sgc_metrics.get("alluvial_geology_present", False)) & (not is_sterile_basin)
        )
        struct_hard = np.clip(0.54 * lineament_01 + 0.22 * slope_hard + 0.16 * fault_prox + 0.08 * fault_inter, 0.0, 1.0)
        struct_aluv = np.clip(0.62 * slope_aluv + 0.26 * lineament_01 + 0.12 * fault_prox, 0.0, 1.0)
        structural_grid = np.where(has_aluv_zone, np.maximum(struct_hard, struct_aluv), struct_hard)
    else:
        slope_factor = np.clip(slope_deg / 32.0, 0.10, 1.0)
        structural_grid = np.clip(
            0.54 * lineament_01 + 0.22 * slope_factor + 0.16 * fault_prox + 0.08 * fault_inter,
            0.0,
            1.0,
        )

    # Campo geocientífico espacial SGC píxel a píxel [0..1] (fallas, intersecciones, litología real, geoquímica)
    if greenfield_mode:
        sgc_base = 0.22
        sgc_grid = np.clip(
            0.46 * litho_fert + 0.28 * fault_prox + 0.16 * fault_inter + 0.10 * sgc_base,
            0.06,
            0.94,
        )
    else:
        dep_bonus = min(0.30, 0.14 + 0.05 * sgc_metrics.get("deposit_count", 0)) if sgc_metrics.get("deposit_count", 0) > 0 else 0.0
        anom_bonus = 0.12 if sgc_metrics.get("geochemical_anomaly_present") else 0.0
        aluv_bonus = (
            0.18
            if (sgc_metrics.get("alluvial_geology_present") and (is_alluvial_model or is_auto_dual) and not is_sterile_basin)
            else 0.0
        )
        sgc_grid = np.clip(
            0.38 * litho_fert
            + 0.22 * fault_prox
            + 0.10 * fault_inter
            + 0.12 * geochem_prox
            + dep_bonus
            + anom_bonus
            + aluv_bonus,
            0.06,
            0.98,
        )

    if is_negative_control:
        sgc_grid = np.full((h, w), 0.10, dtype=np.float64)

    mag_cnt = sgc_metrics.get("magnetic_lineament_count", 0)
    geophys_base = min(0.84, 0.34 + 0.08 * mag_cnt) if mag_cnt > 0 else (0.14 if is_negative_control else 0.40)
    geophys_grid = np.clip(0.45 * geophys_base + 0.30 * lineament_01 + 0.25 * mag_prox, 0.0, 1.0)

    valid_fav_mask = np.isfinite(favorability_01)
    valid_fav = favorability_01[valid_fav_mask]
    fav_fallback = float(np.median(valid_fav)) * 0.65 if valid_fav.size > 0 else 0.18
    fav_work = np.where(valid_fav_mask, favorability_01, fav_fallback)

    if field_samples_prox is not None and np.any(field_samples_prox > 0.05):
        fav_work = np.clip(0.84 * fav_work + 0.16 * np.maximum(fav_work, field_samples_prox), 0.0, 1.0)

    # Integración de placeres aluviales cuando el modelo es `aluvial_placer` o `auto_dual` (aislado en roca dura explícita)
    alluvial_obs_mask = np.zeros((h, w), dtype=bool)
    if (is_alluvial_model or is_auto_dual) and alluvial_power is not None and not is_negative_control and not is_sterile_basin:
        aluv_thr = 0.30 if is_alluvial_model else 0.26
        alluvial_obs_mask = aluv_clean_pre >= aluv_thr
        aluv_mix = 0.86 if is_alluvial_model else 0.84
        fav_work = np.where(
            alluvial_obs_mask,
            np.maximum(fav_work, np.clip(aluv_mix * aluv_clean_pre + (1.0 - aluv_mix) * fav_work, 0.0, 1.0)),
            fav_work,
        )

    evidence_mask = valid_fav_mask | alluvial_obs_mask
    if roi_polygon_mask is not None:
        evidence_mask = evidence_mask & roi_polygon_mask
        domain_px = max(int(np.sum(roi_polygon_mask)), 1)
        observable_pct = round(100.0 * float(np.sum(evidence_mask)) / domain_px, 2)
    else:
        observable_pct = round(100.0 * float(np.sum(evidence_mask)) / max(evidence_mask.size, 1), 2)

    s_linear = (
        w_fav * fav_work
        + w_str * structural_grid
        + w_sgc * (0.55 * sgc_grid + 0.45 * fav_work)
        + w_geo * geophys_grid
    )
    # Compuerta espectral + control litológico real: nunca infla zonas lacustres estériles ni roca sin alteración
    spec_gate = np.clip(fav_work / 0.55, 0.25, 1.0)
    s_fuzzy_sum = 1.0 - (
        (1.0 - 0.84 * fav_work)
        * (1.0 - 0.56 * structural_grid * spec_gate)
        * (1.0 - 0.50 * sgc_grid * spec_gate)
    )
    prosp_raw = np.clip((s_fuzzy_sum ** 0.78) * (np.maximum(s_linear, 0.01) ** 0.22), 0.0, 1.0)

    # Atenuación geológica física en cuencas lacustres/arcillas estériles (p. ej. Q1-l) sin hardcode geográfico
    if is_sterile_basin:
        prosp_raw = np.clip(prosp_raw * np.clip(0.38 + 0.52 * litho_fert, 0.40, 0.72), 0.0, 0.44)
    if is_negative_control:
        prosp_raw = np.clip(s_linear * 0.40, 0.0, 0.42)

    if strict_evidence_mask:
        prosp_grid = np.where(evidence_mask, prosp_raw, np.nan)
    elif roi_polygon_mask is not None:
        prosp_grid = np.where(roi_polygon_mask, prosp_raw, np.nan)
    else:
        prosp_grid = prosp_raw

    sgc_eval_grid = sgc_grid[evidence_mask] if int(np.sum(evidence_mask)) >= 8 else sgc_grid.ravel()
    sgc_score = float(np.percentile(sgc_eval_grid, 80)) if sgc_eval_grid.size > 0 else float(default_lito)

    if int(np.sum(evidence_mask)) >= 8:
        eval_pixels = prosp_raw[evidence_mask]
        fav_eval = fav_work[evidence_mask]
        fav_mean = float(np.mean(fav_eval))
        prosp_p95 = float(np.percentile(eval_pixels, 95))
        prosp_p90 = float(np.percentile(eval_pixels, 90))
        prosp_p85 = float(np.percentile(eval_pixels, 85))
        prosp_mean = float(np.mean(eval_pixels))
        sgc_weight_mpi = 0.08 if greenfield_mode else 0.20
        p_w = 1.0 - sgc_weight_mpi
        mpi_raw = ((0.60 * p_w) * prosp_p95 + (0.40 * p_w) * prosp_p85 + sgc_weight_mpi * sgc_score) * 100.0
        spec_comp = round(float(np.percentile(fav_eval, 85)) * 100.0, 1)
    else:
        fav_mean = 0.0
        prosp_p90 = 0.0
        prosp_mean = 0.0
        mpi_raw = max(8.0, 22.0 * sgc_score)
        spec_comp = 0.0

    if is_sterile_basin:
        mpi_raw = min(mpi_raw, 28.0)
    if is_negative_control:
        mpi_raw = min(mpi_raw, 24.5)
    mpi = round(float(np.clip(mpi_raw, 4.0, 98.5)), 2)

    if int(np.sum(evidence_mask)) < 8:
        cls_code = "Q4"
        cls_label = "Cobertura Nubosa / Dosel Cerrado — Sin Afloramiento Espectral Suficiente"
        cls_color = "#64748b"
        conf = "Baja (Requiere radar/campo)"
    elif mpi >= 75.0:
        cls_code, cls_label, cls_color, conf = "Q1", "Potencial Aurífero Muy Alto — Prioridad de Campo / Perforación", "#FFD700", "Alta"
    elif mpi >= 58.0:
        cls_code, cls_label, cls_color, conf = "Q2", "Potencial Aurífero Alto — Anomalía Consistente", "#f39c12", "Alta"
    elif mpi >= 40.0:
        cls_code, cls_label, cls_color, conf = "Q3", "Potencial Moderado — Requiere Muestreo Geoquímico", "#3498db", "Media"
    else:
        cls_code, cls_label, cls_color, conf = "Q4", "Potencial Bajo / Fondo Litológico Estéril", "#7f8c8d", "Alta"
        if observable_pct < 15.0:
            conf = "Media (Exposición parcial)"

    color_scale_tiers, gold_verdict = _build_color_scale_and_verdict(
        prosp_grid=prosp_grid,
        evidence_mask=evidence_mask,
        mpi=mpi,
        roi_area_ha=roi_area_ha,
        is_open_ocean=False,
        is_negative_control=is_negative_control or is_sterile_basin,
        roi_polygon_mask=roi_polygon_mask,
    )

    dom_mask = roi_polygon_mask if roi_polygon_mask is not None else np.ones((h, w), dtype=bool)
    summary = {
        "mpi": mpi,
        "classification_code": cls_code,
        "classification_label": cls_label,
        "classification_color": cls_color,
        "confidence": conf,
        "favorability_mean": round(fav_mean, 4),
        "prospectivity_mean": round(prosp_mean, 4),
        "prospectivity_p90": round(prosp_p90, 4),
        "observable_coverage_pct": observable_pct,
        "strict_evidence_mask": strict_evidence_mask,
        "greenfield_mode": greenfield_mode,
        "lithology_class": litho_class,
        "dominant_lithology": sgc_metrics.get("dominant_lithology", "No cartografiada"),
        "color_scale_tiers": color_scale_tiers,
        "gold_verdict": gold_verdict,
        "component_scores": {
            "spectral": spec_comp,
            "structural": round(float(np.percentile(structural_grid[dom_mask], 85)) * 100.0, 1),
            "geological_sgc": round(sgc_score * 100.0, 1),
            "geophysical": round(float(np.percentile(geophys_grid[dom_mask], 80)) * 100.0, 1),
        },
        "integrated_weights_normalized": {
            "favorability": round(w_fav, 3),
            "structural": round(w_str, 3),
            "geological_sgc": round(w_sgc, 3),
            "geophysical": round(w_geo, 3),
        },
    }
    return prosp_grid, summary


def compute_subsurface_paleo_prospectivity(
    prospectivity_surface_01: np.ndarray,
    favorability_01: np.ndarray,
    slope_deg: np.ndarray,
    lineament_01: np.ndarray,
    deposit_model: str,
    sgc_metrics: Dict[str, Any],
    sgc_spatial: Optional[Dict[str, np.ndarray]] = None,
    paleo_geo: Optional[Dict[str, Any]] = None,
    jrc_data: Optional[Dict[str, Any]] = None,
    sar_data: Optional[Dict[str, Any]] = None,
    raw_indices: Optional[Dict[str, np.ndarray]] = None,
    is_negative_control: bool = False,
    is_open_ocean: bool = False,
    roi_polygon_mask: Optional[np.ndarray] = None,
    greenfield_mode: bool = False,
    roi_area_ha: float = 1600.0,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """
    Calcula el Potencial de Subsuelo, Terrazas Aluviales Antiguas y Paleocanales (5 sensores):
    - JRC Global Surface Water 1984–2020 (cauces abandonados/migrados y barras de meandro)
    - Geomorfología Copernicus DEM (HAND + TPI + pendiente fluvial)
    - Radar SAR Sentinel-1 RTC (VV/VH penetración de nubes y humedad/lineamientos bajo dosel)
    - Estructuras/Geoquímica/Geofísica SGC + Geobotánica Red-Edge Sentinel-2
    """
    h, w = prospectivity_surface_01.shape
    if deposit_model == "porfido_au_cu":
        deposit_model = "porfido"

    if is_open_ocean:
        marine = np.full((h, w), 0.02, dtype=np.float64)
        return marine, marine.copy(), {
            "subsurface_mpi": 2.0,
            "paleochannel_area_ha": 0.0,
            "lost_river_pct": 0.0,
            "paleo_occ_pct": 0.0,
            "active_river_pct": 0.0,
            "sar_available": False,
            "jrc_available": False,
            "hand_mean_m": 0.0,
            "subsurface_verdict_label": "Mar Abierto / Sin Terrazas",
        }

    litho_class = str(sgc_metrics.get("lithology_class", "Moderada"))
    is_sterile_basin = ("Lacustre" in litho_class or "Estéril" in litho_class)

    jrc_paleo = (
        np.asarray(jrc_data["paleo_historical_01"], dtype=np.float64)
        if (jrc_data is not None and "paleo_historical_01" in jrc_data)
        else np.zeros((h, w), dtype=np.float64)
    )
    terrace_paleo = (
        np.asarray(paleo_geo["terrace_paleo_01"], dtype=np.float64)
        if (paleo_geo is not None and "terrace_paleo_01" in paleo_geo)
        else np.zeros((h, w), dtype=np.float64)
    )
    hand_m = (
        np.asarray(paleo_geo["hand_m"], dtype=np.float64)
        if (paleo_geo is not None and "hand_m" in paleo_geo)
        else np.full((h, w), 15.0, dtype=np.float64)
    )

    default_lito = float(sgc_metrics.get("lithology_fertility_score", 0.50))
    fault_prox = sgc_spatial.get("fault_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    fault_inter = sgc_spatial.get("fault_intersection") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    mag_prox = sgc_spatial.get("mag_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    geochem_prox = sgc_spatial.get("geochem_prox") if sgc_spatial else np.zeros((h, w), dtype=np.float64)
    litho_fert = sgc_spatial.get("litho_fertility") if sgc_spatial else np.full((h, w), default_lito, dtype=np.float64)

    anom_bonus = 0.14 if (sgc_metrics.get("geochemical_anomaly_present") and not greenfield_mode) else 0.0
    mag_bonus = 0.08 if sgc_metrics.get("magnetic_lineament_count", 0) >= 5 else 0.0
    sgc_sub = np.clip(
        0.36 * litho_fert
        + 0.24 * fault_prox
        + 0.12 * fault_inter
        + 0.16 * geochem_prox
        + 0.12 * mag_prox
        + anom_bonus
        + mag_bonus,
        0.05,
        1.0,
    )

    sar_available = bool(sar_data is not None and "sar_moisture_01" in sar_data and "sar_lineament_01" in sar_data)
    if sar_available and sar_data is not None:
        sar_sub = np.clip(0.62 * sar_data["sar_moisture_01"] + 0.38 * sar_data["sar_lineament_01"], 0.0, 1.0)
    else:
        sar_sub = np.full((h, w), 0.28, dtype=np.float64)

    # Anomalía geobotánica bajo dosel (NDMI / NDRE Red-Edge)
    geobot_sub = np.zeros((h, w), dtype=np.float64)
    if raw_indices is not None:
        ndvi_raw = raw_indices.get("ndvi")
        veg_ok = np.isfinite(ndvi_raw) & (ndvi_raw > 0.30) if ndvi_raw is not None else np.zeros((h, w), dtype=bool)
        for gb_key in ("ndre", "ndmi"):
            arr = raw_indices.get(gb_key)
            if arr is not None and np.any(np.isfinite(arr) & veg_ok):
                v_vals = arr[np.isfinite(arr) & veg_ok]
                if v_vals.size >= 8:
                    p10, p90 = np.percentile(v_vals, [10, 90])
                    span = max(float(p90 - p10), 1e-5)
                    # Stress geobotánico o anomalía de humedad de borde bajo dosel
                    rel_stress = np.clip((float(p90) - np.nan_to_num(arr, nan=float(p90))) / span, 0.0, 1.0)
                    geobot_sub = np.maximum(geobot_sub, np.where(veg_ok, rel_stress * 0.85, 0.0))

    sub_hard = np.clip(0.46 * sgc_sub + 0.28 * lineament_01 + 0.16 * sar_sub + 0.10 * geobot_sub, 0.0, 1.0)
    if deposit_model in ("aluvial_placer", "auto_dual") and not is_sterile_basin:
        paleo_core = np.maximum(jrc_paleo * 0.96, terrace_paleo * (0.64 + 0.36 * sgc_sub))
        sub_fluv = np.clip(0.56 * paleo_core + 0.24 * sgc_sub + 0.14 * sar_sub + 0.06 * geobot_sub, 0.0, 1.0)
        t_slope = np.clip((slope_deg - 9.0) / 5.0, 0.0, 1.0)
        subsurface_01 = np.clip((1.0 - t_slope) * sub_fluv + t_slope * sub_hard, 0.0, 1.0)
    else:
        subsurface_01 = sub_hard

    if is_sterile_basin or is_negative_control:
        subsurface_01 = np.clip(subsurface_01 * 0.25, 0.0, 0.22)

    surf_valid = np.isfinite(prospectivity_surface_01)
    integrated_all_01 = np.where(
        surf_valid,
        np.maximum(np.nan_to_num(prospectivity_surface_01, nan=0.0), subsurface_01 * 0.92),
        subsurface_01,
    )

    if roi_polygon_mask is not None:
        subsurface_01 = np.where(roi_polygon_mask, subsurface_01, np.nan)
        integrated_all_01 = np.where(roi_polygon_mask, integrated_all_01, np.nan)
        dom_mask = roi_polygon_mask
    else:
        dom_mask = np.ones((h, w), dtype=bool)

    dom_vals = integrated_all_01[dom_mask & np.isfinite(integrated_all_01)]
    if dom_vals.size > 0:
        p95_sub = float(np.percentile(dom_vals, 95))
        p85_sub = float(np.percentile(dom_vals, 85))
        sub_mpi = round(float(np.clip((0.60 * p95_sub + 0.40 * p85_sub) * 100.0, 4.0, 96.0)), 2)
    else:
        sub_mpi = 4.0

    if is_sterile_basin or is_negative_control:
        sub_mpi = min(sub_mpi, 22.0)

    total_dom = max(int(np.sum(dom_mask)), 1)
    paleo_px = int(np.sum(dom_mask & np.isfinite(integrated_all_01) & (integrated_all_01 >= 0.52)))
    paleochannel_area_ha = round((paleo_px / total_dom) * roi_area_ha, 2)
    hand_mean_m = round(float(np.mean(hand_m[dom_mask])), 1)

    jrc_available = jrc_data is not None
    lost_pct = float(jrc_data.get("lost_river_pct", 0.0)) if jrc_data else 0.0
    paleo_occ_pct = float(jrc_data.get("paleo_occ_pct", 0.0)) if jrc_data else 0.0
    active_riv_pct = float(jrc_data.get("active_river_pct", 0.0)) if jrc_data else 0.0

    if is_sterile_basin or is_negative_control:
        verdict_lbl = "Cuenca Lacustre / Sin Potencial de Paleocanal Aurífero"
    elif lost_pct >= 2.0 or paleo_occ_pct >= 6.0:
        verdict_lbl = "Paleocanales Históricos JRC (1984–2020) y Terrazas Aluviales Activos"
    elif sub_mpi >= 55.0:
        verdict_lbl = "Terraza Fluvial / Corredor Profundo Favorable bajo Cobertura (HAND+SGC+SAR)"
    else:
        verdict_lbl = "Potencial de Subsuelo Moderado / Bajo"

    summary = {
        "subsurface_mpi": sub_mpi,
        "paleochannel_area_ha": paleochannel_area_ha,
        "lost_river_pct": lost_pct,
        "paleo_occ_pct": paleo_occ_pct,
        "active_river_pct": active_riv_pct,
        "sar_available": sar_available,
        "jrc_available": jrc_available,
        "hand_mean_m": hand_mean_m,
        "subsurface_verdict_label": verdict_lbl,
    }
    return subsurface_01, integrated_all_01, summary


def build_geoai_exploration_plan(
    deposit_model: str,
    mpi: float,
    targets_count: int,
    p1_count: int,
    aster_swir_available: bool,
    sgc_metrics: Dict[str, Any],
    is_open_ocean: bool = False,
) -> Dict[str, Any]:
    """Genera el Plan Operativo de Exploración Aurífera por Fases del Motor Analítico GeoAuV2."""
    model_cfg = DEPOSIT_MODELS.get(deposit_model, DEPOSIT_MODELS["orogenico_vetas"])
    nearest_dep = sgc_metrics.get("nearest_deposit_name") or "ocurrencias del cinturón metalogénico"

    if is_open_ocean:
        return {
            "model_label": model_cfg["label"],
            "executive_narrative": (
                "El cuadrante seleccionado corresponde a superficie marina abierta sin afloramientos continentales ni "
                "terrazas aluviales emergidas (MPI 2.0/100 — Q4 Estéril). Desplace el visor hacia cuencas continentales o distritos auríferos."
            ),
            "phases": [
                {
                    "phase": "Reubicación de Área de Estudio",
                    "actions": [
                        "Seleccionar un distrito aurífero continental o buscar un municipio/río en el buscador superior.",
                    ],
                }
            ],
        }

    if deposit_model == "aluvial_placer":
        phases = [
            {
                "phase": "Fase 1 — Cartografía Geomorfológica de Terrazas y Muestreo de Batea (1–2 semanas)",
                "actions": [
                    f"Verificar en campo los {max(p1_count, 1)} foco(s) P1 sobre barras puntuales de grava, meandros abandonados y terrazas cuaternarias (Q-al / Q-t).",
                    "Muestreo sistemático de sedimentos activos y concentrados de batea cuantificando granos de oro libre, magnetita detrítica, ilmenita y circón.",
                    "Fotogrametría con dron para delimitar espesores de terraza alta/baja y dinámicas de paleocauce.",
                ],
            },
            {
                "phase": "Fase 2 — Apiques Sistemáticos y Sondeos de Paleocanal (3–5 semanas)",
                "actions": [
                    "Excavación de apiques y sondeos tipo Banka / vibracore en malla 100×100 m hasta alcanzar el contacto con roca fresca (bedrock / peña).",
                    f"Cubicación granulométrica y tenores en mg Au/m³ correlacionados con {nearest_dep}.",
                    "Tomografía de Resistividad Eléctrica (ERT) y refracción sísmica somera para mapear trampas en depresiones del basamento.",
                ],
            },
            {
                "phase": "Fase 3 — Evaluación Hidrometalúrgica Libre de Mercurio y Planeación Minera (2–3 meses)",
                "actions": [
                    "Pruebas de recuperación gravimétrica centrífuga (Knelson / Falcon) y mesas concentradoras libres de mercurio.",
                    "Modelamiento 3D de bloques aluviales, balance hídrico ambiental y validación jurídica ante ANM.",
                ],
            },
        ]
    else:
        phases = [
            {
                "phase": "Fase 1 — Verificación Espectral y Cartografía Estructural de Vetas (1–2 semanas)",
                "actions": [
                    f"Inspeccionar en campo los {max(p1_count, 1)} blanco(s) P1 (pines 🎯 Au) con espectrómetro portátil SWIR confirmando picos de alunita/sericita (2.16–2.20 µm) y sombreros de hierro.",
                    "Levantamiento estructural escala 1:2.500 sobre cruces de fallas, zonas de cizalla y lineamientos de alta densidad.",
                    "Muestreo selectivo de afloramientos de cuarzo-sulfuros oxidados (gossan) y brechas hidrotermales.",
                ],
            },
            {
                "phase": "Fase 2 — Geoquímica Sistemática y Magnetometría Terrestre de Detalle (3–5 semanas)",
                "actions": [
                    "Muestreo por canales (rock-chip) y suelos en malla 100×50 m con ensayo al fuego (Au g/t) + ICP-MS multielemental (Ag, As, Sb, Bi, Te, Cu, Mo, Pb, Zn).",
                    "Malla de magnetometría terrestre cada 50 m para trazar corredores de Vacío Magnético Hidrotermal asociados a sulfidización de magnetita.",
                    f"Calibración geoquímica-estructural frente al depósito de referencia {nearest_dep}.",
                ],
            },
            {
                "phase": "Fase 3 — Polarización Inducida (IP/Resistividad) y Perforación Diamantina DDH (2–4 meses)",
                "actions": [
                    "Secciones de Polarización Inducida (cargabilidad de pirita/sulfuros auríferos) y Resistividad (núcleos silicificados) sobre blancos P1.",
                    "Programa inicial de sondajes diamantinos (DDH inclinados 55°–65°) orientados perpendicularmente al rumbo estructural medido.",
                ],
            },
        ]

    swir_note = (
        "Fusión SWIR/TIR orbital completa activa para discriminación mineralógica fina."
        if aster_swir_available
        else "Cascada multiespectral Sentinel-2 + Landsat activa; se sugiere apoyo de espectrometría portátil SWIR en roca fresca/alterada."
    )

    narrative = (
        f"El motor analítico GeoAuV2 evaluó el cuadrante bajo el modelo {model_cfg['label']}, registrando un Índice de Prospectividad "
        f"Aurífera (MPI) de {mpi}/100 con {targets_count} blanco(s) delimitado(s) ({p1_count} de Prioridad 1 — Alta). {swir_note}"
    )
    return {
        "model_label": model_cfg["label"],
        "executive_narrative": narrative,
        "phases": phases,
    }
