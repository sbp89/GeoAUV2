"""
Utilidades Geoespaciales Métricas para GeoAuV2
"""
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from pyproj import Transformer


def point_to_bbox(lat: float, lon: float, size_km: float = 4.0) -> List[float]:
    """Convierte un punto central (lat, lon) y lado en km a [min_lon, min_lat, max_lon, max_lat]."""
    half_km = max(float(size_km), 0.2) / 2.0
    d_lat = half_km / 111.32
    cos_lat = max(math.cos(math.radians(lat)), 0.05)
    d_lon = half_km / (111.32 * cos_lat)
    return [
        round(lon - d_lon, 6),
        round(lat - d_lat, 6),
        round(lon + d_lon, 6),
        round(lat + d_lat, 6),
    ]


def bbox_to_geojson_polygon(bbox: List[float], properties: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Genera un Feature GeoJSON rectangular a partir de [min_lon, min_lat, max_lon, max_lat]."""
    min_lon, min_lat, max_lon, max_lat = bbox
    return {
        "type": "Feature",
        "properties": properties or {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]],
        },
    }


def calculate_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia geodésica Haversine en kilómetros."""
    r_earth = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lon1)
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2.0) ** 2
    )
    return 2.0 * r_earth * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def bbox_area_km2(bbox: List[float]) -> float:
    """Área aproximada en km² corrigiendo convergencia meridiana."""
    min_lon, min_lat, max_lon, max_lat = bbox
    mean_lat = 0.5 * (min_lat + max_lat)
    height_km = abs(max_lat - min_lat) * 111.32
    width_km = abs(max_lon - min_lon) * 111.32 * max(math.cos(math.radians(mean_lat)), 0.05)
    return max(height_km * width_km, 0.001)


def calculate_line_density(features: List[Dict[str, Any]], bbox: List[float]) -> float:
    """Calcula densidad lineal (km / km²) de trazas estructurales o geofísicas dentro del ROI."""
    area = bbox_area_km2(bbox)
    total_km = 0.0
    for feat in features:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type", "")
        coords = geom.get("coordinates") or []
        lines = []
        if gtype == "LineString":
            lines = [coords]
        elif gtype == "MultiLineString":
            lines = coords
        for line in lines:
            for i in range(len(line) - 1):
                p1, p2 = line[i], line[i + 1]
                if len(p1) >= 2 and len(p2) >= 2:
                    total_km += calculate_distance_km(p1[1], p1[0], p2[1], p2[0])
    return round(total_km / area, 3)


