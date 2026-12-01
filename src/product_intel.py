"""Product ingestion (Amazon ASIN/URL, Shopify JSON, Causal Bazaar payloads) & 10-bucket review defect engine.

Pure Python 3.15 stdlib only:
- Parses Amazon URLs / ASINs (`B0...`), Shopify product URLs (live `/products/<handle>.json` fetch),
  or keyword/category inputs.
- Ingests Causal Bazaar wholesale payloads (`treg:treg.amazon.product.detail`,
  `treg:serpapi.x.amazon-product`, `treg:treg.amazon.search.products`,
  `apify:laisidata/amazon-reviews-scraper`) cleanly.
- Provides clearly labeled `benchmark_catalog_estimate` fallbacks (`data_provenance`) when live
  marketplace payloads are not passed.
- Deterministic 10-bucket 1-to-3-star review defect clustering & factory BOM/QC upgrade spec generator.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib import parse as urllib_parse

from .http_probe import probe_http

_ASIN_URL_RE = re.compile(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE)
_ASIN_RAW_RE = re.compile(r"\b(B0[A-Z0-9]{8})\b", re.IGNORECASE)
_SHOPIFY_PRODUCT_RE = re.compile(r"/products/([a-zA-Z0-9._-]+)", re.IGNORECASE)
_HTML_STRIP_RE = re.compile(r"<[^>]+>")


BENCHMARK_PRESETS: Dict[str, Dict[str, Any]] = {
    "gan_charger_65w": {
        "preset_id": "gan_charger_65w",
        "asin": "B09C5RG6KV",
        "title": "65W 3-Port GaN USB-C PD Fast Wall Charger (Foldable Plug)",
        "category": "consumer_electronics",
        "hts_query": "8504.40",
        "hts_code": "8504.40.95",
        "retail_price_usd": 36.99,
        "fob_usd": 7.40,
        "unit_weight_kg": 0.16,
        "dimensions_in": [4.2, 2.8, 1.5],
        "rating": 4.4,
        "review_count": 4820,
        "monthly_units": 900,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Gets dangerously hot on 65W load", "body": "Charger overheats after 20 minutes charging my laptop and shuts off repeatedly. Battery charging drops out."},
            {"rating": 2, "title": "Heavy charger falls out of wall outlet", "body": "Prongs are loose and the plug slips right out of standard US wall sockets. Poor fit design."},
            {"rating": 1, "title": "USB-C port stopped working after 3 weeks", "body": "Top USB-C port died completely and cracked near the seam. Cheap plastic shell durability issue."},
            {"rating": 2, "title": "Box arrived crushed with no padding", "body": "Thin cardboard box was smashed in transit and plug prongs were bent on arrival."},
            {"rating": 3, "title": "Does not negotiate 65W with MacBook when 2 cables plugged", "body": "Power split drops to 30W when a second cable is attached, compatibility issue not explained in manual."},
            {"rating": 2, "title": "No USB-C cable included and vague manual", "body": "Missing 100W E-marker cable that photos implied, and instructions are tiny unreadable text."},
        ],
    },
    "insulated_tumbler_40oz": {
        "preset_id": "insulated_tumbler_40oz",
        "asin": "B0BQZ9419L",
        "title": "40oz Vacuum Insulated Stainless Steel Tumbler with Handle & Straw Lid",
        "category": "home_kitchen",
        "hts_query": "9617.00",
        "hts_code": "9617.00.30.00",
        "retail_price_usd": 34.95,
        "fob_usd": 5.80,
        "unit_weight_kg": 0.62,
        "dimensions_in": [10.6, 5.8, 4.2],
        "rating": 4.5,
        "review_count": 8310,
        "monthly_units": 1200,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Leaks everywhere if tilted in a bag", "body": "Silicone gasket around the lid is too thin so coffee leaks out around the straw hole and rim."},
            {"rating": 2, "title": "Powder coating chipped in first week", "body": "Paint started peeling and scratching off the stainless finish after two gentle hand washes."},
            {"rating": 1, "title": "Arrived dented at the bottom", "body": "No bubble wrap or foam insert inside the mailer box so the base arrived dented in transit."},
            {"rating": 2, "title": "Does not fit standard car cup holder", "body": "Base diameter is slightly too wide for my SUV cup holder despite listing claiming universal fit."},
            {"rating": 3, "title": "Metallic smell from lid rubber", "body": "Strong chemical rubber odor from the lid gasket even after washing twice."},
            {"rating": 2, "title": "Missing spare straw and brush", "body": "Package arrived missing the silicone straw tip and cleaning brush advertised in bullet points."},
        ],
    },
    "anc_earbuds_pro": {
        "preset_id": "anc_earbuds_pro",
        "asin": "B0C7X9N3P1",
        "title": "Hybrid ANC Wireless Bluetooth 5.4 Earbuds with 40H Charging Case",
        "category": "consumer_electronics",
        "hts_query": "8518.30",
        "hts_code": "8518.30.20",
        "retail_price_usd": 49.99,
        "fob_usd": 10.20,
        "unit_weight_kg": 0.14,
        "dimensions_in": [4.5, 3.8, 1.8],
        "rating": 4.2,
        "review_count": 2940,
        "monthly_units": 650,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Left earbud stops charging in case", "body": "Battery drains unevenly and charging pins lose contact after one month."},
            {"rating": 2, "title": "Bluetooth cuts out during calls", "body": "Frequent disconnect and pairing lag with iPhone and Windows laptop multipoint."},
            {"rating": 2, "title": "Ear tips slip out when jogging", "body": "Sizing of medium and large ear tips runs too small and feels uncomfortable."},
            {"rating": 1, "title": "Hinge on case snapped off", "body": "Cheap plastic lid hinge broke cleanly after a minor drop."},
            {"rating": 3, "title": "Touch controls are confusing", "body": "Setup manual is unclear and accidental touches constantly pause audio."},
        ],
    },
    "smart_pet_feeder": {
        "preset_id": "smart_pet_feeder",
        "asin": "B0D2M8K5W9",
        "title": "4L Wi-Fi Automatic Cat & Small Dog Feeder with Stainless Bowl",
        "category": "pet_supplies",
        "hts_query": "8509.80",
        "hts_code": "8509.80.50",
        "retail_price_usd": 64.99,
        "fob_usd": 15.50,
        "unit_weight_kg": 1.65,
        "dimensions_in": [13.2, 8.4, 8.2],
        "rating": 4.3,
        "review_count": 1760,
        "monthly_units": 400,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Wi-Fi app fails to pair on 5GHz router", "body": "Connectivity setup failed three times; only works on 2.4GHz and disconnects overnight."},
            {"rating": 2, "title": "Kibble jams the dispensing rotor", "body": "Plastic auger motor jammed on standard kibble and stopped dispensing while we were away."},
            {"rating": 2, "title": "Lid lock is weak and moisture gets in", "body": "Desiccant seal does not stay tight and food goes stale from humidity."},
            {"rating": 1, "title": "Power adapter missing from box", "body": "Box was missing the USB power brick and braided anti-chew cord."},
        ],
    },
    "silicone_air_fryer_liner": {
        "preset_id": "silicone_air_fryer_liner",
        "asin": "B0B5Z9H7K4",
        "title": "2-Pack Reusable Food-Grade Silicone Air Fryer Basket Liners (8-Inch)",
        "category": "home_kitchen",
        "hts_query": "3924.10",
        "hts_code": "3924.10.40.00",
        "retail_price_usd": 19.99,
        "fob_usd": 2.35,
        "unit_weight_kg": 0.34,
        "dimensions_in": [8.5, 8.5, 2.2],
        "rating": 4.4,
        "review_count": 6120,
        "monthly_units": 1500,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Strong plastic smell at 400F", "body": "Silicone gives off a harsh chemical odor in the air fryer even after baking off."},
            {"rating": 2, "title": "Walls collapse when lifting hot food", "body": "Silicone is too thin and floppy so grease spills out when lifting the handles."},
            {"rating": 2, "title": "Smaller than advertised 8 inches", "body": "Inner base is only 6.7 inches, sizing does not fit a 6-quart basket well."},
        ],
    },
    "tpe_yoga_mat_6mm": {
        "preset_id": "tpe_yoga_mat_6mm",
        "asin": "B08596L2M9",
        "title": "6mm Non-Slip Eco TPE Yoga Mat with Carrying Strap",
        "category": "sports_outdoors",
        "hts_query": "9506.91",
        "hts_code": "9506.91.00.30",
        "retail_price_usd": 29.99,
        "fob_usd": 4.60,
        "unit_weight_kg": 0.95,
        "dimensions_in": [24.2, 5.2, 5.2],
        "rating": 4.4,
        "review_count": 5180,
        "monthly_units": 1000,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Strong factory rubber smell out of wrap", "body": "Unbearable chemical odor when unrolled even after airing outside."},
            {"rating": 2, "title": "Edges curl and mat tears under shoes", "body": "Surface tore after two workouts and edges stay curled up."},
            {"rating": 2, "title": "Missing carrying strap in package", "body": "Strap shown in listing photos was not included in the box."},
        ],
    },
    "led_architect_lamp": {
        "preset_id": "led_architect_lamp",
        "asin": "B09375W5K2",
        "title": "Clamp LED Architect Desk Lamp with Stepless Dimming & USB Port",
        "category": "home_kitchen",
        "hts_query": "9405.21",
        "hts_code": "9405.21.80.10",
        "retail_price_usd": 42.99,
        "fob_usd": 8.90,
        "unit_weight_kg": 0.88,
        "dimensions_in": [16.5, 5.5, 2.8],
        "rating": 4.5,
        "review_count": 2840,
        "monthly_units": 600,
        "sample_negative_reviews": [
            {"rating": 1, "title": "Power adapter gets hot and flickers", "body": "After 30 minutes the LED flickers and the power brick gets too hot to touch."},
            {"rating": 2, "title": "Desk clamp slips on thick wood desk", "body": "Clamp opening is too small for a 2.2-inch desk edge and pads slip."},
            {"rating": 2, "title": "Box arrived crushed and arm bent", "body": "Packaging had thin foam so the swing arm hinge arrived bent in transit."},
        ],
    },
    "aluminum_laptop_stand": {
        "preset_id": "aluminum_laptop_stand",
        "asin": "B09V4L2H8T",
        "title": "Ergonomic Foldable CNC Aluminum Laptop Stand for 11-17 Inch Laptops",
        "category": "office_products",
        "hts_query": "7616.99",
        "hts_code": "7616.99.51",
        "retail_price_usd": 32.99,
        "fob_usd": 6.10,
        "unit_weight_kg": 0.78,
        "dimensions_in": [10.8, 9.2, 1.9],
        "rating": 4.6,
        "review_count": 3450,
        "monthly_units": 700,
        "sample_negative_reviews": [
            {"rating": 2, "title": "Hinge sags under 16-inch MacBook Pro", "body": "After two weeks the hinge tension loosened and drops down while typing."},
            {"rating": 2, "title": "Sharp aluminum edges scratched my wrist", "body": "Finish on the front lip has sharp burrs and rubber pads peeled off."},
            {"rating": 1, "title": "Missing hex wrench for hinge adjustment", "body": "No allen key included to tighten the joint and instructions were not in the box."},
        ],
    },
}


DEFECT_BUCKETS: Tuple[Dict[str, Any], ...] = (
    {
        "bucket_id": "packaging_transit_damage",
        "label": "Packaging & Transit Damage",
        "keywords": ("crushed", "dented", "smashed", "box", "packaging", "transit", "bent", "bubble wrap", "foam", "arrived broken", "damaged"),
        "upgrade_spec": "Upgrade outer retail box to 350gsm E-flute corrugated + molded pulp or EVA corner insert passing ISTA-3A 1.2m drop test.",
        "fob_delta_usd": 0.32,
        "aql_target": "AQL 1.0 Major / ISTA-3A carton drop check",
        "return_reduction_pct": 2.4,
    },
    {
        "bucket_id": "durability_structural_failure",
        "label": "Durability & Structural Failure",
        "keywords": ("broke", "snapped", "cracked", "hinge", "loose", "sags", "floppy", "collapse", "jammed", "stopped working", "died", "cheap plastic", "fragile", "torn"),
        "upgrade_spec": "Reinforce stress joints with glass-filled ABS/PC or thicker gauge metal wall (+0.4mm) and mandate 5,000-cycle fatigue QC testing.",
        "fob_delta_usd": 0.65,
        "aql_target": "AQL 1.0 Major / 5,000-cycle mechanical fatigue test",
        "return_reduction_pct": 3.5,
    },
    {
        "bucket_id": "power_battery_overheating",
        "label": "Power, Battery & Thermal Overheating",
        "keywords": ("hot", "overheat", "overheats", "battery", "drains", "charging", "shuts off", "voltage", "thermal", "burn", "spark", "watt", "power"),
        "upgrade_spec": "Add NTC thermistor potting compound + UL/ETL-certified GaN controller IC with active thermal throttling under 65C surface temp.",
        "fob_delta_usd": 0.85,
        "aql_target": "100% 4-hour full-load burn-in & Hi-Pot dielectric test",
        "return_reduction_pct": 4.0,
    },
    {
        "bucket_id": "leak_seal_moisture",
        "label": "Leakage, Gasket Seal & Moisture Ingress",
        "keywords": ("leak", "leaks", "leaking", "spill", "spills", "gasket", "seal", "moisture", "humidity", "waterproof", "drip", "stale"),
        "upgrade_spec": "Replace thin TPE ring with dual-lip food-grade platinum silicone gasket (Shore 50A) and 100% inverted vacuum/pressure leak test.",
        "fob_delta_usd": 0.28,
        "aql_target": "AQL 0.65 Critical / 30-min inverted 45-degree leak test",
        "return_reduction_pct": 3.2,
    },
    {
        "bucket_id": "sizing_fit_dimension_mismatch",
        "label": "Sizing, Fit & Dimensional Mismatch",
        "keywords": ("fit", "cup holder", "too wide", "too small", "too big", "sizing", "diameter", "inches", "falls out", "prongs", "slip out", "uncomfortable"),
        "upgrade_spec": "Re-tool contact geometry to standard US dimensional tolerances (e.g., <=74mm cup-holder base / UL-498 plug grip retention) + include multi-size fit kit.",
        "fob_delta_usd": 0.25,
        "aql_target": "Go/No-Go caliper gauge verification on 5% lot sample",
        "return_reduction_pct": 2.6,
    },
    {
        "bucket_id": "material_odor_finish",
        "label": "Material Quality, Odor & Surface Finish",
        "keywords": ("smell", "odor", "chemical", "peeling", "chipped", "scratch", "scratched", "paint", "finish", "burrs", "sharp", "rubber", "coating", "rust"),
        "upgrade_spec": "Mandate 4-hour post-cure bake for platinum silicone (zero VOC odor) or chamfered CNC edge deburring + 3H scratch-resistant powder coat.",
        "fob_delta_usd": 0.38,
        "aql_target": "ASTM D3359 cross-hatch adhesion + sensory odor check",
        "return_reduction_pct": 2.1,
    },
    {
        "bucket_id": "missing_parts_accessories",
        "label": "Missing Parts & Accessories",
        "keywords": ("missing", "not included", "no cable", "no allen", "spare", "brush", "wrench", "cord", "adapter missing", "incomplete"),
        "upgrade_spec": "Add check-weigher scale gate (+/-5g tolerance) at end of packing line and bundle the #1 requested accessory (cable/brush/hex key).",
        "fob_delta_usd": 0.45,
        "aql_target": "100% inline weight-verification gate prior to carton seal",
        "return_reduction_pct": 2.0,
    },
    {
        "bucket_id": "instructions_setup_usability",
        "label": "Instructions, Setup & Usability Friction",
        "keywords": ("manual", "instructions", "unclear", "unreadable", "confusing", "accidental", "touch", "setup", "tiny text", "guide"),
        "upgrade_spec": "Include illustrated 1-page Quick-Start Card (11pt English typography) + QR video walkthrough and tune capacitive touch debounce threshold.",
        "fob_delta_usd": 0.15,
        "aql_target": "Pre-shipment print proof & UX first-run check",
        "return_reduction_pct": 1.6,
    },
    {
        "bucket_id": "compatibility_connectivity",
        "label": "Compatibility & Wireless Connectivity",
        "keywords": ("bluetooth", "wi-fi", "wifi", "5ghz", "disconnect", "pairing", "lag", "compatibility", "macbook", "iphone", "multipoint", "negotiate", "router", "app"),
        "upgrade_spec": "Upgrade firmware/chipset to dual-band Wi-Fi or PD 3.1 PPS dynamic load-balancing profile with clear port-wattage laser engraving.",
        "fob_delta_usd": 0.70,
        "aql_target": "Multi-device interoperability test matrix (iOS/Android/macOS/Win)",
        "return_reduction_pct": 2.9,
    },
    {
        "bucket_id": "value_expectation_mismatch",
        "label": "Listing Claims & Value Expectation Mismatch",
        "keywords": ("advertised", "claimed", "photos", "overpriced", "misleading", "smaller than", "not worth", "expected", "disappointed", "false"),
        "upgrade_spec": "Align A+ listing infographics and box callouts with verified lab specs (exact wattage split, inner dimensions, and in-box contents checklist).",
        "fob_delta_usd": 0.10,
        "aql_target": "Listing-vs-golden-sample compliance signoff",
        "return_reduction_pct": 1.5,
    },
)


def extract_asin(text: str) -> Optional[str]:
    raw = (text or "").strip()
    if not raw:
        return None
    m = _ASIN_URL_RE.search(raw)
    if m:
        return m.group(1).upper()
    m2 = _ASIN_RAW_RE.search(raw)
    if m2:
        return m2.group(1).upper()
    return None


def _match_preset(query: str) -> Optional[Dict[str, Any]]:
    q = (query or "").strip().lower()
    if not q:
        return None
    if q in BENCHMARK_PRESETS:
        return dict(BENCHMARK_PRESETS[q])
    for preset in BENCHMARK_PRESETS.values():
        if preset["asin"].lower() == q:
            return dict(preset)
    best: Optional[Tuple[int, Dict[str, Any]]] = None
    tokens = [t for t in re.split(r"[^a-z0-9]+", q) if len(t) >= 2]
    for preset in BENCHMARK_PRESETS.values():
        hay = f"{preset['preset_id']} {preset['title']} {preset['category']}".lower()
        score = sum(len(t) for t in tokens if t in hay)
        if score > 0 and (best is None or score > best[0]):
            best = (score, preset)
    return dict(best[1]) if best is not None else None


def fetch_shopify_product(url: str, *, timeout: float = 12.0) -> Optional[Dict[str, Any]]:
    """Fetch live Shopify storefront product JSON (`/products/<handle>.json` with `/products.json` fallback)."""
    parsed = urllib_parse.urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    m = _SHOPIFY_PRODUCT_RE.search(parsed.path or "")
    if not m:
        return None
    handle = m.group(1).removesuffix(".json")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    json_url = f"{origin}/products/{handle}.json"
    prod: Optional[Dict[str, Any]] = None
    source_url = json_url

    resp = probe_http(
        json_url,
        method="GET",
        headers={"Accept": "application/json"},
        timeout=timeout,
        retries=0,
        strict_false_200=True,
    )
    if resp.ok:
        try:
            data = resp.json()
            if isinstance(data, dict) and isinstance(data.get("product"), dict):
                prod = data["product"]
        except json.JSONDecodeError:
            prod = None

    if prod is None:
        # Shopify CDN often rate-limits single-handle `.json` while serving `/products.json` at 200 OK.
        for page_limit in (30, 150):
            catalog_url = f"{origin}/products.json?limit={page_limit}"
            cat_resp = probe_http(
                catalog_url,
                method="GET",
                headers={"Accept": "application/json"},
                timeout=timeout,
                retries=0,
                strict_false_200=True,
            )
            if cat_resp.ok:
                try:
                    cat_data = cat_resp.json()
                    products = cat_data.get("products") if isinstance(cat_data, dict) else None
                    if isinstance(products, list):
                        for candidate in products:
                            if isinstance(candidate, dict) and str(candidate.get("handle") or "").lower() == handle.lower():
                                prod = candidate
                                source_url = catalog_url
                                break
                except json.JSONDecodeError:
                    prod = None
            if prod is not None:
                break

    if not isinstance(prod, dict):
        return None

    variants = prod.get("variants") if isinstance(prod.get("variants"), list) else []
    first_var = variants[0] if variants and isinstance(variants[0], dict) else {}
    price = _safe_float(first_var.get("price"), 29.99)
    grams = _safe_float(first_var.get("grams"), 0.0)
    weight_kg = round(grams / 1000.0, 3) if grams > 0 else 0.45
    title = str(prod.get("title") or handle.replace("-", " ").title()).strip()
    body_text = _HTML_STRIP_RE.sub(" ", str(prod.get("body_html") or "")).strip()
    product_type = str(prod.get("product_type") or "").strip().lower()

    return {
        "source_type": "shopify_url",
        "source_url": source_url,
        "data_provenance": "live_shopify_json",
        "title": title,
        "brand": str(prod.get("vendor") or "").strip(),
        "category": _infer_category(f"{title} {product_type}"),
        "retail_price_usd": round(price, 2),
        "fob_usd": round(max(1.5, price * 0.22), 2),
        "unit_weight_kg": weight_kg,
        "dimensions_in": [8.0, 5.5, 3.0],
        "rating": None,
        "review_count": 0,
        "description_excerpt": body_text[:400],
        "variants_count": len(variants),
        "reviews": [],
    }


def parse_bazaar_payload(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Normalize Causal Bazaar wholesale payloads (treg Amazon detail/search, serpapi Amazon, crawl4ai reviews)."""
    root: Mapping[str, Any] = payload
    if isinstance(payload.get("result"), Mapping):
        res_obj = payload["result"]
        if isinstance(res_obj.get("output"), Mapping):
            out_obj = res_obj["output"]
            if isinstance(out_obj.get("product"), Mapping):
                root = out_obj["product"]
            elif isinstance(out_obj.get("products"), list) and out_obj["products"] and isinstance(out_obj["products"][0], Mapping):
                root = out_obj["products"][0]
            else:
                root = out_obj
        else:
            root = res_obj
    elif isinstance(payload.get("data"), Mapping):
        root = payload["data"]
    elif isinstance(payload.get("product_results"), Mapping):
        root = payload["product_results"]
    elif isinstance(payload.get("product"), Mapping):
        root = payload["product"]

    title = str(
        root.get("product_title")
        or root.get("title")
        or payload.get("title")
        or "Imported Marketplace Product"
    ).strip()
    asin = str(root.get("asin") or payload.get("asin") or "").strip().upper() or None

    raw_price = (
        root.get("product_price")
        or root.get("extracted_price")
        or root.get("price")
        or payload.get("retail_price_usd")
    )
    price = _parse_money(raw_price, default=34.99)

    rating = _safe_float(
        root.get("product_star_rating") or root.get("rating") or payload.get("rating"),
        4.3,
    )
    raw_rev_count = (
        root.get("product_num_ratings")
        or root.get("reviews_count")
        or (root.get("reviews") if not isinstance(root.get("reviews"), list) else None)
        or payload.get("review_count")
    )
    review_count = int(_safe_float(raw_rev_count, 250.0))

    dims, weight_kg = _extract_dims_and_weight(root)
    cat_raw = str(
        root.get("category_path")
        or root.get("category")
        or payload.get("category")
        or title
    )
    category = _infer_category(cat_raw)

    reviews: List[Dict[str, Any]] = []
    for key in ("reviews", "rows", "top_reviews", "customer_reviews", "negative_reviews", "items"):
        cand = payload.get(key)
        if not isinstance(cand, list) and isinstance(payload.get("result"), Mapping):
            cand = payload["result"].get(key)
        if not isinstance(cand, list):
            cand = root.get(key)
        if isinstance(cand, list):
            for rev in cand:
                if isinstance(rev, Mapping):
                    reviews.append(
                        {
                            "rating": int(_safe_float(rev.get("rating") or rev.get("stars") or rev.get("ratingScore"), 2.0)),
                            "title": str(rev.get("title") or rev.get("reviewTitle") or "").strip(),
                            "body": str(rev.get("body") or rev.get("text") or rev.get("reviewDescription") or rev.get("comment") or "").strip(),
                        }
                    )
            if reviews:
                break

    fob = _safe_float(payload.get("fob_usd"), round(max(1.5, price * 0.22), 2))
    return {
        "source_type": "wholesale_bazaar_payload",
        "data_provenance": "wholesale_bazaar_payload",
        "asin": asin,
        "title": title,
        "brand": str(root.get("brand") or root.get("manufacturer") or "").strip(),
        "category": category,
        "retail_price_usd": round(price, 2),
        "fob_usd": round(fob, 2),
        "unit_weight_kg": round(weight_kg, 3),
        "dimensions_in": dims,
        "rating": round(rating, 2),
        "review_count": review_count,
        "reviews": reviews,
    }


