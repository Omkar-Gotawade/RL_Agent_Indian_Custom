"""
Case database: 60 synthetic Bills of Entry for the CBIC Customs RL Environment.
Seed = 42. DO NOT MODIFY this file.

Distribution:
  - clean:  20 cases (no anomalies, GREEN channel)
  - easy:   20 cases (1 anomaly, ORANGE/RED)
  - medium: 12 cases (2-3 anomalies)
  - hard:    8 cases (3+ high-severity anomalies, RED channel)

Total: 60 cases
"""
from __future__ import annotations

import random
from typing import List, Tuple

from environment.models import (
    AnomalyType,
    CargoManifest,
    CaseMetadata,
    InspectionChannel,
)

# ---------------------------------------------------------------------------
# Helper: build a clean case (no anomalies, GREEN)
# ---------------------------------------------------------------------------

def _clean(
    rng: random.Random,
    idx: int,
    port: str = "JNPT",
) -> Tuple[CargoManifest, CaseMetadata]:
    iec = f"IEC{1000 + idx:04d}"
    val = rng.uniform(5_000, 80_000)
    wt = rng.uniform(100, 5_000)
    commodity_pool = [
        "Cotton Yarn", "Polypropylene Granules", "Electronic Components",
        "Auto Parts", "Textile Machinery", "Paper Reels", "PVC Pipes",
        "Industrial Bearings", "Ceramic Tiles", "Pharmaceutical Raw Materials",
    ]
    hs_pool = [
        "5205.11", "3902.10", "8542.31", "8708.10", "8445.11",
        "4802.55", "3917.31", "8482.10", "6907.21", "2933.39",
    ]
    origin_pool = [
        "China", "Germany", "USA", "South Korea", "Taiwan",
        "Japan", "Netherlands", "Singapore", "Malaysia", "Vietnam",
    ]
    c_idx = rng.randint(0, len(commodity_pool) - 1)
    manifest = CargoManifest(
        boe_number=f"BOE{2024000 + idx:07d}",
        importer_name=f"Importer {idx:03d} Pvt Ltd",
        iec_code=iec,
        iec_age_months=rng.randint(24, 180),
        country_of_origin=origin_pool[c_idx % len(origin_pool)],
        commodity=commodity_pool[c_idx],
        hs_code=hs_pool[c_idx % len(hs_pool)],
        declared_weight_kg=round(wt, 2),
        declared_value_inr=round(val * 83.0, 2),
        market_value_inr=round(val * 83.0 * rng.uniform(0.95, 1.05), 2),
        previous_violations=0,
        related_party=False,
        related_party_disclosed=False,
        routing_countries=[origin_pool[c_idx % len(origin_pool)], "India"],
        port_of_entry=port,
        exporter_name=f"Exporter {idx:03d} Co.",
        container_count=rng.randint(1, 4),
        volume_cbm=round(wt / rng.uniform(150, 250), 2),
        invoice_number=f"INV-{2024000 + idx}",
    )
    meta = CaseMetadata(
        case_id=f"CLEAN-{idx:03d}",
        difficulty="clean",
        true_anomalies=[],
        correct_channel=InspectionChannel.GREEN,
        duty_gap_inr=None,
        explanation="No anomalies. Goods, value, and documents are consistent.",
    )
    return manifest, meta


# ---------------------------------------------------------------------------
# Build the full 60-case database
# ---------------------------------------------------------------------------

