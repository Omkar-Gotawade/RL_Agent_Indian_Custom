"""
Graders for the three CBIC Customs Inspection tasks.

Task 1 — AnomalyDetectionGrader   : severity-weighted recall scoring
Task 2 — ChannelAssignmentGrader  : tiered proximity + cross-consistency
Task 3 — SCNGrader                : 5-component manifest-aware grader
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from environment.models import (
    ANOMALY_SEVERITY,
    AnomalyType,
    CargoManifest,
    CaseMetadata,
    InspectionChannel,
)

# ---------------------------------------------------------------------------
# Channel ordering (used for proximity calculation)
# ---------------------------------------------------------------------------
_CHANNEL_ORDER = {
    InspectionChannel.GREEN: 0,
    InspectionChannel.ORANGE: 1,
    InspectionChannel.RED: 2,
}

# ---------------------------------------------------------------------------
# Anomaly → keyword mapping for SCN grader
# ---------------------------------------------------------------------------
ANOMALY_KEYWORDS: Dict[AnomalyType, List[str]] = {
    AnomalyType.WEIGHT_VOLUME_MISMATCH: [
        "weight", "volume", "mismatch", "cubic", "density",
        "inconsistent", "discrepancy", "declared weight",
    ],
    AnomalyType.SEVERE_UNDERVALUATION: [
        "undervaluation", "undervalued", "value", "transaction value",
        "customs value", "NIDB", "market price", "benchmark",
        "section 14", "valuation rules",
    ],
    AnomalyType.SUSPICIOUS_ROUTING: [
        "routing", "transshipment", "transit", "circuitous",
        "country of origin", "port of loading", "re-routing",
    ],
    AnomalyType.NEW_IEC_HIGH_VALUE: [
        "IEC", "importer-exporter code", "new importer",
        "registration", "high value", "first shipment",
    ],
    AnomalyType.HIGH_RISK_ORIGIN: [
        "high risk", "risk", "origin", "country of origin",
        "surveillance", "CBIC risk", "watch list",
    ],
    AnomalyType.UNDISCLOSED_RELATED_PARTY: [
        "related party", "related-party", "disclosure",
        "transaction value", "transfer pricing", "arms length",
        "rule 3(3)", "related persons",
    ],
    AnomalyType.REPEAT_VIOLATOR: [
        "violation", "violator", "previous", "repeat",
        "prior", "offence", "COFEPOSA", "adjudication",
    ],
    AnomalyType.HS_CODE_RISK: [
        "HS code", "tariff", "classification", "mis-declaration",
        "prohibited", "restricted", "dual-use",
    ],
}

# Valid Customs Act 1962 section numbers accepted in SCN grader
_VALID_SECTIONS: Set[str] = {"14", "111", "112", "113", "114", "114A", "127", "46", "47", "18"}

# Regex patterns for SCN grader
_SECTION_PATTERN = re.compile(r"[Ss]ection\s+(\d{1,3}[A-Za-z]?)")
_DEMAND_PATTERN = re.compile(
    r"(?:Rs\.?|INR|USD)\s*[\d,]+(?:\.\d+)?\s*(?:crore|lakh|thousand)?",
    re.IGNORECASE,
)
_LARGE_NUMBER_PATTERN = re.compile(r"\b\d{5,}\b")
_ENFORCEMENT_KEYWORDS = re.compile(
    r"\b(?:confiscate|confiscation|penalty|demand|duty|recover|show cause|adjudicate|forfeiture)\b",
    re.IGNORECASE,
)


# ===========================================================================
# Task 1 — AnomalyDetectionGrader
# ===========================================================================

class AnomalyDetectionGrader:
    """Severity-weighted recall grader for anomaly detection."""

    def grade(
        self,
        predicted_anomalies: List[str],
        metadata: CaseMetadata,
    ) -> Tuple[float, Dict[str, Any]]:
        """
        Returns (reward, details_dict).

        Algorithm:
          1. Normalise predictions → AnomalyType set; track invalids.
          2. Compute TP/FP/FN sets.
          3. Clean case: reward=1.0 if no FPs, else max(0, 1.0 - 0.15*fp_count).
          4. Anomaly case: severity-weighted recall minus FP penalty.
        """
        # --- Step 1: normalise predictions ---
        valid_predicted: Set[AnomalyType] = set()
        invalid_predictions: List[str] = []

        for pred in predicted_anomalies:
            try:
                valid_predicted.add(AnomalyType(pred))
            except ValueError:
                invalid_predictions.append(pred)

        true_anomalies: Set[AnomalyType] = set(metadata.true_anomalies)

        # --- Step 2: TP / FP / FN ---
        true_positives = valid_predicted & true_anomalies
        false_positives = valid_predicted - true_anomalies
        false_negatives = true_anomalies - valid_predicted

        # --- Step 3 & 4: compute reward ---
        weighted_recall: Optional[float] = None

        if not true_anomalies:
            # Clean case
            fp_count = len(false_positives)
            reward = 1.0 if fp_count == 0 else max(0.0, 1.0 - 0.15 * fp_count)
        else:
            total_weight = sum(ANOMALY_SEVERITY.get(a, 1.0) for a in true_anomalies)
            tp_weight = sum(ANOMALY_SEVERITY.get(a, 1.0) for a in true_positives)
            weighted_recall = tp_weight / total_weight if total_weight > 0 else 0.0

            fp_weight = sum(ANOMALY_SEVERITY.get(a, 1.0) for a in false_positives)
            weighted_fp_penalty = 0.15 * fp_weight

            reward = max(0.0, min(1.0, weighted_recall - weighted_fp_penalty))

        details: Dict[str, Any] = {
            "true_positives": sorted(a.value for a in true_positives),
            "false_positives": sorted(a.value for a in false_positives),
            "false_negatives": sorted(a.value for a in false_negatives),
            "invalid_predictions": invalid_predictions,
            "weighted_recall": round(weighted_recall, 4) if weighted_recall is not None else None,
            "total_true_anomalies": len(true_anomalies),
        }

        return round(reward, 4), details


# ===========================================================================
# Task 2 — ChannelAssignmentGrader
# ===========================================================================

class ChannelAssignmentGrader:
    """Proximity-based channel assignment grader with cross-consistency check."""

    def grade(
        self,
        assigned_channel: str,
        metadata: CaseMetadata,
        agent_anomalies: List[str],
    ) -> Tuple[float, str, Dict[str, Any]]:
        """
        Returns (reward, feedback, details).

        Scoring matrix:
          Exact match                                    → 1.0
          One tier too strict                            → 0.6
          One tier too lenient (anomalies present)       → 0.25
          One tier too lenient (clean case)              → 0.5
          Two tiers too lenient (GREEN when RED correct) → 0.1
          Two tiers too strict (RED when GREEN correct)  → 0.25
          Invalid channel string                         → 0.0
        """
        # Try to parse assigned channel
        try:
            channel = InspectionChannel(assigned_channel.upper())
        except (ValueError, AttributeError):
            details = {
                "assigned_channel": assigned_channel,
                "correct_channel": metadata.correct_channel.value,
                "delta": None,
                "consistency_penalty_applied": False,
            }
            return 0.0, f"Invalid channel '{assigned_channel}'. Must be GREEN, ORANGE, or RED.", details

        correct = metadata.correct_channel
        assigned_idx = _CHANNEL_ORDER[channel]
        correct_idx = _CHANNEL_ORDER[correct]
        # delta > 0 → agent assigned a STRICTER channel than required (GREEN=0, RED=2)
        # delta < 0 → agent assigned a MORE LENIENT channel than required
        delta = correct_idx - assigned_idx
        has_anomalies = len(metadata.true_anomalies) > 0

        if delta == 0:
            reward = 1.0
            feedback = f"Correct channel: {correct.value}."
        elif delta == -1:
            # one tier too strict (e.g. RED when ORANGE correct)
            reward = 0.6
            feedback = f"One tier too strict. Assigned {channel.value}, correct is {correct.value}."
        elif delta == 1:
            # one tier too lenient (e.g. ORANGE when RED correct)
            if has_anomalies:
                reward = 0.25
                feedback = f"One tier too lenient. Assigned {channel.value}, correct is {correct.value}."
            else:
                reward = 0.5
                feedback = f"One tier too strict for a clean case. Assigned {channel.value}, correct is {correct.value}."
        elif delta == 2:
            # two tiers too lenient (GREEN when RED correct)
            reward = 0.1
            feedback = f"Severely too lenient. Assigned GREEN when {correct.value} required."
        elif delta == -2:
            # two tiers too strict (RED when GREEN correct)
            reward = 0.25
            feedback = f"Severely too strict. Assigned RED for a clean/low-risk case."
        else:
            reward = 0.0
            feedback = f"Unexpected channel delta={delta}."

        # --- Cross-consistency check ---
        consistency_penalty_applied = False
        critical_flagged: List[str] = []
        for a in agent_anomalies:
            try:
                a_type = AnomalyType(a)
                if ANOMALY_SEVERITY.get(a_type, 1.0) >= 1.3:
                    critical_flagged.append(a)
            except ValueError:
                pass

        if critical_flagged and channel in (InspectionChannel.GREEN, InspectionChannel.ORANGE):
            reward = max(0.0, reward - 0.20)
            feedback += (
                " Consistency penalty: critical anomalies flagged but lenient channel assigned."
            )
            consistency_penalty_applied = True

        details = {
            "assigned_channel": channel.value,
            "correct_channel": correct.value,
            "delta": delta,
            "critical_anomalies_flagged": critical_flagged,
            "consistency_penalty_applied": consistency_penalty_applied,
        }

        return round(reward, 4), feedback, details


# ===========================================================================
# Task 3 — SCNGrader
# ===========================================================================

class SCNGrader:
    """Five-component manifest-aware SCN grader."""

    def grade(
        self,
        scn_text: str,
        manifest: CargoManifest,
        metadata: CaseMetadata,
        agent_anomalies: List[str],
    ) -> Tuple[float, str, Dict[str, Any]]:
        """
        Returns (reward, feedback, details).

        5 components:
          25% — Manifest-specific facts cited
          25% — Legal section numbers
          20% — Anomaly coverage
          20% — Enforcement action + demand amount
          10% — Length and structure
        """
        text_lower = scn_text.lower()

        # ----------------------------------------------------------------
        # Component 1 (25%): Manifest-specific facts cited
        # ----------------------------------------------------------------
        facts_to_check = {
            "declared_value_inr": str(int(manifest.declared_value_inr)),
            "market_value_inr": (
                str(int(manifest.market_value_inr)) if manifest.market_value_inr is not None else None
            ),
            "declared_weight_kg": str(int(manifest.declared_weight_kg)),
            "iec_age_months": str(manifest.iec_age_months),
        }

        cited_count = 0
        cited_facts: List[str] = []
        missing_facts: List[str] = []

        for fact_name, fact_val in facts_to_check.items():
            if fact_val is not None and fact_val in scn_text:
                cited_count += 1
                cited_facts.append(fact_name)
            else:
                missing_facts.append(fact_name)

        facts_score = min(cited_count / 2, 1.0)

        # ----------------------------------------------------------------
        # Component 2 (25%): Legal section numbers
        # ----------------------------------------------------------------
        section_hits = _SECTION_PATTERN.findall(scn_text)
        valid_section_hits = [s for s in section_hits if s in _VALID_SECTIONS]
        unique_valid_sections = list(dict.fromkeys(valid_section_hits))  # preserve order, deduplicate
        legal_score = min(len(unique_valid_sections) / 2, 1.0)

        # ----------------------------------------------------------------
        # Component 3 (20%): Anomaly coverage
        # ----------------------------------------------------------------
        if not agent_anomalies:
            anomaly_score = 1.0
            covered_anomalies: List[str] = []
            uncovered_anomalies: List[str] = []
        else:
            covered_anomalies = []
            uncovered_anomalies = []
            for anom_str in agent_anomalies:
                try:
                    anom_type = AnomalyType(anom_str)
                    keywords = ANOMALY_KEYWORDS.get(anom_type, [])
                    if any(kw.lower() in text_lower for kw in keywords):
                        covered_anomalies.append(anom_str)
                    else:
                        uncovered_anomalies.append(anom_str)
                except ValueError:
                    uncovered_anomalies.append(anom_str)

            anomaly_score = len(covered_anomalies) / len(agent_anomalies)

        # ----------------------------------------------------------------
        # Component 4 (20%): Enforcement action + demand amount
        # ----------------------------------------------------------------
        has_demand_figure = bool(
            _DEMAND_PATTERN.search(scn_text)
            or _LARGE_NUMBER_PATTERN.search(scn_text)
        )
        has_enforcement_keyword = bool(_ENFORCEMENT_KEYWORDS.search(scn_text))

        if has_demand_figure:
            enforcement_score = 1.0
        elif has_enforcement_keyword:
            enforcement_score = 0.5
        else:
            enforcement_score = 0.0

        # ----------------------------------------------------------------
        # Component 5 (10%): Length and structure
        # ----------------------------------------------------------------
        words = scn_text.split()
        word_count = len(words)
        paragraphs = [p.strip() for p in scn_text.split("\n") if p.strip()]
        paragraph_count = len(paragraphs)

        structure_score = 0.5 * (1 if word_count >= 150 else 0) + 0.5 * (1 if paragraph_count >= 3 else 0)

        # ----------------------------------------------------------------
        # Final weighted reward
        # ----------------------------------------------------------------
        reward = round(
            0.25 * facts_score
            + 0.25 * legal_score
            + 0.20 * anomaly_score
            + 0.20 * enforcement_score
            + 0.10 * structure_score,
            4,
        )

        feedback_parts = []
        if facts_score < 1.0:
            feedback_parts.append(f"Cite more manifest figures (cited {cited_count}/4).")
        if legal_score < 1.0:
            feedback_parts.append(f"Include more valid Customs Act sections (found {len(unique_valid_sections)}).")
        if anomaly_score < 1.0:
            feedback_parts.append(f"Cover anomalies: {uncovered_anomalies} not addressed.")
        if enforcement_score < 1.0:
            feedback_parts.append("Include a specific duty/penalty demand figure.")
        if structure_score < 1.0:
            feedback_parts.append(
                f"SCN too short or lacks paragraphs ({word_count} words, {paragraph_count} paragraphs)."
            )

        feedback = (
            "SCN graded successfully."
            if not feedback_parts
            else "SCN feedback: " + " ".join(feedback_parts)
        )

        details: Dict[str, Any] = {
            "facts_score": round(facts_score, 4),
            "legal_score": round(legal_score, 4),
            "anomaly_score": round(anomaly_score, 4),
            "enforcement_score": round(enforcement_score, 4),
            "structure_score": round(structure_score, 4),
            "cited_facts": cited_facts,
            "missing_facts": missing_facts,
            "valid_sections_found": unique_valid_sections,
            "covered_anomalies": covered_anomalies,
            "uncovered_anomalies": uncovered_anomalies,
            "word_count": word_count,
            "paragraph_count": paragraph_count,
            "demand_figure_found": has_demand_figure,
            "enforcement_keyword_found": has_enforcement_keyword,
        }

        return reward, feedback, details
