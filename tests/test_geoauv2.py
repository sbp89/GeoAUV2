"""
Suite de Pruebas Científicas, Visuales, Prefactibilidad e Integración End-to-End — GeoAuV2 v2.3
"""
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
import numpy as np

from backend.core.gee_exporter import generate_gee_javascript
from backend.core.indices import (
    build_environmental_mask,
    compute_all_indices,
    render_alluvial_placer_png_b64,
    render_gold_classic_glow_png_b64,
    render_gold_hotspots_png_b64,
    sdiv,
)
from backend.core.ml_engine import (
    apply_majority_filter_2d,
    apply_sieve_filter_2d,
    cosine_similarity_spectral,
    kmeans_classify_stack,
    supervised_classify_spectral,
)
from backend.core.multisensor_scene import build_multisensor_cube
from backend.core.normalize import normalize_array
from backend.core.prospectivity import compute_integrated_prospectivity
from backend.core.structural import (
    analyze_magnetometry_survey,
    compute_slope_and_lineaments,
    generate_demo_magnetometry_points,
)
from backend.core.targets_validation import (
    extract_prioritized_targets,
    validate_targets_statistically,
)
from backend.main import _build_field_samples_proximity, app
from backend.services.sgc_service import SGCService
from backend.utils.geo_utils import point_to_bbox