def _safe_float(val: Any, default: float) -> float:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return float(val)
    m = re.search(r"-?\d+(?:\.\d+)?", str(val).replace(",", ""))
    return float(m.group(0)) if m else default


def _parse_money(val: Any, default: float = 29.99) -> float:
    if isinstance(val, Mapping):
        for k in ("value", "amount", "raw", "extracted"):
            if k in val:
                return _parse_money(val[k], default=default)
    parsed = _safe_float(val, default)
    return parsed if parsed > 0 else default


def _extract_dims_and_weight(root: Mapping[str, Any]) -> Tuple[List[float], float]:
    dims = [7.5, 5.0, 2.8]
    weight_kg = 0.42
    info = root.get("product_information") or root.get("specifications") or {}
    if isinstance(info, Mapping):
        dim_str = str(
            info.get("Package Dimensions")
            or info.get("Product Dimensions")
            or info.get("dimensions")
            or ""
        )
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", dim_str)]
        if len(nums) >= 3:
            dims = [round(nums[0], 2), round(nums[1], 2), round(nums[2], 2)]
        wt_str = str(info.get("Item Weight") or info.get("Weight") or info.get("weight") or "")
        if wt_str:
            wt_val = _safe_float(wt_str, 0.0)
            low = wt_str.lower()
            if wt_val > 0:
                if "ounce" in low or "oz" in low:
                    weight_kg = round(wt_val * 0.0283495, 3)
                elif "pound" in low or "lb" in low:
                    weight_kg = round(wt_val * 0.453592, 3)
                elif "gram" in low or " g" in low:
                    weight_kg = round(wt_val / 1000.0, 3)
                else:
                    weight_kg = round(wt_val, 3)
    return dims, max(0.05, weight_kg)


