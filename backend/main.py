"""
Servidor Principal FastAPI — GeoAuV2
Plataforma Inteligente de Prospección Aurífera Multisensor, IA Geocientífica, Geofísica 3D y Catastro Minero.
"""
from concurrent.futures import ThreadPoolExecutor
import datetime
import math
import os
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt
from shapely.geometry import mapping as shapely_mapping, shape
from shapely.ops import transform as shapely_transform

from backend.config import (
    APP_NAME,
    APP_TITLE,
    APP_VERSION,
    CRON_SECRET,
    DEPOSIT_MODELS,
    DISTRICT_PRESETS,
    RGB_COMPOSITES_CATALOG,
    YOLO_MINERAL_MODELS,
)
from backend.core.auth_manager import (
    authenticate_user,
    create_session_token,
    create_user,
    delete_user,
    list_users,
    verify_session_token,
)
from backend.core.cog_reader import fetch_jrc_paleochannel_cog, fetch_sentinel1_sar_rtc_cog
from backend.core.gee_exporter import generate_gee_javascript
from backend.core.indices import (
    INDICES_CATALOG,
    apply_mask_to_indices,
    build_environmental_mask,
    compute_all_indices,
    render_alluvial_placer_png_b64,
    render_categorical_png_b64,
    render_gold_classic_glow_png_b64,
    render_gold_hotspots_png_b64,
    render_paleo_subsurface_plasma_png_b64,
    render_rgb_composite_b64,
    render_scalar_png_b64,
    render_subcanopy_corridors_png_b64,
)
from backend.core.ml_engine import (
    cosine_similarity_spectral,
    kmeans_classify_stack,
    supervised_classify_spectral,
)
from backend.core.multisensor_scene import SPECTRAL_WAVELENGTHS_UM, build_multisensor_cube
from backend.core.normalize import normalize_array
from backend.core.prospectivity import (
    build_geoai_exploration_plan,
    compute_integrated_prospectivity,
    compute_mineral_favorability,
    compute_subsurface_paleo_prospectivity,
    rasterize_sgc_spatial_fields,
)
from backend.core.report_generator import (
    LAYER_REPORT_META,
    build_faithful_report_map_jpeg_b64,
    build_layer_legend_html,
    build_standalone_html_report,
)
from backend.core.structural import (
    analyze_magnetometry_survey,
    compute_paleo_geomorphology,
    compute_slope_and_lineaments,
    fetch_or_synthesize_dem,
    generate_demo_magnetometry_points,
)
from backend.core.targets_validation import (
    extract_prioritized_targets,
    validate_targets_statistically,
)
from backend.models import (
    AnalysisRequest,
    CreateUserRequest,
    GEEScriptRequest,
    LoginRequest,
    MagnetometryRequest,
    ProjectSaveRequest,
)
from backend.services.anm_service import ANMService
from backend.services.sgc_service import SGCService
from backend.services.supabase_service import SupabaseService
from backend.utils.geo_utils import (
    bbox_to_geojson_polygon,
    parse_coordinate_string,
    point_to_bbox,
    utm_epsg_for_lonlat,
)
from backend.utils.geocoder import search_places_colombia