class TestGeoAuV2CoreAndAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_safe_division_sdiv_preserves_nan(self) -> None:
        num = np.array([[2.0, 4.0], [1.0, np.nan]])
        den = np.array([[1.0, 0.0], [1e-9, 2.0]])
        out = sdiv(num, den)
        self.assertAlmostEqual(float(out[0, 0]), 2.0)
        self.assertTrue(np.isnan(out[0, 1]))
        self.assertTrue(np.isnan(out[1, 0]))
        self.assertTrue(np.isnan(out[1, 1]))

    def test_normalization_and_28_multisensor_plus_alluvial_indices(self) -> None:
        bbox = [-74.718, 7.060, -74.680, 7.098]
        cube, diag = build_multisensor_cube(bbox=bbox, sensor_mode="multisensor", start_date="2005-01-01", grid_size=48)
        self.assertTrue(diag["aster_swir_available"])
        idx = compute_all_indices(cube, sensor_mode="multisensor", aster_swir_available=True)
        expected_aster = {
            "alunita", "aaa_rbd5", "caolinita", "sericita", "ohi",
            "mgoh_co3", "clorita", "calcita", "fe3", "fe2",
            "gossan", "cuarzo", "silice", "carbonatos", "mafico",
        }
        self.assertTrue(expected_aster.issubset(set(idx.keys())))
        self.assertIn("s2_arcilla_cai", idx)
        self.assertIn("s2_aluvial_turbidez", idx)
        self.assertIn("l8_arcilla", idx)

        arr = idx["alunita"].copy()
        arr[0, 0] = np.nan
        norm, stats = normalize_array(arr, method="p2_p98")
        self.assertTrue(np.isnan(norm[0, 0]))
        finite_vals = norm[np.isfinite(norm)]
        self.assertGreaterEqual(float(np.min(finite_vals)), 0.0)
        self.assertLessEqual(float(np.max(finite_vals)), 1.0)
        self.assertEqual(len(stats["histogram"]["counts"]), 24)

    def test_ml_kmeans_rf_svm_filters_and_spectral_similarity(self) -> None:
        bbox = [-65.770, -19.638, -65.730, -19.598]
        cube, _ = build_multisensor_cube(
            bbox=bbox,
            sensor_mode="multisensor",
            start_date="2004-01-01",
            known_occurrences=[{"name": "Domo Central", "lat": -19.6185, "lon": -65.7497}],
            grid_size=40,
        )
        raw_idx = compute_all_indices(cube, sensor_mode="multisensor", aster_swir_available=True)
        norm_idx = {k: normalize_array(v)[0] for k, v in raw_idx.items()}
        stack_keys = ["alunita", "sericita", "gossan", "fe3", "s2_arcilla_cai"]

        lbl_km, km_meta = kmeans_classify_stack(norm_idx, stack_keys, n_clusters=5)
        self.assertEqual(lbl_km.shape, (40, 40))
        self.assertEqual(len(km_meta["clusters"]), 5)

        lbl_rf, rf_meta = supervised_classify_spectral(norm_idx, cube, bbox, stack_keys, classifier="random_forest")
        self.assertEqual(lbl_rf.shape, (40, 40))
        self.assertGreater(rf_meta["accuracy_metrics"]["overall_accuracy"], 0.55)

        lbl_svm, svm_meta = supervised_classify_spectral(norm_idx, cube, bbox, stack_keys, classifier="svm")
        self.assertEqual(lbl_svm.shape, (40, 40))
        self.assertGreater(svm_meta["accuracy_metrics"]["overall_accuracy"], 0.55)

        noisy = np.ones((10, 10), dtype=np.int32) * 2
        noisy[5, 5] = 4
        cleaned_maj = apply_majority_filter_2d(noisy, window_size=3)
        cleaned_sieve = apply_sieve_filter_2d(noisy, min_pixels=4)
        self.assertEqual(int(cleaned_maj[5, 5]), 2)
        self.assertEqual(int(cleaned_sieve[5, 5]), 2)

        sim_map, sim_meta = cosine_similarity_spectral(
            norm_idx, bbox, stack_keys, anchors=[{"lat": -19.6185, "lon": -65.7497}]
        )
        self.assertEqual(sim_map.shape, (40, 40))
        self.assertIn("loo_coherence", sim_meta)

    def test_magnetometry_hydrothermal_voids_and_structural_dem(self) -> None:
        pts = generate_demo_magnetometry_points(7.0792, -74.6988)
        res = analyze_magnetometry_survey(pts)
        self.assertEqual(res["points_count"], 64)
        self.assertGreater(res["void_zones_count"], 0)
        self.assertLess(res["min_b_ut"], res["regional_baseline_ut"] - 1.5)
        self.assertEqual(len(res["grid_3d"]["b_total_ut"]), 28)

        yy, xx = np.mgrid[0:32, 0:32]
        dem = 1200.0 + 15.0 * xx + 8.0 * np.sin(yy)
        slope, lin, st = compute_slope_and_lineaments(dem, [-74.72, 7.06, -74.68, 7.10])
        self.assertEqual(slope.shape, (32, 32))
        self.assertEqual(lin.shape, (32, 32))
        self.assertGreater(st["slope_mean_deg"], 0.1)

    def test_targets_peak_coords_anm_intersection_and_utm_validation(self) -> None:
        bbox = [-74.72, 7.06, -74.68, 7.10]
        yy, xx = np.mgrid[0:50, 0:50] / 50.0
        prosp = np.exp(-(((xx - 0.5) ** 2 + (yy - 0.5) ** 2) / 0.02))

        # 1. Sin títulos ANM -> Área Libre Solicitable
        targets_free, fc, csv_txt = extract_prioritized_targets(prosp, bbox, threshold=0.68, min_area_ha=1.0)
        self.assertGreaterEqual(len(targets_free), 1)
        self.assertEqual(targets_free[0]["priority_code"], "P1")
        self.assertEqual(targets_free[0]["id"], "AU-01")
        self.assertIn("peak_lat", targets_free[0])
        self.assertIn("peak_lon", targets_free[0])
        self.assertTrue(targets_free[0]["is_free_area"])
        self.assertIn("Libre", targets_free[0]["legal_state"])
        self.assertIn("Prioridad 1", csv_txt)

        # 2. Con polígono ANM superpuesto -> Titulada ANM
        mock_anm = {
            "titulos_vigentes": {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "properties": {"EXPEDIENTE": "HJJ-08001"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [-74.71, 7.07],
                            [-74.69, 7.07],
                            [-74.69, 7.09],
                            [-74.71, 7.09],
                            [-74.71, 7.07],
                        ]],
                    },
                }],
            },
            "solicitudes_vigentes": {"type": "FeatureCollection", "features": []},
        }
        targets_titled, _, _ = extract_prioritized_targets(
            prosp, bbox, threshold=0.68, min_area_ha=1.0, anm_vectors=mock_anm
        )
        self.assertFalse(targets_titled[0]["is_free_area"])
        self.assertIn("Titulada ANM", targets_titled[0]["legal_state"])

        val = validate_targets_statistically(
            targets=targets_free,
            prospectivity_01=prosp,
            bbox=bbox,
            known_occurrences=[{"name": "Mina Centro", "lat": 7.08, "lon": -74.70}],
            buffer_m=250.0,
        )
        self.assertEqual(val["confusion_matrix"]["tp"], 1)
        self.assertEqual(val["control_points"][0]["distance_to_target_m"], 0.0)
        self.assertGreater(val["spatial_gain"], 1.5)

    def test_gold_hotspot_and_alluvial_renderers(self) -> None:
        yy, xx = np.mgrid[0:48, 0:48] / 48.0
        prosp = np.exp(-(((xx - 0.55) ** 2 + (yy - 0.45) ** 2) / 0.03))
        b64_hot = render_gold_hotspots_png_b64(prosp, cutoff=0.36)
        b64_cls = render_gold_classic_glow_png_b64(prosp)
        b64_alv = render_alluvial_placer_png_b64(prosp, prosp * 0.5)
        self.assertTrue(b64_hot.startswith("data:image/png;base64,"))
        self.assertTrue(b64_cls.startswith("data:image/png;base64,"))
        self.assertTrue(b64_alv.startswith("data:image/png;base64,"))

    def test_open_ocean_rejection_and_alluvial_district(self) -> None:
        # Océano Pacífico abierto debe ser rechazado como estéril (Q4, MPI <= 5)
        r_ocean = self.client.post("/api/analyze", json={
            "lat": 4.5000,
            "lon": -79.5000,
            "roi_size_km": 4.0,
            "save_to_cloud": False,
        })
        self.assertEqual(r_ocean.status_code, 200)
        d_ocean = r_ocean.json()
        self.assertTrue(d_ocean["diagnostics"]["is_open_ocean"])
        self.assertLessEqual(d_ocean["prospectivity_summary"]["mpi"], 5.0)
        self.assertEqual(d_ocean["prospectivity_summary"]["classification_code"], "Q4")
        self.assertFalse(d_ocean["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertEqual(d_ocean["prospectivity_summary"]["gold_verdict"]["level_code"], "SIN_EVIDENCIA")

        # Distrito aluvial Bajo Cauca debe activar capa aluvial, prospectividad alta y veredicto positivo
        r_alv = self.client.post("/api/analyze", json={
            "preset_id": "bajo_cauca",
            "lat": 7.5920,
            "lon": -74.8120,
            "deposit_model": "aluvial_placer",
            "roi_size_km": 5.0,
            "save_to_cloud": False,
        })
        self.assertEqual(r_alv.status_code, 200)
        d_alv = r_alv.json()
        self.assertIn("alluvial_placer", d_alv["raster_overlays"])
        self.assertIn("gold_hotspots", d_alv["raster_overlays"])
        self.assertGreater(d_alv["prospectivity_summary"]["mpi"], 45.0)
        self.assertTrue(d_alv["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])

    def test_api_endpoints_and_cascade_vs_negative_control(self) -> None:
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["system"], "GeoAuV2")
        self.assertEqual(r_health.json()["version"], "2.5.0")

        r_cat = self.client.get("/api/catalog")
        self.assertEqual(r_cat.status_code, 200)
        self.assertGreaterEqual(len(r_cat.json()["presets"]), 12)

        r_seg = self.client.post("/api/analyze", json={
            "preset_id": "segovia",
            "lat": 7.0792,
            "lon": -74.6988,
            "roi_size_km": 4.0,
            "ml_method": "random_forest",
            "save_to_cloud": False,
        })
        self.assertEqual(r_seg.status_code, 200)
        d_seg = r_seg.json()
        self.assertIn("elevation_m", d_seg["pixel_inspector"])
        self.assertIn("spectral_similarity", d_seg["ml_summary"])

        r_neg = self.client.post("/api/analyze", json={
            "preset_id": "bogota_control",
            "lat": 4.7500,
            "lon": -74.1200,
            "roi_size_km": 4.0,
            "save_to_cloud": False,
        })
        self.assertEqual(r_neg.status_code, 200)
        d_neg = r_neg.json()
        self.assertGreater(d_seg["prospectivity_summary"]["mpi"], d_neg["prospectivity_summary"]["mpi"] + 20.0)
        self.assertTrue(d_seg["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertFalse(d_neg["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertEqual(d_neg["prospectivity_summary"]["gold_verdict"]["level_code"], "SIN_EVIDENCIA")

        tiers = d_seg["prospectivity_summary"]["color_scale_tiers"]
        self.assertEqual(len(tiers), 5)
        total_pct = sum(float(t["pct_of_roi"]) for t in tiers)
        self.assertAlmostEqual(total_pct, 100.0, delta=0.5)
        total_ha = sum(float(t["area_ha"]) for t in tiers)
        self.assertAlmostEqual(total_ha, 1600.0, delta=5.0)

        r_casc = self.client.post("/api/analyze", json={
            "lat": -17.3620,
            "lon": -67.4520,
            "sensor_mode": "multisensor",
            "start_date": "2024-06-01",
            "end_date": "2026-10-01",
            "save_to_cloud": False,
        })
        self.assertEqual(r_casc.status_code, 200)
        self.assertFalse(r_casc.json()["diagnostics"]["aster_swir_available"])
        self.assertGreaterEqual(r_casc.json()["diagnostics"]["cascade_level"], 2)

        for tpl in ("sentinel2_descarga", "multisensor_6modulos", "supervisado_rf_svm"):
            g = generate_gee_javascript(tpl, "Segovia_Test", [-74.72, 7.06, -74.68, 7.10])
            self.assertIn("ee.ImageCollection", g["code"])

        r_mag = self.client.post("/api/magnetometry/analyze", json={"use_demo_dataset": True, "save_to_cloud": False})
        self.assertEqual(r_mag.status_code, 200)
        self.assertEqual(r_mag.json()["points_count"], 64)

        r_fav = self.client.get("/favicon.svg")
        self.assertEqual(r_fav.status_code, 200)
        self.assertIn("<svg", r_fav.text)

        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertIn("GeoAuV2", r_root.text)
        self.assertIn("simple-mode", r_root.text)
        self.assertIn("btnToggleSimpleMode", r_root.text)
        self.assertIn("verdictHeadline", r_root.text)
        self.assertIn("colorScaleRowsWrap", r_root.text)
        self.assertIn("methodologyModal", r_root.text)
        self.assertIn("mobileBottomNav", r_root.text)
        self.assertIn("authLoginOverlay", r_root.text)
        self.assertIn("usersModal", r_root.text)
        self.assertIn("btnMeasureDist", r_root.text)
        self.assertIn("measureReadoutCard", r_root.text)
        for clean_id in (
            "simpleSidebar",
            "cleanMapBar",
            "simpleLayersPopover",
            "simpleHoverBar",
            "chkGreenfield",
            "verdictEnvAlert",
        ):
            self.assertIn(clean_id, r_root.text)

    def test_v24_lithology_custom_polygon_greenfield_samples_and_runap(self) -> None:
        # 1. Fertilidad litológica real SGC: arcillas lacustres vs. intrusivo granodiorítico
        score_lac, cls_lac = SGCService.classify_lithology_fertility(
            "Q1-l", "Arcillas, turbas y arenas lacustres de sabana", "orogenico_vetas"
        )
        score_int, cls_int = SGCService.classify_lithology_fertility(
            "J-Pi", "Batolito granodiorítico y cuarzodiorita metamorfoseada con filones", "orogenico_vetas"
        )
        self.assertLessEqual(score_lac, 0.25)
        self.assertTrue("Estéril" in cls_lac or "Desfavorable" in cls_lac)
        self.assertGreaterEqual(score_int, 0.70)
        self.assertIn("Favorable", cls_int)

        # 2. Cruce ambiental RUNAP marca blancos como ambientalmente restringidos
        bbox = [-74.72, 7.06, -74.68, 7.10]
        yy, xx = np.mgrid[0:50, 0:50] / 50.0
        prosp = np.exp(-(((xx - 0.5) ** 2 + (yy - 0.5) ** 2) / 0.02))
        mock_runap = {
            "titulos_vigentes": {"type": "FeatureCollection", "features": []},
            "solicitudes_vigentes": {"type": "FeatureCollection", "features": []},
            "areas_protegidas_runap": {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "properties": {"ap_nombre": "Parque Nacional Prueba", "ap_categoria": "PNN"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [-74.71, 7.07], [-74.69, 7.07], [-74.69, 7.09], [-74.71, 7.09], [-74.71, 7.07]
                        ]],
                    },
                }],
            },
        }
        t_runap, _, _ = extract_prioritized_targets(prosp, bbox, threshold=0.68, min_area_ha=1.0, anm_vectors=mock_runap)
        self.assertGreaterEqual(len(t_runap), 1)
        self.assertTrue(t_runap[0]["is_env_restricted"])
        self.assertFalse(t_runap[0]["is_free_area"])
        self.assertIn("RUNAP", t_runap[0]["legal_state"])

        # 3. Evaluación por polígono personalizado de lote en Segovia
        poly_feat = {
            "type": "Feature",
            "properties": {"name": "Lote Prueba"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [-74.708, 7.070],
                    [-74.688, 7.070],
                    [-74.688, 7.088],
                    [-74.708, 7.088],
                    [-74.708, 7.070],
                ]],
            },
        }
        r_poly = self.client.post("/api/analyze", json={
            "lat": 7.079,
            "lon": -74.698,
            "polygon_geojson": poly_feat,
            "save_to_cloud": False,
        })
        self.assertEqual(r_poly.status_code, 200)
        d_poly = r_poly.json()
        self.assertTrue(d_poly["metadata"]["is_custom_polygon"])
        self.assertGreater(d_poly["metadata"]["roi_area_ha"], 300.0)
        self.assertIn("subcanopy_corridors", d_poly["raster_overlays"])
        pb = d_poly["metadata"]["bbox"]
        for t in d_poly["targets"]:
            self.assertTrue(pb[0] <= t["lon"] <= pb[2])
            self.assertTrue(pb[1] <= t["lat"] <= pb[3])

        # 4. Modo Exploración Virgen (greenfield_mode) + muestras reales de campo
        r_gf = self.client.post("/api/analyze", json={
            "lat": 7.0792,
            "lon": -74.6988,
            "roi_size_km": 4.0,
            "greenfield_mode": True,
            "field_samples": [{"lat": 7.0792, "lon": -74.6988, "grade_gt": 4.2, "label": "M1"}],
            "save_to_cloud": False,
        })
        self.assertEqual(r_gf.status_code, 200)
        d_gf = r_gf.json()
        self.assertTrue(d_gf["metadata"]["greenfield_mode"])
        self.assertEqual(d_gf["metadata"]["field_samples_count"], 1)

    def test_v241_radiometry_fix_auto_dual_riocauca_and_field_samples(self) -> None:
        # 1. Coordenada real del usuario en Río Cauca (7.4115, -75.3007) en 1x1 km y 4x4 km con auto_dual
        for sz in (1.0, 4.0):
            r_rc = self.client.post("/api/analyze", json={
                "lat": 7.4115,
                "lon": -75.3007,
                "roi_size_km": sz,
                "deposit_model": "auto_dual",
                "ndvi_threshold": 0.50,
                "save_to_cloud": False,
            })
            self.assertEqual(r_rc.status_code, 200)
            d_rc = r_rc.json()
            ms = d_rc["diagnostics"]["mask_stats"]
            self.assertLess(ms["cloud_nodata_pct"], 25.0)
            self.assertGreaterEqual(ms["valid_rock_soil_pct"], 6.0)
            ps = d_rc["prospectivity_summary"]
            self.assertTrue(ps["gold_verdict"]["has_gold_evidence"])
            ev_pct = sum(
                float(t["pct_of_roi"]) for t in ps["color_scale_tiers"] if t["tier_id"] != "sin_evidencia"
            )
            self.assertTrue(len(d_rc["targets"]) >= 1 or ev_pct > 3.0)

        # 2. Bogotá en modo auto_dual debe seguir clasificando SIN_EVIDENCIA por litología lacustre Q1-l
        r_bog_dual = self.client.post("/api/analyze", json={
            "preset_id": "bogota_control",
            "lat": 4.7500,
            "lon": -74.1200,
            "roi_size_km": 4.0,
            "deposit_model": "auto_dual",
            "save_to_cloud": False,
        })
        self.assertEqual(r_bog_dual.status_code, 200)
        d_bog_dual = r_bog_dual.json()
        self.assertFalse(d_bog_dual["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertEqual(d_bog_dual["prospectivity_summary"]["gold_verdict"]["level_code"], "SIN_EVIDENCIA")

        # 3. _build_field_samples_proximity con dicts y objetos Pydantic
        bbox_seg = point_to_bbox(7.0792, -74.6988, 4.0)
        prox, occs = _build_field_samples_proximity(
            [{"lat": 7.0792, "lon": -74.6988, "grade_gt": 5.0, "label": "M_Dict"}],
            bbox_seg,
            88,
        )
        self.assertIsNotNone(prox)
        self.assertGreaterEqual(float(np.max(prox)), 0.90)
        self.assertEqual(len(occs), 1)

        # 4. Litología N2-Sc real de El Bagre (conglomerados y turbas) no debe falsamente marcarse estéril, y Q1-l lacustre sí
        s_n2sc, lbl_n2sc = SGCService.classify_lithology_fertility(
            "N2-Sc",
            "Conglomerados, y arenitas líticas conglomeráticas intercaladas con arcillolitas, limolitas y turbas.",
            "auto_dual",
        )
        self.assertGreaterEqual(s_n2sc, 0.85)
        self.assertNotIn("Estéril", lbl_n2sc)

        s_q1l, lbl_q1l = SGCService.classify_lithology_fertility(
            "Q1-l",
            "Arcillas, turbas, y arcillas arenosas con niveles delgados de gravas",
            "aluvial_placer",
        )
        self.assertLessEqual(s_q1l, 0.20)
        self.assertIn("Lacustre", lbl_q1l)

        # 5. El Bagre (7.9368, -74.8323, 2x2 km) en modo auto_dual debe detectar focos y potencial >= 65
        r_eb = self.client.post("/api/analyze", json={
            "lat": 7.9368,
            "lon": -74.8323,
            "roi_size_km": 2.0,
            "deposit_model": "auto_dual",
            "ndvi_threshold": 0.50,
            "save_to_cloud": False,
        })
        self.assertEqual(r_eb.status_code, 200)
        d_eb = r_eb.json()
        self.assertLess(d_eb["diagnostics"]["mask_stats"]["cloud_nodata_pct"], 20.0)
        self.assertGreaterEqual(d_eb["prospectivity_summary"]["mpi"], 65.0)
        self.assertTrue(d_eb["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertGreaterEqual(len(d_eb["targets"]), 1)
        self.assertGreaterEqual(d_eb["sgc_metrics"]["lithology_fertility_score"], 0.80)

    def test_v25_paleochannels_jrc_sar_hand_caucasia_and_deep_mine(self) -> None:
        # 1. Caucasia-Cáceres: detección histórica de paleocanales JRC + HAND + SAR + capa Plasma
        r_cau = self.client.post("/api/analyze", json={
            "lat": 7.9450,
            "lon": -75.2050,
            "roi_size_km": 3.0,
            "deposit_model": "auto_dual",
            "ndvi_threshold": 0.50,
            "save_to_cloud": False,
        })
        self.assertEqual(r_cau.status_code, 200)
        d_cau = r_cau.json()
        self.assertIn("paleo_subsurface", d_cau["raster_overlays"])
        sub_cau = d_cau["prospectivity_summary"].get("subsurface_summary") or {}
        self.assertTrue(sub_cau.get("jrc_available"))
        self.assertTrue(sub_cau.get("lost_river_pct", 0.0) > 5.0 or sub_cau.get("paleo_occ_pct", 0.0) > 10.0)
        self.assertGreaterEqual(sub_cau.get("subsurface_mpi", 0.0), 60.0)
        self.assertTrue(d_cau["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertGreaterEqual(len(d_cau["targets"]), 1)

        # 2. Operación minera activa del usuario (~35m bajo terraza aluvial, cubierta por bosque en 7.4118, -75.3006)
        r_mine = self.client.post("/api/analyze", json={
            "lat": 7.4118,
            "lon": -75.3006,
            "roi_size_km": 2.0,
            "deposit_model": "auto_dual",
            "ndvi_threshold": 0.50,
            "save_to_cloud": False,
        })
        self.assertEqual(r_mine.status_code, 200)
        d_mine = r_mine.json()
        pi = d_mine["pixel_inspector"]
        mid = pi["grid_size"] // 2
        self.assertIsNotNone(pi.get("subsurface_prospectivity"))
        self.assertIsNotNone(pi.get("hand_m"))
        self.assertGreaterEqual(float(pi["subsurface_prospectivity"][mid][mid]), 0.50)
        self.assertLessEqual(float(pi["hand_m"][mid][mid]), 16.0)
        self.assertTrue(d_mine["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertGreaterEqual(len(d_mine["targets"]), 1)

        # 3. Control negativo Bogotá en auto_dual: tanto superficie como subsuelo deben mantenerse sin falsos positivos
        r_bog = self.client.post("/api/analyze", json={
            "preset_id": "bogota_control",
            "lat": 4.7500,
            "lon": -74.1200,
            "roi_size_km": 4.0,
            "deposit_model": "auto_dual",
            "save_to_cloud": False,
        })
        self.assertEqual(r_bog.status_code, 200)
        d_bog = r_bog.json()
        self.assertFalse(d_bog["prospectivity_summary"]["gold_verdict"]["has_gold_evidence"])
        self.assertLess(d_bog["prospectivity_summary"]["subsurface_summary"]["subsurface_mpi"], 32.0)
        self.assertEqual(len(d_bog["targets"]), 0)

        # 4. HTML raíz incluye controles v2.5.0
        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertIn("verdictSubsurfacePill", r_root.text)
        self.assertIn("paleo_subsurface", r_root.text)

    def test_auth_login_and_user_creation_lifecycle(self) -> None:
        # 1. Sin token debe rechazar acceso a /api/auth/me y /api/auth/users
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/users").status_code, 401)

        # 2. Clave errónea debe responder 401
        r_bad = self.client.post("/api/auth/login", json={"username": "Momentum", "password": "Momentum1"})
        self.assertEqual(r_bad.status_code, 401)

        # 3. Credenciales correctas Momentum / Momentum1.
        r_ok = self.client.post("/api/auth/login", json={"username": "Momentum", "password": "Momentum1."})
        self.assertEqual(r_ok.status_code, 200)
        login_data = r_ok.json()
        self.assertTrue(login_data["authenticated"])
        self.assertEqual(login_data["user"]["username"], "Momentum")
        token = login_data["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 4. Verificar sesión /api/auth/me y listado /api/auth/users
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 200)
        r_list = self.client.get("/api/auth/users", headers=headers)
        self.assertEqual(r_list.status_code, 200)
        self.assertTrue(any(u["username"] == "Momentum" for u in r_list.json()["users"]))

        # 5. Crear un nuevo usuario y comprobar que puede iniciar sesión
        new_uname = "ExploraTestUser"
        self.client.delete(f"/api/auth/users/{new_uname}", headers=headers)
        r_create = self.client.post(
            "/api/auth/users",
            headers=headers,
            json={
                "username": new_uname,
                "password": "ClaveGeo2026.",
                "full_name": "Geólogo de Prueba",
                "role": "geologo",
            },
        )
        self.assertEqual(r_create.status_code, 200)
        self.assertTrue(r_create.json()["created"])

        r_login2 = self.client.post("/api/auth/login", json={"username": new_uname, "password": "ClaveGeo2026."})
        self.assertEqual(r_login2.status_code, 200)
        self.assertTrue(r_login2.json()["authenticated"])
        self.assertEqual(r_login2.json()["user"]["username"], new_uname)

        # 6. No se permite eliminar la cuenta principal Momentum
        self.assertEqual(self.client.delete("/api/auth/users/Momentum", headers=headers).status_code, 400)

        # 7. Limpiar usuario de prueba creado
        r_del = self.client.delete(f"/api/auth/users/{new_uname}", headers=headers)
        self.assertEqual(r_del.status_code, 200)
        self.assertTrue(r_del.json()["deleted"])

    def test_prefeasibility_rigor_nan_urban_alluvial_isolation_and_audit(self) -> None:
        # 1. Máscara urbana: mitad roca alterada expuesta, mitad concreto/techo urbano brillante
        h, w = 20, 20
        cube = {
            "S2_B2": np.full((h, w), 0.06),
            "S2_B3": np.full((h, w), 0.08),
            "S2_B4": np.full((h, w), 0.14),
            "S2_B8": np.full((h, w), 0.16),
            "S2_B8A": np.full((h, w), 0.17),
            "S2_B11": np.full((h, w), 0.28),
            "S2_B12": np.full((h, w), 0.18),
        }
        # Mitad derecha: firma urbana plana de alto albedo azul
        cube["S2_B2"][:, 10:] = 0.18
        cube["S2_B3"][:, 10:] = 0.19
        cube["S2_B4"][:, 10:] = 0.20
        cube["S2_B8"][:, 10:] = 0.18
        cube["S2_B8A"][:, 10:] = 0.18
        cube["S2_B11"][:, 10:] = 0.22
        cube["S2_B12"][:, 10:] = 0.20

        idx = compute_all_indices(cube, sensor_mode="sentinel2", aster_swir_available=False)
        valid_mask, m_stats = build_environmental_mask(cube, idx, mask_urban=True)
        self.assertTrue(np.all(valid_mask[:, :10]))
        self.assertFalse(np.any(valid_mask[:, 10:]))
        self.assertAlmostEqual(float(m_stats["urban_masked_pct"]), 50.0, places=1)

        # 2. Preservación estricta de NaN y aislamiento de ALLUVIAL_POWER en roca dura
        fav = np.full((h, w), 0.72)
        fav[:6, :6] = np.nan  # Dosel denso o nube enmascarada
        slope = np.full((h, w), 6.0)
        lin = np.full((h, w), 0.65)
        sgc_m = {"litho_favorability": 0.75, "fault_favorability": 0.70}

        prosp_orog_alv1, _ = compute_integrated_prospectivity(
            fav, slope, lin, "orogenico_vetas", sgc_m,
            alluvial_power=np.ones((h, w)), alluvial_active_pct=40.0, strict_evidence_mask=True,
        )
        prosp_orog_alv0, _ = compute_integrated_prospectivity(
            fav, slope, lin, "orogenico_vetas", sgc_m,
            alluvial_power=np.zeros((h, w)), alluvial_active_pct=0.0, strict_evidence_mask=True,
        )
        # NaN bajo bosque/nube jamás debe extrapolarse cuando strict_evidence_mask=True
        self.assertTrue(np.all(np.isnan(prosp_orog_alv1[:6, :6])))
        # En vetas orogénicas, alluvial_power no debe alterar ni un decimal de la prospectividad
        self.assertTrue(np.allclose(prosp_orog_alv1, prosp_orog_alv0, equal_nan=True))

        # En modelo aluvial_placer sí debe activarse el aporte geomorfológico aluvial
        prosp_placer_hi, _ = compute_integrated_prospectivity(
            fav, slope, lin, "aluvial_placer", sgc_m,
            alluvial_power=np.ones((h, w)), alluvial_active_pct=35.0, strict_evidence_mask=True,
        )
        prosp_placer_lo, _ = compute_integrated_prospectivity(
            fav, slope, lin, "aluvial_placer", sgc_m,
            alluvial_power=np.zeros((h, w)), alluvial_active_pct=0.0, strict_evidence_mask=True,
        )
        self.assertGreater(float(np.nanmean(prosp_placer_hi)), float(np.nanmean(prosp_placer_lo)) + 0.05)

        # 3. Verificación de methodology_audit y trazabilidad en API y reporte HTML
        r_an = self.client.post("/api/analyze", json={
            "preset_id": "segovia",
            "lat": 7.0792,
            "lon": -74.6988,
            "roi_size_km": 4.0,
            "mask_urban": True,
            "strict_evidence_mask": True,
            "save_to_cloud": False,
        })
        self.assertEqual(r_an.status_code, 200)
        body = r_an.json()
        self.assertIn("methodology_audit", body)
        audit = body["methodology_audit"]
        self.assertIn("sources_active", audit)
        self.assertIn("surface_breakdown", audit)
        self.assertIn("active_equations", audit)
        self.assertIn("prefeasibility_scope", audit)
        self.assertGreaterEqual(len(audit["sources_active"]), 4)
        self.assertIn("Trazabilidad Científica", body["standalone_report_html"])

    def test_printable_pdf_report_with_map_images(self) -> None:
        from PIL import Image
        import base64
        import io
        import re
        from backend.core.report_generator import build_standalone_html_report

        # Imagen sintética base y overlay RGBA válidos para verificar composición cartográfica fiel
        buf_base = io.BytesIO()
        Image.new("RGB", (64, 64), (34, 85, 48)).save(buf_base, format="PNG")
        b64_base = "data:image/png;base64," + base64.b64encode(buf_base.getvalue()).decode("ascii")

        buf_ov = io.BytesIO()
        Image.new("RGBA", (64, 64), (249, 115, 22, 180)).save(buf_ov, format="PNG")
        b64_ov = "data:image/png;base64," + base64.b64encode(buf_ov.getvalue()).decode("ascii")

        poly_geom = {
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[-75.220, 7.930], [-75.190, 7.930], [-75.190, 7.960], [-75.220, 7.960], [-75.220, 7.930]]],
            },
        }
        mock_analysis = {
            "metadata": {
                "roi_name": "Prueba Caucasia",
                "center_lat": 7.945,
                "center_lon": -75.205,
                "roi_size_km": 4.0,
                "roi_area_ha": 1088.0,
                "is_custom_polygon": True,
                "roi_geojson": poly_geom,
                "bbox": [-75.225, 7.925, -75.185, 7.965],
                "timestamp": "2026-12-11T05:00:00Z",
            },
            "diagnostics": {"optical_source": "Sentinel-2 COG 16-bit", "cascade_logs": ["OK"]},
            "favorability_info": {"deposit_model": "auto_dual"},
            "prospectivity_summary": {
                "mpi": 72.5,
                "classification_code": "Q1",
                "confidence": "Alta",
                "free_targets_count": 1,
                "structural_stats": {"elevation_min_m": 45, "elevation_max_m": 180, "slope_mean_deg": 4.2},
                "component_scores": {"spectral": 68, "structural": 75, "geological_sgc": 80, "geophysical": 70},
                "subsurface_summary": {"subsurface_mpi": 68.4, "paleochannel_area_ha": 420.5, "hand_mean_m": 5.2},
                "gold_verdict": {"level_code": "ALTA", "headline": "EVIDENCIA ALTA DE ORO", "plain_explanation": "Paleocanales activos."},
                "color_scale_tiers": [
                    {"short_label": "Alta", "range_label": "68–80%", "color_hex": "#f97316", "area_ha": 86.0, "pct_of_roi": 5.4, "meaning": "Depósito probable"}
                ],
            },
            "validation": {"kappa": 0.78, "overall_accuracy": 0.89, "spatial_gain": 3.1, "utm_epsg": 32618, "buffer_m": 250, "confusion_matrix": {"tp": 8, "fp": 1, "fn": 1, "tn": 30}, "f1_score": 0.88},
            "sgc_metrics": {"fault_count": 3, "nearest_fault_km": 0.6, "deposit_count": 2, "dominant_lithology": "Q-al", "lithology_class": "Favorable"},
            "legal_status": {"status_summary": "1 título ANM", "environmental_alert": "Sin RUNAP"},
            "targets": [
                {"id": "AU-01", "rank": 1, "priority_code": "P1", "priority": "Muy Alta", "lat": 7.945, "lon": -75.205, "peak_lat": 7.946, "peak_lon": -75.204, "area_ha": 12.4, "score_max": 0.81, "dominant_alteration": "Paleocanal", "legal_state": "Área Libre", "is_free_area": True, "in_protected_area": False},
                {"id": "AU-02", "rank": 2, "priority_code": "P2", "priority": "Media", "lat": 7.940, "lon": -75.210, "peak_lat": 7.940, "peak_lon": -75.210, "area_ha": 5.1, "score_max": 0.69, "dominant_alteration": "Terraza", "legal_state": "⛔ Restricción Ambiental RUNAP", "is_free_area": False, "is_env_restricted": True},
            ],
            "geoai_plan": {"executive_narrative": "Resumen ejecutivo.", "phases": [{"phase": "Fase 1", "actions": ["Muestreo GPS"]}]},
            "methodology_audit": {"deposit_model_label": "Automático Dual", "sources_active": [], "surface_breakdown": {}, "prefeasibility_scope": {}},
            "raster_overlays": {"rgb_natural_432": b64_base, "paleo_subsurface": b64_ov, "gold_hotspots": b64_ov},
            "vector_layers": {
                "titulos_vigentes": {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"EXPEDIENTE": "EXP-123", "TITULAR": "Minera Prueba SAS", "MINERALES": "ORO", "ETAPA": "Explotación"}, "geometry": {"type": "Polygon", "coordinates": [[[-75.215, 7.935], [-75.195, 7.935], [-75.195, 7.955], [-75.215, 7.955], [-75.215, 7.935]]]}}]},
                "fallas": {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-75.22, 7.93], [-75.19, 7.96]]}}]},
            },
        }
        report_html = build_standalone_html_report(mock_analysis)
        self.assertEqual(report_html.count("data:image/jpeg;base64,"), 1)
        m_jpg = re.search(r"data:image/jpeg;base64,([A-Za-z0-9+/=]+)", report_html)
        self.assertIsNotNone(m_jpg)
        im_map = Image.open(io.BytesIO(base64.b64decode(m_jpg.group(1))))
        self.assertGreaterEqual(im_map.width, 960)
        self.assertGreaterEqual(im_map.height, 600)

        for expected in (
            "EVIDENCIA ALTA DE ORO",
            "Trazabilidad Científica",
            "window.print()",
            "⛔ En RUNAP",
            "EXP-123",
            "Minera Prueba SAS",
            "Perímetro del Lote Evaluado",
            "Acción Recomendada en Campo",
            "7°56",
        ):
            self.assertIn(expected, report_html)
        self.assertLess(len(report_html), 450_000)

        # Endpoint de sincronización de mapa según vista en vivo
        r_sync = self.client.post("/api/report/render-map", json={
            "metadata": mock_analysis["metadata"],
            "targets": mock_analysis["targets"],
            "vector_layers": mock_analysis["vector_layers"],
            "overlay_uri": b64_ov,
            "rgb_fallback_uri": b64_base,
            "overlay_key": "gold_hotspots",
            "basemap_key": "esri_sat",
            "opacity": 0.72,
            "show_labels": True,
            "show_anm": True,
            "show_fallas": True,
            "show_runap": True,
            "show_targets": True,
        })
        self.assertEqual(r_sync.status_code, 200)
        d_sync = r_sync.json()
        self.assertTrue(d_sync["map_jpeg_uri"].startswith("data:image/jpeg;base64,"))
        im_sync = Image.open(io.BytesIO(base64.b64decode(d_sync["map_jpeg_uri"].split(",", 1)[1])))
        self.assertGreaterEqual(im_sync.width, 960)
        self.assertIn("Escala 5 Colores", d_sync["layer_title"])

    def test_multiformat_coordinate_parser_and_api(self) -> None:
        from backend.utils.geo_utils import parse_coordinate_string

        cases = [
            ("7.945, -75.205", 7.945, -75.205),
            ("7,945; -75,205", 7.945, -75.205),
            ("7.945° N, 75.205° O", 7.945, -75.205),
            ("75.205 W, 7.945 N", 7.945, -75.205),
            ("lat: 7.0792 lon: -74.6988", 7.0792, -74.6988),
            ("7°56'42\"N 75°12'18\"W", 7.945, -75.205),
            ("7 04 45.1 N, 74 41 55.7 O", 7.079194, -74.698806),
            ("7° 56.70' N, 75° 12.30' W", 7.945, -75.205),
            ("https://www.google.com/maps/@7.945,-75.205,15z", 7.945, -75.205),
            ("https://maps.google.com/?q=7.0792,-74.6988", 7.0792, -74.6988),
            ("18N 477400 878220", 7.9447, -75.2050),
            ("18P 533200E 782500N", 7.07906, -74.69936),
            ("4812000, 2342000", 7.0920, -74.7029),
            ("EPSG:9377 E:4812000 N:2342000", 7.0920, -74.7029),
            ("MAGNA 3116 933200 1275500", 7.0789, -74.6820),
        ]
        for raw, exp_lat, exp_lon in cases:
            res = parse_coordinate_string(raw)
            self.assertIsNotNone(res, f"No parseó formato: {raw}")
            self.assertAlmostEqual(res["lat"], exp_lat, delta=0.015, msg=f"Lat mismatch en {raw}")
            self.assertAlmostEqual(res["lon"], exp_lon, delta=0.015, msg=f"Lon mismatch en {raw}")

        # Endpoint GET /api/parse-coordinates y POST /api/parse-coordinates
        r_get = self.client.get("/api/parse-coordinates", params={"q": "18N 477400 878220"})
        self.assertEqual(r_get.status_code, 200)
        d_get = r_get.json()
        self.assertTrue(d_get["found"])
        self.assertAlmostEqual(d_get["lat"], 7.9447, delta=0.01)

        r_post = self.client.post("/api/parse-coordinates", json={"query": "EPSG:9377 4812000, 2342000"})
        self.assertEqual(r_post.status_code, 200)
        d_post = r_post.json()
        self.assertTrue(d_post["found"])
        self.assertAlmostEqual(d_post["lat"], 7.0920, delta=0.01)

        r_bad = self.client.get("/api/parse-coordinates", params={"q": "texto sin coordenadas"})
        self.assertEqual(r_bad.status_code, 200)
        self.assertFalse(r_bad.json()["found"])

    def test_custom_polygon_study_and_small_presets(self) -> None:
        import base64
        import io
        from PIL import Image

        # 1. Validar UI HTML con nuevos tamaños pequeños (200m, 500m) y constructores de polígono
        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        for token in (
            'value="0.2"',
            'value="0.5"',
            'data-msize="0.2"',
            'data-msize="0.5"',
            "btnTogglePolyCoords",
            "inpPolyCoords",
            "btnBuildPolyFromCoords",
            "btnPolyUndo",
            "study_micro",
        ):
            self.assertIn(token, r_root.text)

        # 2. Cuadrantes pequeños predeterminados: 200x200 m (4 ha) y 500x500 m (25 ha)
        for sz_km, exp_ha, exp_lbl in ((0.2, 4.0, "200×200 m"), (0.5, 25.0, "500×500 m")):
            r_sm = self.client.post("/api/analyze", json={
                "lat": 7.0792,
                "lon": -74.6988,
                "roi_size_km": sz_km,
                "deposit_model": "auto_dual",
                "save_to_cloud": False,
            })
            self.assertEqual(r_sm.status_code, 200)
            d_sm = r_sm.json()
            self.assertFalse(d_sm["metadata"]["is_custom_polygon"])
            self.assertAlmostEqual(d_sm["metadata"]["roi_area_ha"], exp_ha, delta=0.1)
            self.assertIn(exp_lbl, d_sm["standalone_report_html"])

        # 3. Polígono pequeño en rombo (~250m) enviado como FeatureCollection:
        #    verifica recorte ajustado, área geodésica y transparencia exterior en overlays
        diamond_fc = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"name": "Lote Rombo"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [-74.6988, 7.0812],
                        [-74.6968, 7.0792],
                        [-74.6988, 7.0772],
                        [-74.7008, 7.0792],
                        [-74.6988, 7.0812],
                    ]],
                },
            }],
        }
        r_poly = self.client.post("/api/analyze", json={
            "lat": 7.0792,
            "lon": -74.6988,
            "roi_size_km": 4.0,
            "polygon_geojson": diamond_fc,
            "deposit_model": "auto_dual",
            "save_to_cloud": False,
        })
        self.assertEqual(r_poly.status_code, 200)
        d_poly = r_poly.json()
        self.assertTrue(d_poly["metadata"]["is_custom_polygon"])
        self.assertLess(d_poly["metadata"]["roi_area_ha"], 15.0)
        self.assertGreater(d_poly["metadata"]["roi_area_ha"], 5.0)
        # Padding ajustado al lote (bbox mucho menor que 1 km)
        pb = d_poly["metadata"]["bbox"]
        self.assertLess(pb[2] - pb[0], 0.006)
        self.assertLess(pb[3] - pb[1], 0.006)
        self.assertIn("Polígono de Lote / Finca", d_poly["standalone_report_html"])

        # Verificar que las esquinas exteriores al rombo estén transparentes (alpha == 0) en capas raster
        for layer_key in ("paleo_subsurface", "gold_hotspots", "alluvial_placer", "ml_clusters"):
            uri = d_poly["raster_overlays"][layer_key]
            self.assertTrue(uri.startswith("data:image/png;base64,"))
            raw_bytes = base64.b64decode(uri.split(",", 1)[1])
            im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
            w_im, h_im = im.size
            for cx, cy in ((0, 0), (w_im - 1, 0), (0, h_im - 1), (w_im - 1, h_im - 1)):
                _, _, _, alpha_px = im.getpixel((cx, cy))
                self.assertEqual(alpha_px, 0, f"Esquina ({cx},{cy}) no recortada en {layer_key}")

    def test_geocoder_san_miguel_and_taraza_el_quince(self) -> None:
        r_sm = self.client.get("/api/geocode", params={"q": "San Miguel", "limit": 10})
        self.assertEqual(r_sm.status_code, 200)
        d_sm = r_sm.json()
        self.assertGreaterEqual(d_sm["count"], 3)
        self.assertTrue(any("san miguel" in f"{it['name']} {it['sub']}".lower() for it in d_sm["results"]))

        r_tq = self.client.get("/api/geocode", params={"q": "Tarazá el quince", "lat": 6.1977, "lon": -75.5570, "limit": 10})
        self.assertEqual(r_tq.status_code, 200)
        d_tq = r_tq.json()
        self.assertGreaterEqual(d_tq["count"], 1)
        has_quince = any(
            "quince" in f"{it['name']} {it['sub']}".lower() and 7.30 <= it["lat"] <= 7.55 and -75.45 <= it["lon"] <= -75.15
            for it in d_tq["results"][:2]
        )
        self.assertTrue(has_quince, f"El Quince cercano a Tarazá/Valdivia no quedó en Top 2: {d_tq['results'][:4]}")

    def test_surrounding_anm_titles_and_default_auto_dual(self) -> None:
        from shapely.geometry import box as shp_box
        from backend.models import AnalysisRequest
        from backend.services.anm_service import ANMService

        # 1. Modelo por defecto siempre automático dual
        self.assertEqual(AnalysisRequest().deposit_model, "auto_dual")

        # 2. Endpoint GeoIP de respaldo /api/client-location
        r_none = self.client.get("/api/client-location")
        self.assertEqual(r_none.status_code, 200)
        self.assertFalse(r_none.json()["found"])

        r_ip = self.client.get(
            "/api/client-location",
            headers={
                "x-vercel-ip-latitude": "6.2442",
                "x-vercel-ip-longitude": "-75.5812",
                "x-vercel-ip-city": "Medell%C3%ADn",
            },
        )
        self.assertEqual(r_ip.status_code, 200)
        d_ip = r_ip.json()
        self.assertTrue(d_ip["found"])
        self.assertAlmostEqual(d_ip["lat"], 6.2442, delta=0.001)
        self.assertEqual(d_ip["city"], "Medellín")

        # 3. Clasificación inside vs nearby en títulos mineros ANM
        small_bbox = [-75.2072, 7.9428, -75.2028, 7.9472]
        surr_bbox = ANMService._expand_anm_surrounding_bbox(small_bbox)
        self.assertGreaterEqual(surr_bbox[2] - surr_bbox[0], 0.05)
        self.assertGreaterEqual(surr_bbox[3] - surr_bbox[1], 0.05)

        roi_box = shp_box(*small_bbox)
        fake_feats = [
            {
                "type": "Feature",
                "properties": {"EXPEDIENTE": "IN-1"},
                "geometry": {"type": "Polygon", "coordinates": [[[-75.206, 7.944], [-75.204, 7.944], [-75.204, 7.946], [-75.206, 7.946], [-75.206, 7.944]]]},
            },
            {
                "type": "Feature",
                "properties": {"EXPEDIENTE": "OUT-1"},
                "geometry": {"type": "Polygon", "coordinates": [[[-75.185, 7.944], [-75.180, 7.944], [-75.180, 7.946], [-75.185, 7.946], [-75.185, 7.944]]]},
            },
        ]
        inside, nearby = ANMService._tag_anm_scope(fake_feats, roi_box)
        self.assertEqual(len(inside), 1)
        self.assertEqual(inside[0]["properties"]["_geoau_scope"], "inside")
        self.assertEqual(len(nearby), 1)
        self.assertEqual(nearby[0]["properties"]["_geoau_scope"], "nearby")

        # 4. HTML contiene mobilePinAnalyzeBar y Tipo de Oro dentro de simpleOptionsAccordion
        r_html = self.client.get("/")
        self.assertEqual(r_html.status_code, 200)
        html_txt = r_html.text
        self.assertIn("mobilePinAnalyzeBar", html_txt)
        self.assertIn("btnMobileAnalyzePin", html_txt)
        acc_idx = html_txt.find('id="simpleOptionsAccordion"')
        gold_idx = html_txt.find('id="selSimpleGoldType"')
        self.assertGreater(acc_idx, 0)
        self.assertGreater(gold_idx, acc_idx)

    def test_zero_external_system_traces_in_repository(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        forbidden_tokens = [
            "geo" + "mineral",
            "mineral" + "exploration" + "ai",
            "eddy" + "cc66",
            "edwin" + " calle",
            "geo" + "nort",
            "spatial" + "mind",
            "dzet" + "saka",
            "alpha" + "earth",
            "alpha_" + "earth",
            ".geo" + "miner",
        ]
        exts = {".py", ".html", ".css", ".js", ".md", ".sql", ".toml", ".json", ".svg"}
        skip_dirs = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules"}

        violations = []
        for path in repo_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            if any(part in skip_dirs for part in path.parts):
                continue
            txt = path.read_text(encoding="utf-8", errors="ignore").lower()
            for tok in forbidden_tokens:
                if tok in txt:
                    violations.append(f"{path.relative_to(repo_root)} -> '{tok}'")
        self.assertEqual(violations, [], f"Se detectaron rastros externos prohibidos: {violations}")


if __name__ == "__main__":
    unittest.main()
