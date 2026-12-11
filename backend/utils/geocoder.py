"""
Motor Geocodificador Multi-Fuente para Municipios, Veredas, Corregimientos, Ríos y Sectores de Colombia — GeoAuV2
Combina en paralelo ArcGIS World Geocoder (COL), Photon (OSM) y Nominatim con puntuación normalizada
sin acentos, desempate por proximidad y deduplicación geográfica.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import re
import ssl
from typing import Any, Dict, List, Optional, Tuple
import unicodedata
import urllib.parse
import urllib.request


_STOPWORDS = {"de", "del", "la", "las", "los", "y", "en", "sector", "vereda", "corregimiento"}


def _norm_text(raw: str) -> str:
    txt = unicodedata.normalize("NFKD", str(raw or ""))
    txt = "".join(ch for ch in txt if not unicodedata.combining(ch))
    txt = re.sub(r"[^a-z0-9\s]", " ", txt.lower())
    return re.sub(r"\s+", " ", txt).strip()


def _ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_get_json(url: str, timeout: float = 2.8) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GeoAuV2/2.5 (Geocoder; https://geoauv2.vercel.app)",
            "Accept-Language": "es,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _in_colombia(lat: float, lon: float) -> bool:
    return (-4.5 <= lat <= 13.8) and (-79.5 <= lon <= -66.5)


def _fetch_arcgis_col(query: str, bias_lat: Optional[float], bias_lon: Optional[float]) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {
        "f": "json",
        "maxLocations": "10",
        "sourceCountry": "COL",
        "outFields": "PlaceName,Place_addr,Type,Region,Subregion,City,District,Country",
        "SingleLine": query,
    }
    if bias_lat is not None and bias_lon is not None:
        params["location"] = f"{bias_lon:.5f},{bias_lat:.5f}"

    url = "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?" + urllib.parse.urlencode(params)
    data = _http_get_json(url, timeout=2.8)
    out: List[Dict[str, Any]] = []
    for c in data.get("candidates") or []:
        loc = c.get("location") or {}
        lat = loc.get("y")
        lon = loc.get("x")
        if lat is None or lon is None:
            continue
        attrs = c.get("attributes") or {}
        addr = str(c.get("address") or "").strip()
        place_name = str(attrs.get("PlaceName") or "").strip()
        city = str(attrs.get("City") or "").strip()
        subreg = str(attrs.get("Subregion") or "").strip()
        reg = str(attrs.get("Region") or "").strip()
        ptype = str(attrs.get("Type") or "").strip()

        parts = [p for p in addr.split(",") if p.strip()]
        name = place_name or (parts[0].strip() if parts else addr)
        sub_parts = []
        if len(parts) > 1:
            sub_parts = [p.strip() for p in parts[1:]]
        else:
            for x in (city, subreg, reg):
                if x and x.lower() != name.lower() and x not in sub_parts:
                    sub_parts.append(x)
        sub = ", ".join(sub_parts[:3]) or (ptype or "Colombia")
        out.append({
            "name": name,
            "sub": sub,
            "lat": round(float(lat), 6),
            "lon": round(float(lon), 6),
            "category": ptype or "Lugar",
            "raw_score": float(c.get("score") or 70.0) / 100.0,
            "source": "arcgis",
        })
    return out


def _fetch_photon(query: str, bias_lat: Optional[float], bias_lon: Optional[float]) -> List[Dict[str, Any]]:
    lat_b = bias_lat if bias_lat is not None else 6.5
    lon_b = bias_lon if bias_lon is not None else -75.0
    params = {
        "q": query,
        "limit": "10",
        "lang": "default",
        "lat": f"{lat_b:.4f}",
        "lon": f"{lon_b:.4f}",
    }
    url = "https://photon.komoot.io/api/?" + urllib.parse.urlencode(params)
    data = _http_get_json(url, timeout=2.8)
    out: List[Dict[str, Any]] = []
    for f in data.get("features") or []:
        coords = (f.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        pr = f.get("properties") or {}
        country = str(pr.get("country") or "").strip()
        cc = str(pr.get("countrycode") or "").upper()
        if cc and cc != "CO" and not _in_colombia(lat, lon):
            continue
        name = str(pr.get("name") or pr.get("city") or pr.get("county") or "").strip()
        if not name:
            continue
        sub_bits = []
        for k in ("locality", "district", "city", "county", "state"):
            v = str(pr.get(k) or "").strip()
            if v and v.lower() != name.lower() and v not in sub_bits:
                sub_bits.append(v)
        if country and country not in sub_bits:
            sub_bits.append(country)
        osm_val = str(pr.get("osm_value") or pr.get("type") or "Lugar").replace("_", " ").title()
        out.append({
            "name": name,
            "sub": ", ".join(sub_bits[:3]) or "Colombia",
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "category": osm_val,
            "raw_score": 0.78,
            "source": "photon",
        })
    return out


def _fetch_nominatim_co(query: str) -> List[Dict[str, Any]]:
    params = {
        "format": "json",
        "limit": "8",
        "countrycodes": "co",
        "addressdetails": "1",
        "q": query,
    }
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    data = _http_get_json(url, timeout=2.8)
    out: List[Dict[str, Any]] = []
    for it in (data if isinstance(data, list) else []):
        try:
            lat = float(it["lat"])
            lon = float(it["lon"])
        except Exception:
            continue
        disp = str(it.get("display_name") or "")
        parts = [p.strip() for p in disp.split(",") if p.strip()]
        if not parts:
            continue
        name = parts[0]
        sub = ", ".join(parts[1:4]) if len(parts) > 1 else "Colombia"
        cat = str(it.get("type") or it.get("class") or "Lugar").replace("_", " ").title()
        out.append({
            "name": name,
            "sub": sub,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "category": cat,
            "raw_score": 0.80,
            "source": "nominatim",
        })
    return out


_PREFIX_WORDS = {"san", "santa", "santo", "puerto", "villa", "rio", "quebrada", "cerro", "alto", "bajo", "nueva", "nuevo"}


def _resolve_anchor_point(
    raw_tokens: List[str],
    key_tokens: List[str],
) -> Optional[Tuple[float, float, str]]:
    """Si la consulta incluye municipio + sector (ej. 'Tarazá el quince'), ubica el municipio ancla."""
    if len(key_tokens) < 2:
        return None
    cand_terms: List[str] = []
    if key_tokens[0] not in _PREFIX_WORDS and len(key_tokens[0]) >= 4:
        cand_terms.append(key_tokens[0])
    if key_tokens[-1] not in _PREFIX_WORDS and key_tokens[-1] not in cand_terms and len(key_tokens[-1]) >= 4:
        cand_terms.append(key_tokens[-1])
    if not cand_terms:
        return None

    for term in cand_terms:
        hits = _safe_run(_fetch_arcgis_col, term, None, None)
        for h in hits[:4]:
            h_name = _norm_text(h.get("name", ""))
            h_sub = _norm_text(h.get("sub", ""))
            cat_l = str(h.get("category") or "").lower()
            is_admin = any(k in cat_l for k in ("city", "town", "village", "municip", "populated", "locality", "subregion"))
            if h_name == term and float(h.get("raw_score", 0)) >= 0.90 and (is_admin or "colombia" in h_sub or h_sub):
                return float(h["lat"]), float(h["lon"]), term
    return None


def search_places_colombia(
    query: str,
    bias_lat: Optional[float] = None,
    bias_lon: Optional[float] = None,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """
    Busca municipios, corregimientos, veredas, sectores, ríos y sitios mineros de Colombia
    combinando ArcGIS World Geocoder, Photon y Nominatim con desempate inteligente.
    """
    q = str(query or "").strip()
    if len(q) < 2:
        return []

    q_norm = _norm_text(q)
    raw_tokens = [t for t in q_norm.split() if len(t) >= 2]
    key_tokens = [t for t in raw_tokens if t not in _STOPWORDS] or raw_tokens

    subphrases: List[str] = []
    if len(raw_tokens) >= 2:
        for i in range(len(raw_tokens) - 1):
            subphrases.append(f"{raw_tokens[i]} {raw_tokens[i + 1]}")

    candidates: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_arc = pool.submit(_safe_run, _fetch_arcgis_col, q, bias_lat, bias_lon)
        f_pho = pool.submit(_safe_run, _fetch_photon, q, bias_lat, bias_lon)
        f_nom = pool.submit(_safe_run, _fetch_nominatim_co, q)
        f_anc = pool.submit(_resolve_anchor_point, raw_tokens, key_tokens)
        candidates.extend(f_arc.result())
        candidates.extend(f_pho.result())
        candidates.extend(f_nom.result())
        anchor = f_anc.result()

    if anchor is not None and len(raw_tokens) >= 2:
        anc_lat, anc_lon, anc_term = anchor
        rest_tokens = [t for t in raw_tokens if t != anc_term]
        if rest_tokens:
            rest_q = " ".join(rest_tokens)
            with ThreadPoolExecutor(max_workers=2) as pool2:
                f_r1 = pool2.submit(_safe_run, _fetch_arcgis_col, f"{rest_q}, {anc_term}", anc_lat, anc_lon)
                f_r2 = pool2.submit(_safe_run, _fetch_photon, rest_q, anc_lat, anc_lon)
                candidates.extend(f_r1.result())
                candidates.extend(f_r2.result())

    # Si era consulta multi-palabra (ej. "Taraza el quince") sin resultados suficientes, reintentar sin conectores
    if len(candidates) < 2 and len(raw_tokens) >= 2:
        alt_q = " ".join(key_tokens)
        if alt_q and alt_q != q_norm:
            candidates.extend(_safe_run(_fetch_arcgis_col, alt_q, bias_lat, bias_lon))
            candidates.extend(_safe_run(_fetch_photon, alt_q, bias_lat, bias_lon))

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for item in candidates:
        lat = float(item["lat"])
        lon = float(item["lon"])
        name_n = _norm_text(item.get("name", ""))
        sub_n = _norm_text(item.get("sub", ""))
        full_n = f"{name_n} {sub_n}".strip()

        score = float(item.get("raw_score", 0.7)) * 22.0
        if _in_colombia(lat, lon):
            score += 25.0

        if key_tokens:
            hits = sum(1 for tok in key_tokens if tok in full_n)
            ratio = hits / float(len(key_tokens))
            score += ratio * 45.0
            if hits == len(key_tokens):
                score += 14.0

        if q_norm and name_n == q_norm:
            score += 22.0
        elif q_norm and q_norm in name_n:
            score += 12.0
        elif subphrases and any(sp == name_n for sp in subphrases):
            score += 20.0
        elif subphrases and any(sp in name_n for sp in subphrases):
            score += 11.0

        if anchor is not None:
            anc_lat, anc_lon, anc_term = anchor
            if name_n != anc_term:
                dist_anc = math.hypot(lat - anc_lat, lon - anc_lon)
                score += 36.0 / (1.0 + dist_anc * 2.5)
        elif bias_lat is not None and bias_lon is not None:
            dist_deg = math.hypot(lat - float(bias_lat), lon - float(bias_lon))
            score += 12.0 / (1.0 + dist_deg)

        scored.append((score, {
            "name": item["name"],
            "sub": item["sub"],
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "category": item.get("category", "Lugar"),
            "source": item.get("source", "geocoder"),
        }))

    scored.sort(key=lambda x: x[0], reverse=True)

    deduped: List[Dict[str, Any]] = []
    for _, it in scored:
        too_close = any(
            abs(d["lat"] - it["lat"]) < 0.008 and abs(d["lon"] - it["lon"]) < 0.008
            for d in deduped
        )
        if not too_close:
            deduped.append(it)
        if len(deduped) >= max(1, min(int(limit), 15)):
            break

    return deduped


def _safe_run(fn: Any, *args: Any) -> List[Dict[str, Any]]:
    try:
        return fn(*args)
    except Exception:
        return []