def utm_epsg_for_lonlat(lon: float, lat: float) -> int:
    """Determina el código EPSG UTM métrico WGS84 para cualquier coordenada terrestre."""
    zone = int((lon + 180.0) // 6.0) + 1
    zone = max(1, min(60, zone))
    return (32600 + zone) if lat >= 0 else (32700 + zone)


def _clean_projected_num(raw: str) -> Optional[float]:
    s = raw.strip().replace(" ", "")
    if not s:
        return None
    # Soporta separadores de miles tipo "4.812.000" o "4,812,000"
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    elif re.fullmatch(r"-?\d{1,3}(?:,\d{3})+", s):
        s = s.replace(",", "")
    elif "," in s and "." not in s:
        s = s.replace(",", ".")
    elif "," in s and "." in s:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _transform_to_wgs84(epsg_code: int, x_val: float, y_val: float) -> Optional[Tuple[float, float]]:
    try:
        tr = Transformer.from_crs(f"EPSG:{epsg_code}", "EPSG:4326", always_xy=True)
        lon, lat = tr.transform(x_val, y_val)
        if math.isfinite(lat) and math.isfinite(lon) and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return round(float(lat), 6), round(float(lon), 6)
    except Exception:
        return None
    return None


def parse_coordinate_string(query: str) -> Optional[Dict[str, Any]]:
    """
    Analiza múltiples formatos de coordenadas y los convierte a WGS84 (lat, lon):
    - Enlaces Google Maps (@lat,lon / ?q=lat,lon / ?ll=lat,lon), OSM (#map=) y geo:lat,lon
    - EPSG explícito (EPSG:9377 MAGNA-SIRGAS Origen Nacional, EPSG:3116, EPSG:32618, etc.)
    - UTM WGS84 (ej. '18N 533200 782500', '18P 533200E 782500N', 'UTM 18N E:533200 N:782500')
    - MAGNA-SIRGAS Origen Nacional automático (ej. '4812000, 2342000' o 'E:4812000 N:2342000')
    - GMS / DMS (ej. '7°04\'45"N 74°41\'55"W', '7 04 45 N 74 41 55 O')
    - Grados y Minutos Decimales DDM (ej. '7° 04.75\' N, 74° 41.92\' W')
    - Grados Decimales DD con punto o coma decimal, prefijos lat/lon o hemisferios en cualquier orden
    """
    if not query or not isinstance(query, str):
        return None
    text = query.strip()
    if len(text) < 5:
        return None

    # 1. Enlaces Google Maps / OpenStreetMap / geo:
    url_patterns = [
        ("Google Maps", r"@(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)"),
        ("Google Maps", r"[?&](?:q|ll|query|center)=(-?\d{1,2}\.\d+)\s*(?:,|%2C)\s*(-?\d{1,3}\.\d+)"),
        ("OpenStreetMap", r"#map=\d+/(-?\d{1,2}\.\d+)/(-?\d{1,3}\.\d+)"),
        ("Geo URI", r"^geo:\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)"),
    ]
    for fmt_name, pat in url_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            la, lo = float(m.group(1)), float(m.group(2))
            if -90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0:
                return {"lat": round(la, 6), "lon": round(lo, 6), "format": fmt_name, "detail": f"{la:.5f}, {lo:.5f}"}

    # 2. EPSG explícito (EPSG:9377, EPSG:3116, EPSG:32618, etc.)
    m_epsg = re.search(
        r"(?i)(?:epsg\s*[:=]?\s*)(\d{4,5})\D*?([EN]\s*[:=]?\s*)?(-?[\d.,]+)\s*([EN])?\s*[,;/\s]+\s*([EN]\s*[:=]?\s*)?(-?[\d.,]+)\s*([EN])?",
        text,
    )
    if m_epsg:
        code = int(m_epsg.group(1))
        lbl1 = (m_epsg.group(2) or m_epsg.group(4) or "").strip().upper()[:1]
        lbl2 = (m_epsg.group(5) or m_epsg.group(7) or "").strip().upper()[:1]
        v1 = _clean_projected_num(m_epsg.group(3))
        v2 = _clean_projected_num(m_epsg.group(6))
        if v1 is not None and v2 is not None:
            x_val, y_val = v1, v2
            if lbl1 == "N" or lbl2 == "E":
                x_val, y_val = v2, v1
            elif code == 9377 and v1 < 3_500_000 <= v2:
                x_val, y_val = v2, v1
            conv = _transform_to_wgs84(code, x_val, y_val)
            if conv:
                return {"lat": conv[0], "lon": conv[1], "format": f"EPSG:{code}", "detail": f"E={x_val:.0f}, N={y_val:.0f}"}

    # 3. UTM WGS84 (ej. '18N 533200 782500', '18P 533200E 782500N', 'UTM 18N E:533200 N:782500')
    m_utm = re.search(
        r"(?i)(?:utm\s*)?(\d{1,2})\s*([C-HJ-NP-X])\b(?:\s*(?:m|metros|zone|zona))?[\s,:;/]+(?:([EN])\s*[:=]?\s*)?([\d.,]+)\s*([EN])?[\s,;/]+(?:([EN])\s*[:=]?\s*)?([\d.,]+)\s*([EN])?",
        text,
    )
    if m_utm:
        zone = int(m_utm.group(1))
        band = m_utm.group(2).upper()
        if 1 <= zone <= 60:
            v1 = _clean_projected_num(m_utm.group(4))
            v2 = _clean_projected_num(m_utm.group(7))
            lbl1 = (m_utm.group(3) or m_utm.group(5) or "").strip().upper()[:1]
            lbl2 = (m_utm.group(6) or m_utm.group(8) or "").strip().upper()[:1]
            if v1 is not None and v2 is not None:
                easting, northing = (v2, v1) if (lbl1 == "N" or lbl2 == "E") else (v1, v2)
                is_north = True if band == "N" else (False if band == "S" else (band >= "N"))
                epsg = (32600 if is_north else 32700) + zone
                if 100_000 <= easting <= 950_000 and 0 <= northing <= 10_000_000:
                    conv = _transform_to_wgs84(epsg, easting, northing)
                    if conv:
                        return {
                            "lat": conv[0],
                            "lon": conv[1],
                            "format": f"UTM {zone}{band}",
                            "detail": f"E={easting:.0f} m, N={northing:.0f} m (EPSG:{epsg})",
                        }

    # 4. MAGNA-SIRGAS (Origen Nacional EPSG:9377 o Bogotá EPSG:3116)
    has_magna_kw = bool(re.search(r"(?i)\b(magna|sirgas|ctm12|origen|3116|9377|bogota)\b", text))
    m_proj = re.search(
        r"(?i)(?:([EN])\s*[:=]?\s*)?([\d.,]{6,14})\s*([EN])?\s*[,;/\s]+\s*(?:([EN])\s*[:=]?\s*)?([\d.,]{6,14})\s*([EN])?",
        text,
    )
    if m_proj and not re.search(r"[°º'\"]", text):
        v1 = _clean_projected_num(m_proj.group(2))
        v2 = _clean_projected_num(m_proj.group(5))
        lbl1 = (m_proj.group(1) or m_proj.group(3) or "").strip().upper()[:1]
        lbl2 = (m_proj.group(4) or m_proj.group(6) or "").strip().upper()[:1]
        if v1 is not None and v2 is not None:
            # Origen Nacional EPSG:9377: E ~ [3.8M, 5.8M], N ~ [900k, 3.3M]
            if (3_800_000 <= v1 <= 5_800_000 and 900_000 <= v2 <= 3_300_000) or (
                3_800_000 <= v2 <= 5_800_000 and 900_000 <= v1 <= 3_300_000
            ):
                easting, northing = (v1, v2) if 3_800_000 <= v1 <= 5_800_000 else (v2, v1)
                if lbl1 == "N" and lbl2 == "E":
                    easting, northing = v2, v1
                conv = _transform_to_wgs84(9377, easting, northing)
                if conv and -5.0 <= conv[0] <= 15.0 and -82.0 <= conv[1] <= -66.0:
                    return {
                        "lat": conv[0],
                        "lon": conv[1],
                        "format": "MAGNA-SIRGAS (EPSG:9377)",
                        "detail": f"E={easting:.0f}, N={northing:.0f}",
                    }
            # MAGNA-SIRGAS Bogotá EPSG:3116 explícito
            if has_magna_kw and 350_000 <= v1 <= 2_100_000 and 350_000 <= v2 <= 2_100_000:
                epsg = 3116
                easting, northing = (v2, v1) if (lbl1 == "N" or lbl2 == "E") else (v1, v2)
                conv = _transform_to_wgs84(epsg, easting, northing)
                if conv and -5.0 <= conv[0] <= 15.0 and -82.0 <= conv[1] <= -66.0:
                    return {
                        "lat": conv[0],
                        "lon": conv[1],
                        "format": "MAGNA Bogotá (EPSG:3116)",
                        "detail": f"E={easting:.0f}, N={northing:.0f}",
                    }

    # 5. GMS / DMS (Grados, Minutos y Segundos)
    dms_pat = re.compile(
        r"(?i)(?:([NSEWO])\s*)?(-?\d{1,3})\s*[°º\s:]+\s*(\d{1,2})\s*['’`\s:]+\s*(\d{1,2}(?:[.,]\d+)?)\s*(?:[\"”″]\s*)?([NSEWO])?"
    )
    dms_parts = list(dms_pat.finditer(text))
    if len(dms_parts) >= 2:
        vals: List[Tuple[float, Optional[str]]] = []
        valid_dms = True
        for m in dms_parts[:2]:
            hem = (m.group(1) or m.group(5) or "").upper() or None
            deg = float(m.group(2))
            mins = float(m.group(3))
            secs = float(m.group(4).replace(",", "."))
            if mins >= 60.0 or secs >= 60.0:
                valid_dms = False
                break
            sign = -1.0 if deg < 0 or hem in ("S", "W", "O") else 1.0
            dec = sign * (abs(deg) + mins / 60.0 + secs / 3600.0)
            vals.append((dec, hem))
        if valid_dms and len(vals) == 2:
            (v1, h1), (v2, h2) = vals
            if h1 in ("E", "W", "O") or h2 in ("N", "S"):
                lon, lat = v1, v2
            else:
                lat, lon = v1, v2
            if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                return {"lat": round(lat, 6), "lon": round(lon, 6), "format": "GMS (DMS)", "detail": f"{lat:.5f}, {lon:.5f}"}

    # 6. DDM (Grados y Minutos Decimales, sin segundos)
    ddm_pat = re.compile(
        r"(?i)(?:([NSEWO])\s*)?(-?\d{1,3})\s*[°º\s:]+\s*(\d{1,2}(?:[.,]\d+)?)\s*['’`]?\s*([NSEWO])?"
    )
    ddm_parts = list(ddm_pat.finditer(text))
    if len(ddm_parts) >= 2 and (re.search(r"[°º'’`NSEWO]", text, re.IGNORECASE)):
        vals = []
        valid_ddm = True
        for m in ddm_parts[:2]:
            hem = (m.group(1) or m.group(4) or "").upper() or None
            deg = float(m.group(2))
            mins = float(m.group(3).replace(",", "."))
            if mins >= 60.0:
                valid_ddm = False
                break
            sign = -1.0 if deg < 0 or hem in ("S", "W", "O") else 1.0
            dec = sign * (abs(deg) + mins / 60.0)
            vals.append((dec, hem))
        if valid_ddm and len(vals) == 2:
            (v1, h1), (v2, h2) = vals
            if h1 in ("E", "W", "O") or h2 in ("N", "S"):
                lon, lat = v1, v2
            else:
                lat, lon = v1, v2
            if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                return {"lat": round(lat, 6), "lon": round(lon, 6), "format": "Grados Min. Dec. (DDM)", "detail": f"{lat:.5f}, {lon:.5f}"}

    # 7. Grados Decimales (DD): punto o coma decimal, etiquetas o hemisferios en cualquier orden
    # Caso A: coma decimal con separador ';' '/' o espacio: "7,945; -75,205" o "7,945 -75,205"
    m_comma = re.fullmatch(
        r"(?i)\s*(?:lat(?:itud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3},\d+)\s*[°º]?\s*([NSEWO])?\s*[;/\s]+\s*(?:lon(?:gitud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3},\d+)\s*[°º]?\s*([NSEWO])?\s*",
        text,
    )
    if m_comma:
        h1 = (m_comma.group(1) or m_comma.group(3) or "").upper() or None
        h2 = (m_comma.group(4) or m_comma.group(6) or "").upper() or None
        v1 = float(m_comma.group(2).replace(",", "."))
        v2 = float(m_comma.group(5).replace(",", "."))
        if h1 in ("S", "W", "O"):
            v1 = -abs(v1)
        if h2 in ("S", "W", "O"):
            v2 = -abs(v2)
        lat, lon = (v2, v1) if (h1 in ("E", "W", "O") or h2 in ("N", "S")) else (v1, v2)
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return {"lat": round(lat, 6), "lon": round(lon, 6), "format": "Decimal (coma)", "detail": f"{lat:.5f}, {lon:.5f}"}

    # Caso B: punto decimal estándar, etiquetas lat/lon o hemisferios: "7.945, -75.205", "7.945° N, 75.205° W", "75.205 W, 7.945 N"
    m_dd = re.fullmatch(
        r"(?i)\s*(?:lat(?:itud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3}(?:\.\d+)?)\s*[°º]?\s*([NSEWO])?\s*[,;/\s]+\s*(?:lon(?:gitud)?\s*[:=]?\s*)?([NSEWO])?\s*(-?\d{1,3}(?:\.\d+)?)\s*[°º]?\s*([NSEWO])?\s*",
        text,
    )
    if m_dd and ("." in m_dd.group(2) or "." in m_dd.group(5) or any(g for g in (m_dd.group(1), m_dd.group(3), m_dd.group(4), m_dd.group(6)))):
        h1 = (m_dd.group(1) or m_dd.group(3) or "").upper() or None
        h2 = (m_dd.group(4) or m_dd.group(6) or "").upper() or None
        v1 = float(m_dd.group(2))
        v2 = float(m_dd.group(5))
        if h1 in ("S", "W", "O"):
            v1 = -abs(v1)
        if h2 in ("S", "W", "O"):
            v2 = -abs(v2)
        lat, lon = (v2, v1) if (h1 in ("E", "W", "O") or h2 in ("N", "S")) else (v1, v2)
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return {"lat": round(lat, 6), "lon": round(lon, 6), "format": "Decimal (WGS84)", "detail": f"{lat:.5f}, {lon:.5f}"}

    return None
