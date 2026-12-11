"""
Lector Nativo Cloud-Optimized GeoTIFF (COG) vía HTTP Range — GeoAuV2
Permite consultar en tiempo real reflectancia calibrada de superficie de 16 bits (Sentinel-2 L2A BOA)
y topografía radar oficial de 30 metros (Copernicus DEM GLO-30 float32) descargando únicamente
las teselas internas del cuadrante de estudio sin requerir binarios GDAL pesados en entorno serverless.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import ssl
import struct
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.request
import zlib

import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import convolve, gaussian_filter, uniform_filter

from backend.config import PLANETARY_COMPUTER_SAS_URL, PLANETARY_COMPUTER_STAC_URL


_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 12: 8, 16: 8}
_TYPE_FMTS = {1: "B", 3: "H", 4: "I", 12: "d", 16: "Q"}
_SAS_TOKEN_CACHE: Dict[str, Tuple[float, str]] = {}
_ON_DEMAND_TAGS = {324, 325, 33550, 33922}


def _ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_range_get(url: str, start: int, end_inclusive: int, timeout: float = 4.2) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "Range": f"bytes={start}-{end_inclusive}",
            "User-Agent": "GeoAuV2/2.3 ScientificCOGReader",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
        return resp.read()


def _parse_tiff_ifds(
    header_bytes: bytes,
    url: Optional[str] = None,
    timeout: float = 4.2,
) -> List[Dict[int, Any]]:
    """Extrae la cadena de directorios IFD (TIFF clásico y BigTIFF), leyendo arreglos grandes bajo demanda."""
    if len(header_bytes) < 16:
        return []
    magic = header_bytes[:2]
    if magic not in (b"II", b"MM"):
        return []
    endian = "<" if magic == b"II" else ">"
    ver = struct.unpack(endian + "H", header_bytes[2:4])[0]
    if ver not in (42, 43):
        return []
    is_big = ver == 43
    if is_big:
        ifd_off = struct.unpack(endian + "Q", header_bytes[8:16])[0]
    else:
        ifd_off = struct.unpack(endian + "I", header_bytes[4:8])[0]

    def _read_bytes_range(off: int, blen: int) -> Optional[bytes]:
        if off + blen <= len(header_bytes):
            return header_bytes[off : off + blen]
        if url:
            try:
                return _http_range_get(url, off, off + blen - 1, timeout=timeout)
            except Exception:
                return None
        return None

    ifds: List[Dict[int, Any]] = []
    visited = set()
    hdr_buf = header_bytes
    while ifd_off > 0 and ifd_off not in visited:
        visited.add(ifd_off)
        if ifd_off + 20 >= len(hdr_buf):
            if url and ifd_off < 10_000_000:
                try:
                    extra = _http_range_get(url, ifd_off, ifd_off + 8191, timeout=timeout)
                    base_off = ifd_off
                    hdr_buf = extra
                    rel_off = 0
                except Exception:
                    break
            else:
                break
        else:
            base_off = 0
            rel_off = ifd_off

        if is_big:
            if rel_off + 8 > len(hdr_buf):
                break
            num_entries = struct.unpack(endian + "Q", hdr_buf[rel_off : rel_off + 8])[0]
            pos = rel_off + 8
            entry_sz, next_sz = 20, 8
        else:
            if rel_off + 2 > len(hdr_buf):
                break
            num_entries = struct.unpack(endian + "H", hdr_buf[rel_off : rel_off + 2])[0]
            pos = rel_off + 2
            entry_sz, next_sz = 12, 4

        if num_entries > 200:
            break
        needed_end = pos + num_entries * entry_sz + next_sz
        if needed_end > len(hdr_buf):
            if url:
                try:
                    hdr_buf = _http_range_get(url, base_off + rel_off, base_off + needed_end + 1024, timeout=timeout)
                    base_off = base_off + rel_off
                    pos = 8 if is_big else 2
                except Exception:
                    break
            else:
                break

        tags: Dict[int, Any] = {"_endian": endian}
        for _ in range(num_entries):
            if is_big:
                tag, typ, cnt, val_off = struct.unpack(endian + "HHQQ", hdr_buf[pos : pos + 20])
                inline_lim = 8
                inline_fmt = "Q"
            else:
                tag, typ, cnt, val_off = struct.unpack(endian + "HHII", hdr_buf[pos : pos + 12])
                inline_lim = 4
                inline_fmt = "I"
            pos += entry_sz
            byte_len = _TYPE_SIZES.get(typ, 1) * cnt
            fmt = _TYPE_FMTS.get(typ)
            if not fmt or byte_len <= 0:
                continue
            if byte_len <= inline_lim:
                raw = struct.pack(endian + inline_fmt, val_off)[:byte_len]
            elif val_off >= base_off and (val_off - base_off + byte_len) <= len(hdr_buf):
                s = val_off - base_off
                raw = hdr_buf[s : s + byte_len]
            elif tag in _ON_DEMAND_TAGS and url:
                raw = _read_bytes_range(val_off, byte_len)
                if raw is None or len(raw) < byte_len:
                    continue
            else:
                continue
            vals = struct.unpack(endian + str(cnt) + fmt, raw)
            tags[tag] = vals if cnt > 1 else vals[0]
        ifds.append(tags)
        if pos + next_sz > len(hdr_buf):
            break
        ifd_off = struct.unpack(endian + ("Q" if is_big else "I"), hdr_buf[pos : pos + next_sz])[0]
    return ifds


def _decode_cog_tile(
    compressed_bytes: bytes,
    tw: int,
    th: int,
    bits_per_sample: int,
    sample_format: int,
    predictor: int,
    endian: str,
) -> np.ndarray:
    """Descomprime una tesela Deflate y revierte predictores horizontales enteros (2) o flotantes (3)."""
    raw = zlib.decompress(compressed_bytes)
    if bits_per_sample == 32 and sample_format == 3:
        if predictor == 3:
            row_bytes = np.frombuffer(raw, dtype=np.uint8).reshape(th, tw * 4)
            accum = np.cumsum(row_bytes, axis=1, dtype=np.uint8)
            planes = accum.reshape(th, 4, tw)
            if endian == "<":
                planes = planes[:, ::-1, :]
            reordered = planes.transpose(0, 2, 1).copy()
            return reordered.view(endian + "f4").reshape(th, tw).astype(np.float32)
        return np.frombuffer(raw, dtype=endian + "f4").reshape(th, tw).astype(np.float32)

    dt = np.dtype(endian + ("u2" if bits_per_sample == 16 else "u1"))
    arr = np.frombuffer(raw, dtype=dt).reshape(th, tw)
    if predictor == 2:
        arr = np.cumsum(arr, axis=1, dtype=dt)
    return arr.astype(np.float32)


def read_cog_Projected_window(
    url: str,
    xmin: float,
    ymin: float,
    xmax: float,
    ymax: float,
    out_size: int = 88,
    target_res_m: float = 20.0,
    is_categorical: bool = False,
    timeout: float = 4.2,
) -> Optional[np.ndarray]:
    """
    Lee la ventana proyectada [xmin, ymin, xmax, ymax] desde un archivo COG remoto,
    eligiendo la pirámide interna óptima que preserve el co-registro espacial sin sobrecarga de red.
    """
    hdr = _http_range_get(url, 0, 32767, timeout=timeout)
    ifds = _parse_tiff_ifds(hdr, url=url, timeout=timeout)
    if not ifds or 33550 not in ifds[0] or 33922 not in ifds[0]:
        return None

    base = ifds[0]
    base_w, base_h = int(base[256]), int(base[257])
    base_px_x, base_px_y = float(base[33550][0]), float(base[33550][1])
    tie = base[33922]
    origin_x, origin_y = float(tie[3]), float(tie[4])

    # Seleccionar pirámide interna con resolución <= target_res_m para evitar descargar megabytes innecesarios
    chosen = base
    for cand in ifds:
        if 256 not in cand or 324 not in cand or 325 not in cand:
            continue
        cw = int(cand[256])
        factor = base_w / max(cw, 1)
        cand_res = base_px_x * factor
        if cand_res <= target_res_m * 1.15:
            chosen = cand
        else:
            break

    w_img, h_img = int(chosen[256]), int(chosen[257])
    tw, th = int(chosen[322]), int(chosen[323])
    bps = int(chosen[258]) if not isinstance(chosen[258], tuple) else int(chosen[258][0])
    sfmt = int(chosen.get(339, 1)) if not isinstance(chosen.get(339, 1), tuple) else int(chosen[339][0])
    pred = int(chosen.get(317, 1))
    endian = chosen["_endian"]

    scale_x = base_px_x * (base_w / max(w_img, 1))
    scale_y = base_px_y * (base_h / max(h_img, 1))

    c0 = int(math.floor((min(xmin, xmax) - origin_x) / scale_x))
    c1 = int(math.ceil((max(xmin, xmax) - origin_x) / scale_x))
    r0 = int(math.floor((origin_y - max(ymin, ymax)) / scale_y))
    r1 = int(math.ceil((origin_y - min(ymin, ymax)) / scale_y))

    if c1 < 0 or r1 < 0 or c0 >= w_img or r0 >= h_img:
        return None

    c0_cl, c1_cl = max(0, c0), min(w_img - 1, max(0, c1))
    r0_cl, r1_cl = max(0, r0), min(h_img - 1, max(0, r1))
    if c1_cl <= c0_cl or r1_cl <= r0_cl:
        return None

    tx0, tx1 = c0_cl // tw, c1_cl // tw
    ty0, ty1 = r0_cl // th, r1_cl // th
    if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 16:
        return None

    tiles_across = (w_img + tw - 1) // tw
    offs = chosen[324] if isinstance(chosen[324], tuple) else (chosen[324],)
    bcs = chosen[325] if isinstance(chosen[325], tuple) else (chosen[325],)

    canvas = np.full(((ty1 - ty0 + 1) * th, (tx1 - tx0 + 1) * tw), np.nan, dtype=np.float32)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            t_idx = ty * tiles_across + tx
            if t_idx < 0 or t_idx >= len(offs):
                continue
            off, bc = int(offs[t_idx]), int(bcs[t_idx])
            if bc <= 0:
                continue
            comp = _http_range_get(url, off, off + bc - 1, timeout=timeout)
            tile_arr = _decode_cog_tile(comp, tw, th, bps, sfmt, pred, endian)
            y_slice = slice((ty - ty0) * th, (ty - ty0 + 1) * th)
            x_slice = slice((tx - tx0) * tw, (tx - tx0 + 1) * tw)
            canvas[y_slice, x_slice] = tile_arr

    sub = canvas[r0_cl - ty0 * th : r1_cl - ty0 * th + 1, c0_cl - tx0 * tw : c1_cl - tx0 * tw + 1]
    if sub.size == 0:
        return None

    if is_categorical:
        rr = np.linspace(0, sub.shape[0] - 1, out_size).round().astype(int)
        cc = np.linspace(0, sub.shape[1] - 1, out_size).round().astype(int)
        return sub[np.ix_(rr, cc)].astype(np.float64)

    # Remuestreo con Convolución Normalizada (evita sangrado de NaN/0 en bordes)
    valid = np.isfinite(sub)
    if not np.any(valid):
        return None
    clean_vals = np.where(valid, sub, 0.0).astype(np.float32)
    clean_w = valid.astype(np.float32)
    num_rs = np.asarray(
        Image.fromarray(clean_vals, mode="F").resize((out_size, out_size), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )
    den_rs = np.asarray(
        Image.fromarray(clean_w, mode="F").resize((out_size, out_size), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )
    out = np.full((out_size, out_size), np.nan, dtype=np.float64)
    ok = den_rs > 0.25
    out[ok] = num_rs[ok] / den_rs[ok]
    return out


def fetch_sentinel2_l2a_cog_cube(
    stac_features: List[Dict[str, Any]],
    bbox_wgs84: List[float],
    grid_size: int = 88,
) -> Optional[Tuple[Dict[str, np.ndarray], Dict[str, Any]]]:
    """
    Descarga las 7 bandas reflectivas calibradas de 16 bits (B02..B12) + máscara oficial ESA SCL
    desde la mejor escena Sentinel-2 L2A COG. Si hay parches de nube parciales (>8%) y existe una
    segunda escena limpia en el catálogo STAC, rellena los píxeles nubosos con observación real limpia.
    """
    if not stac_features:
        return None

    min_lon, min_lat, max_lon, max_lat = bbox_wgs84
    roi_width_m = abs(max_lon - min_lon) * 111320.0 * max(math.cos(math.radians(0.5 * (min_lat + max_lat))), 0.1)
    target_res_m = max(20.0, min(60.0, roi_width_m / max(grid_size, 32)))

    band_specs = [
        ("S2_B2", "blue", False),
        ("S2_B3", "green", False),
        ("S2_B4", "red", False),
        ("S2_B8", "nir", False),
        ("S2_B8A", "nir08", False),
        ("S2_B11", "swir16", False),
        ("S2_B12", "swir22", False),
        ("SCL", "scl", True),
    ]

    def _load_single_feature(feat: Dict[str, Any]) -> Optional[Dict[str, np.ndarray]]:
        props = feat.get("properties") or {}
        epsg = props.get("proj:epsg")
        assets = feat.get("assets") or {}
        if not epsg or not all(ak in assets for _, ak, _ in band_specs):
            return None
        boa_already_applied = bool(props.get("earthsearch:boa_offset_applied", False))

        tr = Transformer.from_crs("EPSG:4326", f"EPSG:{int(epsg)}", always_xy=True)
        xs, ys = zip(
            tr.transform(min_lon, min_lat),
            tr.transform(max_lon, min_lat),
            tr.transform(max_lon, max_lat),
            tr.transform(min_lon, max_lat),
        )
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)

        def _worker(spec: Tuple[str, str, bool]) -> Tuple[str, Optional[np.ndarray]]:
            out_key, asset_key, is_cat = spec
            asset = assets[asset_key]
            href = asset.get("href", "")
            if not href.startswith("http"):
                return out_key, None
            arr = None
            try:
                arr = read_cog_Projected_window(
                    url=href,
                    xmin=xmin,
                    ymin=ymin,
                    xmax=xmax,
                    ymax=ymax,
                    out_size=grid_size,
                    target_res_m=target_res_m,
                    is_categorical=is_cat,
                    timeout=4.8,
                )
            except Exception:
                arr = None
            if arr is None:
                return out_key, None
            if is_cat:
                return out_key, arr

            rb = (asset.get("raster:bands") or [{}])[0]
            scale = float(rb.get("scale", 0.0001))
            raw_offset = float(rb.get("offset", 0.0))
            nodata = float(rb.get("nodata", 0.0))

            valid_dn = np.isfinite(arr) & (arr != nodata) & (arr > 0.0)
            # Evitar doble descuento radiométrico (-0.1) cuando Element84 ya ajustó BOA o DN p10 < 950
            if boa_already_applied:
                eff_offset = 0.0
            elif raw_offset < -0.05 and np.any(valid_dn) and float(np.percentile(arr[valid_dn], 10)) < 950.0:
                eff_offset = 0.0
            else:
                eff_offset = raw_offset

            refl = np.full_like(arr, np.nan, dtype=np.float64)
            refl[valid_dn] = arr[valid_dn] * scale + eff_offset
            bad = (~np.isfinite(refl)) | (refl <= 0.001) | (refl > 1.05)
            refl[bad] = np.nan
            return out_key, np.clip(refl, 0.001, 1.0)

        with ThreadPoolExecutor(max_workers=8) as pool:
            loaded = dict(pool.map(_worker, band_specs))

        if any(loaded.get(k) is None for k, _, _ in band_specs):
            return None

        # Bandas Red-Edge opcionales (B05, B06) para análisis geobotánico bajo bosque (NDRE)
        re_assets = [("S2_B5", "rededge1"), ("S2_B6", "rededge2")]
        if all(ak in assets and str(assets[ak].get("href", "")).startswith("http") for _, ak in re_assets):
            def _re_worker(sp: Tuple[str, str]) -> Tuple[str, Optional[np.ndarray]]:
                ok_k, ak = sp
                ast = assets[ak]
                try:
                    raw_re = read_cog_Projected_window(
                        url=ast["href"], xmin=xmin, ymin=ymin, xmax=xmax, ymax=ymax,
                        out_size=grid_size, target_res_m=target_res_m, is_categorical=False, timeout=4.2,
                    )
                    if raw_re is None:
                        return ok_k, None
                    rb = (ast.get("raster:bands") or [{}])[0]
                    sc = float(rb.get("scale", 0.0001))
                    ro = float(rb.get("offset", 0.0))
                    nd = float(rb.get("nodata", 0.0))
                    vdn = np.isfinite(raw_re) & (raw_re != nd) & (raw_re > 0.0)
                    eo = 0.0 if (boa_already_applied or (ro < -0.05 and np.any(vdn) and float(np.percentile(raw_re[vdn], 10)) < 950.0)) else ro
                    rf = np.full_like(raw_re, np.nan, dtype=np.float64)
                    rf[vdn] = raw_re[vdn] * sc + eo
                    rf[(~np.isfinite(rf)) | (rf <= 0.001) | (rf > 1.05)] = np.nan
                    return ok_k, np.clip(rf, 0.001, 1.0)
                except Exception:
                    return ok_k, None

            with ThreadPoolExecutor(max_workers=2) as re_pool:
                for rk, rarr in re_pool.map(_re_worker, re_assets):
                    if rarr is not None:
                        loaded[rk] = rarr

        return {k: v for k, v in loaded.items() if v is not None}

    def _compute_bad_mask(d: Dict[str, np.ndarray]) -> np.ndarray:
        scl = np.nan_to_num(d["SCL"], nan=0.0).round().astype(int)
        scl_bad = np.isin(scl, [0, 1, 3, 8, 9, 10, 11])
        band_bad = (~np.isfinite(d["S2_B4"])) | (~np.isfinite(d["S2_B8"])) | (~np.isfinite(d["S2_B11"]))
        return scl_bad | band_bad

    http_features = [
        f for f in stac_features
        if all(str((f.get("assets") or {}).get(ak, {}).get("href", "")).startswith("http") for _, ak, _ in band_specs)
    ]
    if not http_features:
        return None

    try:
        primary_feat: Optional[Dict[str, Any]] = None
        primary_data: Optional[Dict[str, np.ndarray]] = None
        best_bad_pct = 101.0
        used_idx = 0

        for idx, cand_feat in enumerate(http_features[:3]):
            cand_data = _load_single_feature(cand_feat)
            if cand_data is None:
                continue
            cand_bad_pct = 100.0 * float(np.mean(_compute_bad_mask(cand_data)))
            if cand_bad_pct < best_bad_pct:
                best_bad_pct = cand_bad_pct
                primary_feat = cand_feat
                primary_data = cand_data
                used_idx = idx
            if cand_bad_pct < 15.0:
                break

        if primary_data is None or primary_feat is None:
            return None

        remaining_feats = [f for j, f in enumerate(http_features) if j != used_idx]
        cloud_or_bad = _compute_bad_mask(primary_data)
        cloud_pct = 100.0 * float(np.mean(cloud_or_bad))
        scenes_composited = 1

        # Composición multitemporal automática sobre hasta 3 escenas adicionales (total 4) si persisten nubes/huecos (> 5%)
        if cloud_pct > 5.0 and remaining_feats:
            for extra_feat in remaining_feats[:3]:
                if cloud_pct <= 3.0:
                    break
                sec_data = _load_single_feature(extra_feat)
                if sec_data is None:
                    continue
                clean_2 = ~_compute_bad_mask(sec_data)
                patch_mask = cloud_or_bad & clean_2
                if np.any(patch_mask):
                    for k in ("S2_B2", "S2_B3", "S2_B4", "S2_B5", "S2_B6", "S2_B8", "S2_B8A", "S2_B11", "S2_B12"):
                        if k in primary_data and k in sec_data:
                            primary_data[k] = np.where(patch_mask, sec_data[k], primary_data[k])
                    primary_data["SCL"] = np.where(patch_mask, sec_data["SCL"], primary_data["SCL"])
                    scenes_composited += 1
                    cloud_or_bad = _compute_bad_mask(primary_data)
                    cloud_pct = 100.0 * float(np.mean(cloud_or_bad))

        scl_final = np.nan_to_num(primary_data["SCL"], nan=0.0).round().astype(int)
        cloud_final_mask = np.isin(scl_final, [0, 1, 3, 8, 9, 10, 11])

        # Guardar RGB continuo para vista previa visual, pero aplicar máscara estricta SCL=NaN a las bandas analíticas
        rgb_preview = np.stack([
            np.nan_to_num(primary_data["S2_B4"], nan=0.04),
            np.nan_to_num(primary_data["S2_B3"], nan=0.04),
            np.nan_to_num(primary_data["S2_B2"], nan=0.04),
        ], axis=-1)

        for k in ("S2_B2", "S2_B3", "S2_B4", "S2_B5", "S2_B6", "S2_B8", "S2_B8A", "S2_B11", "S2_B12"):
            if k not in primary_data:
                continue
            arr = primary_data[k].copy()
            arr[cloud_final_mask] = np.nan
            primary_data[k] = arr

        primary_data["RGB_PREVIEW"] = rgb_preview
        meta = {
            "cog_real": True,
            "primary_scene_id": str(primary_feat.get("id", "")),
            "scenes_composited": scenes_composited,
            "target_res_m": round(target_res_m, 1),
            "scl_cloud_masked_pct": round(100.0 * float(np.mean(cloud_final_mask)), 2),
            "scl_water_pct": round(100.0 * float(np.mean(scl_final == 6)), 2),
            "scl_bare_soil_pct": round(100.0 * float(np.mean(scl_final == 5)), 2),
            "scl_vegetation_pct": round(100.0 * float(np.mean(scl_final == 4)), 2),
        }
        return primary_data, meta
    except Exception:
        return None


def _copernicus_dem_tile_url(lat_floor: int, lon_floor: int) -> str:
    ns = f"N{lat_floor:02d}" if lat_floor >= 0 else f"S{abs(lat_floor):02d}"
    ew = f"E{lon_floor:03d}" if lon_floor >= 0 else f"W{abs(lon_floor):03d}"
    tile_id = f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"
    return f"https://copernicus-dem-30m.s3.amazonaws.com/{tile_id}/{tile_id}.tif"


def fetch_copernicus_dem_30m_cog(
    bbox_wgs84: List[float],
    grid_size: int = 88,
) -> Optional[np.ndarray]:
    """
    Obtiene el Modelo Digital de Elevación Oficial Copernicus GLO-30 (30 m, float32)
    directamente desde su repositorio Cloud-Optimized GeoTIFF público vía HTTP Range.
    """
    min_lon, min_lat, max_lon, max_lat = bbox_wgs84
    c_lat = int(math.floor(0.5 * (min_lat + max_lat)))
    c_lon = int(math.floor(0.5 * (min_lon + max_lon)))
    target_res_deg = max(0.00028, min(0.0025, abs(max_lon - min_lon) / max(grid_size, 32)))

    # Si el cuadrante está contenido en una sola celda de 1°x1° (caso estándar para ROIs de 1-25 km)
    if math.floor(min_lat) == math.floor(max_lat) and math.floor(min_lon) == math.floor(max_lon):
        url = _copernicus_dem_tile_url(int(math.floor(min_lat)), int(math.floor(min_lon)))
        try:
            dem = read_cog_Projected_window(
                url=url,
                xmin=min_lon,
                ymin=min_lat,
                xmax=max_lon,
                ymax=max_lat,
                out_size=grid_size,
                target_res_m=target_res_deg,
                is_categorical=False,
                timeout=3.8,
            )
            if dem is not None and np.sum(np.isfinite(dem)) >= (grid_size * grid_size * 0.5):
                med = float(np.nanmedian(dem))
                return np.where(np.isfinite(dem), dem, med)
        except Exception:
            return None
        return None

    # Caso borde en frontera de grado entero: consultar celda central
    try:
        url = _copernicus_dem_tile_url(c_lat, c_lon)
        clip_min_lon = max(min_lon, float(c_lon) + 1e-5)
        clip_max_lon = min(max_lon, float(c_lon + 1) - 1e-5)
        clip_min_lat = max(min_lat, float(c_lat) + 1e-5)
        clip_max_lat = min(max_lat, float(c_lat + 1) - 1e-5)
        dem = read_cog_Projected_window(
            url=url,
            xmin=clip_min_lon,
            ymin=clip_min_lat,
            xmax=clip_max_lon,
            ymax=clip_max_lat,
            out_size=grid_size,
            target_res_m=0.00028,
            is_categorical=False,
            timeout=3.8,
        )
        if dem is not None and np.sum(np.isfinite(dem)) >= (grid_size * grid_size * 0.4):
            med = float(np.nanmedian(dem))
            return np.where(np.isfinite(dem), dem, med)
    except Exception:
        return None
    return None


def _get_pc_sas_token(collection: str, timeout: float = 4.5) -> Optional[str]:
    """Obtiene y cachea por 25 min el token SAS de Microsoft Planetary Computer."""
    now = time.monotonic()
    cached = _SAS_TOKEN_CACHE.get(collection)
    if cached and (now - cached[0]) < 1500.0:
        return cached[1]
    try:
        req = urllib.request.Request(
            f"{PLANETARY_COMPUTER_SAS_URL}/{collection}",
            headers={"User-Agent": "GeoAuV2/2.5"},
        )
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
            tok = json.loads(resp.read().decode("utf-8")).get("token")
            if tok:
                _SAS_TOKEN_CACHE[collection] = (now, str(tok))
                return str(tok)
    except Exception:
        pass
    return None


def _pc_stac_search(collection: str, bbox_wgs84: List[float], limit: int = 2, timeout: float = 4.5) -> List[Dict[str, Any]]:
    payload = json.dumps({
        "collections": [collection],
        "bbox": bbox_wgs84,
        "limit": limit,
    }).encode("utf-8")
    try:
        req = urllib.request.Request(
            PLANETARY_COMPUTER_STAC_URL,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "GeoAuV2/2.5"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
            return json.loads(resp.read().decode("utf-8")).get("features") or []
    except Exception:
        return []


def fetch_jrc_paleochannel_cog(
    bbox_wgs84: List[float],
    grid_size: int = 88,
) -> Optional[Dict[str, Any]]:
    """
    Descarga las capas históricas JRC Global Surface Water (1984–2020, 30 m COG) desde Planetary Computer:
    - `occurrence`: frecuencia histórica de agua superficial (0–100%).
    - `transitions`: migración fluvial 1984–2020 (clases 3, 6, 8, 9, 10 revelan cauces antiguos abandonados).
    - `recurrence`: recurrencia estacional multianual.
    """
    feats = _pc_stac_search("jrc-gsw", bbox_wgs84, limit=1, timeout=4.5)
    tok = _get_pc_sas_token("jrc-gsw", timeout=4.0)
    if not feats or not tok:
        return None

    feat = feats[0]
    assets = feat.get("assets") or {}
    if not all(k in assets for k in ("occurrence", "transitions", "recurrence")):
        return None

    min_lon, min_lat, max_lon, max_lat = bbox_wgs84

    def _load_jrc(key: str) -> Optional[np.ndarray]:
        href = f"{assets[key]['href']}?{tok}"
        try:
            return read_cog_Projected_window(
                url=href,
                xmin=min_lon,
                ymin=min_lat,
                xmax=max_lon,
                ymax=max_lat,
                out_size=grid_size,
                target_res_m=0.00025,
                is_categorical=True,
                timeout=5.2,
            )
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        res_map = dict(zip(("occurrence", "transitions", "recurrence"), pool.map(_load_jrc, ("occurrence", "transitions", "recurrence"))))

    occ = res_map.get("occurrence")
    trn = res_map.get("transitions")
    rec = res_map.get("recurrence")
    if occ is None or trn is None or rec is None:
        return None

    occ_clean = np.where((occ >= 0) & (occ <= 100), occ, 0.0)
    rec_clean = np.where((rec >= 0) & (rec <= 100), rec, 0.0)
    trn_int = np.nan_to_num(trn, nan=0.0).round().astype(int)

    active_river = occ_clean >= 78.0
    lost_river = np.isin(trn_int, [3, 6, 8, 9, 10])
    pointbar_occ = (occ_clean >= 1.0) & (occ_clean < 78.0)

    paleo_raw = np.where(
        active_river,
        0.0,
        np.where(
            lost_river,
            np.maximum(0.88, occ_clean / 85.0),
            np.where(pointbar_occ, 0.45 + 0.50 * (occ_clean / 78.0), np.clip(rec_clean / 100.0, 0.0, 0.40)),
        ),
    )
    paleo_historical_01 = np.clip(paleo_raw, 0.0, 1.0)

    return {
        "occurrence": occ_clean,
        "transitions": trn_int,
        "recurrence": rec_clean,
        "active_river": active_river,
        "lost_river": lost_river,
        "paleo_historical_01": paleo_historical_01,
        "active_river_pct": round(100.0 * float(np.mean(active_river)), 2),
        "paleo_occ_pct": round(100.0 * float(np.mean(pointbar_occ)), 2),
        "lost_river_pct": round(100.0 * float(np.mean(lost_river)), 2),
        "tile_id": str(feat.get("id", "jrc-gsw")),
        "source": "JRC Global Surface Water 1984–2020 (30 m COG)",
    }


def fetch_sentinel1_sar_rtc_cog(
    bbox_wgs84: List[float],
    grid_size: int = 88,
) -> Optional[Dict[str, Any]]:
    """
    Descarga bandas Radar SAR Sentinel-1 RTC (VV y VH, 10 m) desde Planetary Computer COG.
    El radar banda C (5.4 GHz) atraviesa 100% nubes y capta humedad dieléctrica de paleocauces y escarpes bajo dosel.
    """
    feats = _pc_stac_search("sentinel-1-rtc", bbox_wgs84, limit=2, timeout=4.5)
    tok = _get_pc_sas_token("sentinel-1-rtc", timeout=4.0)
    if not feats or not tok:
        return None

    feats_sorted = sorted(feats, key=lambda f: str((f.get("properties") or {}).get("datetime", "")), reverse=True)
    feat = feats_sorted[0]
    props = feat.get("properties") or {}
    assets = feat.get("assets") or {}
    if "vv" not in assets or "vh" not in assets:
        return None

    epsg_raw = props.get("proj:epsg")
    if epsg_raw is None and isinstance(props.get("proj:code"), str) and ":" in props["proj:code"]:
        try:
            epsg_raw = int(props["proj:code"].split(":")[-1])
        except Exception:
            epsg_raw = None
    if epsg_raw is None:
        return None

    min_lon, min_lat, max_lon, max_lat = bbox_wgs84
    roi_width_m = abs(max_lon - min_lon) * 111320.0 * max(math.cos(math.radians(0.5 * (min_lat + max_lat))), 0.1)
    target_res_m = max(20.0, min(50.0, roi_width_m / max(grid_size, 32)))

    tr = Transformer.from_crs("EPSG:4326", f"EPSG:{int(epsg_raw)}", always_xy=True)
    xs, ys = zip(
        tr.transform(min_lon, min_lat),
        tr.transform(max_lon, min_lat),
        tr.transform(max_lon, max_lat),
        tr.transform(min_lon, max_lat),
    )
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)

    def _load_sar(pol: str) -> Optional[np.ndarray]:
        href = f"{assets[pol]['href']}?{tok}"
        try:
            return read_cog_Projected_window(
                url=href,
                xmin=xmin,
                ymin=ymin,
                xmax=xmax,
                ymax=ymax,
                out_size=grid_size,
                target_res_m=target_res_m,
                is_categorical=False,
                timeout=5.2,
            )
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        sar_map = dict(zip(("vv", "vh"), pool.map(_load_sar, ("vv", "vh"))))

    vv = sar_map.get("vv")
    vh = sar_map.get("vh")
    if vv is None or vh is None:
        return None

    valid = np.isfinite(vv) & np.isfinite(vh) & (vv > 0) & (vh > 0)
    if float(np.mean(valid)) < 0.25:
        return None

    vv_db = 10.0 * np.log10(np.clip(np.where(valid, vv, 0.05), 1e-4, 10.0))
    vh_db = 10.0 * np.log10(np.clip(np.where(valid, vh, 0.015), 1e-4, 10.0))

    # Contraste polarimétrico (VV - VH) + variación textural en paleocauces húmedos/terrazas bajo bosque
    pol_diff = vv_db - vh_db
    low_backscatter = np.clip((-13.5 - vh_db) / 9.0, 0.0, 1.0)
    local_anom = np.clip(uniform_filter(pol_diff, size=5, mode="nearest") - pol_diff, 0.0, 4.0) / 4.0
    sar_moisture_01 = np.clip(gaussian_filter(0.60 * low_backscatter + 0.40 * local_anom, sigma=0.7), 0.0, 1.0)

    kx = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float64)
    ky = np.array([[-1, -2, -1], [0, 0, 0], [1, 2, 1]], dtype=np.float64)
    grad = np.hypot(convolve(vh_db, kx, mode="nearest"), convolve(vh_db, ky, mode="nearest"))
    p95_g = max(float(np.percentile(grad, 95)), 1e-6)
    sar_lineament_01 = np.clip(gaussian_filter(grad / p95_g, sigma=0.8), 0.0, 1.0)

    return {
        "vv_db": vv_db,
        "vh_db": vh_db,
        "sar_moisture_01": sar_moisture_01,
        "sar_lineament_01": sar_lineament_01,
        "scene_id": str(feat.get("id", "S1_RTC")),
        "date": str(props.get("datetime", ""))[:10],
        "source": "Sentinel-1 SAR RTC 10 m (Polarización Dual VV/VH)",
    }
