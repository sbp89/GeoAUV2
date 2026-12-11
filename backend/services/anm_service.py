"""
Servicio de Consulta al Catastro Minero Oficial ANM (Colombia) — GeoAuV2
Con respaldo dual entre WebGIS ANM y Visor Público de Catastro Minero.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import ssl
from typing import Any, Dict, List, Tuple
import urllib.parse
import urllib.request

from shapely.geometry import box as shp_box, shape as shp_shape

from backend.config import (
    ANM_INDIGENA_URLS,
    ANM_RESERVA_URLS,
    ANM_SOLICITUDES_URLS,
    ANM_TITULOS_URLS,
    RUNAP_URLS,
)


class ANMService:
    @staticmethod
    def _is_in_colombia(bbox: List[float]) -> bool:
        c_lon = 0.5 * (bbox[0] + bbox[2])
        c_lat = 0.5 * (bbox[1] + bbox[3])
        return (-82.0 <= c_lon <= -66.5) and (-4.5 <= c_lat <= 13.8)

    @staticmethod
    def _expand_anm_surrounding_bbox(bbox: List[float]) -> List[float]:
        """Expande el cuadro de consulta ANM para visualizar también títulos mineros aledaños al sector."""
        min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox]
        span_lon = max(max_lon - min_lon, 0.002)
        span_lat = max(max_lat - min_lat, 0.002)
        pad_lon = min(max(span_lon * 1.15, 0.028), 0.09)
        pad_lat = min(max(span_lat * 1.15, 0.028), 0.09)
        return [
            round(min_lon - pad_lon, 6),
            round(min_lat - pad_lat, 6),
            round(max_lon + pad_lon, 6),
            round(max_lat + pad_lat, 6),
        ]

    @staticmethod
    def _tag_anm_scope(features: List[Dict[str, Any]], roi_box: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Clasifica cada polígono ANM en intersectado (`inside`) vs. entorno (`nearby`)."""
        inside: List[Dict[str, Any]] = []
        nearby: List[Dict[str, Any]] = []
        for feat in features:
            if not isinstance(feat, dict):
                continue
            props = dict(feat.get("properties") or {})
            geom_raw = feat.get("geometry")
            is_inside = True
            if geom_raw:
                try:
                    g = shp_shape(geom_raw)
                    if not g.is_valid:
                        g = g.buffer(0)
                    is_inside = bool(roi_box.intersects(g))
                except Exception:
                    is_inside = True
            props["_geoau_scope"] = "inside" if is_inside else "nearby"
            tagged = {**feat, "properties": props}
            if is_inside:
                inside.append(tagged)
            else:
                nearby.append(tagged)
        return inside, nearby

    @staticmethod
    def _fetch_anm_single(endpoint_url: str, bbox: List[float], timeout_sec: float = 3.8) -> List[Dict[str, Any]] | None:
        min_lon, min_lat, max_lon, max_lat = bbox
        params = {
            "geometry": f"{min_lon},{min_lat},{max_lon},{max_lat}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "outSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "true",
            "resultRecordCount": "160",
            "f": "geojson",
        }
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        try:
            url = f"{endpoint_url}/query?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(url, headers={"User-Agent": "GeoAuV2/2.2"})
            with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if "error" not in data and isinstance(data.get("features"), list):
                    return data["features"]
        except Exception:
            pass

        try:
            params["f"] = "json"
            url = f"{endpoint_url}/query?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(url, headers={"User-Agent": "GeoAuV2/2.2"})
            with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
                if "error" in raw:
                    return None
                feats: List[Dict[str, Any]] = []
                for f_raw in raw.get("features", []):
                    geom = f_raw.get("geometry") or {}
                    if "rings" in geom:
                        feats.append({
                            "type": "Feature",
                            "properties": f_raw.get("attributes") or {},
                            "geometry": {"type": "Polygon", "coordinates": geom["rings"]},
                        })
                return feats
        except Exception:
            return None

    @staticmethod
    def _fetch_anm_cascade(urls: List[str], bbox: List[float], timeout_sec: float = 3.8) -> List[Dict[str, Any]]:
        for url in urls:
            res = ANMService._fetch_anm_single(url, bbox, timeout_sec)
            if res is not None:
                return res
        return []

    @staticmethod
    def get_cadastre_data(bbox: List[float]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        if not ANMService._is_in_colombia(bbox):
            return (
                {
                    "status_summary": "Jurisdicción Internacional (Fuera de Catastro Minero ANM Colombia)",
                    "active_titles_count": 0,
                    "nearby_titles_count": 0,
                    "applications_count": 0,
                    "restricted_areas_count": 0,
                    "environmental_restrictions_count": 0,
                    "ethnic_restricted_count": 0,
                    "protected_areas_names": [],
                    "environmental_alert": "Fuera de cobertura RUNAP Colombia",
                    "titles_details": [],
                },
                {
                    "titulos_vigentes": {"type": "FeatureCollection", "features": []},
                    "solicitudes_vigentes": {"type": "FeatureCollection", "features": []},
                    "areas_protegidas_runap": {"type": "FeatureCollection", "features": []},
                    "zonas_restringidas": {"type": "FeatureCollection", "features": []},
                },
            )

        surround_bbox = ANMService._expand_anm_surrounding_bbox(bbox)
        roi_box = shp_box(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))

        with ThreadPoolExecutor(max_workers=5) as ex:
            f_tit = ex.submit(ANMService._fetch_anm_cascade, ANM_TITULOS_URLS, surround_bbox, 3.8)
            f_sol = ex.submit(ANMService._fetch_anm_cascade, ANM_SOLICITUDES_URLS, surround_bbox, 3.6)
            f_res = ex.submit(ANMService._fetch_anm_cascade, ANM_RESERVA_URLS, bbox, 3.2)
            f_etn = ex.submit(ANMService._fetch_anm_cascade, ANM_INDIGENA_URLS, bbox, 3.2)
            f_run = ex.submit(ANMService._fetch_anm_cascade, RUNAP_URLS, bbox, 3.4)
            titulos_raw = f_tit.result()
            solicitudes_raw = f_sol.result()
            reservas = f_res.result()
            etnicas = f_etn.result()
            runap = f_run.result()

        titulos_inside, titulos_nearby = ANMService._tag_anm_scope(titulos_raw, roi_box)
        solicitudes_inside, solicitudes_nearby = ANMService._tag_anm_scope(solicitudes_raw, roi_box)
        titulos_all = titulos_inside + titulos_nearby
        solicitudes_all = solicitudes_inside + solicitudes_nearby

        details = []
        for t in (titulos_inside or titulos_nearby)[:20]:
            p = t.get("properties") or {}
            try:
                area_v = round(float(p.get("AREA_HA") or p.get("AREA_HECTAREAS") or 0.0), 2)
            except Exception:
                area_v = 0.0
            details.append({
                "expediente": str(p.get("CODIGO_EXPEDIENTE") or p.get("NUMERO_EXPEDIENTE") or "N/A"),
                "titular": str(p.get("NOMBRE_DE_TITULAR") or p.get("TITULAR") or "Concesionario Minero"),
                "estado": str(p.get("ESTADO") or "Vigente"),
                "etapa": str(p.get("ETAPA") or "Exploración / Explotación"),
                "minerales": str(p.get("MINERALES") or "Oro y Metales Preciosos"),
                "area_ha": area_v,
                "scope": p.get("_geoau_scope", "inside"),
            })

        protected_names: List[str] = []
        for rf in runap:
            rp = rf.get("properties") or {}
            nm = str(rp.get("ap_nombre") or rp.get("NOMBRE") or "").strip()
            cat = str(rp.get("ap_categoria") or rp.get("CATEGORIA") or "").strip()
            if nm:
                lbl = f"{nm} ({cat})" if cat else nm
                if lbl not in protected_names:
                    protected_names.append(lbl[:90])
            if len(protected_names) >= 5:
                break

        if runap:
            env_alert = f"⛔ Intersecta {len(runap)} Área(s) Protegida(s) RUNAP: {', '.join(protected_names) or 'Área Ambiental Protegida'}"
        else:
            env_alert = "✅ Sin superposición con áreas protegidas RUNAP"

        nearby_note = f" · {len(titulos_nearby)} título(s) aledaño(s) en alrededores" if len(titulos_nearby) > 0 else ""
        if len(titulos_inside) > 0:
            summary = f"Área con {len(titulos_inside)} Título(s) Minero(s) Vigente(s) en el sector (ANM){nearby_note}"
        elif len(solicitudes_inside) > 0:
            summary = f"Área con {len(solicitudes_inside)} Solicitud(es) en Trámite en el sector (ANM){nearby_note}"
        else:
            summary = f"Área Libre en el sector evaluado (ANM — Solicitable){nearby_note}"

        zonas_restr = list(reservas) + list(etnicas)
        return (
            {
                "status_summary": summary,
                "active_titles_count": len(titulos_inside),
                "nearby_titles_count": len(titulos_nearby),
                "applications_count": len(solicitudes_inside),
                "restricted_areas_count": len(zonas_restr),
                "environmental_restrictions_count": len(runap),
                "ethnic_restricted_count": len(etnicas),
                "protected_areas_names": protected_names,
                "environmental_alert": env_alert,
                "titles_details": details,
            },
            {
                "titulos_vigentes": {"type": "FeatureCollection", "features": titulos_all},
                "solicitudes_vigentes": {"type": "FeatureCollection", "features": solicitudes_all},
                "areas_protegidas_runap": {"type": "FeatureCollection", "features": runap},
                "zonas_restringidas": {"type": "FeatureCollection", "features": zonas_restr},
            },
        )
