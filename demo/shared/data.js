// Built by api/build_example.py. Do not edit by hand.
window.DEMO = {
 "place": {
  "name": "Venda Nova",
  "city": "Belo Horizonte",
  "state": "MG"
 },
 "center": {
  "lat": -19.8165,
  "lon": -43.9555
 },
 "radius_m": 500,
 "image": {
  "src": "aerial.jpg",
  "side_m": 1119.5,
  "px": 2048,
  "date": "2025-12-25",
  "date_label": "25 Dec 2025",
  "source": "Esri World Imagery (Vantor)",
  "zoom": 19,
  "m_per_px": 0.547
 },
 "overlays": {
  "heat": "heat.png",
  "low": "low.png"
 },
 "counts": {
  "pool": 26,
  "water_tank": 39,
  "tyres": 4,
  "scrap_yard": 1,
  "car_repair": 36
 },
 "groups": {
  "pool": 26,
  "tank": 39,
  "strategic": 41
 },
 "strategic_by_source": {
  "pbh-atividade-economica": 34,
  "overture": 7
 },
 "credits": [
  "Imagery © Google Earth (training data) · UFMG BH-Pools/BH-WaterTanks",
  "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
  "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)"
 ],
 "finder": "Pools and water tanks: trained detectors",
 "detector": {
  "used": true,
  "note": null
 },
 "context": {
  "heat_anom_c": 1.1,
  "heat_percentile": 72,
  "low_ground_share": 0.269,
  "low_ground_level": "alto",
  "landsat_scenes": 10,
  "sentinel2_date": "2026-09-27",
  "error": null
 },
 "sources": {
  "sentinel2_error": null,
  "osm_error": null,
  "places_error": null
 },
 "flight": {
  "half_within_m": 350,
  "ninety_within_m": 500,
  "mean_m": 288
 },
 "stages": [
  {
   "key": "image",
   "label": "Fetching the aerial image",
   "detail": "25 Dec 2025 · 0.3 m per pixel"
  },
  {
   "key": "pool",
   "label": "Looking for pools and water tanks",
   "detail": "Trained detectors"
  },
  {
   "key": "pond",
   "label": "Checking ponds on the latest Sentinel-2 pass",
   "detail": "27 Sep 2026"
  },
  {
   "key": "osm",
   "label": "Listing tyre shops, car repair and scrap yards",
   "detail": "OpenStreetMap and business registers"
  },
  {
   "key": "heat",
   "label": "Measuring surface heat",
   "detail": "10 Landsat passes"
  },
  {
   "key": "low",
   "label": "Mapping low ground by streams"
  }
 ],
 "sites": [
  {
   "id": "01",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 69,
   "area_m2": 55.7,
   "source": "detector",
   "lat": -19.816773,
   "lon": -43.956092,
   "x": 0.4448,
   "y": 0.5274,
   "bearing": 243.6,
   "crop": "crops/01.jpg",
   "crop_m": 40
  },
  {
   "id": "02",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 154,
   "area_m2": 299.8,
   "source": "detector",
   "lat": -19.816885,
   "lon": -43.956915,
   "x": 0.3678,
   "y": 0.5385,
   "bearing": 253.7,
   "crop": "crops/02.jpg",
   "crop_m": 40
  },
  {
   "id": "03",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 158,
   "area_m2": 41.3,
   "source": "detector",
   "lat": -19.81782,
   "lon": -43.956047,
   "x": 0.449,
   "y": 0.6315,
   "bearing": 201.2,
   "crop": "crops/03.jpg",
   "crop_m": 40
  },
  {
   "id": "04",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 256,
   "area_m2": 67.4,
   "source": "detector",
   "lat": -19.814567,
   "lon": -43.956834,
   "x": 0.3754,
   "y": 0.308,
   "bearing": 327.0,
   "crop": "crops/04.jpg",
   "crop_m": 40
  },
  {
   "id": "05",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 267,
   "area_m2": 35.3,
   "source": "detector",
   "lat": -19.81874,
   "lon": -43.954593,
   "x": 0.5851,
   "y": 0.7231,
   "bearing": 159.1,
   "crop": "crops/05.jpg",
   "crop_m": 40
  },
  {
   "id": "06",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 275,
   "area_m2": 287.0,
   "source": "detector",
   "lat": -19.817578,
   "lon": -43.95787,
   "x": 0.2784,
   "y": 0.6075,
   "bearing": 244.1,
   "crop": "crops/06.jpg",
   "crop_m": 40
  },
  {
   "id": "07",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 281,
   "area_m2": 31.2,
   "source": "detector",
   "lat": -19.814262,
   "lon": -43.954261,
   "x": 0.6162,
   "y": 0.2776,
   "bearing": 27.6,
   "crop": "crops/07.jpg",
   "crop_m": 40
  },
  {
   "id": "08",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 319,
   "area_m2": 106.6,
   "source": "detector",
   "lat": -19.819362,
   "lon": -43.955758,
   "x": 0.4761,
   "y": 0.7849,
   "bearing": 184.8,
   "crop": "crops/08.jpg",
   "crop_m": 40
  },
  {
   "id": "09",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 320,
   "area_m2": 28.6,
   "source": "detector",
   "lat": -19.819322,
   "lon": -43.954888,
   "x": 0.5575,
   "y": 0.781,
   "bearing": 168.4,
   "crop": "crops/09.jpg",
   "crop_m": 40
  },
  {
   "id": "10",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 327,
   "area_m2": 75.5,
   "source": "detector",
   "lat": -19.813561,
   "lon": -43.955563,
   "x": 0.4943,
   "y": 0.2079,
   "bearing": 358.9,
   "crop": "crops/10.jpg",
   "crop_m": 40
  },
  {
   "id": "11",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 340,
   "area_m2": 40.3,
   "source": "detector",
   "lat": -19.815977,
   "lon": -43.952295,
   "x": 0.8001,
   "y": 0.4482,
   "bearing": 80.2,
   "crop": "crops/11.jpg",
   "crop_m": 40
  },
  {
   "id": "12",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 389,
   "area_m2": 161.1,
   "source": "detector",
   "lat": -19.818423,
   "lon": -43.958605,
   "x": 0.2096,
   "y": 0.6915,
   "bearing": 236.6,
   "crop": "crops/12.jpg",
   "crop_m": 40
  },
  {
   "id": "13",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 397,
   "area_m2": 63.4,
   "source": "detector",
   "lat": -19.814147,
   "lon": -43.952643,
   "x": 0.7676,
   "y": 0.2662,
   "bearing": 48.9,
   "crop": "crops/13.jpg",
   "crop_m": 40
  },
  {
   "id": "14",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 415,
   "area_m2": 60.0,
   "source": "detector",
   "lat": -19.814491,
   "lon": -43.95216,
   "x": 0.8128,
   "y": 0.3004,
   "bearing": 57.5,
   "crop": "crops/14.jpg",
   "crop_m": 40
  },
  {
   "id": "15",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 415,
   "area_m2": 26.8,
   "source": "detector",
   "lat": -19.816535,
   "lon": -43.951534,
   "x": 0.8713,
   "y": 0.5037,
   "bearing": 90.6,
   "crop": "crops/15.jpg",
   "crop_m": 40
  },
  {
   "id": "16",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 416,
   "area_m2": 16.7,
   "source": "detector",
   "lat": -19.820241,
   "lon": -43.955517,
   "x": 0.4986,
   "y": 0.8724,
   "bearing": 180.2,
   "crop": "crops/16.jpg",
   "crop_m": 40
  },
  {
   "id": "17",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 445,
   "area_m2": 100.3,
   "source": "detector",
   "lat": -19.815322,
   "lon": -43.959564,
   "x": 0.1199,
   "y": 0.3831,
   "bearing": 287.1,
   "crop": "crops/17.jpg",
   "crop_m": 40
  },
  {
   "id": "18",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 446,
   "area_m2": 38.1,
   "source": "detector",
   "lat": -19.820507,
   "lon": -43.955413,
   "x": 0.5083,
   "y": 0.8988,
   "bearing": 178.8,
   "crop": "crops/18.jpg",
   "crop_m": 40
  },
  {
   "id": "19",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 447,
   "area_m2": 38.2,
   "source": "detector",
   "lat": -19.813981,
   "lon": -43.95883,
   "x": 0.1886,
   "y": 0.2497,
   "bearing": 308.8,
   "crop": "crops/19.jpg",
   "crop_m": 40
  },
  {
   "id": "20",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 463,
   "area_m2": 82.0,
   "source": "detector",
   "lat": -19.812562,
   "lon": -43.956928,
   "x": 0.3666,
   "y": 0.1085,
   "bearing": 341.2,
   "crop": "crops/20.jpg",
   "crop_m": 40
  },
  {
   "id": "21",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 466,
   "area_m2": 33.1,
   "source": "detector",
   "lat": -19.814323,
   "lon": -43.951699,
   "x": 0.8559,
   "y": 0.2837,
   "bearing": 58.7,
   "crop": "crops/21.jpg",
   "crop_m": 40
  },
  {
   "id": "22",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 478,
   "area_m2": 41.8,
   "source": "detector",
   "lat": -19.813819,
   "lon": -43.959073,
   "x": 0.1658,
   "y": 0.2336,
   "bearing": 308.6,
   "crop": "crops/22.jpg",
   "crop_m": 40
  },
  {
   "id": "23",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 479,
   "area_m2": 32.2,
   "source": "detector",
   "lat": -19.817877,
   "lon": -43.951162,
   "x": 0.9062,
   "y": 0.6372,
   "bearing": 108.7,
   "crop": "crops/23.jpg",
   "crop_m": 40
  },
  {
   "id": "24",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 483,
   "area_m2": 42.4,
   "source": "detector",
   "lat": -19.820832,
   "lon": -43.955813,
   "x": 0.4709,
   "y": 0.9312,
   "bearing": 183.9,
   "crop": "crops/24.jpg",
   "crop_m": 40
  },
  {
   "id": "25",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 500,
   "area_m2": 128.4,
   "source": "detector",
   "lat": -19.820991,
   "lon": -43.9552,
   "x": 0.5283,
   "y": 0.947,
   "bearing": 176.4,
   "crop": "crops/25.jpg",
   "crop_m": 40
  },
  {
   "id": "26",
   "kind": "pool",
   "group": "pool",
   "label": "Pool",
   "check": "Is it treated? A pool without chlorine, or left empty with rain in it, breeds thousands of mosquitoes.",
   "fix": "Keep it chlorinated, or cover it if it is not in use.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 1,
   "dist_m": 500,
   "area_m2": 278.1,
   "source": "detector",
   "lat": -19.812049,
   "lon": -43.954818,
   "x": 0.564,
   "y": 0.0575,
   "bearing": 8.2,
   "crop": "crops/26.jpg",
   "crop_m": 40
  },
  {
   "id": "27",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 152,
   "area_m2": 7.0,
   "source": "detector",
   "lat": -19.815286,
   "lon": -43.95484,
   "x": 0.562,
   "y": 0.3795,
   "bearing": 27.2,
   "crop": "crops/27.jpg",
   "crop_m": 24
  },
  {
   "id": "28",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 201,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.817429,
   "lon": -43.957146,
   "x": 0.3462,
   "y": 0.5927,
   "bearing": 238.9,
   "crop": "crops/28.jpg",
   "crop_m": 24
  },
  {
   "id": "29",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 224,
   "area_m2": 8.4,
   "source": "detector",
   "lat": -19.816008,
   "lon": -43.953426,
   "x": 0.6943,
   "y": 0.4513,
   "bearing": 75.9,
   "crop": "crops/29.jpg",
   "crop_m": 24
  },
  {
   "id": "30",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 239,
   "area_m2": 6.5,
   "source": "detector",
   "lat": -19.816162,
   "lon": -43.953243,
   "x": 0.7114,
   "y": 0.4666,
   "bearing": 81.0,
   "crop": "crops/30.jpg",
   "crop_m": 24
  },
  {
   "id": "31",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 241,
   "area_m2": 10.7,
   "source": "detector",
   "lat": -19.81516,
   "lon": -43.957306,
   "x": 0.3312,
   "y": 0.367,
   "bearing": 308.2,
   "crop": "crops/31.jpg",
   "crop_m": 24
  },
  {
   "id": "32",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 242,
   "area_m2": 9.4,
   "source": "detector",
   "lat": -19.814852,
   "lon": -43.95399,
   "x": 0.6415,
   "y": 0.3363,
   "bearing": 40.8,
   "crop": "crops/32.jpg",
   "crop_m": 24
  },
  {
   "id": "33",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 248,
   "area_m2": 7.2,
   "source": "detector",
   "lat": -19.816145,
   "lon": -43.953156,
   "x": 0.7196,
   "y": 0.4649,
   "bearing": 80.9,
   "crop": "crops/33.jpg",
   "crop_m": 24
  },
  {
   "id": "34",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 254,
   "area_m2": 7.1,
   "source": "detector",
   "lat": -19.81756,
   "lon": -43.957655,
   "x": 0.2985,
   "y": 0.6057,
   "bearing": 242.3,
   "crop": "crops/34.jpg",
   "crop_m": 24
  },
  {
   "id": "35",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 260,
   "area_m2": 9.6,
   "source": "detector",
   "lat": -19.817709,
   "lon": -43.957627,
   "x": 0.3012,
   "y": 0.6205,
   "bearing": 238.8,
   "crop": "crops/35.jpg",
   "crop_m": 24
  },
  {
   "id": "36",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 280,
   "area_m2": 7.0,
   "source": "detector",
   "lat": -19.816347,
   "lon": -43.958169,
   "x": 0.2504,
   "y": 0.485,
   "bearing": 273.4,
   "crop": "crops/36.jpg",
   "crop_m": 24
  },
  {
   "id": "37",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 292,
   "area_m2": 7.5,
   "source": "detector",
   "lat": -19.814923,
   "lon": -43.957733,
   "x": 0.2912,
   "y": 0.3434,
   "bearing": 306.9,
   "crop": "crops/37.jpg",
   "crop_m": 24
  },
  {
   "id": "38",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 298,
   "area_m2": 6.7,
   "source": "detector",
   "lat": -19.81483,
   "lon": -43.957726,
   "x": 0.2919,
   "y": 0.3341,
   "bearing": 308.6,
   "crop": "crops/38.jpg",
   "crop_m": 24
  },
  {
   "id": "39",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 302,
   "area_m2": 7.6,
   "source": "detector",
   "lat": -19.815718,
   "lon": -43.958268,
   "x": 0.2412,
   "y": 0.4225,
   "bearing": 286.7,
   "crop": "crops/39.jpg",
   "crop_m": 24
  },
  {
   "id": "40",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 308,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.815931,
   "lon": -43.95838,
   "x": 0.2307,
   "y": 0.4436,
   "bearing": 281.8,
   "crop": "crops/40.jpg",
   "crop_m": 24
  },
  {
   "id": "41",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 314,
   "area_m2": 20.0,
   "source": "detector",
   "lat": -19.819248,
   "lon": -43.954812,
   "x": 0.5646,
   "y": 0.7736,
   "bearing": 166.7,
   "crop": "crops/41.jpg",
   "crop_m": 24
  },
  {
   "id": "42",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 322,
   "area_m2": 5.5,
   "source": "detector",
   "lat": -19.818095,
   "lon": -43.958066,
   "x": 0.2601,
   "y": 0.6589,
   "bearing": 236.5,
   "crop": "crops/42.jpg",
   "crop_m": 24
  },
  {
   "id": "43",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 339,
   "area_m2": 7.8,
   "source": "detector",
   "lat": -19.819537,
   "lon": -43.955744,
   "x": 0.4774,
   "y": 0.8023,
   "bearing": 184.3,
   "crop": "crops/43.jpg",
   "crop_m": 24
  },
  {
   "id": "44",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 344,
   "area_m2": 6.5,
   "source": "detector",
   "lat": -19.81351,
   "lon": -43.956355,
   "x": 0.4202,
   "y": 0.2028,
   "bearing": 345.0,
   "crop": "crops/44.jpg",
   "crop_m": 24
  },
  {
   "id": "45",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 358,
   "area_m2": 7.2,
   "source": "detector",
   "lat": -19.818497,
   "lon": -43.952818,
   "x": 0.7512,
   "y": 0.6989,
   "bearing": 128.4,
   "crop": "crops/45.jpg",
   "crop_m": 24
  },
  {
   "id": "46",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 360,
   "area_m2": 6.7,
   "source": "detector",
   "lat": -19.818914,
   "lon": -43.957792,
   "x": 0.2857,
   "y": 0.7404,
   "bearing": 221.7,
   "crop": "crops/46.jpg",
   "crop_m": 24
  },
  {
   "id": "47",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 381,
   "area_m2": 6.4,
   "source": "detector",
   "lat": -19.813577,
   "lon": -43.953599,
   "x": 0.6781,
   "y": 0.2095,
   "bearing": 31.5,
   "crop": "crops/47.jpg",
   "crop_m": 24
  },
  {
   "id": "48",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 399,
   "area_m2": 6.5,
   "source": "detector",
   "lat": -19.81902,
   "lon": -43.952784,
   "x": 0.7544,
   "y": 0.7509,
   "bearing": 134.6,
   "crop": "crops/48.jpg",
   "crop_m": 24
  },
  {
   "id": "49",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 399,
   "area_m2": 7.4,
   "source": "detector",
   "lat": -19.819003,
   "lon": -43.952772,
   "x": 0.7555,
   "y": 0.7492,
   "bearing": 134.3,
   "crop": "crops/49.jpg",
   "crop_m": 24
  },
  {
   "id": "50",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 407,
   "area_m2": 7.5,
   "source": "detector",
   "lat": -19.812864,
   "lon": -43.955956,
   "x": 0.4575,
   "y": 0.1386,
   "bearing": 353.3,
   "crop": "crops/50.jpg",
   "crop_m": 24
  },
  {
   "id": "51",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 409,
   "area_m2": 5.9,
   "source": "detector",
   "lat": -19.816241,
   "lon": -43.951603,
   "x": 0.8649,
   "y": 0.4745,
   "bearing": 86.0,
   "crop": "crops/51.jpg",
   "crop_m": 24
  },
  {
   "id": "52",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 411,
   "area_m2": 7.7,
   "source": "detector",
   "lat": -19.812872,
   "lon": -43.954735,
   "x": 0.5718,
   "y": 0.1394,
   "bearing": 11.3,
   "crop": "crops/52.jpg",
   "crop_m": 24
  },
  {
   "id": "53",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 432,
   "area_m2": 7.9,
   "source": "detector",
   "lat": -19.812619,
   "lon": -43.955658,
   "x": 0.4854,
   "y": 0.1142,
   "bearing": 357.8,
   "crop": "crops/53.jpg",
   "crop_m": 24
  },
  {
   "id": "54",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 434,
   "area_m2": 6.1,
   "source": "detector",
   "lat": -19.813296,
   "lon": -43.953138,
   "x": 0.7212,
   "y": 0.1815,
   "bearing": 34.8,
   "crop": "crops/54.jpg",
   "crop_m": 24
  },
  {
   "id": "55",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 444,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.82001,
   "lon": -43.95752,
   "x": 0.3112,
   "y": 0.8494,
   "bearing": 208.4,
   "crop": "crops/55.jpg",
   "crop_m": 24
  },
  {
   "id": "56",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 448,
   "area_m2": 8.5,
   "source": "detector",
   "lat": -19.818597,
   "lon": -43.951848,
   "x": 0.842,
   "y": 0.7088,
   "bearing": 121.4,
   "crop": "crops/56.jpg",
   "crop_m": 24
  },
  {
   "id": "57",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 465,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.812636,
   "lon": -43.957196,
   "x": 0.3415,
   "y": 0.1159,
   "bearing": 337.6,
   "crop": "crops/57.jpg",
   "crop_m": 24
  },
  {
   "id": "58",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 477,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.812579,
   "lon": -43.953651,
   "x": 0.6732,
   "y": 0.1102,
   "bearing": 24.0,
   "crop": "crops/58.jpg",
   "crop_m": 24
  },
  {
   "id": "59",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 479,
   "area_m2": 7.2,
   "source": "detector",
   "lat": -19.817013,
   "lon": -43.950949,
   "x": 0.9261,
   "y": 0.5513,
   "bearing": 96.9,
   "crop": "crops/59.jpg",
   "crop_m": 24
  },
  {
   "id": "60",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 481,
   "area_m2": 6.8,
   "source": "detector",
   "lat": -19.817017,
   "lon": -43.950935,
   "x": 0.9274,
   "y": 0.5517,
   "bearing": 96.9,
   "crop": "crops/60.jpg",
   "crop_m": 24
  },
  {
   "id": "61",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 483,
   "area_m2": 7.3,
   "source": "detector",
   "lat": -19.813565,
   "lon": -43.958909,
   "x": 0.1812,
   "y": 0.2083,
   "bearing": 312.5,
   "crop": "crops/61.jpg",
   "crop_m": 24
  },
  {
   "id": "62",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 484,
   "area_m2": 7.1,
   "source": "detector",
   "lat": -19.812674,
   "lon": -43.9533,
   "x": 0.7061,
   "y": 0.1197,
   "bearing": 28.5,
   "crop": "crops/62.jpg",
   "crop_m": 24
  },
  {
   "id": "63",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 488,
   "area_m2": 7.2,
   "source": "detector",
   "lat": -19.812595,
   "lon": -43.953364,
   "x": 0.7001,
   "y": 0.1118,
   "bearing": 27.3,
   "crop": "crops/63.jpg",
   "crop_m": 24
  },
  {
   "id": "64",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 490,
   "area_m2": 8.7,
   "source": "detector",
   "lat": -19.816101,
   "lon": -43.950831,
   "x": 0.9371,
   "y": 0.4606,
   "bearing": 84.8,
   "crop": "crops/64.jpg",
   "crop_m": 24
  },
  {
   "id": "65",
   "kind": "water_tank",
   "group": "tank",
   "label": "Water tank",
   "check": "Does it have a lid? The image cannot show whether a tank is open or closed; an uncovered one is a classic breeding site.",
   "fix": "Close it with a tight lid or a fine screen.",
   "how": "Spotted by a detector on the aerial image.",
   "src": "Esri World Imagery (Vantor), 25 Dec 2025",
   "priority": 2,
   "dist_m": 494,
   "area_m2": 9.0,
   "source": "detector",
   "lat": -19.815233,
   "lon": -43.96003,
   "x": 0.0763,
   "y": 0.3742,
   "bearing": 286.5,
   "crop": "crops/65.jpg",
   "crop_m": 24
  },
  {
   "id": "s01",
   "kind": "tyres",
   "group": "strategic",
   "label": "Tyre shop",
   "check": "Are tyres kept in the open? Tyres left outside collect rainwater.",
   "fix": "Store tyres under a roof, drilled or dry.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 1,
   "dist_m": 326,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813584,
   "lon": -43.955169,
   "x": 0.5312,
   "y": 0.2102,
   "bearing": 6.1,
   "crop": "crops/s01.jpg",
   "crop_m": 40
  },
  {
   "id": "s02",
   "kind": "tyres",
   "group": "strategic",
   "label": "Tyre shop",
   "check": "Are tyres kept in the open? Tyres left outside collect rainwater.",
   "fix": "Store tyres under a roof, drilled or dry.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 1,
   "dist_m": 332,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.818614,
   "lon": -43.957745,
   "x": 0.2901,
   "y": 0.7105,
   "bearing": 224.9,
   "crop": "crops/s02.jpg",
   "crop_m": 40
  },
  {
   "id": "s03",
   "kind": "scrap_yard",
   "group": "strategic",
   "label": "Scrap yard",
   "check": "Is scrap left in the open? It holds water in many small containers.",
   "fix": "Cover or drain the scrap.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 1,
   "dist_m": 403,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.819216,
   "lon": -43.952946,
   "x": 0.7392,
   "y": 0.7704,
   "bearing": 138.5,
   "crop": "crops/s03.jpg",
   "crop_m": 40
  },
  {
   "id": "s04",
   "kind": "tyres",
   "group": "strategic",
   "label": "Tyre shop",
   "check": "Are tyres kept in the open? Tyres left outside collect rainwater.",
   "fix": "Store tyres under a roof, drilled or dry.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 1,
   "dist_m": 421,
   "area_m2": null,
   "source": "overture",
   "lat": -19.81949,
   "lon": -43.95303,
   "x": 0.7314,
   "y": 0.7977,
   "bearing": 142.1,
   "crop": "crops/s04.jpg",
   "crop_m": 40
  },
  {
   "id": "s05",
   "kind": "tyres",
   "group": "strategic",
   "label": "Tyre shop",
   "check": "Are tyres kept in the open? Tyres left outside collect rainwater.",
   "fix": "Store tyres under a roof, drilled or dry.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 1,
   "dist_m": 441,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.820283,
   "lon": -43.954225,
   "x": 0.6195,
   "y": 0.8765,
   "bearing": 162.4,
   "crop": "crops/s05.jpg",
   "crop_m": 40
  },
  {
   "id": "s06",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 29,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.81642,
   "lon": -43.955762,
   "x": 0.4757,
   "y": 0.4923,
   "bearing": 287.6,
   "crop": "crops/s06.jpg",
   "crop_m": 40
  },
  {
   "id": "s07",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 117,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817083,
   "lon": -43.956426,
   "x": 0.4136,
   "y": 0.5582,
   "bearing": 236.0,
   "crop": "crops/s07.jpg",
   "crop_m": 40
  },
  {
   "id": "s08",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 141,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817201,
   "lon": -43.956622,
   "x": 0.3952,
   "y": 0.57,
   "bearing": 236.3,
   "crop": "crops/s08.jpg",
   "crop_m": 40
  },
  {
   "id": "s09",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 221,
   "area_m2": null,
   "source": "overture",
   "lat": -19.817942,
   "lon": -43.954041,
   "x": 0.6367,
   "y": 0.6437,
   "bearing": 136.4,
   "crop": "crops/s09.jpg",
   "crop_m": 40
  },
  {
   "id": "s10",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 234,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.818569,
   "lon": -43.955074,
   "x": 0.5401,
   "y": 0.706,
   "bearing": 169.0,
   "crop": "crops/s10.jpg",
   "crop_m": 40
  },
  {
   "id": "s11",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 241,
   "area_m2": null,
   "source": "overture",
   "lat": -19.815237,
   "lon": -43.953632,
   "x": 0.675,
   "y": 0.3746,
   "bearing": 54.4,
   "crop": "crops/s11.jpg",
   "crop_m": 40
  },
  {
   "id": "s12",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 246,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817371,
   "lon": -43.953335,
   "x": 0.7028,
   "y": 0.5869,
   "bearing": 113.2,
   "crop": "crops/s12.jpg",
   "crop_m": 40
  },
  {
   "id": "s13",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 275,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.816369,
   "lon": -43.952872,
   "x": 0.7461,
   "y": 0.4872,
   "bearing": 87.0,
   "crop": "crops/s13.jpg",
   "crop_m": 40
  },
  {
   "id": "s14",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 292,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.814357,
   "lon": -43.957105,
   "x": 0.35,
   "y": 0.2871,
   "bearing": 324.8,
   "crop": "crops/s14.jpg",
   "crop_m": 40
  },
  {
   "id": "s15",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 297,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817038,
   "lon": -43.952716,
   "x": 0.7607,
   "y": 0.5538,
   "bearing": 101.6,
   "crop": "crops/s15.jpg",
   "crop_m": 40
  },
  {
   "id": "s16",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 299,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.815765,
   "lon": -43.952755,
   "x": 0.7571,
   "y": 0.4271,
   "bearing": 74.2,
   "crop": "crops/s16.jpg",
   "crop_m": 40
  },
  {
   "id": "s17",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 304,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813777,
   "lon": -43.955264,
   "x": 0.5223,
   "y": 0.2294,
   "bearing": 4.7,
   "crop": "crops/s17.jpg",
   "crop_m": 40
  },
  {
   "id": "s18",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 304,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813777,
   "lon": -43.955264,
   "x": 0.5223,
   "y": 0.2294,
   "bearing": 4.7,
   "crop": "crops/s18.jpg",
   "crop_m": 40
  },
  {
   "id": "s19",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 310,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.816295,
   "lon": -43.952548,
   "x": 0.7765,
   "y": 0.4798,
   "bearing": 85.8,
   "crop": "crops/s19.jpg",
   "crop_m": 40
  },
  {
   "id": "s20",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 311,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817569,
   "lon": -43.952757,
   "x": 0.7569,
   "y": 0.6066,
   "bearing": 112.5,
   "crop": "crops/s20.jpg",
   "crop_m": 40
  },
  {
   "id": "s21",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 311,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817569,
   "lon": -43.952757,
   "x": 0.7569,
   "y": 0.6066,
   "bearing": 112.5,
   "crop": "crops/s21.jpg",
   "crop_m": 40
  },
  {
   "id": "s22",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 326,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813584,
   "lon": -43.955169,
   "x": 0.5312,
   "y": 0.2102,
   "bearing": 6.1,
   "crop": "crops/s22.jpg",
   "crop_m": 40
  },
  {
   "id": "s23",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 343,
   "area_m2": null,
   "source": "overture",
   "lat": -19.818104,
   "lon": -43.952702,
   "x": 0.762,
   "y": 0.6598,
   "bearing": 121.4,
   "crop": "crops/s23.jpg",
   "crop_m": 40
  },
  {
   "id": "s24",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 381,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.816362,
   "lon": -43.951863,
   "x": 0.8406,
   "y": 0.4865,
   "bearing": 87.7,
   "crop": "crops/s24.jpg",
   "crop_m": 40
  },
  {
   "id": "s25",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 385,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.81832,
   "lon": -43.952365,
   "x": 0.7936,
   "y": 0.6813,
   "bearing": 121.7,
   "crop": "crops/s25.jpg",
   "crop_m": 40
  },
  {
   "id": "s26",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 385,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.81832,
   "lon": -43.952365,
   "x": 0.7936,
   "y": 0.6813,
   "bearing": 121.7,
   "crop": "crops/s26.jpg",
   "crop_m": 40
  },
  {
   "id": "s27",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 399,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.812972,
   "lon": -43.956185,
   "x": 0.4361,
   "y": 0.1493,
   "bearing": 349.7,
   "crop": "crops/s27.jpg",
   "crop_m": 40
  },
  {
   "id": "s28",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 401,
   "area_m2": null,
   "source": "overture",
   "lat": -19.81868,
   "lon": -43.958549,
   "x": 0.2149,
   "y": 0.7171,
   "bearing": 232.7,
   "crop": "crops/s28.jpg",
   "crop_m": 40
  },
  {
   "id": "s29",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 413,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.818181,
   "lon": -43.951984,
   "x": 0.8292,
   "y": 0.6675,
   "bearing": 117.0,
   "crop": "crops/s29.jpg",
   "crop_m": 40
  },
  {
   "id": "s30",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 416,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.818555,
   "lon": -43.95218,
   "x": 0.8109,
   "y": 0.7047,
   "bearing": 123.4,
   "crop": "crops/s30.jpg",
   "crop_m": 40
  },
  {
   "id": "s31",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 416,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.818555,
   "lon": -43.95218,
   "x": 0.8109,
   "y": 0.7047,
   "bearing": 123.4,
   "crop": "crops/s31.jpg",
   "crop_m": 40
  },
  {
   "id": "s32",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 419,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.819539,
   "lon": -43.953134,
   "x": 0.7216,
   "y": 0.8025,
   "bearing": 143.8,
   "crop": "crops/s32.jpg",
   "crop_m": 40
  },
  {
   "id": "s33",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 429,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813397,
   "lon": -43.957934,
   "x": 0.2724,
   "y": 0.1916,
   "bearing": 323.6,
   "crop": "crops/s33.jpg",
   "crop_m": 40
  },
  {
   "id": "s34",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 438,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.81947,
   "lon": -43.952752,
   "x": 0.7574,
   "y": 0.7957,
   "bearing": 139.0,
   "crop": "crops/s34.jpg",
   "crop_m": 40
  },
  {
   "id": "s35",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 448,
   "area_m2": null,
   "source": "overture",
   "lat": -19.817186,
   "lon": -43.951279,
   "x": 0.8952,
   "y": 0.5685,
   "bearing": 99.8,
   "crop": "crops/s35.jpg",
   "crop_m": 40
  },
  {
   "id": "s36",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 462,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.816838,
   "lon": -43.959906,
   "x": 0.0879,
   "y": 0.5339,
   "bearing": 265.3,
   "crop": "crops/s36.jpg",
   "crop_m": 40
  },
  {
   "id": "s37",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 472,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.81705,
   "lon": -43.95997,
   "x": 0.0819,
   "y": 0.555,
   "bearing": 262.5,
   "crop": "crops/s37.jpg",
   "crop_m": 40
  },
  {
   "id": "s38",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in Overture Maps Places, not seen from above.",
   "src": "Overture Maps Foundation, Places 2026-10-21.0 (CDLA-Permissive-2.0)",
   "priority": 2,
   "dist_m": 477,
   "area_m2": null,
   "source": "overture",
   "lat": -19.820702,
   "lon": -43.954586,
   "x": 0.5857,
   "y": 0.9182,
   "bearing": 168.4,
   "crop": "crops/s38.jpg",
   "crop_m": 40
  },
  {
   "id": "s39",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 485,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.813135,
   "lon": -43.958448,
   "x": 0.2243,
   "y": 0.1655,
   "bearing": 320.5,
   "crop": "crops/s39.jpg",
   "crop_m": 40
  },
  {
   "id": "s40",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 492,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.817725,
   "lon": -43.950982,
   "x": 0.923,
   "y": 0.6221,
   "bearing": 106.1,
   "crop": "crops/s40.jpg",
   "crop_m": 40
  },
  {
   "id": "s41",
   "kind": "car_repair",
   "group": "strategic",
   "label": "Car repair shop",
   "check": "Are tyres or parts kept in the open? They hold rainwater.",
   "fix": "Store tyres and parts under a roof.",
   "how": "Listed in the city's business register, not seen from above.",
   "src": "Prefeitura de Belo Horizonte, Atividade Econômica, Nov 2026 (CC-BY)",
   "priority": 2,
   "dist_m": 496,
   "area_m2": null,
   "source": "pbh-atividade-economica",
   "lat": -19.812229,
   "lon": -43.954132,
   "x": 0.6282,
   "y": 0.0754,
   "bearing": 16.8,
   "crop": "crops/s41.jpg",
   "crop_m": 40
  }
 ],
 "route": {
  "source": "osrm-route-foot",
  "order": [
   70,
   26,
   75,
   31,
   6,
   82,
   81,
   86,
   65,
   9,
   43,
   78,
   3,
   30,
   37,
   36,
   38,
   39,
   35,
   101,
   100,
   64,
   16,
   18,
   21,
   60,
   103,
   97,
   56,
   19,
   91,
   49,
   52,
   51,
   25,
   105,
   57,
   62,
   61,
   53,
   46,
   12,
   13,
   20,
   63,
   50,
   10,
   80,
   83,
   77,
   32,
   29,
   28,
   73,
   76,
   85,
   84,
   79,
   88,
   14,
   59,
   58,
   99,
   104,
   22,
   93,
   55,
   95,
   94,
   90,
   89,
   87,
   44,
   48,
   47,
   67,
   98,
   68,
   96,
   69,
   102,
   24,
   23,
   17,
   15,
   42,
   7,
   8,
   40,
   4,
   74,
   2,
   0,
   71,
   72,
   1,
   27,
   34,
   33,
   5,
   41,
   11,
   92,
   66,
   45,
   54
  ],
  "legs": [
   {
    "distance_m": 26,
    "duration_s": 20,
    "path": [
     [
      -19.816817,
      -43.955895
     ],
     [
      -19.816637,
      -43.956049
     ]
    ]
   },
   {
    "distance_m": 406,
    "duration_s": 327,
    "path": [
     [
      -19.816637,
      -43.956049
     ],
     [
      -19.816817,
      -43.955895
     ],
     [
      -19.817126,
      -43.955704
     ],
     [
      -19.816944,
      -43.954994
     ],
     [
      -19.816039,
      -43.954013
     ],
     [
      -19.815534,
      -43.954462
     ],
     [
      -19.815242,
      -43.954738
     ],
     [
      -19.815218,
      -43.954762
     ]
    ]
   },
   {
    "distance_m": 237,
    "duration_s": 190,
    "path": [
     [
      -19.815218,
      -43.954762
     ],
     [
      -19.815242,
      -43.954738
     ],
     [
      -19.815534,
      -43.954462
     ],
     [
      -19.816039,
      -43.954013
     ],
     [
      -19.815892,
      -43.95389
     ],
     [
      -19.815776,
      -43.95399
     ],
     [
      -19.815707,
      -43.953927
     ],
     [
      -19.815668,
      -43.953893
     ],
     [
      -19.815621,
      -43.953851
     ],
     [
      -19.815541,
      -43.953936
     ],
     [
      -19.815298,
      -43.953649
     ],
     [
      -19.815271,
      -43.953674
     ]
    ]
   },
   {
    "distance_m": 52,
    "duration_s": 42,
    "path": [
     [
      -19.815271,
      -43.953674
     ],
     [
      -19.815213,
      -43.953727
     ],
     [
      -19.815107,
      -43.953824
     ],
     [
      -19.815013,
      -43.95391
     ],
     [
      -19.814915,
      -43.954
     ]
    ]
   },
   {
    "distance_m": 279,
    "duration_s": 223,
    "path": [
     [
      -19.814915,
      -43.954
     ],
     [
      -19.815136,
      -43.954279
     ],
     [
      -19.815181,
      -43.954241
     ],
     [
      -19.815236,
      -43.954194
     ],
     [
      -19.815311,
      -43.954131
     ],
     [
      -19.81533,
      -43.954156
     ],
     [
      -19.815362,
      -43.954203
     ],
     [
      -19.815242,
      -43.954305
     ],
     [
      -19.815235,
      -43.954318
     ],
     [
      -19.815231,
      -43.954445
     ],
     [
      -19.815115,
      -43.954541
     ],
     [
      -19.814653,
      -43.955031
     ],
     [
      -19.814076,
      -43.954481
     ]
    ]
   },
   {
    "distance_m": 220,
    "duration_s": 176,
    "path": [
     [
      -19.814076,
      -43.954481
     ],
     [
      -19.814653,
      -43.955031
     ],
     [
      -19.814237,
      -43.955577
     ],
     [
      -19.813824,
      -43.955205
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.813824,
      -43.955205
     ]
    ]
   },
   {
    "distance_m": 23,
    "duration_s": 18,
    "path": [
     [
      -19.813824,
      -43.955205
     ],
     [
      -19.813668,
      -43.955064
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.813668,
      -43.955064
     ]
    ]
   },
   {
    "distance_m": 225,
    "duration_s": 180,
    "path": [
     [
      -19.813668,
      -43.955064
     ],
     [
      -19.814237,
      -43.955577
     ],
     [
      -19.813861,
      -43.956174
     ],
     [
      -19.813522,
      -43.955863
     ],
     [
      -19.813403,
      -43.955749
     ]
    ]
   },
   {
    "distance_m": 103,
    "duration_s": 82,
    "path": [
     [
      -19.813403,
      -43.955749
     ],
     [
      -19.813522,
      -43.955863
     ],
     [
      -19.813861,
      -43.956174
     ],
     [
      -19.813713,
      -43.95647
     ]
    ]
   },
   {
    "distance_m": 128,
    "duration_s": 103,
    "path": [
     [
      -19.813713,
      -43.95647
     ],
     [
      -19.813568,
      -43.95676
     ],
     [
      -19.81373,
      -43.956822
     ],
     [
      -19.814318,
      -43.957177
     ]
    ]
   },
   {
    "distance_m": 228,
    "duration_s": 183,
    "path": [
     [
      -19.814318,
      -43.957177
     ],
     [
      -19.81373,
      -43.956822
     ],
     [
      -19.813985,
      -43.956332
     ],
     [
      -19.814054,
      -43.956225
     ],
     [
      -19.814686,
      -43.956618
     ]
    ]
   },
   {
    "distance_m": 317,
    "duration_s": 253,
    "path": [
     [
      -19.814686,
      -43.956618
     ],
     [
      -19.814054,
      -43.956225
     ],
     [
      -19.813985,
      -43.956332
     ],
     [
      -19.81373,
      -43.956822
     ],
     [
      -19.814974,
      -43.957573
     ],
     [
      -19.815011,
      -43.957595
     ]
    ]
   },
   {
    "distance_m": 11,
    "duration_s": 9,
    "path": [
     [
      -19.815011,
      -43.957595
     ],
     [
      -19.814974,
      -43.957573
     ],
     [
      -19.814927,
      -43.957545
     ]
    ]
   },
   {
    "distance_m": 9,
    "duration_s": 7,
    "path": [
     [
      -19.814927,
      -43.957545
     ],
     [
      -19.814974,
      -43.957573
     ],
     [
      -19.814998,
      -43.957587
     ]
    ]
   },
   {
    "distance_m": 106,
    "duration_s": 84,
    "path": [
     [
      -19.814998,
      -43.957587
     ],
     [
      -19.81518,
      -43.957693
     ],
     [
      -19.815348,
      -43.957783
     ],
     [
      -19.815398,
      -43.957831
     ],
     [
      -19.815468,
      -43.957962
     ],
     [
      -19.815784,
      -43.958113
     ]
    ]
   },
   {
    "distance_m": 26,
    "duration_s": 21,
    "path": [
     [
      -19.815784,
      -43.958113
     ],
     [
      -19.816,
      -43.958217
     ]
    ]
   },
   {
    "distance_m": 33,
    "duration_s": 26,
    "path": [
     [
      -19.816,
      -43.958217
     ],
     [
      -19.816272,
      -43.958347
     ]
    ]
   },
   {
    "distance_m": 270,
    "duration_s": 216,
    "path": [
     [
      -19.816272,
      -43.958347
     ],
     [
      -19.816502,
      -43.958457
     ],
     [
      -19.816206,
      -43.959822
     ],
     [
      -19.816358,
      -43.959843
     ],
     [
      -19.816422,
      -43.959854
     ],
     [
      -19.816905,
      -43.959894
     ],
     [
      -19.817057,
      -43.959946
     ]
    ]
   },
   {
    "distance_m": 25,
    "duration_s": 20,
    "path": [
     [
      -19.817057,
      -43.959946
     ],
     [
      -19.816905,
      -43.959894
     ],
     [
      -19.816839,
      -43.959889
     ]
    ]
   },
   {
    "distance_m": 160,
    "duration_s": 128,
    "path": [
     [
      -19.816839,
      -43.959889
     ],
     [
      -19.816422,
      -43.959854
     ],
     [
      -19.816358,
      -43.959843
     ],
     [
      -19.816206,
      -43.959822
     ],
     [
      -19.816167,
      -43.960001
     ],
     [
      -19.815668,
      -43.959859
     ],
     [
      -19.815557,
      -43.959909
     ]
    ]
   },
   {
    "distance_m": 558,
    "duration_s": 449,
    "path": [
     [
      -19.815557,
      -43.959909
     ],
     [
      -19.815668,
      -43.959859
     ],
     [
      -19.816167,
      -43.960001
     ],
     [
      -19.815979,
      -43.960856
     ],
     [
      -19.815921,
      -43.961096
     ],
     [
      -19.815571,
      -43.961757
     ],
     [
      -19.815361,
      -43.961749
     ],
     [
      -19.815115,
      -43.961403
     ],
     [
      -19.815026,
      -43.961294
     ],
     [
      -19.814822,
      -43.961012
     ],
     [
      -19.814725,
      -43.960848
     ],
     [
      -19.81468,
      -43.960771
     ],
     [
      -19.814776,
      -43.96038
     ],
     [
      -19.814795,
      -43.960302
     ],
     [
      -19.814978,
      -43.959478
     ]
    ]
   },
   {
    "distance_m": 410,
    "duration_s": 330,
    "path": [
     [
      -19.814978,
      -43.959478
     ],
     [
      -19.814795,
      -43.960302
     ],
     [
      -19.814776,
      -43.96038
     ],
     [
      -19.81468,
      -43.960771
     ],
     [
      -19.814617,
      -43.960487
     ],
     [
      -19.814557,
      -43.960156
     ],
     [
      -19.814477,
      -43.960065
     ],
     [
      -19.814408,
      -43.960016
     ],
     [
      -19.813755,
      -43.959611
     ],
     [
      -19.814138,
      -43.959053
     ],
     [
      -19.813928,
      -43.95894
     ]
    ]
   },
   {
    "distance_m": 5,
    "duration_s": 4,
    "path": [
     [
      -19.813928,
      -43.95894
     ],
     [
      -19.813891,
      -43.958921
     ]
    ]
   },
   {
    "distance_m": 33,
    "duration_s": 26,
    "path": [
     [
      -19.813891,
      -43.958921
     ],
     [
      -19.813627,
      -43.958779
     ]
    ]
   },
   {
    "distance_m": 64,
    "duration_s": 52,
    "path": [
     [
      -19.813627,
      -43.958779
     ],
     [
      -19.813436,
      -43.958676
     ],
     [
      -19.813111,
      -43.958498
     ]
    ]
   },
   {
    "distance_m": 121,
    "duration_s": 97,
    "path": [
     [
      -19.813111,
      -43.958498
     ],
     [
      -19.812936,
      -43.958403
     ],
     [
      -19.813245,
      -43.957755
     ],
     [
      -19.813433,
      -43.957861
     ]
    ]
   },
   {
    "distance_m": 319,
    "duration_s": 255,
    "path": [
     [
      -19.813433,
      -43.957861
     ],
     [
      -19.813245,
      -43.957755
     ],
     [
      -19.813419,
      -43.957415
     ],
     [
      -19.81373,
      -43.956822
     ],
     [
      -19.813568,
      -43.95676
     ],
     [
      -19.813213,
      -43.957414
     ],
     [
      -19.812724,
      -43.956978
     ],
     [
      -19.812592,
      -43.957014
     ]
    ]
   },
   {
    "distance_m": 31,
    "duration_s": 25,
    "path": [
     [
      -19.812592,
      -43.957014
     ],
     [
      -19.812724,
      -43.956978
     ],
     [
      -19.812624,
      -43.956866
     ]
    ]
   },
   {
    "distance_m": 256,
    "duration_s": 205,
    "path": [
     [
      -19.812624,
      -43.956866
     ],
     [
      -19.812724,
      -43.956978
     ],
     [
      -19.813213,
      -43.957414
     ],
     [
      -19.813568,
      -43.95676
     ],
     [
      -19.813464,
      -43.956716
     ],
     [
      -19.813354,
      -43.956637
     ],
     [
      -19.812936,
      -43.956226
     ]
    ]
   },
   {
    "distance_m": 25,
    "duration_s": 20,
    "path": [
     [
      -19.812936,
      -43.956226
     ],
     [
      -19.81277,
      -43.956064
     ]
    ]
   },
   {
    "distance_m": 81,
    "duration_s": 65,
    "path": [
     [
      -19.81277,
      -43.956064
     ],
     [
      -19.812366,
      -43.955666
     ],
     [
      -19.812493,
      -43.955527
     ]
    ]
   },
   {
    "distance_m": 340,
    "duration_s": 272,
    "path": [
     [
      -19.812493,
      -43.955527
     ],
     [
      -19.812811,
      -43.955182
     ],
     [
      -19.811898,
      -43.954261
     ],
     [
      -19.81261,
      -43.954064
     ],
     [
      -19.813069,
      -43.954501
     ]
    ]
   },
   {
    "distance_m": 202,
    "duration_s": 162,
    "path": [
     [
      -19.813069,
      -43.954501
     ],
     [
      -19.81261,
      -43.954064
     ],
     [
      -19.811898,
      -43.954261
     ],
     [
      -19.812239,
      -43.954605
     ]
    ]
   },
   {
    "distance_m": 91,
    "duration_s": 73,
    "path": [
     [
      -19.812239,
      -43.954605
     ],
     [
      -19.811898,
      -43.954261
     ],
     [
      -19.812238,
      -43.954167
     ]
    ]
   },
   {
    "distance_m": 75,
    "duration_s": 60,
    "path": [
     [
      -19.812238,
      -43.954167
     ],
     [
      -19.81261,
      -43.954064
     ],
     [
      -19.8124,
      -43.953851
     ]
    ]
   },
   {
    "distance_m": 149,
    "duration_s": 119,
    "path": [
     [
      -19.8124,
      -43.953851
     ],
     [
      -19.81261,
      -43.954064
     ],
     [
      -19.813056,
      -43.953518
     ],
     [
      -19.812837,
      -43.953275
     ],
     [
      -19.812807,
      -43.953223
     ]
    ]
   },
   {
    "distance_m": 1,
    "duration_s": 1,
    "path": [
     [
      -19.812807,
      -43.953223
     ],
     [
      -19.812802,
      -43.953215
     ]
    ]
   },
   {
    "distance_m": 85,
    "duration_s": 68,
    "path": [
     [
      -19.812802,
      -43.953215
     ],
     [
      -19.812837,
      -43.953275
     ],
     [
      -19.813056,
      -43.953518
     ],
     [
      -19.813106,
      -43.953112
     ]
    ]
   },
   {
    "distance_m": 92,
    "duration_s": 74,
    "path": [
     [
      -19.813106,
      -43.953112
     ],
     [
      -19.813056,
      -43.953518
     ],
     [
      -19.81339,
      -43.953827
     ]
    ]
   },
   {
    "distance_m": 294,
    "duration_s": 235,
    "path": [
     [
      -19.81339,
      -43.953827
     ],
     [
      -19.813056,
      -43.953518
     ],
     [
      -19.813164,
      -43.952644
     ],
     [
      -19.813635,
      -43.953156
     ],
     [
      -19.814068,
      -43.9528
     ],
     [
      -19.814189,
      -43.952701
     ]
    ]
   },
   {
    "distance_m": 88,
    "duration_s": 70,
    "path": [
     [
      -19.814189,
      -43.952701
     ],
     [
      -19.814309,
      -43.952602
     ],
     [
      -19.814156,
      -43.95242
     ],
     [
      -19.814337,
      -43.952239
     ],
     [
      -19.814445,
      -43.952132
     ],
     [
      -19.814457,
      -43.952121
     ]
    ]
   },
   {
    "distance_m": 42,
    "duration_s": 33,
    "path": [
     [
      -19.814457,
      -43.952121
     ],
     [
      -19.814497,
      -43.952081
     ],
     [
      -19.814501,
      -43.952028
     ],
     [
      -19.814354,
      -43.951788
     ]
    ]
   },
   {
    "distance_m": 778,
    "duration_s": 624,
    "path": [
     [
      -19.814354,
      -43.951788
     ],
     [
      -19.814501,
      -43.952028
     ],
     [
      -19.814497,
      -43.952081
     ],
     [
      -19.814445,
      -43.952132
     ],
     [
      -19.814337,
      -43.952239
     ],
     [
      -19.814156,
      -43.95242
     ],
     [
      -19.814309,
      -43.952602
     ],
     [
      -19.814648,
      -43.952803
     ],
     [
      -19.814726,
      -43.952839
     ],
     [
      -19.814825,
      -43.952837
     ],
     [
      -19.814942,
      -43.952813
     ],
     [
      -19.815342,
      -43.952547
     ],
     [
      -19.814387,
      -43.950794
     ],
     [
      -19.814997,
      -43.950483
     ],
     [
      -19.81547,
      -43.951437
     ],
     [
      -19.815618,
      -43.951577
     ],
     [
      -19.815796,
      -43.951681
     ],
     [
      -19.815864,
      -43.95081
     ]
    ]
   },
   {
    "distance_m": 140,
    "duration_s": 112,
    "path": [
     [
      -19.815864,
      -43.95081
     ],
     [
      -19.815796,
      -43.951681
     ],
     [
      -19.816236,
      -43.951706
     ]
    ]
   },
   {
    "distance_m": 189,
    "duration_s": 151,
    "path": [
     [
      -19.816236,
      -43.951706
     ],
     [
      -19.815796,
      -43.951681
     ],
     [
      -19.815618,
      -43.951577
     ],
     [
      -19.81547,
      -43.951437
     ],
     [
      -19.815719,
      -43.951851
     ],
     [
      -19.815747,
      -43.951942
     ],
     [
      -19.815741,
      -43.952049
     ],
     [
      -19.815719,
      -43.952266
     ]
    ]
   },
   {
    "distance_m": 51,
    "duration_s": 40,
    "path": [
     [
      -19.815719,
      -43.952266
     ],
     [
      -19.815716,
      -43.952297
     ],
     [
      -19.815733,
      -43.952509
     ],
     [
      -19.815778,
      -43.952683
     ],
     [
      -19.815802,
      -43.952736
     ]
    ]
   },
   {
    "distance_m": 108,
    "duration_s": 87,
    "path": [
     [
      -19.815802,
      -43.952736
     ],
     [
      -19.815836,
      -43.952809
     ],
     [
      -19.815939,
      -43.952895
     ],
     [
      -19.81631,
      -43.952967
     ],
     [
      -19.816344,
      -43.952552
     ]
    ]
   },
   {
    "distance_m": 33,
    "duration_s": 26,
    "path": [
     [
      -19.816344,
      -43.952552
     ],
     [
      -19.816318,
      -43.952867
     ]
    ]
   },
   {
    "distance_m": 32,
    "duration_s": 25,
    "path": [
     [
      -19.816318,
      -43.952867
     ],
     [
      -19.81631,
      -43.952967
     ],
     [
      -19.816295,
      -43.953169
     ]
    ]
   },
   {
    "distance_m": 9,
    "duration_s": 7,
    "path": [
     [
      -19.816295,
      -43.953169
     ],
     [
      -19.816289,
      -43.953254
     ]
    ]
   },
   {
    "distance_m": 20,
    "duration_s": 16,
    "path": [
     [
      -19.816289,
      -43.953254
     ],
     [
      -19.816274,
      -43.953449
     ]
    ]
   },
   {
    "distance_m": 246,
    "duration_s": 197,
    "path": [
     [
      -19.816274,
      -43.953449
     ],
     [
      -19.816262,
      -43.953608
     ],
     [
      -19.817016,
      -43.953164
     ],
     [
      -19.817149,
      -43.953327
     ],
     [
      -19.817765,
      -43.954082
     ],
     [
      -19.817796,
      -43.954136
     ]
    ]
   },
   {
    "distance_m": 132,
    "duration_s": 106,
    "path": [
     [
      -19.817796,
      -43.954136
     ],
     [
      -19.817765,
      -43.954082
     ],
     [
      -19.817149,
      -43.953327
     ],
     [
      -19.817321,
      -43.953232
     ]
    ]
   },
   {
    "distance_m": 118,
    "duration_s": 94,
    "path": [
     [
      -19.817321,
      -43.953232
     ],
     [
      -19.817149,
      -43.953327
     ],
     [
      -19.817016,
      -43.953164
     ],
     [
      -19.817612,
      -43.952848
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.817612,
      -43.952848
     ]
    ]
   },
   {
    "distance_m": 123,
    "duration_s": 98,
    "path": [
     [
      -19.817612,
      -43.952848
     ],
     [
      -19.817016,
      -43.953164
     ],
     [
      -19.81696,
      -43.953024
     ],
     [
      -19.816989,
      -43.952711
     ]
    ]
   },
   {
    "distance_m": 187,
    "duration_s": 149,
    "path": [
     [
      -19.816989,
      -43.952711
     ],
     [
      -19.817075,
      -43.951789
     ],
     [
      -19.816412,
      -43.951716
     ],
     [
      -19.8164,
      -43.951866
     ]
    ]
   },
   {
    "distance_m": 36,
    "duration_s": 29,
    "path": [
     [
      -19.8164,
      -43.951866
     ],
     [
      -19.816412,
      -43.951716
     ],
     [
      -19.816433,
      -43.951522
     ]
    ]
   },
   {
    "distance_m": 183,
    "duration_s": 146,
    "path": [
     [
      -19.816433,
      -43.951522
     ],
     [
      -19.816412,
      -43.951716
     ],
     [
      -19.817075,
      -43.951789
     ],
     [
      -19.817153,
      -43.950949
     ]
    ]
   },
   {
    "distance_m": 2,
    "duration_s": 1,
    "path": [
     [
      -19.817153,
      -43.950949
     ],
     [
      -19.817152,
      -43.950964
     ]
    ]
   },
   {
    "distance_m": 32,
    "duration_s": 26,
    "path": [
     [
      -19.817152,
      -43.950964
     ],
     [
      -19.817123,
      -43.951272
     ]
    ]
   },
   {
    "distance_m": 219,
    "duration_s": 175,
    "path": [
     [
      -19.817123,
      -43.951272
     ],
     [
      -19.817075,
      -43.951789
     ],
     [
      -19.817703,
      -43.951881
     ],
     [
      -19.817786,
      -43.950988
     ]
    ]
   },
   {
    "distance_m": 17,
    "duration_s": 14,
    "path": [
     [
      -19.817786,
      -43.950988
     ],
     [
      -19.817771,
      -43.951151
     ]
    ]
   },
   {
    "distance_m": 131,
    "duration_s": 104,
    "path": [
     [
      -19.817771,
      -43.951151
     ],
     [
      -19.817703,
      -43.951881
     ],
     [
      -19.818052,
      -43.951919
     ],
     [
      -19.818186,
      -43.951936
     ]
    ]
   },
   {
    "distance_m": 44,
    "duration_s": 35,
    "path": [
     [
      -19.818186,
      -43.951936
     ],
     [
      -19.818583,
      -43.951986
     ]
    ]
   },
   {
    "distance_m": 25,
    "duration_s": 20,
    "path": [
     [
      -19.818583,
      -43.951986
     ],
     [
      -19.818629,
      -43.952023
     ],
     [
      -19.818655,
      -43.952079
     ],
     [
      -19.818658,
      -43.952133
     ],
     [
      -19.818649,
      -43.952196
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.818649,
      -43.952196
     ]
    ]
   },
   {
    "distance_m": 43,
    "duration_s": 35,
    "path": [
     [
      -19.818649,
      -43.952196
     ],
     [
      -19.818639,
      -43.952259
     ],
     [
      -19.818503,
      -43.952357
     ],
     [
      -19.81843,
      -43.952401
     ],
     [
      -19.818357,
      -43.952441
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.818357,
      -43.952441
     ]
    ]
   },
   {
    "distance_m": 108,
    "duration_s": 86,
    "path": [
     [
      -19.818357,
      -43.952441
     ],
     [
      -19.817861,
      -43.952712
     ],
     [
      -19.81794,
      -43.952889
     ],
     [
      -19.81814,
      -43.95277
     ]
    ]
   },
   {
    "distance_m": 32,
    "duration_s": 26,
    "path": [
     [
      -19.81814,
      -43.95277
     ],
     [
      -19.818392,
      -43.95262
     ]
    ]
   },
   {
    "distance_m": 58,
    "duration_s": 48,
    "path": [
     [
      -19.818392,
      -43.95262
     ],
     [
      -19.818509,
      -43.95255
     ],
     [
      -19.818617,
      -43.952485
     ],
     [
      -19.818704,
      -43.952451
     ],
     [
      -19.818877,
      -43.952421
     ]
    ]
   },
   {
    "distance_m": 0,
    "duration_s": 0,
    "path": [
     [
      -19.818877,
      -43.952421
     ]
    ]
   },
   {
    "distance_m": 1205,
    "duration_s": 974,
    "path": [
     [
      -19.818877,
      -43.952421
     ],
     [
      -19.818704,
      -43.952451
     ],
     [
      -19.818617,
      -43.952485
     ],
     [
      -19.818509,
      -43.95255
     ],
     [
      -19.81794,
      -43.952889
     ],
     [
      -19.817861,
      -43.952712
     ],
     [
      -19.81843,
      -43.952401
     ],
     [
      -19.818503,
      -43.952357
     ],
     [
      -19.818639,
      -43.952259
     ],
     [
      -19.818658,
      -43.952133
     ],
     [
      -19.818655,
      -43.952079
     ],
     [
      -19.818629,
      -43.952023
     ],
     [
      -19.818583,
      -43.951986
     ],
     [
      -19.818052,
      -43.951919
     ],
     [
      -19.817703,
      -43.951881
     ],
     [
      -19.81783,
      -43.95052
     ],
     [
      -19.817975,
      -43.95038
     ],
     [
      -19.81807,
      -43.950346
     ],
     [
      -19.818157,
      -43.950329
     ],
     [
      -19.818518,
      -43.950488
     ],
     [
      -19.818639,
      -43.950583
     ],
     [
      -19.819328,
      -43.951122
     ],
     [
      -19.819323,
      -43.951174
     ],
     [
      -19.819318,
      -43.951222
     ],
     [
      -19.820032,
      -43.951794
     ],
     [
      -19.820062,
      -43.951817
     ],
     [
      -19.820152,
      -43.951787
     ],
     [
      -19.82111,
      -43.952724
     ],
     [
      -19.8211,
      -43.952759
     ],
     [
      -19.821082,
      -43.952792
     ],
     [
      -19.821046,
      -43.952819
     ],
     [
      -19.82098,
      -43.952844
     ],
     [
      -19.820871,
      -43.952834
     ],
     [
      -19.82077,
      -43.95284
     ],
     [
      -19.820705,
      -43.952844
     ],
     [
      -19.820651,
      -43.952848
     ],
     [
      -19.820329,
      -43.952883
     ],
     [
      -19.819823,
      -43.953088
     ],
     [
      -19.819466,
      -43.953225
     ],
     [
      -19.819518,
      -43.953381
     ],
     [
      -19.819401,
      -43.95325
     ]
    ]
   },
   {
    "distance_m": 53,
    "duration_s": 43,
    "path": [
     [
      -19.819401,
      -43.95325
     ],
     [
      -19.819518,
      -43.953381
     ],
     [
      -19.819466,
      -43.953225
     ],
     [
      -19.819612,
      -43.953169
     ]
    ]
   },
   {
    "distance_m": 8,
    "duration_s": 6,
    "path": [
     [
      -19.819612,
      -43.953169
     ],
     [
      -19.819546,
      -43.953194
     ]
    ]
   },
   {
    "distance_m": 1,
    "duration_s": 1,
    "path": [
     [
      -19.819546,
      -43.953194
     ],
     [
      -19.819558,
      -43.95319
     ]
    ]
   },
   {
    "distance_m": 149,
    "duration_s": 119,
    "path": [
     [
      -19.819558,
      -43.95319
     ],
     [
      -19.819466,
      -43.953225
     ],
     [
      -19.819518,
      -43.953381
     ],
     [
      -19.819988,
      -43.953754
     ],
     [
      -19.82006,
      -43.953816
     ],
     [
      -19.820389,
      -43.954071
     ]
    ]
   },
   {
    "distance_m": 61,
    "duration_s": 49,
    "path": [
     [
      -19.820389,
      -43.954071
     ],
     [
      -19.820578,
      -43.954217
     ],
     [
      -19.820516,
      -43.954546
     ]
    ]
   },
   {
    "distance_m": 116,
    "duration_s": 93,
    "path": [
     [
      -19.820516,
      -43.954546
     ],
     [
      -19.820407,
      -43.955121
     ],
     [
      -19.82045,
      -43.95513
     ],
     [
      -19.820586,
      -43.955169
     ],
     [
      -19.820669,
      -43.955209
     ],
     [
      -19.820824,
      -43.955376
     ]
    ]
   },
   {
    "distance_m": 37,
    "duration_s": 30,
    "path": [
     [
      -19.820824,
      -43.955376
     ],
     [
      -19.820848,
      -43.955401
     ],
     [
      -19.820649,
      -43.95564
     ]
    ]
   },
   {
    "distance_m": 69,
    "duration_s": 55,
    "path": [
     [
      -19.820649,
      -43.95564
     ],
     [
      -19.820848,
      -43.955401
     ],
     [
      -19.820669,
      -43.955209
     ],
     [
      -19.820607,
      -43.955179
     ]
    ]
   },
   {
    "distance_m": 38,
    "duration_s": 31,
    "path": [
     [
      -19.820607,
      -43.955179
     ],
     [
      -19.820586,
      -43.955169
     ],
     [
      -19.82045,
      -43.95513
     ],
     [
      -19.820407,
      -43.955121
     ],
     [
      -19.820269,
      -43.95511
     ]
    ]
   },
   {
    "distance_m": 272,
    "duration_s": 217,
    "path": [
     [
      -19.820269,
      -43.95511
     ],
     [
      -19.82015,
      -43.955101
     ],
     [
      -19.818906,
      -43.955039
     ],
     [
      -19.818909,
      -43.955366
     ],
     [
      -19.818984,
      -43.95552
     ],
     [
      -19.819116,
      -43.955643
     ],
     [
      -19.819326,
      -43.955863
     ],
     [
      -19.819458,
      -43.955927
     ]
    ]
   },
   {
    "distance_m": 21,
    "duration_s": 17,
    "path": [
     [
      -19.819458,
      -43.955927
     ],
     [
      -19.819326,
      -43.955863
     ],
     [
      -19.819295,
      -43.95583
     ]
    ]
   },
   {
    "distance_m": 145,
    "duration_s": 116,
    "path": [
     [
      -19.819295,
      -43.95583
     ],
     [
      -19.819116,
      -43.955643
     ],
     [
      -19.818984,
      -43.95552
     ],
     [
      -19.818909,
      -43.955366
     ],
     [
      -19.818906,
      -43.955039
     ],
     [
      -19.819314,
      -43.955059
     ]
    ]
   },
   {
    "distance_m": 8,
    "duration_s": 7,
    "path": [
     [
      -19.819314,
      -43.955059
     ],
     [
      -19.819237,
      -43.955056
     ]
    ]
   },
   {
    "distance_m": 82,
    "duration_s": 66,
    "path": [
     [
      -19.819237,
      -43.955056
     ],
     [
      -19.818906,
      -43.955039
     ],
     [
      -19.818931,
      -43.954605
     ]
    ]
   },
   {
    "distance_m": 82,
    "duration_s": 66,
    "path": [
     [
      -19.818931,
      -43.954605
     ],
     [
      -19.818906,
      -43.955039
     ],
     [
      -19.818762,
      -43.955075
     ],
     [
      -19.818588,
      -43.955136
     ]
    ]
   },
   {
    "distance_m": 150,
    "duration_s": 120,
    "path": [
     [
      -19.818588,
      -43.955136
     ],
     [
      -19.818374,
      -43.955212
     ],
     [
      -19.817821,
      -43.955406
     ],
     [
      -19.818058,
      -43.955925
     ]
    ]
   },
   {
    "distance_m": 200,
    "duration_s": 160,
    "path": [
     [
      -19.818058,
      -43.955925
     ],
     [
      -19.817821,
      -43.955406
     ],
     [
      -19.817126,
      -43.955704
     ],
     [
      -19.816817,
      -43.955895
     ],
     [
      -19.8167,
      -43.955995
     ]
    ]
   },
   {
    "distance_m": 79,
    "duration_s": 63,
    "path": [
     [
      -19.8167,
      -43.955995
     ],
     [
      -19.816817,
      -43.955895
     ],
     [
      -19.817122,
      -43.956399
     ]
    ]
   },
   {
    "distance_m": 24,
    "duration_s": 20,
    "path": [
     [
      -19.817122,
      -43.956399
     ],
     [
      -19.817241,
      -43.956595
     ]
    ]
   },
   {
    "distance_m": 58,
    "duration_s": 46,
    "path": [
     [
      -19.817241,
      -43.956595
     ],
     [
      -19.817324,
      -43.956732
     ],
     [
      -19.817254,
      -43.956826
     ],
     [
      -19.817133,
      -43.95706
     ]
    ]
   },
   {
    "distance_m": 83,
    "duration_s": 66,
    "path": [
     [
      -19.817133,
      -43.95706
     ],
     [
      -19.817254,
      -43.956826
     ],
     [
      -19.817324,
      -43.956732
     ],
     [
      -19.817536,
      -43.95707
     ]
    ]
   },
   {
    "distance_m": 59,
    "duration_s": 47,
    "path": [
     [
      -19.817536,
      -43.95707
     ],
     [
      -19.817831,
      -43.95754
     ]
    ]
   },
   {
    "distance_m": 7,
    "duration_s": 5,
    "path": [
     [
      -19.817831,
      -43.95754
     ],
     [
      -19.817798,
      -43.957486
     ]
    ]
   },
   {
    "distance_m": 18,
    "duration_s": 14,
    "path": [
     [
      -19.817798,
      -43.957486
     ],
     [
      -19.817877,
      -43.957613
     ],
     [
      -19.817887,
      -43.957628
     ]
    ]
   },
   {
    "distance_m": 44,
    "duration_s": 35,
    "path": [
     [
      -19.817887,
      -43.957628
     ],
     [
      -19.818062,
      -43.95788
     ],
     [
      -19.818142,
      -43.957948
     ]
    ]
   },
   {
    "distance_m": 93,
    "duration_s": 75,
    "path": [
     [
      -19.818142,
      -43.957948
     ],
     [
      -19.81825,
      -43.958005
     ],
     [
      -19.8185,
      -43.958105
     ],
     [
      -19.818496,
      -43.958132
     ],
     [
      -19.818499,
      -43.958158
     ],
     [
      -19.81851,
      -43.958183
     ],
     [
      -19.818528,
      -43.958202
     ],
     [
      -19.818551,
      -43.958215
     ],
     [
      -19.818576,
      -43.95822
     ],
     [
      -19.818601,
      -43.958217
     ],
     [
      -19.818701,
      -43.958489
     ]
    ]
   },
   {
    "distance_m": 5,
    "duration_s": 4,
    "path": [
     [
      -19.818701,
      -43.958489
     ],
     [
      -19.818717,
      -43.958533
     ]
    ]
   },
   {
    "distance_m": 90,
    "duration_s": 72,
    "path": [
     [
      -19.818717,
      -43.958533
     ],
     [
      -19.818601,
      -43.958217
     ],
     [
      -19.818624,
      -43.958205
     ],
     [
      -19.818643,
      -43.958185
     ],
     [
      -19.818655,
      -43.95816
     ],
     [
      -19.818659,
      -43.958133
     ],
     [
      -19.818655,
      -43.958106
     ],
     [
      -19.818643,
      -43.958081
     ],
     [
      -19.818624,
      -43.958062
     ],
     [
      -19.8186,
      -43.95805
     ],
     [
      -19.818678,
      -43.957765
     ]
    ]
   },
   {
    "distance_m": 5,
    "duration_s": 4,
    "path": [
     [
      -19.818678,
      -43.957765
     ],
     [
      -19.818689,
      -43.957723
     ]
    ]
   },
   {
    "distance_m": 687,
    "duration_s": 550,
    "path": [
     [
      -19.818689,
      -43.957723
     ],
     [
      -19.8186,
      -43.95805
     ],
     [
      -19.818624,
      -43.958062
     ],
     [
      -19.818643,
      -43.958081
     ],
     [
      -19.818655,
      -43.958106
     ],
     [
      -19.818659,
      -43.958133
     ],
     [
      -19.818655,
      -43.95816
     ],
     [
      -19.818643,
      -43.958185
     ],
     [
      -19.818624,
      -43.958205
     ],
     [
      -19.818601,
      -43.958217
     ],
     [
      -19.818735,
      -43.958581
     ],
     [
      -19.818997,
      -43.959268
     ],
     [
      -19.81916,
      -43.959416
     ],
     [
      -19.819324,
      -43.959603
     ],
     [
      -19.819528,
      -43.959464
     ],
     [
      -19.819719,
      -43.959441
     ],
     [
      -19.819707,
      -43.959267
     ],
     [
      -19.819729,
      -43.959189
     ],
     [
      -19.819746,
      -43.959175
     ],
     [
      -19.819821,
      -43.959112
     ],
     [
      -19.819942,
      -43.959021
     ],
     [
      -19.82018,
      -43.958841
     ],
     [
      -19.820369,
      -43.958699
     ],
     [
      -19.82041,
      -43.958668
     ],
     [
      -19.820617,
      -43.958512
     ],
     [
      -19.820994,
      -43.958229
     ],
     [
      -19.820577,
      -43.95814
     ],
     [
      -19.820305,
      -43.958082
     ],
     [
      -19.820244,
      -43.958069
     ],
     [
      -19.820018,
      -43.958079
     ],
     [
      -19.819808,
      -43.958087
     ],
     [
      -19.819772,
      -43.958075
     ],
     [
      -19.819752,
      -43.958045
     ],
     [
      -19.819766,
      -43.957847
     ],
     [
      -19.819782,
      -43.957611
     ],
     [
      -19.820011,
      -43.957607
     ]
    ]
   }
  ]
 }
};