def _infer_category(text: str) -> str:
    low = (text or "").lower()
    mapping = (
        ("consumer_electronics", ("charger", "gan", "usb-c", "earbud", "headphone", "power bank", "battery", "speaker", "cable", "electronics")),
        ("cell_phone_accessories", ("phone case", "magsafe", "screen protector", "iphone")),
        ("pet_supplies", ("pet", "cat", "dog", "feeder", "collar", "leash", "litter")),
        ("apparel", ("shirt", "hoodie", "jacket", "legging", "dress", "apparel", "clothing", "sock")),
        ("footwear", ("shoe", "sneaker", "boot", "sandal", "footwear")),
        ("beauty_personal_care", ("serum", "skincare", "cosmetic", "makeup", "cream", "beauty")),
        ("sports_outdoors", ("yoga", "fitness", "dumbbell", "camping", "sport", "outdoor", "cycling")),
        ("toys_games", ("toy", "puzzle", "lego", "game", "plush")),
        ("office_products", ("laptop stand", "desk", "office", "monitor", "keyboard")),
        ("luggage_bags", ("backpack", "luggage", "bag", "duffel", "tote")),
        ("furniture", ("chair", "table", "shelf", "furniture", "cabinet")),
        ("home_kitchen", ("tumbler", "flask", "bottle", "kitchen", "air fryer", "silicone", "lamp", "home")),
    )
    for cat, kws in mapping:
        if any(k in low for k in kws):
            return cat
    return "home_kitchen"


