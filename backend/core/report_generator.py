"""
Generador de Informe Técnico Geocientífico HTML/PDF Imprimible con Mapas — GeoAuV2
"""
import base64
import html
import io
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int = 12, bold: bool = False) -> ImageFont.ImageFont:
    """Carga fuente portátil compatible con Linux (Vercel) y Windows sin rutas fijas."""
    candidates = (
        ["DejaVuSans-Bold.ttf", "arialbd.ttf", "seguisb.ttf", "LiberationSans-Bold.ttf"]
        if bold
        else ["DejaVuSans.ttf", "arial.ttf", "segoeui.ttf", "LiberationSans-Regular.ttf"]
    )
    for fname in candidates:
        try:
            return ImageFont.truetype(fname, size=size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _decode_data_uri_rgba(uri: Optional[str]) -> Optional[Image.Image]:
    if not uri or not isinstance(uri, str):
        return None
    try:
        b64_part = uri.split(",", 1)[1] if "," in uri else uri
        raw = base64.b64decode(b64_part)
        return Image.open(io.BytesIO(raw)).convert("RGBA")
    except Exception:
        return None


def _lonlat_to_px(lon: float, lat: float, bbox: List[float], size_px: int) -> Tuple[int, int]:
    minx, miny, maxx, maxy = bbox
    dx = (maxx - minx) if abs(maxx - minx) > 1e-9 else 1e-6
    dy = (maxy - miny) if abs(maxy - miny) > 1e-9 else 1e-6
    px = int(round(((lon - minx) / dx) * (size_px - 1)))
    py = int(round(((maxy - lat) / dy) * (size_px - 1)))
    return px, py


def _draw_geojson_geometries(
    draw: ImageDraw.ImageDraw,
    geojson_obj: Optional[Dict[str, Any]],
    bbox: List[float],
    size_px: int,
    outline_rgba: Tuple[int, int, int, int],
    width: int = 2,
    fill_rgba: Optional[Tuple[int, int, int, int]] = None,
) -> None:
    """Dibuja Polygon, MultiPolygon, LineString y MultiLineString GeoJSON sobre PIL ImageDraw."""
    if not geojson_obj:
        return

    features: List[Dict[str, Any]] = []
    gtype = geojson_obj.get("type")
    if gtype == "FeatureCollection":
        features = geojson_obj.get("features") or []
    elif gtype == "Feature":
        features = [geojson_obj]
    elif gtype in ("Polygon", "MultiPolygon", "LineString", "MultiLineString"):
        features = [{"geometry": geojson_obj}]

    def _draw_ring(ring: List[Any], closed: bool) -> None:
        pts = [
            _lonlat_to_px(float(c[0]), float(c[1]), bbox, size_px)
            for c in ring
            if isinstance(c, (list, tuple)) and len(c) >= 2
        ]
        if len(pts) < 2:
            return
        if closed and len(pts) >= 3:
            if fill_rgba is not None:
                draw.polygon(pts, fill=fill_rgba)
            closed_pts = pts + [pts[0]]
            draw.line(closed_pts, fill=outline_rgba, width=width)
        else:
            draw.line(pts, fill=outline_rgba, width=width)

    for feat in features[:160]:
        geom = (feat or {}).get("geometry") or {}
        gt = geom.get("type")
        coords = geom.get("coordinates") or []
        if gt == "Polygon" and coords:
            _draw_ring(coords[0], closed=True)
        elif gt == "MultiPolygon":
            for poly in coords:
                if poly:
                    _draw_ring(poly[0], closed=True)
        elif gt == "LineString":
            _draw_ring(coords, closed=False)
        elif gt == "MultiLineString":
            for line in coords:
                _draw_ring(line, closed=False)


def _build_map_panel_jpeg_b64(
    analysis: Dict[str, Any],
    overlay_key: str,
    badge_title: str,
    size_px: int = 600,
) -> str:
    """Compone imagen satelital real + capa temática + vectores ANM/RUNAP/Fallas + focos en JPEG base64."""
    ro = analysis.get("raster_overlays") or {}
    meta = analysis.get("metadata") or {}
    vec = analysis.get("vector_layers") or {}
    targets = analysis.get("targets") or []

    bbox = meta.get("bbox")
    if not (isinstance(bbox, list) and len(bbox) == 4):
        c_lat = float(meta.get("center_lat", 7.08))
        c_lon = float(meta.get("center_lon", -74.70))
        d = 0.018
        bbox = [c_lon - d, c_lat - d, c_lon + d, c_lat + d]
    bbox = [float(x) for x in bbox]

    base_img = _decode_data_uri_rgba(ro.get("rgb_natural_432")) or _decode_data_uri_rgba(ro.get("rgb_swir_12_8a_4"))
    if base_img is not None:
        canvas = base_img.resize((size_px, size_px), Image.Resampling.BILINEAR)
    else:
        canvas = Image.new("RGBA", (size_px, size_px), (15, 23, 42, 255))

    overlay_img = _decode_data_uri_rgba(ro.get(overlay_key))
    if overlay_img is not None:
        ov = overlay_img.resize((size_px, size_px), Image.Resampling.NEAREST)
        r, g, b, a = ov.split()
        a = a.point(lambda v: int(v * 0.82))
        canvas = Image.alpha_composite(canvas, Image.merge("RGBA", (r, g, b, a)))

    # Capa de vectores y anotaciones cartográficas con transparencia
    v_layer = Image.new("RGBA", (size_px, size_px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(v_layer)

    # 1. Cuadrante o lote personalizado
    if meta.get("is_custom_polygon") and meta.get("roi_geojson"):
        _draw_geojson_geometries(draw, meta.get("roi_geojson"), bbox, size_px, (16, 185, 129, 240), width=3)
    else:
        draw.rectangle([3, 3, size_px - 4, size_px - 4], outline=(253, 224, 71, 210), width=2)

    # 2. Títulos Mineros ANM, RUNAP, Zonas Restringidas y Fallas SGC
    _draw_geojson_geometries(
        draw, vec.get("titulos_vigentes"), bbox, size_px,
        outline_rgba=(192, 132, 252, 230), width=2, fill_rgba=(168, 85, 247, 26),
    )
    _draw_geojson_geometries(
        draw, vec.get("areas_protegidas_runap"), bbox, size_px,
        outline_rgba=(239, 68, 68, 240), width=2, fill_rgba=(239, 68, 68, 42),
    )
    _draw_geojson_geometries(
        draw, vec.get("zonas_restringidas"), bbox, size_px,
        outline_rgba=(249, 115, 22, 235), width=2, fill_rgba=(249, 115, 22, 32),
    )
    _draw_geojson_geometries(draw, vec.get("fallas"), bbox, size_px, outline_rgba=(0, 229, 255, 220), width=2)

    font_sm = _load_font(11, bold=True)
    font_xs = _load_font(10, bold=False)
    font_badge = _load_font(12, bold=True)

    # 3. Focos prioritarios (#1..#12)
    for t in targets[:12]:
        pk_lat = t.get("peak_lat", t.get("lat"))
        pk_lon = t.get("peak_lon", t.get("lon"))
        if pk_lat is None or pk_lon is None:
            continue
        px, py = _lonlat_to_px(float(pk_lon), float(pk_lat), bbox, size_px)
        px = max(16, min(size_px - 16, px))
        py = max(28, min(size_px - 28, py))
        is_p1 = t.get("priority_code") == "P1"
        ring_col = (220, 38, 38, 255) if is_p1 else (234, 88, 12, 255)
        draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(255, 255, 255, 245), outline=ring_col, width=3)
        draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=ring_col)

        tag = f"#{t.get('rank', '')}"
        lx = min(size_px - 38, px + 9)
        ly = max(24, py - 10)
        tw = max(22, len(tag) * 7 + 8)
        draw.rounded_rectangle([lx, ly, lx + tw, ly + 16], radius=5, fill=(11, 17, 32, 220), outline=(251, 191, 36, 220), width=1)
        draw.text((lx + 4, ly + 2), tag, fill=(254, 240, 138, 255), font=font_xs)

    # 4. Insignia superior izquierda + Rosa de Norte
    pad_x = min(size_px - 60, max(160, len(badge_title) * 7 + 22))
    draw.rounded_rectangle([10, 10, 10 + pad_x, 34], radius=7, fill=(11, 17, 32, 220), outline=(245, 158, 11, 215), width=1)
    draw.text((18, 15), badge_title, fill=(248, 250, 252, 255), font=font_badge)

    draw.rounded_rectangle([size_px - 42, 10, size_px - 10, 34], radius=7, fill=(11, 17, 32, 220), outline=(148, 163, 184, 190), width=1)
    draw.text((size_px - 35, 15), "N ▲", fill=(251, 191, 36, 255), font=font_sm)

    # 5. Barra de escala métrica inferior izquierda + coordenadas centro
    roi_km = float(meta.get("roi_size_km") or 4.0)
    scale_km = 1.0 if roi_km >= 3.0 else (0.5 if roi_km >= 1.5 else 0.25)
    bar_w = max(44, min(180, int(round((scale_km / max(roi_km, 0.25)) * size_px))))
    scale_lbl = f"{int(scale_km)} km" if scale_km >= 1.0 else f"{int(scale_km * 1000)} m"
    draw.rounded_rectangle([10, size_px - 36, 22 + bar_w + 46, size_px - 10], radius=6, fill=(11, 17, 32, 215))
    draw.line([(18, size_px - 22), (18 + bar_w, size_px - 22)], fill=(251, 191, 36, 255), width=3)
    draw.line([(18, size_px - 26), (18, size_px - 18)], fill=(251, 191, 36, 255), width=2)
    draw.line([(18 + bar_w, size_px - 26), (18 + bar_w, size_px - 18)], fill=(251, 191, 36, 255), width=2)
    draw.text((24 + bar_w, size_px - 29), scale_lbl, fill=(248, 250, 252, 255), font=font_xs)

    c_lat = float(meta.get("center_lat", 0.0))
    c_lon = float(meta.get("center_lon", 0.0))
    coord_txt = f"{c_lat:.4f}, {c_lon:.4f}"
    cw = len(coord_txt) * 6 + 16
    draw.rounded_rectangle([size_px - cw - 10, size_px - 34, size_px - 10, size_px - 10], radius=6, fill=(11, 17, 32, 215))
    draw.text((size_px - cw - 2, size_px - 28), coord_txt, fill=(226, 232, 240, 255), font=font_xs)

    merged = Image.alpha_composite(canvas, v_layer).convert("RGB")
    buf = io.BytesIO()
    merged.save(buf, format="JPEG", quality=85, subsampling=0, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def build_standalone_html_report(analysis: Dict[str, Any]) -> str:
    """Genera un informe técnico ejecutivo y de campo listo para imprimir o exportar a PDF con mapas."""
    meta = analysis.get("metadata", {})
    prosp = analysis.get("prospectivity_summary", {})
    val = analysis.get("validation", {})
    diag = analysis.get("diagnostics", {})
    sgc = analysis.get("sgc_metrics", {})
    legal = analysis.get("legal_status", {})
    targets = analysis.get("targets", [])
    plan = analysis.get("geoai_plan", {})
    ml_info = analysis.get("ml_summary", {})
    audit = analysis.get("methodology_audit", {})
    comp = prosp.get("component_scores", {})
    sub = prosp.get("subsurface_summary") or {}
    verdict = prosp.get("gold_verdict") or {}
    tiers = prosp.get("color_scale_tiers") or []

    map_plasma_uri = _build_map_panel_jpeg_b64(
        analysis, "paleo_subsurface", "5 Sensores: Paleocanales y Subsuelo (Plasma)"
    )
    map_surface_uri = _build_map_panel_jpeg_b64(
        analysis, "gold_hotspots", "Superficie Optica (Escala 5 Colores)"
    )

    roi_name = html.escape(str(meta.get("roi_name", "Cuadrante Evaluado")))
    roi_area_ha = meta.get("roi_area_ha") or round((float(meta.get("roi_size_km") or 4.0) ** 2) * 100.0, 1)

    # Colores del veredicto ejecutivo
    lv = verdict.get("level_code", "")
    if lv in ("MUY_ALTA", "ALTA"):
        v_bg, v_bdr, v_ink = "#ecfdf5", "#10b981", "#065f46"
    elif lv == "MODERADA":
        v_bg, v_bdr, v_ink = "#fffbeb", "#f59e0b", "#92400e"
    else:
        v_bg, v_bdr, v_ink = "#f1f5f9", "#64748b", "#334155"

    v_headline = html.escape(str(verdict.get("headline") or prosp.get("classification_label") or "Estudio Completado"))
    v_explain = html.escape(str(verdict.get("plain_explanation") or plan.get("executive_narrative") or ""))

    # Tabla de Escala de 5 Colores
    rows_tiers = ""
    for tr in tiers:
        hex_c = html.escape(str(tr.get("color_hex", "#64748b")))
        rows_tiers += (
            f"<tr>"
            f"<td><span class='swatch' style='background:{hex_c};'></span> <strong>{html.escape(str(tr.get('short_label', tr.get('label', ''))))}</strong></td>"
            f"<td><strong>{html.escape(str(tr.get('range_label', '')))}</strong></td>"
            f"<td>{tr.get('area_ha', 0)} ha</td>"
            f"<td>{tr.get('pct_of_roi', 0)}%</td>"
            f"<td>{html.escape(str(tr.get('meaning', '')))}</td>"
            f"</tr>"
        )

    # Barras de 4 pilares
    pillars = [
        ("Espectral (Arcillas, Óxidos, Sílice)", float(comp.get("spectral", 0)), "#f59e0b"),
        ("Control Estructural y Relieve DEM", float(comp.get("structural", 0)), "#0ea5e9"),
        ("Geología y Metalogenia SGC", float(comp.get("geological_sgc", 0)), "#10b981"),
        ("Respuesta Geofísica / Radar", float(comp.get("geophysical", 0)), "#8b5cf6"),
    ]
    pillars_html = ""
    for p_lbl, p_val, p_col in pillars:
        w_pct = max(0.0, min(100.0, p_val))
        pillars_html += (
            f"<div class='pillar-row'>"
            f"<div class='pillar-meta'><span>{html.escape(p_lbl)}</span><strong>{p_val:.1f}%</strong></div>"
            f"<div class='pillar-track'><div class='pillar-fill' style='width:{w_pct:.1f}%;background:{p_col};'></div></div>"
            f"</div>"
        )

    rows_sources = ""
    for src in audit.get("sources_active", []):
        rows_sources += (
            f"<tr>"
            f"<td><strong>{html.escape(str(src.get('category', '')))}</strong></td>"
            f"<td>{html.escape(str(src.get('name', '')))}</td>"
            f"<td><strong>{html.escape(str(src.get('badge', '')))}</strong></td>"
            f"<td>{html.escape(str(src.get('detail', '')))}</td>"
            f"</tr>"
        )
    surf = audit.get("surface_breakdown", diag.get("mask_stats", {}))
    scope_info = audit.get("prefeasibility_scope", {})

    rows_targets = ""
    for t in targets[:18]:
        pk_lat = float(t.get("peak_lat", t["lat"]))
        pk_lon = float(t.get("peak_lon", t["lon"]))
        leg_st = str(t.get("legal_state", "Área Libre"))
        is_free = bool(t.get("is_free_area", True))
        leg_col = "#065f46" if is_free else "#1e40af"
        leg_bg = "#d1fae5" if is_free else "#dbeafe"
        in_runap = bool(t.get("in_protected_area", False))
        env_badge = (
            "<span class='pill-err'>⛔ En RUNAP</span>"
            if in_runap
            else "<span class='pill-ok'>✅ Libre RUNAP</span>"
        )
        gmaps_url = f"https://www.google.com/maps?q={pk_lat},{pk_lon}"
        rows_targets += (
            f"<tr>"
            f"<td><strong>{html.escape(str(t.get('id', '#' + str(t.get('rank', '')))))}</strong></td>"
            f"<td><strong>{html.escape(str(t.get('priority_code', '')))}</strong> ({html.escape(str(t.get('priority', '')))})</td>"
            f"<td><a href='{gmaps_url}' target='_blank' style='color:#b45309;text-decoration:none;font-weight:600;'>"
            f"{pk_lat:.6f}, {pk_lon:.6f} ↗</a></td>"
            f"<td>{t.get('area_ha', 0)} ha</td>"
            f"<td><strong>{round(float(t.get('score_max', 0)) * 100, 1)}%</strong> ({float(t.get('score_max', 0)):.3f})</td>"
            f"<td>{html.escape(str(t.get('dominant_alteration', '')))}</td>"
            f"<td><span style='background:{leg_bg};color:{leg_col};padding:2px 7px;border-radius:99px;font-size:10.5px;font-weight:700;'>{html.escape(leg_st)}</span></td>"
            f"<td>{env_badge}</td>"
            f"</tr>"
        )
    if not rows_targets:
        rows_targets = "<tr><td colspan='8'>Sin focos auríferos sobre el umbral configurado (zona estéril o control negativo).</td></tr>"

    rows_clusters = ""
    for c in ml_info.get("clusters", []):
        rows_clusters += (
            f"<tr><td>Dominio {html.escape(str(c.get('cluster_id', '')))}</td>"
            f"<td>{html.escape(str(c.get('geological_zone', '')))}</td>"
            f"<td>{c.get('area_pct', 0)}%</td>"
            f"<td>{html.escape(str(c.get('confidence', 'Media')))}</td></tr>"
        )

    phases_html = ""
    for ph in plan.get("phases", []):
        items = "".join(f"<li>{html.escape(str(act))}</li>" for act in ph.get("actions", []))
        phases_html += f"<div class='phase'><h4>{html.escape(str(ph.get('phase', '')))}</h4><ul>{items}</ul></div>"

    cm = val.get("confusion_matrix", {})
    logs_html = "".join(f"<li>{html.escape(str(lg))}</li>" for lg in diag.get("cascade_logs", []))

    safe_file_slug = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(meta.get("roi_name", "GeoAuV2")))[:48]

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<title>Informe Técnico GeoAuV2 — {roi_name}</title>
<style>
  @page {{ size: letter portrait; margin: 11mm; }}
  * {{ box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
  body {{ font-family: 'Segoe UI', Inter, Roboto, Arial, sans-serif; color: #1c2430; margin: 22px auto; max-width: 980px; line-height: 1.48; background: #fff; }}
  .action-bar {{ position: sticky; top: 8px; z-index: 50; background: #0f172a; color: #f8fafc; padding: 10px 14px; border-radius: 10px; display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 18px; box-shadow: 0 8px 24px rgba(15,23,42,0.22); }}
  .action-bar small {{ color: #cbd5e1; font-size: 12px; }}
  .action-btns {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .btn-print {{ background: #f59e0b; color: #0f172a; border: none; padding: 9px 16px; border-radius: 7px; font-weight: 800; cursor: pointer; font-size: 13px; }}
  .btn-save {{ background: #1e293b; color: #f8fafc; border: 1px solid #475569; padding: 9px 14px; border-radius: 7px; font-weight: 700; cursor: pointer; font-size: 13px; }}
  header {{ border-bottom: 3px solid #f59e0b; padding-bottom: 12px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; }}
  h1 {{ margin: 0; font-size: 21px; color: #0f172a; }}
  h2 {{ font-size: 15px; color: #92400e; border-left: 4px solid #f59e0b; padding-left: 10px; margin-top: 20px; margin-bottom: 8px; }}
  .verdict-banner {{ background: {v_bg}; border: 1.5px solid {v_bdr}; border-left: 6px solid {v_bdr}; border-radius: 10px; padding: 12px 15px; margin-bottom: 14px; }}
  .verdict-title {{ font-size: 16px; font-weight: 800; color: {v_ink}; margin-bottom: 4px; }}
  .verdict-sub {{ font-size: 12.8px; color: #1e293b; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 12px 0 16px; }}
  .kpi {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 12px; }}
  .kpi .lbl {{ font-size: 10.5px; text-transform: uppercase; color: #64748b; letter-spacing: 0.04em; font-weight: 700; }}
  .kpi .val {{ font-size: 18px; font-weight: 800; color: #0f172a; margin-top: 3px; }}
  .kpi .sub {{ font-size: 11px; color: #475569; margin-top: 2px; }}
  .maps-section {{ break-inside: avoid; margin-bottom: 16px; }}
  .maps-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .map-card {{ border: 1px solid #cbd5e1; border-radius: 10px; overflow: hidden; background: #0f172a; }}
  .map-card img {{ display: block; width: 100%; height: auto; }}
  .map-cap {{ background: #f8fafc; color: #334155; padding: 7px 10px; font-size: 11.5px; border-top: 1px solid #cbd5e1; }}
  .plasma-legend {{ margin-top: 8px; padding: 8px 12px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 11px; color: #334155; }}
  .plasma-bar {{ height: 10px; border-radius: 99px; background: linear-gradient(90deg, #0d0887 0%, #7e03a8 30%, #cc4778 58%, #f89540 80%, #f0f921 100%); margin: 5px 0; }}
  .plasma-ticks {{ display: flex; justify-content: space-between; font-weight: 600; color: #475569; }}
  .pillars-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; break-inside: avoid; }}
  .pillar-meta {{ display: flex; justify-content: space-between; font-size: 11.8px; margin-bottom: 3px; }}
  .pillar-track {{ height: 8px; background: #e2e8f0; border-radius: 99px; overflow: hidden; }}
  .pillar-fill {{ height: 100%; border-radius: 99px; }}
  .swatch {{ display: inline-block; width: 11px; height: 11px; border-radius: 3px; vertical-align: middle; margin-right: 4px; border: 1px solid rgba(0,0,0,0.2); }}
  .pill-ok {{ background: #d1fae5; color: #065f46; padding: 2px 7px; border-radius: 99px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }}
  .pill-err {{ background: #fee2e2; color: #991b1b; padding: 2px 7px; border-radius: 99px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 11.8px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; vertical-align: top; }}
  th {{ background: #0f172a; color: #f8fafc; font-weight: 700; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .phase {{ background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 9px 13px; margin-bottom: 8px; break-inside: avoid; }}
  .phase h4 {{ margin: 0 0 5px 0; color: #92400e; font-size: 13px; }}
  .phase ul {{ margin: 0; padding-left: 18px; font-size: 12px; }}
  .card-block {{ break-inside: avoid; }}
  @media print {{
    .no-print {{ display: none !important; }}
    body {{ margin: 0; max-width: none; }}
    h2 {{ break-after: avoid; }}
  }}
</style>
</head>
<body>
<div class="no-print action-bar">
  <small>💡 En el diálogo de impresión elija <strong>«Guardar como PDF»</strong> y active <strong>«Gráficos de fondo»</strong> para conservar mapas y colores.</small>
  <div class="action-btns">
    <button type="button" class="btn-save" onclick="downloadSelfHtml()">⬇ Guardar .HTML</button>
    <button type="button" class="btn-print" onclick="window.print()">🖨️ Imprimir / Guardar PDF</button>
  </div>
</div>

<header>
  <div>
    <h1>GeoAuV2 — Informe Técnico de Prospección Aurífera</h1>
    <div style="font-size:12.5px;color:#475569;">Zona: <strong>{roi_name}</strong> · GPS Centro: <strong>({meta.get('center_lat')}, {meta.get('center_lon')})</strong> · Área: <strong>{roi_area_ha} ha</strong> ({meta.get('roi_size_km')}×{meta.get('roi_size_km')} km)</div>
  </div>
  <div style="text-align:right;font-size:11.5px;color:#64748b;">
    Fecha UTC: {html.escape(str(meta.get('timestamp', '')[:19]))}<br>
    Mosaico Base: <strong>{html.escape(str(diag.get('optical_source', 'Multisensor Sin Nubes')))}</strong>
  </div>
</header>

<div class="verdict-banner">
  <div class="verdict-title">{v_headline}</div>
  <div class="verdict-sub">{v_explain}</div>
</div>

<div class="kpi-grid">
  <div class="kpi">
    <div class="lbl">Índice General de Oro</div>
    <div class="val">{prosp.get('mpi', 0)} / 100</div>
    <div class="sub">Clase {html.escape(str(prosp.get('classification_code', 'Q3')))} · {html.escape(str(prosp.get('confidence', 'Media')))}</div>
  </div>
  <div class="kpi">
    <div class="lbl">Subsuelo / Paleocanales</div>
    <div class="val">{sub.get('subsurface_mpi', '--')} / 100</div>
    <div class="sub">{sub.get('paleochannel_area_ha', 0)} ha · Terraza +{sub.get('hand_mean_m', '--')} m</div>
  </div>
  <div class="kpi">
    <div class="lbl">Focos Prioritarios</div>
    <div class="val">{len(targets)} focos</div>
    <div class="sub">P1: {sum(1 for t in targets if t.get('priority_code')=='P1')} · Área Libre: {prosp.get('free_targets_count', 0)}</div>
  </div>
  <div class="kpi">
    <div class="lbl">Validación Espacial</div>
    <div class="val">κ {val.get('kappa', 0)}</div>
    <div class="sub">OA {round(float(val.get('overall_accuracy', 0))*100, 1)}% · Ganancia {val.get('spatial_gain', 0)}×</div>
  </div>
</div>

<div class="maps-section">
  <h2>1. Cartografía Satelital y Detección Espacial de Oro</h2>
  <div class="maps-grid">
    <div class="map-card">
      <img src="{map_plasma_uri}" alt="Mapa de Paleocanales, Subsuelo y Oro (5 Sensores)" />
      <div class="map-cap"><strong>Vista Subsuelo &amp; Paleocanales (5 Sensores):</strong> Fusión de Sentinel-2, memoria fluvial JRC (1984–2020), Radar SAR Sentinel-1, terrazas HAND y SGC.</div>
    </div>
    <div class="map-card">
      <img src="{map_surface_uri}" alt="Mapa de Superficie Óptica (Escala 5 Colores)" />
      <div class="map-cap"><strong>Vista Superficie Óptica (Escala 5 Colores):</strong> Alteración hidrotermal/aluvial sobre roca y suelo expuesto con focos #1..#{min(12, len(targets))} y capas ANM/RUNAP.</div>
    </div>
  </div>
  <div class="plasma-legend">
    <div><strong>Lectura rápida de mapas:</strong> Púrpura oscuro = fondo estéril · Fucsia/Magenta = cauce o humedad actual · Naranja = terrazas antiguas · <strong>Amarillo-Oro = núcleo prioritario de paleocanal o veta</strong>. Líneas cian = fallas SGC · Contorno violeta = títulos ANM · Contorno rojo = RUNAP · Pines blancos/rojos = focos GPS #1..</div>
    <div class="plasma-bar"></div>
    <div class="plasma-ticks"><span>0% Fondo</span><span>Río JRC</span><span>Terrazas</span><span>Paleocanal</span><span>100% Núcleo Au</span></div>
  </div>
</div>

<h2>2. Balance Geocientífico y Distribución por Escala de Colores</h2>
<div class="pillars-grid">
  {pillars_html}
</div>
<table>
  <thead><tr><th>Categoría de Evidencia</th><th>Rango</th><th>Área</th><th>% Zona</th><th>Significado Operativo</th></tr></thead>
  <tbody>{rows_tiers or "<tr><td colspan='5'>Sin desglose cuantitativo disponible.</td></tr>"}</tbody>
</table>

<h2>3. Blancos y Focos Auríferos Priorizados para Verificación en Campo</h2>
<table>
  <thead><tr><th>ID</th><th>Prioridad</th><th>Coordenada Pico (WGS84)</th><th>Área</th><th>Potencial</th><th>Dominio Mineralógico</th><th>Catastro ANM</th><th>Ambiental RUNAP</th></tr></thead>
  <tbody>{rows_targets}</tbody>
</table>

<div class="card-block">
  <h2>4. Síntesis Ejecutiva y Trazabilidad Científica de Prefactibilidad</h2>
  <p style="font-size:12.5px;">{html.escape(str(plan.get('executive_narrative', '')))}</p>
  <p style="font-size:12px;background:#fefce8;border:1px solid #fde047;padding:8px 12px;border-radius:8px;">
    <strong>Nivel de Evidencia Activo:</strong> {html.escape(str(audit.get('data_authenticity_tier', diag.get('data_authenticity_tier', 'Reflectancia Multisensor'))))} ·
    <strong>Roca/Suelo Observable:</strong> {surf.get('valid_rock_soil_pct', 0)}% ·
    <strong>Bosque Enmascarado:</strong> {surf.get('vegetation_masked_pct', 0)}% ·
    <strong>Nubes SCL:</strong> {surf.get('cloud_nodata_pct', 0)}% ·
    <strong>Filtro Urbano:</strong> {surf.get('urban_masked_pct', 0)}%<br>
    <strong>Subsuelo &amp; Paleocanales (5 Sensores):</strong> {html.escape(str(sub.get('subsurface_verdict_label', 'Evaluado')))} ·
    MPI Subsuelo: <strong>{sub.get('subsurface_mpi', '--')}/100</strong> ·
    Área Paleocanales/Terrazas: <strong>{sub.get('paleochannel_area_ha', 0)} ha</strong>
  </p>
  <table>
    <thead><tr><th>Componente</th><th>Fuente / Motor en Uso</th><th>Estado</th><th>Especificación Técnica</th></tr></thead>
    <tbody>{rows_sources or "<tr><td colspan='4'>Consulte los registros de cascada multisensor abajo.</td></tr>"}</tbody>
  </table>
  <ul style="font-size:11.8px;">{logs_html}</ul>
  <p style="font-size:11.8px;color:#475569;background:#f8fafc;border-left:3px solid #64748b;padding:8px 12px;">
    <strong>Alcance Metodológico de Prefactibilidad:</strong> {html.escape(str(scope_info.get('disclaimer', 'Los sensores satelitales identifican ensamblajes de alteración hidrotermal, óxidos de hierro, controles morfoestructurales, paleocanales y terrazas aluviales. La confirmación de leyes económicas (Au g/t) y profundidad exacta requiere muestreo geoquímico de roca/canal, ensayo al fuego y perforación o apiques en terreno.')))}
  </p>
</div>

<div class="card-block">
  <h2>5. Contexto Geológico Oficial (SGC), Catastro Minero (ANM) y Restricción Ambiental (RUNAP)</h2>
  <p style="font-size:12.3px;">
    <strong>Servicio Geológico Colombiano (SGC):</strong> {sgc.get('fault_count', 0)} fallas cartografiadas (más cercana a {sgc.get('nearest_fault_km', 'N/A')} km),
    {sgc.get('deposit_count', 0)} ocurrencias/yacimientos ({html.escape(str(sgc.get('nearest_deposit_name') or 'Sin registro puntual en SGC'))}),
    Litología SGC: <strong>{html.escape(str(sgc.get('dominant_lithology', 'N/A')))}</strong> ({html.escape(str(sgc.get('lithology_class', 'Moderada')))}),
    Tipología: {html.escape(str(sgc.get('deposit_type_detected', 'N/A')))}.<br>
    <strong>Agencia Nacional de Minería (ANM):</strong> {html.escape(str(legal.get('status_summary', 'Consulta regional completada')))}.<br>
    <strong>Restricciones Ambientales (RUNAP):</strong> {html.escape(str(legal.get('environmental_alert', 'Sin superposición detectada')))}.
  </p>
</div>

<div class="card-block">
  <h2>6. Dominios IA ({html.escape(str(ml_info.get('method', 'K-Means++')))}), Validación UTM y Plan de Campo</h2>
  <table>
    <thead><tr><th>ID</th><th>Dominio Mineralógico / Cobertura</th><th>Área (%)</th><th>Confianza</th></tr></thead>
    <tbody>{rows_clusters}</tbody>
  </table>
  <p style="font-size:12px;">
    <strong>Validación UTM EPSG:{val.get('utm_epsg')} (Buffer {val.get('buffer_m')} m):</strong>
    {html.escape(str(val.get('kappa_interpretation', '')))} ·
    TP={cm.get('tp', 0)}, FP={cm.get('fp', 0)}, FN={cm.get('fn', 0)}, TN={cm.get('tn', 0)} ·
    F1-Score: {val.get('f1_score', 0)}
  </p>
  {phases_html}
</div>

<script>
function downloadSelfHtml() {{
  const blob = new Blob([document.documentElement.outerHTML], {{ type: 'text/html;charset=utf-8' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'Informe_GeoAuV2_{safe_file_slug}.html';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}}
window.addEventListener('load', () => {{
  if (window.__GEOAU_AUTOPRINT__) {{
    setTimeout(() => window.print(), 280);
  }}
}});
</script>
</body>
</html>"""