def _build_cases(seed: int = 42) -> List[Tuple[CargoManifest, CaseMetadata]]:
    rng = random.Random(seed)
    cases: List[Tuple[CargoManifest, CaseMetadata]] = []

    ports = ["JNPT", "Mundra", "Chennai", "Kolkata"]

    # ------------------------------------------------------------------
    # 20 CLEAN cases
    # ------------------------------------------------------------------
    for i in range(20):
        port = ports[i % len(ports)]
        cases.append(_clean(rng, idx=i + 1, port=port))

    # ------------------------------------------------------------------
    # 20 EASY cases — exactly 1 anomaly each
    # ------------------------------------------------------------------
    easy_anomalies = [
        # (AnomalyType, channel, duty_gap_inr, explanation)
        (AnomalyType.SEVERE_UNDERVALUATION, InspectionChannel.ORANGE, 4_50_000,
         "Declared value 40% below benchmark. Possible undervaluation."),
        (AnomalyType.HIGH_RISK_ORIGIN, InspectionChannel.ORANGE, None,
         "Country of origin flagged in CBIC risk matrix."),
        (AnomalyType.HS_CODE_RISK, InspectionChannel.ORANGE, None,
         "HS code associated with mis-declaration risk."),
        (AnomalyType.NEW_IEC_HIGH_VALUE, InspectionChannel.ORANGE, None,
         "IEC registered < 6 months ago importing high-value goods."),
        (AnomalyType.SUSPICIOUS_ROUTING, InspectionChannel.ORANGE, None,
         "Goods routed through multiple transshipment hubs."),
        (AnomalyType.WEIGHT_VOLUME_MISMATCH, InspectionChannel.ORANGE, None,
         "Declared weight inconsistent with declared volume."),
        (AnomalyType.UNDISCLOSED_RELATED_PARTY, InspectionChannel.ORANGE, 2_20_000,
         "Related-party transaction not disclosed on bill of entry."),
        (AnomalyType.REPEAT_VIOLATOR, InspectionChannel.RED, None,
         "Importer has 3+ past violations. Mandatory RED channel."),
        (AnomalyType.SEVERE_UNDERVALUATION, InspectionChannel.ORANGE, 6_80_000,
         "Declared value 50% below market."),
        (AnomalyType.HIGH_RISK_ORIGIN, InspectionChannel.ORANGE, None,
         "Origin country under enhanced surveillance."),
        (AnomalyType.HS_CODE_RISK, InspectionChannel.ORANGE, None,
         "HS code used for prohibited goods in past cases."),
        (AnomalyType.NEW_IEC_HIGH_VALUE, InspectionChannel.ORANGE, None,
         "New importer, first shipment exceeds USD 1 million."),
        (AnomalyType.SUSPICIOUS_ROUTING, InspectionChannel.ORANGE, None,
         "Transshipment via sanctioned jurisdiction."),
        (AnomalyType.WEIGHT_VOLUME_MISMATCH, InspectionChannel.RED, None,
         "Weight-to-volume ratio physically impossible."),
        (AnomalyType.UNDISCLOSED_RELATED_PARTY, InspectionChannel.ORANGE, 1_10_000,
         "Exporter is a subsidiary of importer — not disclosed."),
        (AnomalyType.REPEAT_VIOLATOR, InspectionChannel.RED, None,
         "Active COFEPOSA against IEC holder."),
        (AnomalyType.SEVERE_UNDERVALUATION, InspectionChannel.ORANGE, 3_40_000,
         "Invoice value inconsistent with NIDB data."),
        (AnomalyType.HS_CODE_RISK, InspectionChannel.ORANGE, None,
         "Possible dual-use goods requiring DGFT NOC."),
        (AnomalyType.HIGH_RISK_ORIGIN, InspectionChannel.ORANGE, None,
         "Port of loading on CBIC watch list."),
        (AnomalyType.NEW_IEC_HIGH_VALUE, InspectionChannel.ORANGE, None,
         "IEC < 3 months old. Unusual CIF value pattern."),
    ]

    commodity_names = [
        "LED Lighting Fixtures", "Stainless Steel Screws", "Polymer Beads",
        "Mobile Phone Components", "Hydraulic Pumps", "Dye Intermediates",
        "Microcontroller Chips", "Transformer Cores", "Rubber Seals",
        "Optical Fibres", "Aluminium Profiles", "Ball Bearings",
        "Chemical Solvents", "Printed Circuit Boards", "Electric Motors",
        "Steel Wire Ropes", "Capacitors", "PET Granules",
        "Solar Panel Cells", "Industrial Filters",
    ]
    hs_codes = [
        "9405.40", "7318.15", "3904.10", "8517.12", "8413.50",
        "3204.19", "8542.32", "8504.21", "4016.93", "9001.10",
        "7604.10", "8482.10", "2901.10", "8534.00", "8501.10",
        "7312.10", "8532.21", "3907.60", "8541.40", "8421.39",
    ]
    risk_origins = [
        "China", "UAE", "Hong Kong", "Malaysia", "Singapore",
        "Turkey", "Indonesia", "Bangladesh", "Cambodia", "Vietnam",
        "China", "UAE", "Hong Kong", "Malaysia", "Singapore",
        "Turkey", "Indonesia", "Bangladesh", "Cambodia", "Vietnam",
    ]
    routing_sets = [
        ["China", "Malaysia", "India"],
        ["Bangladesh", "India"],
        ["China", "Hong Kong", "India"],
        ["China", "India"],
        ["Turkey", "UAE", "India"],
        ["Vietnam", "Singapore", "India"],
        ["Indonesia", "India"],
        ["Cambodia", "Singapore", "India"],
        ["UAE", "India"],
        ["Malaysia", "India"],
        ["China", "Vietnam", "India"],
        ["China", "UAE", "India"],
        ["Hong Kong", "Malaysia", "India"],
        ["Taiwan", "Singapore", "India"],
        ["USA", "UAE", "India"],
        ["Turkey", "India"],
        ["Indonesia", "Malaysia", "India"],
        ["Bangladesh", "Singapore", "India"],
        ["Cambodia", "Vietnam", "India"],
        ["Vietnam", "India"],
    ]

    for i, (anom, channel, duty_gap, expl) in enumerate(easy_anomalies):
        base_val = rng.uniform(50_000, 500_000)
        if anom == AnomalyType.SEVERE_UNDERVALUATION:
            declared_val = round(base_val * rng.uniform(0.35, 0.55), 2)
            market_val = round(base_val, 2)
        else:
            declared_val = round(base_val, 2)
            market_val = round(base_val * rng.uniform(0.95, 1.05), 2)

        wt = rng.uniform(200, 10_000)
        if anom == AnomalyType.WEIGHT_VOLUME_MISMATCH:
            vol = round(wt / rng.uniform(0.5, 5), 2)  # physically inconsistent
        else:
            vol = round(wt / rng.uniform(150, 250), 2)

        iec_age = 2 if anom == AnomalyType.NEW_IEC_HIGH_VALUE else rng.randint(24, 180)
        prev_viol = rng.randint(3, 7) if anom == AnomalyType.REPEAT_VIOLATOR else 0
        related = anom == AnomalyType.UNDISCLOSED_RELATED_PARTY
        disclosed = False  # always undisclosed

        manifest = CargoManifest(
            boe_number=f"BOE{2025000 + i + 1:07d}",
            importer_name=f"Easy Importer {i + 1:03d} Ltd",
            iec_code=f"IEC{5000 + i:04d}",
            iec_age_months=iec_age,
            country_of_origin=risk_origins[i],
            commodity=commodity_names[i],
            hs_code=hs_codes[i],
            declared_weight_kg=round(wt, 2),
            declared_value_inr=round(declared_val * 83.0, 2),
            market_value_inr=round(market_val * 83.0, 2),
            previous_violations=prev_viol,
            related_party=related,
            related_party_disclosed=disclosed,
            routing_countries=routing_sets[i],
            port_of_entry=ports[i % len(ports)],
            exporter_name=f"Easy Exporter {i + 1:03d} Co.",
            container_count=rng.randint(1, 6),
            volume_cbm=vol,
            invoice_number=f"EINV-{2025000 + i + 1}",
        )
        meta = CaseMetadata(
            case_id=f"EASY-{i + 1:03d}",
            difficulty="easy",
            true_anomalies=[anom],
            correct_channel=channel,
            duty_gap_inr=duty_gap,
            explanation=expl,
        )
        cases.append((manifest, meta))

    # ------------------------------------------------------------------
    # 12 MEDIUM cases — 2-3 anomalies
    # ------------------------------------------------------------------
    medium_specs = [
        # (anomalies, channel, duty_gap, explanation)
        (
            [AnomalyType.SEVERE_UNDERVALUATION, AnomalyType.HIGH_RISK_ORIGIN],
            InspectionChannel.RED, 12_00_000,
            "Low declared value from high-risk origin.",
        ),
        (
            [AnomalyType.WEIGHT_VOLUME_MISMATCH, AnomalyType.SUSPICIOUS_ROUTING],
            InspectionChannel.RED, None,
            "Physical impossibility in weight/volume from circuitous route.",
        ),
        (
            [AnomalyType.NEW_IEC_HIGH_VALUE, AnomalyType.UNDISCLOSED_RELATED_PARTY],
            InspectionChannel.RED, 8_50_000,
            "New IEC, related party, large value — classic evasion profile.",
        ),
        (
            [AnomalyType.REPEAT_VIOLATOR, AnomalyType.HS_CODE_RISK],
            InspectionChannel.RED, None,
            "Known violator using risk HS codes.",
        ),
        (
            [AnomalyType.SEVERE_UNDERVALUATION, AnomalyType.SUSPICIOUS_ROUTING, AnomalyType.HS_CODE_RISK],
            InspectionChannel.RED, 22_00_000,
            "Three-factor evasion: value, routing and HS anomalies.",
        ),
        (
            [AnomalyType.HIGH_RISK_ORIGIN, AnomalyType.NEW_IEC_HIGH_VALUE],
            InspectionChannel.RED, None,
            "High-risk country, brand-new IEC, large CIF.",
        ),
        (
            [AnomalyType.WEIGHT_VOLUME_MISMATCH, AnomalyType.SEVERE_UNDERVALUATION],
            InspectionChannel.RED, 9_80_000,
            "Both weight and value anomalies — probable concealment.",
        ),
        (
            [AnomalyType.UNDISCLOSED_RELATED_PARTY, AnomalyType.SEVERE_UNDERVALUATION],
            InspectionChannel.RED, 15_00_000,
            "Transfer pricing manipulation via related party.",
        ),
        (
            [AnomalyType.SUSPICIOUS_ROUTING, AnomalyType.HIGH_RISK_ORIGIN, AnomalyType.HS_CODE_RISK],
            InspectionChannel.RED, None,
            "Origin, routing and HS all flagged.",
        ),
        (
            [AnomalyType.REPEAT_VIOLATOR, AnomalyType.SEVERE_UNDERVALUATION],
            InspectionChannel.RED, 18_00_000,
            "Repeat violator continuing value fraud.",
        ),
        (
            [AnomalyType.NEW_IEC_HIGH_VALUE, AnomalyType.SUSPICIOUS_ROUTING],
            InspectionChannel.RED, None,
            "New IEC routing through 4 countries.",
        ),
        (
            [AnomalyType.WEIGHT_VOLUME_MISMATCH, AnomalyType.HIGH_RISK_ORIGIN, AnomalyType.UNDISCLOSED_RELATED_PARTY],
            InspectionChannel.RED, 7_50_000,
            "Weight fraud, risk country, undisclosed related party.",
        ),
    ]

    for i, (anomalies, channel, duty_gap, expl) in enumerate(medium_specs):
        base_val = rng.uniform(100_000, 1_000_000)
        if AnomalyType.SEVERE_UNDERVALUATION in anomalies:
            declared_val = round(base_val * rng.uniform(0.30, 0.50), 2)
            market_val = round(base_val, 2)
        else:
            declared_val = round(base_val, 2)
            market_val = round(base_val * rng.uniform(0.95, 1.05), 2)

        wt = rng.uniform(500, 20_000)
        if AnomalyType.WEIGHT_VOLUME_MISMATCH in anomalies:
            vol = round(wt / rng.uniform(0.3, 3), 2)
        else:
            vol = round(wt / rng.uniform(150, 250), 2)

        iec_age = rng.randint(1, 5) if AnomalyType.NEW_IEC_HIGH_VALUE in anomalies else rng.randint(24, 180)
        prev_viol = rng.randint(3, 8) if AnomalyType.REPEAT_VIOLATOR in anomalies else 0
        related = AnomalyType.UNDISCLOSED_RELATED_PARTY in anomalies

        routing = (
            ["China", "Malaysia", "UAE", "India"]
            if AnomalyType.SUSPICIOUS_ROUTING in anomalies
            else ["China", "India"]
        )
        origin = "Iran" if AnomalyType.HIGH_RISK_ORIGIN in anomalies else "Germany"
        hs = "8543.70" if AnomalyType.HS_CODE_RISK in anomalies else "7326.90"

        manifest = CargoManifest(
            boe_number=f"BOE{2026000 + i + 1:07d}",
            importer_name=f"Medium Importer {i + 1:03d} Pvt Ltd",
            iec_code=f"IEC{7000 + i:04d}",
            iec_age_months=iec_age,
            country_of_origin=origin,
            commodity=f"Medium Commodity {i + 1}",
            hs_code=hs,
            declared_weight_kg=round(wt, 2),
            declared_value_inr=round(declared_val * 83.0, 2),
            market_value_inr=round(market_val * 83.0, 2),
            previous_violations=prev_viol,
            related_party=related,
            related_party_disclosed=False,
            routing_countries=routing,
            port_of_entry=ports[i % len(ports)],
            exporter_name=f"Medium Exporter {i + 1:03d} GmbH",
            container_count=rng.randint(2, 10),
            volume_cbm=vol,
            invoice_number=f"MINV-{2026000 + i + 1}",
        )
        meta = CaseMetadata(
            case_id=f"MEDIUM-{i + 1:03d}",
            difficulty="medium",
            true_anomalies=anomalies,
            correct_channel=channel,
            duty_gap_inr=duty_gap,
            explanation=expl,
        )
        cases.append((manifest, meta))

    # ------------------------------------------------------------------
    # 8 HARD cases — 3+ high-severity anomalies, RED channel
    # ------------------------------------------------------------------
    hard_specs = [
        (
            [
                AnomalyType.REPEAT_VIOLATOR,
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.HIGH_RISK_ORIGIN,
                AnomalyType.SUSPICIOUS_ROUTING,
            ],
            InspectionChannel.RED, 45_00_000,
            "Maximum-risk profile: violator history, value fraud, origin, routing.",
        ),
        (
            [
                AnomalyType.WEIGHT_VOLUME_MISMATCH,
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.HS_CODE_RISK,
                AnomalyType.UNDISCLOSED_RELATED_PARTY,
            ],
            InspectionChannel.RED, 38_00_000,
            "Weight fraud, undervaluation, risk HS, and hidden related party.",
        ),
        (
            [
                AnomalyType.NEW_IEC_HIGH_VALUE,
                AnomalyType.HIGH_RISK_ORIGIN,
                AnomalyType.SUSPICIOUS_ROUTING,
                AnomalyType.HS_CODE_RISK,
            ],
            InspectionChannel.RED, None,
            "New IEC, risk country, circuitous routing, dual-use HS code.",
        ),
        (
            [
                AnomalyType.REPEAT_VIOLATOR,
                AnomalyType.WEIGHT_VOLUME_MISMATCH,
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.HIGH_RISK_ORIGIN,
            ],
            InspectionChannel.RED, 52_00_000,
            "Hard profile: all high-severity anomalies present.",
        ),
        (
            [
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.SUSPICIOUS_ROUTING,
                AnomalyType.UNDISCLOSED_RELATED_PARTY,
                AnomalyType.NEW_IEC_HIGH_VALUE,
            ],
            InspectionChannel.RED, 29_00_000,
            "Value manipulation via new company with hidden related party.",
        ),
        (
            [
                AnomalyType.HIGH_RISK_ORIGIN,
                AnomalyType.HS_CODE_RISK,
                AnomalyType.WEIGHT_VOLUME_MISMATCH,
                AnomalyType.REPEAT_VIOLATOR,
            ],
            InspectionChannel.RED, None,
            "Four anomalies: origin, HS, weight, violator.",
        ),
        (
            [
                AnomalyType.REPEAT_VIOLATOR,
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.UNDISCLOSED_RELATED_PARTY,
                AnomalyType.SUSPICIOUS_ROUTING,
                AnomalyType.HS_CODE_RISK,
            ],
            InspectionChannel.RED, 67_00_000,
            "Five-anomaly mega-evasion case.",
        ),
        (
            [
                AnomalyType.NEW_IEC_HIGH_VALUE,
                AnomalyType.SEVERE_UNDERVALUATION,
                AnomalyType.HIGH_RISK_ORIGIN,
                AnomalyType.WEIGHT_VOLUME_MISMATCH,
                AnomalyType.SUSPICIOUS_ROUTING,
            ],
            InspectionChannel.RED, 43_00_000,
            "Full spectrum evasion: new IEC, low value, risk origin, weight fraud, routing.",
        ),
    ]

    for i, (anomalies, channel, duty_gap, expl) in enumerate(hard_specs):
        base_val = rng.uniform(500_000, 5_000_000)
        if AnomalyType.SEVERE_UNDERVALUATION in anomalies:
            declared_val = round(base_val * rng.uniform(0.20, 0.40), 2)
            market_val = round(base_val, 2)
        else:
            declared_val = round(base_val, 2)
            market_val = round(base_val * rng.uniform(0.95, 1.05), 2)

        wt = rng.uniform(1_000, 50_000)
        if AnomalyType.WEIGHT_VOLUME_MISMATCH in anomalies:
            vol = round(wt / rng.uniform(0.1, 2), 2)
        else:
            vol = round(wt / rng.uniform(150, 250), 2)

        iec_age = rng.randint(1, 4) if AnomalyType.NEW_IEC_HIGH_VALUE in anomalies else rng.randint(12, 60)
        prev_viol = rng.randint(4, 12) if AnomalyType.REPEAT_VIOLATOR in anomalies else 0
        related = AnomalyType.UNDISCLOSED_RELATED_PARTY in anomalies

        routing = ["China", "North Korea", "UAE", "Malaysia", "India"] \
            if AnomalyType.SUSPICIOUS_ROUTING in anomalies else ["China", "India"]
        origin = "North Korea" if AnomalyType.HIGH_RISK_ORIGIN in anomalies else "China"
        hs = "8803.30" if AnomalyType.HS_CODE_RISK in anomalies else "7601.10"

        manifest = CargoManifest(
            boe_number=f"BOE{2027000 + i + 1:07d}",
            importer_name=f"Hard Importer {i + 1:03d} International",
            iec_code=f"IEC{9000 + i:04d}",
            iec_age_months=iec_age,
            country_of_origin=origin,
            commodity=f"Hard Commodity {i + 1}",
            hs_code=hs,
            declared_weight_kg=round(wt, 2),
            declared_value_inr=round(declared_val * 83.0, 2),
            market_value_inr=round(market_val * 83.0, 2),
            previous_violations=prev_viol,
            related_party=related,
            related_party_disclosed=False,
            routing_countries=routing,
            port_of_entry=ports[i % len(ports)],
            exporter_name=f"Hard Exporter {i + 1:03d} Ltd",
            container_count=rng.randint(5, 20),
            volume_cbm=vol,
            invoice_number=f"HINV-{2027000 + i + 1}",
        )
        meta = CaseMetadata(
            case_id=f"HARD-{i + 1:03d}",
            difficulty="hard",
            true_anomalies=anomalies,
            correct_channel=channel,
            duty_gap_inr=duty_gap,
            explanation=expl,
        )
        cases.append((manifest, meta))

    return cases


# Module-level singleton — built once at import time
_CASES: List[Tuple[CargoManifest, CaseMetadata]] = _build_cases(seed=42)


def get_all_cases() -> List[Tuple[CargoManifest, CaseMetadata]]:
    """Return the full list of (manifest, metadata) tuples."""
    return _CASES


def get_case_by_id(case_id: str) -> Tuple[CargoManifest, CaseMetadata]:
    """Look up a case by its metadata case_id."""
    for manifest, meta in _CASES:
        if meta.case_id == case_id:
            return manifest, meta
    raise KeyError(f"No case found with id={case_id!r}")