def resolve_product_input(
    *,
    query: str = "",
    url: str = "",
    asin: str = "",
    preset: str = "",
    title: str = "",
    category: str = "",
    retail_price_usd: Optional[float] = None,
    fob_usd: Optional[float] = None,
    unit_weight_kg: Optional[float] = None,
    dimensions_in: Optional[Sequence[float]] = None,
    monthly_units: Optional[int] = None,
    hts_code: Optional[str] = None,
    reviews: Optional[Sequence[Mapping[str, Any]]] = None,
    bazaar_payload: Optional[Mapping[str, Any]] = None,
    allow_live_shopify: bool = True,
) -> Dict[str, Any]:
    """Normalize any product input into a canonical MarginRadar product profile with explicit provenance."""
    profile: Dict[str, Any] = {}

    if bazaar_payload and isinstance(bazaar_payload, Mapping):
        profile = parse_bazaar_payload(bazaar_payload)
    else:
        target_url = (url or "").strip()
        if not target_url and query.strip().startswith(("http://", "https://")):
            target_url = query.strip()

        if target_url and _SHOPIFY_PRODUCT_RE.search(target_url) and allow_live_shopify:
            shop = fetch_shopify_product(target_url)
            if shop is not None:
                profile = shop

        if not profile:
            found_asin = (asin or "").strip().upper() or extract_asin(target_url) or extract_asin(query)
            matched = (
                _match_preset(preset)
                or (_match_preset(found_asin) if found_asin else None)
                or _match_preset(query or title)
            )
            if matched is not None:
                profile = {
                    "source_type": "preset_or_asin_benchmark",
                    "data_provenance": "benchmark_catalog_estimate",
                    "preset_id": matched["preset_id"],
                    "asin": found_asin or matched["asin"],
                    "title": matched["title"],
                    "category": matched["category"],
                    "hts_code": matched["hts_code"],
                    "hts_query": matched["hts_query"],
                    "retail_price_usd": matched["retail_price_usd"],
                    "fob_usd": matched["fob_usd"],
                    "unit_weight_kg": matched["unit_weight_kg"],
                    "dimensions_in": list(matched["dimensions_in"]),
                    "rating": matched["rating"],
                    "review_count": matched["review_count"],
                    "monthly_units": matched["monthly_units"],
                    "reviews": list(matched["sample_negative_reviews"]),
                }
            else:
                clean_title = (title or query or target_url or "Custom Cross-Border SKU").strip()
                inferred_cat = (category or "").strip().lower() or _infer_category(clean_title)
                base_retail = float(retail_price_usd) if retail_price_usd is not None else 34.99
                base_fob = float(fob_usd) if fob_usd is not None else round(max(1.5, base_retail * 0.22), 2)
                profile = {
                    "source_type": "amazon_asin_estimate" if found_asin else "user_supplied",
                    "data_provenance": "user_supplied" if (retail_price_usd is not None or fob_usd is not None) else "benchmark_catalog_estimate",
                    "asin": found_asin,
                    "title": clean_title,
                    "category": inferred_cat,
                    "retail_price_usd": round(base_retail, 2),
                    "fob_usd": round(base_fob, 2),
                    "unit_weight_kg": 0.40,
                    "dimensions_in": [7.5, 5.0, 2.8],
                    "rating": 4.3,
                    "review_count": 320,
                    "monthly_units": 500,
                    "reviews": [],
                }

    # Explicit user overrides always take precedence.
    if title.strip():
        profile["title"] = title.strip()
    if category.strip():
        profile["category"] = category.strip().lower()
    if retail_price_usd is not None and float(retail_price_usd) > 0:
        profile["retail_price_usd"] = round(float(retail_price_usd), 2)
    if fob_usd is not None and float(fob_usd) > 0:
        profile["fob_usd"] = round(float(fob_usd), 2)
    if unit_weight_kg is not None and float(unit_weight_kg) > 0:
        profile["unit_weight_kg"] = round(float(unit_weight_kg), 3)
    if dimensions_in is not None and len(dimensions_in) == 3:
        profile["dimensions_in"] = [round(max(0.5, float(x)), 2) for x in dimensions_in]
    if monthly_units is not None and int(monthly_units) > 0:
        profile["monthly_units"] = int(monthly_units)
    elif "monthly_units" not in profile:
        profile["monthly_units"] = 500
    if hts_code and hts_code.strip():
        profile["hts_code"] = hts_code.strip()
    if reviews is not None and len(reviews) > 0:
        profile["reviews"] = [dict(r) for r in reviews]
        profile["reviews_provenance"] = "user_or_bazaar_supplied"
    else:
        profile["reviews_provenance"] = (
            "benchmark_sample_reviews" if profile.get("reviews") else "none_supplied"
        )

    return profile