app = FastAPI(
    title=APP_TITLE,
    description=(
        "Plataforma web de prospección aurífera multisensor libre de nubes (Sentinel-2 + ASTER + Landsat 8/9), "
        "clasificación supervisada/no supervisada (K-Means++, Random Forest, RBF-SVM), detección aluvial y de vetas, "
        "magnetometría 3D, cruce catastral ANM/SGC y validación estadística con persistencia en Supabase."
    ),
    version=APP_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(ROOT_DIR, "public")
ANALYSIS_GRID_SIZE = 88


def _require_bearer_user(authorization: str | None) -> Dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sesión requerida. Inicie sesión primero.")
    token = authorization.split(" ", 1)[1].strip()
    claims = verify_session_token(token)
    if not claims:
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada.")
    return claims


@app.post("/api/auth/login")
async def api_auth_login(req: LoginRequest) -> Dict[str, Any]:
    user = authenticate_user(req.username, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Usuario o clave incorrectos")
    token = create_session_token(user["username"], user.get("role", "admin"))
    return {
        "authenticated": True,
        "token": token,
        "user": user,
    }


@app.get("/api/auth/me")
async def api_auth_me(authorization: str | None = Header(default=None)) -> Dict[str, Any]:
    claims = _require_bearer_user(authorization)
    return {
        "authenticated": True,
        "user": claims,
    }


@app.get("/api/auth/users")
async def api_auth_list_users(authorization: str | None = Header(default=None)) -> Dict[str, Any]:
    _require_bearer_user(authorization)
    users = list_users()
    return {"count": len(users), "users": users}


@app.post("/api/auth/users")
async def api_auth_create_user(
    req: CreateUserRequest,
    authorization: str | None = Header(default=None),
) -> Dict[str, Any]:
    claims = _require_bearer_user(authorization)
    try:
        new_user = create_user(
            username=req.username,
            password=req.password,
            full_name=req.full_name or "",
            role=req.role,
            created_by=claims["username"],
        )
        return {"created": True, "user": new_user}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/auth/users/{username}")
async def api_auth_delete_user(
    username: str,
    authorization: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_bearer_user(authorization)
    try:
        deleted = delete_user(username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return {"deleted": True, "username": username}


@app.get("/api/health")
async def api_health() -> Dict[str, Any]:
    sb_status = SupabaseService.health_check()
    return {
        "status": "online",
        "system": APP_NAME,
        "title": APP_TITLE,
        "version": APP_VERSION,
        "supabase": sb_status,
        "presets_count": len(DISTRICT_PRESETS),
        "indices_count": len(INDICES_CATALOG),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }


@app.get("/api/catalog")
async def api_catalog() -> Dict[str, Any]:
    return {
        "presets": DISTRICT_PRESETS,
        "deposit_models": DEPOSIT_MODELS,
        "indices_catalog": INDICES_CATALOG,
        "rgb_composites": RGB_COMPOSITES_CATALOG,
        "yolo_models": YOLO_MINERAL_MODELS,
        "wavelengths_um": SPECTRAL_WAVELENGTHS_UM,
    }


@app.get("/api/parse-coordinates")
async def api_parse_coordinates_get(q: str = "") -> Dict[str, Any]:
    res = parse_coordinate_string(q)
    if not res:
        return {"found": False}
    return {"found": True, **res}


@app.post("/api/parse-coordinates")
async def api_parse_coordinates_post(body: Dict[str, Any]) -> Dict[str, Any]:
    res = parse_coordinate_string(str((body or {}).get("query", "")))
    if not res:
        return {"found": False}
    return {"found": True, **res}


@app.get("/api/geocode")
async def api_geocode(
    q: str = "",
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    results = search_places_colombia(q, bias_lat=lat, bias_lon=lon, limit=limit)
    return {"count": len(results), "results": results}


@app.get("/api/client-location")
async def api_client_location(request: Request) -> Dict[str, Any]:
    """Respaldo aproximado de ubicación por cabeceras GeoIP (Vercel Edge) si el GPS del navegador demora."""
    raw_lat = request.headers.get("x-vercel-ip-latitude")
    raw_lon = request.headers.get("x-vercel-ip-longitude")
    city = request.headers.get("x-vercel-ip-city") or ""
    country = request.headers.get("x-vercel-ip-country") or ""
    try:
        if raw_lat is not None and raw_lon is not None:
            lat_f = float(raw_lat)
            lon_f = float(raw_lon)
            if -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0:
                return {
                    "found": True,
                    "lat": round(lat_f, 5),
                    "lon": round(lon_f, 5),
                    "city": urllib.parse.unquote(city) if city else "",
                    "country": country,
                    "source": "ip",
                }
    except Exception:
        pass
    return {"found": False}


def _default_stack_for_sensor(
    norm_indices: Dict[str, np.ndarray],
    aster_swir: bool,
    deposit_model: str = "orogenico_vetas",
) -> List[str]:
    if deposit_model == "aluvial_placer":
        preferred = ["s2_aluvial_turbidez", "s2_feox", "s2_arcilla_cai", "fe3", "cuarzo", "l8_arcilla", "clorita"]
    elif aster_swir and "alunita" in norm_indices:
        preferred = ["alunita", "caolinita", "sericita", "gossan", "fe3", "cuarzo", "clorita", "s2_arcilla_cai"]
    else:
        preferred = ["s2_arcilla_cai", "s2_feox", "s2_pai", "s2_gossan", "s2_ferroso", "l8_arcilla", "cuarzo"]
    selected = [k for k in preferred if k in norm_indices]
    if len(selected) < 3:
        selected = [k for k in norm_indices.keys() if k not in ("ndvi", "ndwi")][:6]
    return selected


def _downsample_grid(arr: np.ndarray, step: int = 2) -> List[List[float]]:
    sub = arr[::step, ::step]
    clean = np.where(np.isfinite(sub), np.round(sub, 3), -1.0)
    return clean.tolist()


def _build_methodology_audit(
    req: AnalysisRequest,
    diagnostics: Dict[str, Any],
    dem_source: str,
    structural_stats: Dict[str, Any],
    sgc_metrics: Dict[str, Any],
    legal_status: Dict[str, Any],
    ml_summary: Dict[str, Any],
    active_spec_weights: Dict[str, float],
    weight_source: str,
    prosp_summary: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Construye el dictamen de transparencia metodológica ('¿Qué se está usando?') con las fuentes orbitales,
    sensores, resoluciones, ecuaciones, coberturas enmascaradas y alcance de prefactibilidad en tiempo real.
    """
    stac = diagnostics.get("stac_scene") or {}
    cog_real = bool(diagnostics.get("cog_real", False))
    cog_meta = diagnostics.get("cog_meta") or {}
    aster_on = bool(diagnostics.get("aster_swir_available", False))
    mask_stats = diagnostics.get("mask_stats") or {}
    model_cfg = DEPOSIT_MODELS.get(req.deposit_model, DEPOSIT_MODELS["orogenico_vetas"])

    if cog_real:
        s2_status = "activo"
        s2_badge = "COG 16-bit Real"
        s2_detail = (
            f"Escena {stac.get('scene_id', 'S2_L2A')} ({stac.get('date', 'reciente')}, "
            f"nubes {stac.get('cloud_cover_pct', 0)}%) · Bandas B02, B03, B04, B08, B8A, B11, B12 + máscara oficial ESA SCL "
            f"(~{cog_meta.get('target_res_m', 20)} m/px, {cog_meta.get('scenes_composited', 1)} escena(s))."
        )
    else:
        s2_status = "respaldo"
        s2_badge = "Respaldo Óptico"
        s2_detail = f"{diagnostics.get('optical_source', 'Mosaico Sentinel-2 Cloudless')} · Calibración multiespectral."

    if aster_on:
        ast_status = "activo"
        ast_badge = "Archivo 2000–2008"
        ast_detail = "Bandas históricas ASTER L1T VNIR + SWIR (B4–B9, 30 m) + TIR (B10–B14, 90 m) habilitadas para ventana pre-2008."
    else:
        ast_status = "inactivo_fisico"
        ast_badge = "SWIR Inactivo Post-2008"
        ast_detail = (
            "El detector SWIR de ASTER cesó operaciones el 28-abr-2008 (NASA/METI). Por rigor de prefactibilidad no se "
            "sintetizan bandas SWIR artificiales en fechas modernas; los pesos se redistribuyen a reflectancia medida Sentinel-2."
        )

    dem_is_cop = "Copernicus" in dem_source
    sources_active = [
        {
            "id": "optical_swir",
            "category": "Reflectancia Orbital",
            "name": "Sentinel-2 L2A MSI (ESA / Copernicus)",
            "status": s2_status,
            "badge": s2_badge,
            "detail": s2_detail,
        },
        {
            "id": "aster_swir_tir",
            "category": "Espectrometría SWIR/TIR",
            "name": "TERRA ASTER L1T (Archivo Histórico)",
            "status": ast_status,
            "badge": ast_badge,
            "detail": ast_detail,
        },
        {
            "id": "dem_structural",
            "category": "Modelo Digital Elevación",
            "name": dem_source,
            "status": "activo" if dem_is_cop else "respaldo",
            "badge": "30m Float32 COG" if dem_is_cop else "Respaldo DEM",
            "detail": (
                f"Pendiente media {structural_stats.get('slope_mean_deg', 0)}° (máx {structural_stats.get('slope_max_deg', 0)}°) · "
                f"Gradientes morfoestructurales Sobel + Laplaciano."
            ),
        },
        {
            "id": "sgc_geology",
            "category": "Geología y Metalogenia",
            "name": "Servicio Geológico Colombiano (SGC ArcGIS REST)",
            "status": "activo" if sgc_metrics.get("sgc_connected", True) else "respaldo",
            "badge": f"{sgc_metrics.get('fault_count', 0)} Fallas · {sgc_metrics.get('lithology_class', 'Moderada')}",
            "detail": (
                f"Litología: {sgc_metrics.get('dominant_lithology') or 'Consulta regional SGC'} · "
                f"Falla más cercana: {sgc_metrics.get('nearest_fault_km', 'N/A')} km · "
                f"Referencia: {sgc_metrics.get('nearest_deposit_name') or 'Modelo estructural'}."
            ),
        },
        {
            "id": "anm_cadastre",
            "category": "Catastro Minero",
            "name": "Agencia Nacional de Minería (ANM AnnA Minería)",
            "status": "activo",
            "badge": f"{prosp_summary.get('free_targets_count', 0)} Blancos Libres",
            "detail": legal_status.get("status_summary", "Cruce geométrico por polígono contra títulos, solicitudes y zonas étnicas."),
        },
        {
            "id": "runap_env",
            "category": "Restricción Ambiental",
            "name": "Parques Nacionales Naturales (RUNAP Colombia)",
            "status": "activo",
            "badge": (
                f"{legal_status.get('environmental_restrictions_count', 0)} Área(s) RUNAP"
                if legal_status.get("environmental_restrictions_count", 0) > 0
                else "Sin traslape RUNAP"
            ),
            "detail": legal_status.get("environmental_alert", "Sin restricciones ambientales RUNAP dentro del polígono evaluado."),
        },
        {
            "id": "ml_engine",
            "category": "Clasificación IA / ML",
            "name": ml_summary.get("method", "K-Means++ Estandarizado"),
            "status": "activo",
            "badge": f"{len(ml_summary.get('clusters', []))} Dominios",
            "detail": (
                f"Stack activo de {len(ml_summary.get('stack_keys', []))} índices normalizados ({req.norm_method}) + "
                f"Similitud Coseno LOO ({ml_summary.get('spectral_similarity', {}).get('loo_coherence', 0)})."
            ),
        },
        {
            "id": "basemap_visual",
            "category": "Cartografía Base Visual",
            "name": "Mosaicos HD Leaflet (Google Satélite / Sentinel-2 Cloudless / ESRI)",
            "status": "activo",
            "badge": "Solo Visualización",
            "detail": "Las teselas RGB de 8 bits se emplean exclusivamente como fondo cartográfico visual; jamás alteran la matemática espectral.",
        },
        {
            "id": "jrc_gsw",
            "category": "Paleocanales Históricos (36 años)",
            "name": "JRC Global Surface Water (1984–2020 · 30 m COG)",
            "status": "activo" if (prosp_summary.get("subsurface_summary") or {}).get("jrc_available") else "respaldo",
            "badge": f"{(prosp_summary.get('subsurface_summary') or {}).get('paleo_occ_pct', 0)}% Paleocanal",
            "detail": (
                f"Detecta meandros abandonados y migración fluvial histórica "
                f"(río desaparecido: {(prosp_summary.get('subsurface_summary') or {}).get('lost_river_pct', 0)}%)."
            ),
        },
        {
            "id": "sentinel1_sar",
            "category": "Radar Banda C (Penetración Dosel)",
            "name": "Copernicus Sentinel-1 SAR RTC (VV/VH 10 m)",
            "status": "activo" if (prosp_summary.get("subsurface_summary") or {}).get("sar_available") else "respaldo",
            "badge": "Radar VV/VH 10 m",
            "detail": "Atraviesa 100% nubes y capta humedad dieléctrica de paleocauces y escarpes bajo bosque tropical.",
        },
    ]

    active_equations = []
    for k, w_val in active_spec_weights.items():
        cat = INDICES_CATALOG.get(k, {})
        active_equations.append({
            "key": k,
            "name": cat.get("name", k),
            "sensor": cat.get("sensor", "Multisensor"),
            "formula": cat.get("formula", ""),
            "mineral": cat.get("mineral", ""),
            "weight_pct": round(float(w_val) * 100.0, 1),
        })

    iw_norm = prosp_summary.get("integrated_weights_normalized", {})
    return {
        "data_authenticity_tier": diagnostics.get("data_authenticity_tier", "Reflectancia Multisensor"),
        "cog_real": cog_real,
        "deposit_model_key": req.deposit_model,
        "deposit_model_label": model_cfg["label"],
        "weight_source": weight_source,
        "sources_active": sources_active,
        "surface_breakdown": mask_stats,
        "active_equations": active_equations,
        "integrated_pillars_pct": {
            "spectral": round(float(iw_norm.get("favorability", 0.42)) * 100.0, 1),
            "structural": round(float(iw_norm.get("structural", 0.26)) * 100.0, 1),
            "geological_sgc": round(float(iw_norm.get("geological_sgc", 0.20)) * 100.0, 1),
            "geophysical": round(float(iw_norm.get("geophysical", 0.12)) * 100.0, 1),
        },
        "active_filters": {
            "mask_vegetation": req.mask_vegetation,
            "ndvi_threshold": mask_stats.get("effective_ndvi_threshold", req.ndvi_threshold),
            "mask_water": req.mask_water,
            "ndwi_threshold": req.ndwi_threshold,
            "mask_shadows": req.mask_shadows,
            "mask_urban": req.mask_urban,
            "strict_evidence_mask": req.strict_evidence_mask,
            "norm_method": req.norm_method,
        },
        "prefeasibility_scope": {
            "stage": "Prefactibilidad Temprana / Selección de Blancos (Greenfield & Brownfield)",
            "measures_directly": [
                "Reflectancia superficial calibrada BOA de 16 bits (VNIR-SWIR) sobre afloramientos, claros y drenajes.",
                "Ensamblajes de alteración hidrotermal (arcillas Al-OH 2.19-2.20 µm, óxidos férricos Fe³⁺/gossan, sílice).",
                "Lineamientos morfoestructurales reales sobre radar orbital de 30 m (Copernicus GLO-30) y fallas SGC.",
                "Terrazas de grava cuaternaria y pozas de beneficio en pendientes bajas (exclusivo en modo Placer Aluvial).",
            ],
            "requires_ground_verification": [
                "El sensor óptico/SWIR mide los primeros micrómetros de superficie libre de bosque denso y nubes; no penetra dosel cerrado ni subsuelo profundo.",
                "La alteración hidrotermal indica circulación de fluidos potencialmente mineralizantes, pero la ley económica de oro (g/t Au) sólo se certifica mediante muestreo de roca/canal y ensayo al fuego.",
                "Todo blanco P1/P2 debe verificarse con espectrometría portátil en afloramiento, geoquímica multielemental (Au-Ag-As-Sb-Bi), geofísica terrestre (IP/Magnetometría) y perforación DDH.",
            ],
            "disclaimer": (
                "Estudio geocientífico de priorización satelital para prefactibilidad exploratoria. "
                "Las zonas bajo bosque denso (NDVI alto) o nubes SCL se mantienen enmascaradas (Sin Evidencia Espectral) "
                "sin extrapolar anomalías artificiales; confirme leyes de Au mediante muestreo geoquímico y sondajes."
            ),
        },
    }


def _extract_polygon_geometry(geojson_obj: Optional[Dict[str, Any]]) -> Any:
    """Extrae geometría Shapely poligonal desde Feature, FeatureCollection o Geometry."""
    if not isinstance(geojson_obj, dict):
        return None
    gtype = geojson_obj.get("type")
    if gtype == "Feature":
        geom_raw = geojson_obj.get("geometry")
        return shape(geom_raw) if geom_raw else None
    if gtype == "FeatureCollection":
        polys = []
        for f in (geojson_obj.get("features") or []):
            if isinstance(f, dict) and f.get("geometry"):
                g = shape(f["geometry"])
                if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty:
                    polys.append(g)
        if not polys:
            return None
        merged = polys[0]
        for p in polys[1:]:
            merged = merged.union(p)
        return merged
    if gtype in ("Polygon", "MultiPolygon"):
        return shape(geojson_obj)
    return None


def _prepare_custom_polygon(
    polygon_geojson: Optional[Dict[str, Any]],
) -> Optional[Tuple[List[float], float, int, np.ndarray, Dict[str, Any]]]:
    """
    Calcula bbox con margen ajustado al lote, área geodésica real en hectáreas (UTM), resolución de grilla
    adaptativa y máscara booleana para evaluar exclusivamente el lote/finca del usuario.
    """
    geom = _extract_polygon_geometry(polygon_geojson)
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        try:
            geom = geom.buffer(0)
        except Exception:
            pass
    if geom.geom_type == "GeometryCollection":
        from shapely.ops import unary_union
        polys_coll = [g for g in geom.geoms if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty]
        if not polys_coll:
            return None
        geom = unary_union(polys_coll)
    if geom.is_empty or geom.geom_type not in ("Polygon", "MultiPolygon"):
        return None
    min_lon, min_lat, max_lon, max_lat = geom.bounds
    if (max_lon - min_lon) < 1e-6 or (max_lat - min_lat) < 1e-6:
        return None

    c_lon = 0.5 * (min_lon + max_lon)
    c_lat = 0.5 * (min_lat + max_lat)
    epsg = utm_epsg_for_lonlat(c_lon, c_lat)
    tf = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    geom_utm = shapely_transform(tf.transform, geom)
    area_ha = round(max(float(geom_utm.area) / 10000.0, 0.05), 2)

    # Margen proporcional ceñido (~5% del lote, mínimo ~20 m) para no diluir predios pequeños en un cuadrado gigante
    pad_lon = max((max_lon - min_lon) * 0.05, 0.00018)
    pad_lat = max((max_lat - min_lat) * 0.05, 0.00018)
    bbox = [
        round(min_lon - pad_lon, 6),
        round(min_lat - pad_lat, 6),
        round(max_lon + pad_lon, 6),
        round(max_lat + pad_lat, 6),
    ]
    eff_km = max((bbox[2] - bbox[0]) * 111.32, (bbox[3] - bbox[1]) * 111.32)
    grid_size = 112 if eff_km <= 4.5 else 128

    lon_span = max(bbox[2] - bbox[0], 1e-6)
    lat_span = max(bbox[3] - bbox[1], 1e-6)
    img = Image.new("L", (grid_size, grid_size), 0)
    draw = ImageDraw.Draw(img)
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    for poly in polys:
        ext = [
            (((lon - bbox[0]) / lon_span) * (grid_size - 1), ((bbox[3] - lat) / lat_span) * (grid_size - 1))
            for lon, lat in poly.exterior.coords
        ]
        if len(ext) >= 3:
            draw.polygon(ext, fill=1)
        for interior in poly.interiors:
            hole = [
                (((lon - bbox[0]) / lon_span) * (grid_size - 1), ((bbox[3] - lat) / lat_span) * (grid_size - 1))
                for lon, lat in interior.coords
            ]
            if len(hole) >= 3:
                draw.polygon(hole, fill=0)

    mask = np.asarray(img, dtype=bool)
    if not np.any(mask):
        return None

    roi_feature = {
        "type": "Feature",
        "properties": {"name": "Lote Personalizado", "area_ha": area_ha},
        "geometry": shapely_mapping(geom),
    }
    return bbox, area_ha, grid_size, mask, roi_feature


def _build_field_samples_proximity(
    field_samples: Optional[List[Any]],
    bbox: List[float],
    grid_size: int,
) -> Tuple[Optional[np.ndarray], List[Dict[str, Any]]]:
    """Construye grilla de proximidad ponderada desde muestras de campo cargadas por el usuario."""
    if not field_samples:
        return None, []

    min_lon, min_lat, max_lon, max_lat = bbox
    lon_span = max(max_lon - min_lon, 1e-6)
    lat_span = max(max_lat - min_lat, 1e-6)
    mid_lat = 0.5 * (min_lat + max_lat)
    px_m = 0.5 * (
        (lon_span * 111320.0 * max(math.cos(math.radians(mid_lat)), 0.1)) / grid_size
        + (lat_span * 111320.0) / grid_size
    )

    def _s_get(obj: Any, key: str, default: Any = None) -> Any:
        if isinstance(obj, dict):
            return obj.get(key, default)
        return getattr(obj, key, default)

    pos_mask = np.zeros((grid_size, grid_size), dtype=bool)
    extra_occs: List[Dict[str, Any]] = []
    for i, s in enumerate(field_samples):
        raw_lat = _s_get(s, "lat", None)
        raw_lon = _s_get(s, "lon", None)
        if raw_lat is None or raw_lon is None:
            continue
        lat_v = float(raw_lat)
        lon_v = float(raw_lon)
        grade_v = _s_get(s, "grade_gt", None)
        stype = str(_s_get(s, "sample_type", "positivo") or "positivo").lower()
        is_sterile = ("esteril" in stype or "negativ" in stype) or (grade_v is not None and float(grade_v) <= 0.0)
        if is_sterile:
            continue
        if min_lon <= lon_v <= max_lon and min_lat <= lat_v <= max_lat:
            col = int(np.clip(round(((lon_v - min_lon) / lon_span) * (grid_size - 1)), 0, grid_size - 1))
            row = int(np.clip(round(((max_lat - lat_v) / lat_span) * (grid_size - 1)), 0, grid_size - 1))
            pos_mask[row, col] = True
        extra_occs.append({
            "name": _s_get(s, "label", None) or f"Muestra_Campo_{i + 1}",
            "lat": lat_v,
            "lon": lon_v,
            "mineral": "Au",
            "grade_gt": float(grade_v) if grade_v is not None else 1.5,
        })

    if not np.any(pos_mask):
        return None, extra_occs
    dist_m = distance_transform_edt(~pos_mask) * px_m
    prox = np.exp(-dist_m / 420.0)
    return prox, extra_occs


@app.post("/api/analyze")
async def api_analyze(req: AnalysisRequest) -> Dict[str, Any]:
    preset_obj = next((p for p in DISTRICT_PRESETS if p["id"] == req.preset_id), None)
    poly_prep = _prepare_custom_polygon(req.polygon_geojson)
    if poly_prep is not None:
        bbox, roi_area_ha, grid_size, roi_polygon_mask, custom_roi_feature = poly_prep
        center_lon = round(0.5 * (bbox[0] + bbox[2]), 6)
        center_lat = round(0.5 * (bbox[1] + bbox[3]), 6)
        eff_roi_size_km = round(math.sqrt(max(roi_area_ha, 1.0) / 100.0), 2)
        is_custom_polygon = True
    elif req.bbox and len(req.bbox) == 4:
        bbox = [float(x) for x in req.bbox]
        center_lon = round(0.5 * (bbox[0] + bbox[2]), 6)
        center_lat = round(0.5 * (bbox[1] + bbox[3]), 6)
        roi_area_ha = round((float(req.roi_size_km) ** 2) * 100.0, 2)
        grid_size = ANALYSIS_GRID_SIZE
        roi_polygon_mask = None
        custom_roi_feature = None
        eff_roi_size_km = float(req.roi_size_km)
        is_custom_polygon = False
    else:
        center_lat = float(req.lat)
        center_lon = float(req.lon)
        bbox = point_to_bbox(center_lat, center_lon, size_km=req.roi_size_km)
        roi_area_ha = round((float(req.roi_size_km) ** 2) * 100.0, 2)
        grid_size = ANALYSIS_GRID_SIZE
        roi_polygon_mask = None
        custom_roi_feature = None
        eff_roi_size_km = float(req.roi_size_km)
        is_custom_polygon = False

    roi_name = req.project_name or (
        "Mi Lote / Finca Evaluada" if is_custom_polygon
        else (preset_obj["name"] if preset_obj else f"Cuadrante_{center_lat:.4f}_{center_lon:.4f}")
    )

    known_occs: List[Dict[str, Any]] = list(req.known_occurrences or [])
    if not known_occs and preset_obj:
        known_occs.extend(preset_obj.get("known_occurrences", []))
    field_samples_prox, sample_occs = _build_field_samples_proximity(req.field_samples, bbox, grid_size)
    if sample_occs:
        known_occs.extend(sample_occs)
    sb_deps = SupabaseService.get_reference_deposits(bbox)
    for d in sb_deps:
        if not any(abs(o["lat"] - d["lat"]) < 0.002 and abs(o["lon"] - d["lon"]) < 0.002 for o in known_occs):
            known_occs.append({
                "name": d["name"],
                "lat": float(d["lat"]),
                "lon": float(d["lon"]),
                "mineral": d.get("primary_mineral", "Au"),
                "grade_gt": float(d["grade_gt"]) if d.get("grade_gt") is not None else None,
            })

    is_marine_quick = (center_lat > 11.55 and center_lon < -71.5) or (center_lon < -78.05 and -2.0 < center_lat < 7.2)
    with ThreadPoolExecutor(max_workers=5) as pool:
        fut_sgc = pool.submit(SGCService.get_geological_data, bbox, known_occs, req.deposit_model)
        fut_anm = pool.submit(ANMService.get_cadastre_data, bbox)
        fut_dem = pool.submit(fetch_or_synthesize_dem, bbox, grid_size)
        fut_jrc = None if is_marine_quick else pool.submit(fetch_jrc_paleochannel_cog, bbox, grid_size)
        fut_sar = None if is_marine_quick else pool.submit(fetch_sentinel1_sar_rtc_cog, bbox, grid_size)

        sgc_metrics, sgc_vectors = fut_sgc.result()
        legal_status, anm_vectors = fut_anm.result()
        dem_arr, dem_source = fut_dem.result()
        jrc_data = fut_jrc.result() if fut_jrc is not None else None
        sar_data = fut_sar.result() if fut_sar is not None else None

    # Solo activar respaldo de control negativo si no hubo litología SGC en modo offline para bogota_control
    has_lito_sgc = bool((sgc_vectors.get("litologia") or {}).get("features"))
    is_neg_ctrl = (req.preset_id == "bogota_control") and (not has_lito_sgc)

    slope_deg, lineament_01, structural_stats = compute_slope_and_lineaments(dem_arr, bbox)
    paleo_geo = compute_paleo_geomorphology(dem_arr, bbox, slope_deg, jrc_data)

    cube, diagnostics = build_multisensor_cube(
        bbox=bbox,
        sensor_mode=req.sensor_mode,
        start_date=req.start_date,
        end_date=req.end_date,
        cloud_cover_max=req.cloud_cover_max,
        sgc_layers=sgc_vectors,
        sgc_metrics=sgc_metrics,
        known_occurrences=known_occs,
        is_negative_control=is_neg_ctrl,
        grid_size=grid_size,
        slope_deg=slope_deg,
        dem_arr=dem_arr,
    )
    aster_swir = bool(diagnostics["aster_swir_available"])
    is_open_ocean = bool(diagnostics.get("is_open_ocean", False))
    alluvial_active_pct = float(diagnostics.get("alluvial_mining_active_pct", 0.0))

    raw_indices = compute_all_indices(cube, sensor_mode=req.sensor_mode, aster_swir_available=aster_swir)
    valid_mask, mask_stats = build_environmental_mask(
        cube=cube,
        indices=raw_indices,
        mask_vegetation=req.mask_vegetation,
        ndvi_threshold=req.ndvi_threshold,
        mask_water=req.mask_water,
        ndwi_threshold=req.ndwi_threshold,
        mask_shadows=req.mask_shadows,
        mask_urban=req.mask_urban,
    )
    diagnostics["mask_stats"] = mask_stats
    diagnostics["dem_source"] = dem_source

    masked_indices = apply_mask_to_indices(raw_indices, valid_mask)
    norm_indices: Dict[str, np.ndarray] = {}
    indices_stats: Dict[str, Any] = {}
    for k, arr in masked_indices.items():
        norm_arr, st = normalize_array(arr, method=req.norm_method)
        norm_indices[k] = norm_arr
        meta_cat = INDICES_CATALOG.get(k, {"name": k, "sensor": "Multisensor", "formula": "", "group": "General"})
        indices_stats[k] = {**meta_cat, **st}

    stack_keys = (
        [k for k in req.selected_stack_keys if k in norm_indices]
        if req.selected_stack_keys
        else _default_stack_for_sensor(norm_indices, aster_swir, req.deposit_model)
    )
    h_px, w_px = dem_arr.shape
    stack_info = {
        "selected_keys": stack_keys,
        "bands_count": len(stack_keys),
        "dimensions": [h_px, w_px, len(stack_keys)],
        "memory_kb": round((h_px * w_px * len(stack_keys) * 8) / 1024.0, 1),
    }

    user_samples_dicts = [s.model_dump() for s in (req.training_samples or [])]
    if req.ml_method in ("random_forest", "svm"):
        cluster_labels, ml_summary = supervised_classify_spectral(
            norm_indices=norm_indices,
            cube=cube,
            bbox=bbox,
            stack_keys=stack_keys,
            classifier=req.ml_method,
            user_samples=user_samples_dicts,
            apply_majority=req.apply_majority_filter,
            majority_window=req.majority_window,
            apply_sieve=req.apply_sieve_filter,
            sieve_min_pixels=req.sieve_min_pixels,
        )
    else:
        cluster_labels, ml_summary = kmeans_classify_stack(
            norm_indices=norm_indices,
            stack_keys=stack_keys,
            n_clusters=req.n_clusters,
            apply_majority=req.apply_majority_filter,
            majority_window=req.majority_window,
            apply_sieve=req.apply_sieve_filter,
            sieve_min_pixels=req.sieve_min_pixels,
        )

    sim_map, spectral_sim_metrics = cosine_similarity_spectral(
        norm_indices=norm_indices,
        bbox=bbox,
        stack_keys=stack_keys,
        anchors=known_occs,
    )
    ml_summary["spectral_similarity"] = spectral_sim_metrics

    favorability_01, active_spec_weights, weight_source = compute_mineral_favorability(
        norm_indices=norm_indices,
        deposit_model=req.deposit_model,
        aster_swir_available=aster_swir,
        custom_weights=req.custom_spectral_weights,
        strict_nan=req.strict_nan,
        raw_indices=masked_indices,
    )

    sgc_spatial = rasterize_sgc_spatial_fields(
        bbox=bbox,
        grid_size=grid_size,
        sgc_vectors=sgc_vectors,
        deposit_model=req.deposit_model,
        default_litho_fertility=float(sgc_metrics.get("lithology_fertility_score", 0.50)),
    )

    iw_dict = req.integrated_weights.model_dump() if req.integrated_weights else None
    prospectivity_01, prosp_summary = compute_integrated_prospectivity(
        favorability_01=favorability_01,
        slope_deg=slope_deg,
        lineament_01=lineament_01,
        deposit_model=req.deposit_model,
        sgc_metrics=sgc_metrics,
        integrated_weights=iw_dict,
        is_negative_control=is_neg_ctrl,
        is_open_ocean=is_open_ocean,
        alluvial_power=cube.get("ALLUVIAL_POWER"),
        alluvial_active_pct=alluvial_active_pct,
        strict_evidence_mask=req.strict_evidence_mask,
        roi_area_ha=roi_area_ha,
        sgc_spatial=sgc_spatial,
        greenfield_mode=req.greenfield_mode,
        roi_polygon_mask=roi_polygon_mask,
        field_samples_prox=field_samples_prox,
    )
    prosp_summary["structural_stats"] = structural_stats

    if roi_polygon_mask is not None:
        prospectivity_01 = np.where(roi_polygon_mask, prospectivity_01, np.nan)
        favorability_01 = np.where(roi_polygon_mask, favorability_01, np.nan)

    targets, targets_geojson, targets_csv = extract_prioritized_targets(
        prospectivity_01=prospectivity_01,
        bbox=bbox,
        threshold=req.target_threshold,
        min_area_ha=req.min_target_area_ha,
        cluster_labels=cluster_labels,
        clusters_meta=ml_summary.get("clusters", []),
        anm_vectors=anm_vectors,
        is_open_ocean=is_open_ocean,
        domain_area_ha=roi_area_ha,
    )

    subsurface_01, integrated_all_01, subsurface_summary = compute_subsurface_paleo_prospectivity(
        prospectivity_surface_01=prospectivity_01,
        favorability_01=favorability_01,
        slope_deg=slope_deg,
        lineament_01=lineament_01,
        deposit_model=req.deposit_model,
        sgc_metrics=sgc_metrics,
        sgc_spatial=sgc_spatial,
        paleo_geo=paleo_geo,
        jrc_data=jrc_data,
        sar_data=sar_data,
        raw_indices=raw_indices,
        is_negative_control=is_neg_ctrl,
        is_open_ocean=is_open_ocean,
        roi_polygon_mask=roi_polygon_mask,
        greenfield_mode=req.greenfield_mode,
        roi_area_ha=roi_area_ha,
    )
    prosp_summary["subsurface_summary"] = subsurface_summary

    litho_lbl_str = str(sgc_metrics.get("lithology_class", ""))
    is_sterile_basin_main = "Lacustre" in litho_lbl_str or "Estéril" in litho_lbl_str
    if (
        req.deposit_model in ("auto_dual", "aluvial_placer")
        and (not is_open_ocean)
        and (not is_neg_ctrl)
        and (not is_sterile_basin_main)
        and subsurface_summary["subsurface_mpi"] >= 52.0
        and len(targets) < 2
    ):
        extra_targets, _, _ = extract_prioritized_targets(
            prospectivity_01=integrated_all_01,
            bbox=bbox,
            threshold=max(0.58, req.target_threshold - 0.04),
            min_area_ha=req.min_target_area_ha,
            cluster_labels=cluster_labels,
            clusters_meta=ml_summary.get("clusters", []),
            anm_vectors=anm_vectors,
            is_open_ocean=False,
            domain_area_ha=roi_area_ha,
        )
        for et in extra_targets:
            too_close = any(
                abs(et["peak_lat"] - t["peak_lat"]) < 0.0016 and abs(et["peak_lon"] - t["peak_lon"]) < 0.0016
                for t in targets
            )
            if not too_close:
                et["dominant_alteration"] = "Paleocanal Histórico / Terraza Profunda (JRC+HAND+SAR)"
                targets.append(et)
        if extra_targets:
            p_ord = {"P1": 0, "P2": 1, "P3": 2}
            targets.sort(key=lambda t: (p_ord.get(t["priority_code"], 9), -t["score_max"], -t["score_mean"]))
            for idx_r, t in enumerate(targets, start=1):
                t["rank"] = idx_r
                t["id"] = f"AU-{idx_r:02d}"
            targets_geojson = {
                "type": "FeatureCollection",
                "metadata": targets_geojson.get("metadata", {}),
                "features": [
                    {"type": "Feature", "properties": {k: v for k, v in t.items() if k != "geometry"}, "geometry": t["geometry"]}
                    for t in targets
                ],
            }

    p1_count = sum(1 for t in targets if t["priority_code"] == "P1")
    free_targets_count = sum(1 for t in targets if t.get("is_free_area", True))
    gv = prosp_summary.get("gold_verdict")
    if gv and not is_open_ocean and not is_neg_ctrl and not is_sterile_basin_main:
        if not gv.get("has_gold_evidence") and subsurface_summary["subsurface_mpi"] >= 54.0:
            gv["has_gold_evidence"] = True
            gv["level_code"] = "ALTA" if subsurface_summary["subsurface_mpi"] >= 62.0 else "MODERADA"
            gv["semaphore_color"] = "#10b981" if gv["level_code"] == "ALTA" else "#f59e0b"
            gv["headline"] = "✅ POTENCIAL DE SUBSUELO / PALEOCANAL DETECTADO (BAJO BOSQUE)"
            gv["score_pct"] = round(float(subsurface_summary["subsurface_mpi"]), 1)
            gv["plain_explanation"] = (
                f"Aunque el bosque cubre parte de la superficie óptica, el cruce 5-sensores (JRC 1984–2020 + HAND + Radar SAR + SGC) "
                f"identifica {subsurface_summary['paleochannel_area_ha']} ha de paleocanales o terrazas aluviales profundas "
                f"(MPI Subsuelo {subsurface_summary['subsurface_mpi']}/100)."
            )
        elif len(targets) > 0:
            gv["plain_explanation"] = (
                f"Se delimitaron {len(targets)} punto(s) crítico(s) de oro 🎯 en el mapa "
                f"({p1_count} de prioridad máxima P1 y {free_targets_count} en área libre). "
                + gv["plain_explanation"]
            )
        elif gv.get("has_gold_evidence"):
            gv["plain_explanation"] += (
                " Las anomalías detectadas son dispersas y no forman todavía un polígono continuo sobre el umbral actual."
            )

    sgc_dep_feats = sgc_vectors.get("depositos", {}).get("features", [])
    validation = validate_targets_statistically(
        targets=targets,
        prospectivity_01=prospectivity_01,
        bbox=bbox,
        known_occurrences=known_occs,
        sgc_deposits=sgc_dep_feats,
        buffer_m=req.validation_buffer_m,
    )

    geoai_plan = build_geoai_exploration_plan(
        deposit_model=req.deposit_model,
        mpi=prosp_summary["mpi"],
        targets_count=len(targets),
        p1_count=p1_count,
        aster_swir_available=aster_swir,
        sgc_metrics=sgc_metrics,
        is_open_ocean=is_open_ocean,
    )
    gee_default = generate_gee_javascript(
        template_type="multisensor_6modulos",
        roi_name=roi_name,
        bbox=bbox,
        start_date=req.start_date,
        end_date=req.end_date,
        cloud_cover_max=req.cloud_cover_max,
        ndvi_threshold=req.ndvi_threshold,
        deposit_model=req.deposit_model,
    )

    clay_key = "alunita" if "alunita" in norm_indices else "s2_arcilla_cai"
    ser_key = "sericita" if "sericita" in norm_indices else ("s2_pai" if "s2_pai" in norm_indices else clay_key)
    fe_key = "fe3" if "fe3" in norm_indices else "s2_feox"
    sil_key = "silice" if "silice" in norm_indices else ("gossan" if "gossan" in norm_indices else "s2_gossan")

    def _clip_poly_float(arr: np.ndarray, fill_val: float = float("nan")) -> np.ndarray:
        return np.where(roi_polygon_mask, arr, fill_val) if roi_polygon_mask is not None else arr

    def _clip_poly_int(arr: np.ndarray, fill_val: int = -1) -> np.ndarray:
        return np.where(roi_polygon_mask, arr, fill_val) if roi_polygon_mask is not None else arr

    raster_overlays = {
        "paleo_subsurface": render_paleo_subsurface_plasma_png_b64(
            integrated_all_01,
            active_river_mask=(jrc_data.get("active_river") if jrc_data is not None else None),
            roi_polygon_mask=roi_polygon_mask,
        ),
        "gold_hotspots": render_gold_hotspots_png_b64(prospectivity_01, cutoff=0.36),
        "prospectivity_thermal": render_scalar_png_b64(
            prospectivity_01, cmap_name="thermal_rainbow", alpha_valid=225, transparent_below=0.26
        ),
        "prospectivity": render_scalar_png_b64(
            prospectivity_01, cmap_name="inferno_gold", alpha_valid=230, transparent_below=0.25
        ),
        "gold_classic": render_gold_classic_glow_png_b64(prospectivity_01, cutoff=0.30),
        "subcanopy_corridors": render_subcanopy_corridors_png_b64(
            lineament_01=lineament_01,
            fault_prox=sgc_spatial["fault_prox"],
            evidence_mask=np.isfinite(prospectivity_01),
            ndvi=raw_indices["ndvi"],
            roi_polygon_mask=roi_polygon_mask,
        ),
        "alluvial_placer": render_alluvial_placer_png_b64(
            _clip_poly_float(cube["ALLUVIAL_POWER"]),
            _clip_poly_float(cube["TURBID_WATER"], 0.0),
        ),
        "favorability": render_scalar_png_b64(
            favorability_01, cmap_name="turbo_alteration", alpha_valid=215, transparent_below=0.24
        ),
        "ml_clusters": render_categorical_png_b64(_clip_poly_int(cluster_labels, -1), ml_summary.get("palette", {})),
        "cosine_similarity": render_scalar_png_b64(_clip_poly_float(sim_map), cmap_name="viridis", transparent_below=0.30),
        "lineaments": render_scalar_png_b64(_clip_poly_float(lineament_01), cmap_name="viridis", alpha_valid=195, transparent_below=0.22),
        "idx_arcilla": render_scalar_png_b64(_clip_poly_float(norm_indices[clay_key]), cmap_name="turbo_alteration", transparent_below=0.25),
        "idx_feox": render_scalar_png_b64(_clip_poly_float(norm_indices[fe_key]), cmap_name="inferno_gold", transparent_below=0.25),
        "idx_silice_gossan": render_scalar_png_b64(
            _clip_poly_float(norm_indices.get(sil_key, norm_indices[fe_key])), cmap_name="viridis", transparent_below=0.25
        ),
        "ndvi": render_scalar_png_b64(_clip_poly_float(norm_indices["ndvi"]), cmap_name="ndvi_green", alpha_valid=185),
        "rgb_mineralogico": render_rgb_composite_b64(
            np.nan_to_num(norm_indices.get(clay_key, cube["S2_B11"]), nan=0.05),
            np.nan_to_num(norm_indices.get(ser_key, cube["S2_B8A"]), nan=0.05),
            np.nan_to_num(norm_indices.get(fe_key, cube["S2_B4"]), nan=0.05),
            roi_polygon_mask=roi_polygon_mask,
        ),
        "rgb_geologia_12_11_2": render_rgb_composite_b64(
            cube["S2_B12"], cube["S2_B11"], cube["S2_B2"], roi_polygon_mask=roi_polygon_mask
        ),
        "rgb_swir_12_8a_4": render_rgb_composite_b64(
            cube["S2_B12"], cube["S2_B8A"], cube["S2_B4"], roi_polygon_mask=roi_polygon_mask
        ),
        "rgb_infrarrojo_843": render_rgb_composite_b64(
            cube["S2_B8"], cube["S2_B4"], cube["S2_B3"], roi_polygon_mask=roi_polygon_mask
        ),
        "rgb_natural_432": (
            render_rgb_composite_b64(
                cube["RGB_PREVIEW"][:, :, 0],
                cube["RGB_PREVIEW"][:, :, 1],
                cube["RGB_PREVIEW"][:, :, 2],
                roi_polygon_mask=roi_polygon_mask,
            )
            if "RGB_PREVIEW" in cube
            else render_rgb_composite_b64(
                cube["S2_B4"], cube["S2_B3"], cube["S2_B2"], roi_polygon_mask=roi_polygon_mask
            )
        ),
    }

    spec_bands_grid = {}
    for w_item in SPECTRAL_WAVELENGTHS_UM:
        bname = w_item["band"]
        if bname in cube:
            spec_bands_grid[bname] = _downsample_grid(_clip_poly_float(cube[bname]), step=2)

    pixel_inspector = {
        "grid_size": h_px // 2,
        "wavelengths": SPECTRAL_WAVELENGTHS_UM,
        "bands": spec_bands_grid,
        "prospectivity": _downsample_grid(prospectivity_01, step=2),
        "subsurface_prospectivity": _downsample_grid(integrated_all_01, step=2),
        "hand_m": _downsample_grid(_clip_poly_float(paleo_geo["hand_m"]), step=2),
        "jrc_occurrence": _downsample_grid(_clip_poly_float(jrc_data["occurrence"]), step=2) if jrc_data is not None else None,
        "sar_moisture": _downsample_grid(_clip_poly_float(sar_data["sar_moisture_01"]), step=2) if sar_data is not None else None,
        "favorability": _downsample_grid(favorability_01, step=2),
        "clay_index": _downsample_grid(_clip_poly_float(norm_indices[clay_key]), step=2),
        "feox_index": _downsample_grid(_clip_poly_float(norm_indices[fe_key]), step=2),
        "alluvial_power": _downsample_grid(_clip_poly_float(cube["ALLUVIAL_POWER"]), step=2),
        "elevation_m": _downsample_grid(_clip_poly_float(dem_arr), step=2),
        "ndvi": _downsample_grid(_clip_poly_float(raw_indices["ndvi"]), step=2),
        "cluster_id": _clip_poly_int(cluster_labels, -1)[::2, ::2].tolist(),
    }

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    poly_tag = "_poly" if is_custom_polygon else ""
    quad_key = f"{center_lat:.3f}_{center_lon:.3f}_{eff_roi_size_km:.2f}km{poly_tag}_{req.sensor_mode}_{req.deposit_model}"

    cloud_sync = {"saved": False}
    if req.save_to_cloud:
        run_payload = {
            "quadrant_key": quad_key[:150],
            "district_name": roi_name[:180],
            "sensor_mode": req.sensor_mode,
            "deposit_model": req.deposit_model,
            "ml_method": req.ml_method,
            "center_lat": center_lat,
            "center_lon": center_lon,
            "roi_size_km": float(eff_roi_size_km),
            "mpi_score": prosp_summary["mpi"],
            "favorability_mean": prosp_summary["favorability_mean"],
            "prospectivity_mean": prosp_summary["prospectivity_mean"],
            "classification_code": prosp_summary["classification_code"],
            "targets_count": len(targets),
            "p1_targets_count": p1_count,
            "validation_oa": validation["overall_accuracy"],
            "validation_kappa": validation["kappa"],
            "spatial_gain": validation["spatial_gain"],
            "cascade_level": int(diagnostics["cascade_level"]),
            "aster_swir_available": aster_swir,
            "summary_metrics": {
                "component_scores": prosp_summary["component_scores"],
                "landis_koch": validation["kappa_interpretation"],
                "legal_summary": legal_status["status_summary"],
                "free_targets_count": free_targets_count,
            },
        }
        cloud_sync = SupabaseService.save_analysis_run(run_payload, targets)

    prosp_summary["free_targets_count"] = free_targets_count
    methodology_audit = _build_methodology_audit(
        req=req,
        diagnostics=diagnostics,
        dem_source=dem_source,
        structural_stats=structural_stats,
        sgc_metrics=sgc_metrics,
        legal_status=legal_status,
        ml_summary=ml_summary,
        active_spec_weights=active_spec_weights,
        weight_source=weight_source,
        prosp_summary=prosp_summary,
    )

    response_payload: Dict[str, Any] = {
        "metadata": {
            "roi_name": roi_name,
            "preset_id": req.preset_id,
            "center_lat": center_lat,
            "center_lon": center_lon,
            "roi_size_km": eff_roi_size_km,
            "roi_area_ha": roi_area_ha,
            "is_custom_polygon": is_custom_polygon,
            "greenfield_mode": req.greenfield_mode,
            "field_samples_count": len(req.field_samples or []),
            "bbox": bbox,
            "roi_geojson": custom_roi_feature if custom_roi_feature is not None else bbox_to_geojson_polygon(bbox, {"name": roi_name}),
            "timestamp": now_iso,
        },
        "diagnostics": diagnostics,
        "methodology_audit": methodology_audit,
        "indices_stats": indices_stats,
        "stack_info": stack_info,
        "ml_summary": ml_summary,
        "favorability_info": {
            "deposit_model": req.deposit_model,
            "weights_normalized": active_spec_weights,
            "weight_source": weight_source,
            "strict_nan": req.strict_nan,
        },
        "prospectivity_summary": prosp_summary,
        "sgc_metrics": sgc_metrics,
        "legal_status": legal_status,
        "targets": targets,
        "targets_geojson": targets_geojson,
        "targets_csv": targets_csv,
        "validation": validation,
        "geoai_plan": geoai_plan,
        "gee_script_default": gee_default,
        "raster_overlays": raster_overlays,
        "vector_layers": {
            **sgc_vectors,
            **anm_vectors,
            "targets": targets_geojson,
        },
        "pixel_inspector": pixel_inspector,
        "cloud_sync": cloud_sync,
    }
    response_payload["standalone_report_html"] = build_standalone_html_report(response_payload)
    return response_payload


@app.post("/api/magnetometry/analyze")
async def api_magnetometry_analyze(req: MagnetometryRequest) -> Dict[str, Any]:
    if req.points and len(req.points) >= 4 and not req.use_demo_dataset:
        pts_raw = [p.model_dump() for p in req.points]
    else:
        pts_raw = generate_demo_magnetometry_points(req.center_lat, req.center_lon)

    result = analyze_magnetometry_survey(pts_raw)
    cloud_res = {"saved": False}
    if req.save_to_cloud:
        cloud_res = SupabaseService.save_magnetometry_survey({
            "survey_name": req.survey_name[:190],
            "district_name": (req.district_name or "General")[:120],
            "regional_baseline_ut": result["regional_baseline_ut"],
            "min_b_ut": result["min_b_ut"],
            "max_b_ut": result["max_b_ut"],
            "void_zones_count": result["void_zones_count"],
            "points_count": result["points_count"],
            "points_json": result["points"][:120],
            "interpretation": result["interpretation"],
        })
    result["survey_name"] = req.survey_name
    result["cloud_sync"] = cloud_res
    return result


@app.post("/api/gee-script")
async def api_gee_script(req: GEEScriptRequest) -> Dict[str, str]:
    return generate_gee_javascript(
        template_type=req.template_type,
        roi_name=req.roi_name,
        bbox=req.bbox,
        start_date=req.start_date,
        end_date=req.end_date,
        cloud_cover_max=req.cloud_cover_max,
        ndvi_threshold=req.ndvi_threshold,
        deposit_model=req.deposit_model,
    )


@app.post("/api/report/html", response_class=HTMLResponse)
async def api_report_html(analysis_data: Dict[str, Any]) -> HTMLResponse:
    html_doc = build_standalone_html_report(analysis_data)
    return HTMLResponse(content=html_doc)


@app.post("/api/report/render-map")
async def api_report_render_map(payload: Dict[str, Any]) -> Dict[str, Any]:
    overlay_key = str((payload or {}).get("overlay_key") or "paleo_subsurface")
    basemap_key = str((payload or {}).get("basemap_key") or "google_sat")
    opacity = float((payload or {}).get("opacity") if (payload or {}).get("opacity") is not None else 0.84)
    show_labels = bool((payload or {}).get("show_labels", True))
    show_anm = bool((payload or {}).get("show_anm", True))
    show_fallas = bool((payload or {}).get("show_fallas", True))
    show_runap = bool((payload or {}).get("show_runap", True))
    show_targets = bool((payload or {}).get("show_targets", True))

    overlay_uri = (payload or {}).get("overlay_uri")
    rgb_fallback_uri = (payload or {}).get("rgb_fallback_uri")
    ro_subset: Dict[str, Any] = {}
    if overlay_uri:
        ro_subset[overlay_key] = overlay_uri
    if rgb_fallback_uri:
        ro_subset["rgb_natural_432"] = rgb_fallback_uri

    mini_analysis = {
        "metadata": (payload or {}).get("metadata") or {},
        "targets": (payload or {}).get("targets") or [],
        "targets_geojson": (payload or {}).get("targets_geojson") or {},
        "vector_layers": (payload or {}).get("vector_layers") or {},
        "raster_overlays": ro_subset,
    }
    map_uri = build_faithful_report_map_jpeg_b64(
        mini_analysis,
        overlay_key=overlay_key,
        basemap_key=basemap_key,
        opacity=opacity,
        show_labels=show_labels,
        show_anm=show_anm,
        show_fallas=show_fallas,
        show_runap=show_runap,
        show_targets=show_targets,
    )
    meta_cfg = LAYER_REPORT_META.get(overlay_key) or {
        "title": "Mapa Satelital GeoAuV2",
        "caption": "Vista sincronizada desde el visor cartográfico del aplicativo.",
    }
    caption_html = f"<strong>{meta_cfg['title']}:</strong> {meta_cfg['caption']}"
    return {
        "map_jpeg_uri": map_uri,
        "layer_title": meta_cfg["title"],
        "caption_html": caption_html,
        "legend_html": build_layer_legend_html(overlay_key),
    }


@app.get("/api/runs")
async def api_list_runs(limit: int = 15) -> Dict[str, Any]:
    rows = SupabaseService.list_recent_runs(limit=min(max(limit, 1), 50))
    return {"count": len(rows), "runs": rows}


@app.get("/api/projects")
async def api_list_projects(limit: int = 20) -> Dict[str, Any]:
    rows = SupabaseService.list_projects(limit=min(max(limit, 1), 50))
    return {"count": len(rows), "projects": rows}


@app.post("/api/projects")
async def api_save_project(req: ProjectSaveRequest) -> Dict[str, Any]:
    res = SupabaseService.save_project(req.model_dump())
    if not res.get("saved") and SupabaseService.is_configured():
        raise HTTPException(status_code=400, detail=res)
    return res


@app.get("/api/cron/sync-mining")
async def api_cron_sync_mining(
    request: Request,
    authorization: str | None = Header(default=None),
) -> Dict[str, Any]:
    """
    Tarea programada diaria (Vercel Cron `0 6 * * *`) que sincroniza títulos y solicitudes mineras
    sobre distritos auríferos clave de Colombia en `public.geoauv2_mining_cadastre`.
    """
    if CRON_SECRET:
        expected = f"Bearer {CRON_SECRET}"
        if authorization != expected:
            raise HTTPException(status_code=401, detail="No autorizado para ejecutar tarea Cron")

    key_districts = [p for p in DISTRICT_PRESETS if p["country"] == "Colombia" and p["id"] != "bogota_control"][:5]
    records_to_upsert: List[Dict[str, Any]] = []

    for dist in key_districts:
        bbox = point_to_bbox(dist["lat"], dist["lon"], size_km=6.0)
        _, layers = ANMService.get_cadastre_data(bbox)
        for t_feat in layers.get("titulos_vigentes", {}).get("features", [])[:15]:
            props = t_feat.get("properties") or {}
            exp = str(props.get("CODIGO_EXPEDIENTE") or props.get("NUMERO_EXPEDIENTE") or props.get("EXPEDIENTE") or "").strip()
            if not exp:
                continue
            records_to_upsert.append({
                "expediente": exp[:95],
                "record_type": "titulo",
                "titular": str(props.get("NOMBRE_DE_TITULAR") or props.get("TITULAR") or "Concesionario")[:180],
                "estado": str(props.get("ESTADO") or "Vigente")[:80],
                "etapa": str(props.get("ETAPA") or "Explotación")[:80],
                "minerales": str(props.get("MINERALES") or "Oro y Metales Preciosos")[:150],
                "area_ha": float(props.get("AREA_HA") or 0.0),
                "departamento": dist["name"].split("(")[-1].rstrip(")"),
                "municipio": dist["name"].split("-")[0].strip(),
                "min_lon": bbox[0],
                "min_lat": bbox[1],
                "max_lon": bbox[2],
                "max_lat": bbox[3],
                "geom_geojson": t_feat.get("geometry"),
            })

    synced_count = SupabaseService.upsert_cadastre_records(records_to_upsert)
    SupabaseService.log_sync(
        source="vercel_cron_anm_sgc",
        records_synced=synced_count,
        status="SUCCESS",
        details=f"Sincronización diaria completada en {len(key_districts)} distritos auríferos ({len(records_to_upsert)} expedientes consultados).",
    )
    return {
        "status": "ok",
        "districts_checked": len(key_districts),
        "records_found": len(records_to_upsert),
        "records_synced_to_supabase": synced_count,
        "executed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }


if os.path.isdir(PUBLIC_DIR):
    css_dir = os.path.join(PUBLIC_DIR, "css")
    js_dir = os.path.join(PUBLIC_DIR, "js")
    if os.path.isdir(css_dir):
        app.mount("/css", StaticFiles(directory=css_dir), name="css")
    if os.path.isdir(js_dir):
        app.mount("/js", StaticFiles(directory=js_dir), name="js")

    @app.get("/favicon.svg", include_in_schema=False)
    async def serve_favicon() -> FileResponse:
        return FileResponse(os.path.join(PUBLIC_DIR, "favicon.svg"))

    @app.get("/", include_in_schema=False)
    async def serve_spa_index() -> FileResponse:
        return FileResponse(
            os.path.join(PUBLIC_DIR, "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"},
        )