def cluster_review_defects(
    reviews: Sequence[Mapping[str, Any]],
    *,
    product_title: str = "",
) -> Dict[str, Any]:
    """Deterministically cluster 1-to-3-star reviews into 10 engineering defect buckets & factory upgrade spec."""
    normalized: List[Dict[str, Any]] = []
    for raw in reviews:
        if isinstance(raw, str):
            normalized.append({"rating": 2, "title": "", "body": raw.strip()})
            continue
        if not isinstance(raw, Mapping):
            continue
        rating = int(_safe_float(raw.get("rating") or raw.get("stars"), 2.0))
        title = str(raw.get("title") or "").strip()
        body = str(raw.get("body") or raw.get("text") or raw.get("comment") or "").strip()
        if not title and not body:
            continue
        normalized.append({"rating": rating, "title": title, "body": body})

    negative_reviews = [r for r in normalized if r["rating"] <= 3]

    bucket_hits: Dict[str, Dict[str, Any]] = {}
    for b in DEFECT_BUCKETS:
        bucket_hits[b["bucket_id"]] = {
            "bucket_id": b["bucket_id"],
            "label": b["label"],
            "mention_count": 0,
            "share_pct": 0.0,
            "severity": "low",
            "matched_keywords": [],
            "sample_quotes": [],
            "upgrade_spec": b["upgrade_spec"],
            "estimated_fob_delta_usd": b["fob_delta_usd"],
            "aql_target": b["aql_target"],
            "expected_return_reduction_pct": b["return_reduction_pct"],
        }

    total_mentions = 0
    for rev in negative_reviews:
        hay = f"{rev['title']} {rev['body']}".lower()
        quote = (rev["title"] + ": " + rev["body"]).strip(": ")[:180]
        matched_any = False
        for b in DEFECT_BUCKETS:
            found_kws = [kw for kw in b["keywords"] if kw in hay]
            if found_kws:
                matched_any = True
                entry = bucket_hits[b["bucket_id"]]
                entry["mention_count"] += 1
                total_mentions += 1
                for kw in found_kws:
                    if kw not in entry["matched_keywords"]:
                        entry["matched_keywords"].append(kw)
                if len(entry["sample_quotes"]) < 2 and quote not in entry["sample_quotes"]:
                    entry["sample_quotes"].append(quote)
        if not matched_any:
            entry = bucket_hits["value_expectation_mismatch"]
            entry["mention_count"] += 1
            total_mentions += 1
            if len(entry["sample_quotes"]) < 2 and quote not in entry["sample_quotes"]:
                entry["sample_quotes"].append(quote)

    denom = max(1, len(negative_reviews))
    buckets_list = list(bucket_hits.values())
    for entry in buckets_list:
        cnt = int(entry["mention_count"])
        share = round((cnt / denom) * 100.0, 1) if negative_reviews else 0.0
        entry["share_pct"] = share
        if cnt == 0:
            entry["severity"] = "none"
        elif share >= 30.0 or cnt >= 3:
            entry["severity"] = "critical"
        elif share >= 15.0 or cnt >= 2:
            entry["severity"] = "high"
        else:
            entry["severity"] = "medium"

    active = [b for b in buckets_list if b["mention_count"] > 0]
    active.sort(key=lambda x: (-x["mention_count"], -x["expected_return_reduction_pct"], x["bucket_id"]))
    top_upgrades = active[:4]

    total_fob_delta = round(sum(float(b["estimated_fob_delta_usd"]) for b in top_upgrades), 2)
    est_return_drop = round(min(12.0, sum(float(b["expected_return_reduction_pct"]) for b in top_upgrades)), 1)
    est_star_lift = round(min(0.6, 0.12 * len(top_upgrades)), 2)

    factory_rfq_lines = [
        f"FACTORY UPGRADE RFQ SPEC — {product_title or 'Target SKU'}",
        f"Derived from {len(negative_reviews)} 1-to-3-star defect reviews across {len(active)} active defect buckets:",
    ]
    for idx, b in enumerate(top_upgrades, start=1):
        factory_rfq_lines.append(
            f"{idx}. [{b['label']}] ({b['mention_count']} mentions, {b['share_pct']}%) -> "
            f"{b['upgrade_spec']} | Est. FOB delta: +${b['estimated_fob_delta_usd']:.2f}/unit | QC: {b['aql_target']}"
        )

    return {
        "ok": True,
        "total_reviews_input": len(normalized),
        "negative_reviews_analyzed": len(negative_reviews),
        "total_defect_mentions": total_mentions,
        "bucket_taxonomy_size": len(DEFECT_BUCKETS),
        "active_bucket_count": len(active),
        "buckets": buckets_list,
        "top_defects": top_upgrades,
        "factory_upgrade_spec": {
            "recommended_upgrades": [
                {
                    "priority": idx,
                    "bucket_id": b["bucket_id"],
                    "label": b["label"],
                    "engineering_spec": b["upgrade_spec"],
                    "aql_inspection": b["aql_target"],
                    "estimated_fob_delta_usd": b["estimated_fob_delta_usd"],
                }
                for idx, b in enumerate(top_upgrades, start=1)
            ],
            "total_estimated_fob_delta_usd": total_fob_delta,
            "projected_return_rate_reduction_pct": est_return_drop,
            "projected_star_rating_lift": est_star_lift,
            "rfq_brief_text": "\n".join(factory_rfq_lines),
        },
    }
