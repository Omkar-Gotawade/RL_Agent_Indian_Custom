"""
inference.py — Agent runner for the CBIC Customs Inspection RL Environment.

Runs 3 independent task episodes sequentially using an OpenAI-compatible LLM.
Emits exact stdout format required for automated grading.

Usage:
    python inference.py

Environment variables:
    API_BASE_URL  — LLM router base URL (default: https://router.huggingface.co/v1)
    MODEL_NAME    — Model to use      (default: Qwen/Qwen2.5-72B-Instruct)
    HF_TOKEN      — HuggingFace token (required for router)
    SERVER_URL    — Environment server (default: http://localhost:7860)
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional

import httpx
from openai import OpenAI

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_BASE_URL: str = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME: str = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
HF_TOKEN: Optional[str] = os.getenv("HF_TOKEN")
if HF_TOKEN is None:
    raise ValueError("HF_TOKEN environment variable is required")
SERVER_URL: str = os.getenv("SERVER_URL", "http://localhost:7860")

# OpenAI-compatible client pointing to HuggingFace router
client = OpenAI(api_key=HF_TOKEN, base_url=API_BASE_URL)

# HTTP client for environment server calls
_HTTP_TIMEOUT = 90.0

# ---------------------------------------------------------------------------
# Task and step definitions
# ---------------------------------------------------------------------------
TASKS = [
    "manifest-anomaly-detection",
    "channel-assignment",
    "show-cause-notice",
]

# System prompts per step number
SYSTEM_PROMPTS: Dict[int, str] = {
    1: (
        "You are a CBIC customs risk intelligence officer. Analyze the cargo manifest "
        "and return ONLY valid JSON with no other text. The JSON must have exactly one "
        "key: 'anomalies' containing a list of anomaly type strings.\n"
        "Valid anomaly types: weight_volume_mismatch, severe_undervaluation, "
        "suspicious_routing, new_iec_high_value, high_risk_origin, "
        "undisclosed_related_party, repeat_violator, hs_code_risk\n"
        "Return [] if no anomalies detected.\n"
        'Example: {"anomalies": ["severe_undervaluation", "high_risk_origin"]}'
    ),
    2: (
        "You are a CBIC customs officer assigning examination channels. Based on the "
        "manifest and anomalies already detected, assign the correct channel.\n"
        'Return ONLY valid JSON: {"channel": "GREEN" | "ORANGE" | "RED"}\n'
        "GREEN = auto-clear (no anomalies). ORANGE = document check only. "
        "RED = mandatory physical inspection (serious anomalies found)."
    ),
    3: (
        "You are a senior CBIC customs officer drafting a Show Cause Notice. "
        "You MUST include:\n"
        "1. At least 2 specific numbers from the manifest (declared value, market "
        "value, weight, IEC age in months)\n"
        "2. At least 2 real Customs Act 1962 section numbers (valid: 14, 46, 47, "
        "111, 112, 113, 114, 114A, 127)\n"
        "3. A specific duty/penalty demand amount in INR or USD\n"
        "4. At least 3 paragraphs. Minimum 150 words.\n"
        'Return ONLY valid JSON: {"scn_text": "<full SCN text here>"}'
    ),
}

# Step → action name mapping
STEP_ACTION_NAMES: Dict[int, str] = {
    1: "detect_anomalies",
    2: "assign_channel",
    3: "draft_scn",
}

# Task → max steps mapping
TASK_STEPS: Dict[str, int] = {
    "manifest-anomaly-detection": 1,
    "channel-assignment": 2,
    "show-cause-notice": 3,
}

# ---------------------------------------------------------------------------
# Helper: safe JSON extraction
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Extract first JSON object from a string, with fallback regex."""
    # Try direct parse first
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find JSON object with regex
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return None


def _safe_defaults(step: int) -> Dict[str, Any]:
    """Return safe default values if LLM parsing completely fails."""
    if step == 1:
        return {"anomalies": []}
    elif step == 2:
        return {"channel": "ORANGE"}
    else:
        return {"scn_text": ""}


# ---------------------------------------------------------------------------
# Helper: call LLM
# ---------------------------------------------------------------------------

def _call_llm(system_prompt: str, user_prompt: str, step: int) -> Dict[str, Any]:
    """
    Call the LLM via OpenAI-compatible client.
    Retries once on parse failure. Returns safe defaults if both attempts fail.
    """
    for attempt in range(2):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=2048,
            )
            content = response.choices[0].message.content or ""
            parsed = _extract_json(content)
            if parsed is not None:
                return parsed
            # If first attempt fails, retry
            if attempt == 0:
                time.sleep(1)
        except Exception:
            if attempt == 0:
                time.sleep(2)

    return _safe_defaults(step)


# ---------------------------------------------------------------------------
# Helper: build step payload for /step endpoint
# ---------------------------------------------------------------------------

def _build_step_payload(step: int, llm_output: Dict[str, Any]) -> Dict[str, Any]:
    """Build the POST /step payload from LLM output."""
    if step == 1:
        anomalies = llm_output.get("anomalies", [])
        if not isinstance(anomalies, list):
            anomalies = []
        return {"task": "detect_anomalies", "anomalies": anomalies}
    elif step == 2:
        channel = llm_output.get("channel", "ORANGE")
        if not isinstance(channel, str):
            channel = "ORANGE"
        return {"task": "assign_channel", "channel": channel.upper()}
    else:
        scn = llm_output.get("scn_text", "")
        if not isinstance(scn, str):
            scn = ""
        return {"task": "draft_scn", "notice_text": scn}


# ---------------------------------------------------------------------------
# Helper: build user prompt from manifest + episode state
# ---------------------------------------------------------------------------

def _build_user_prompt(
    step: int,
    manifest: Dict[str, Any],
    detected_anomalies: Optional[List[str]] = None,
    assigned_channel: Optional[str] = None,
) -> str:
    """Compose the user message for each step."""
    manifest_lines = [
        "=== CARGO MANIFEST (Bill of Entry) ===",
        f"BOE Number: {manifest.get('boe_number', 'N/A')}",
        f"Importer: {manifest.get('importer_name', 'N/A')}",
        f"IEC Code: {manifest.get('iec_code', 'N/A')}",
        f"IEC Age (months): {manifest.get('iec_age_months', 'N/A')}",
        f"Country of Origin: {manifest.get('country_of_origin', 'N/A')}",
        f"Commodity: {manifest.get('commodity', 'N/A')}",
        f"HS Code: {manifest.get('hs_code', 'N/A')}",
        f"Declared Weight (kg): {manifest.get('declared_weight_kg', 'N/A')}",
        f"Declared Value (INR): {manifest.get('declared_value_inr', 'N/A')}",
        f"Market Value (INR): {manifest.get('market_value_inr', 'N/A')}",
        f"Previous Violations: {manifest.get('previous_violations', 0)}",
        f"Related Party: {manifest.get('related_party', False)}",
        f"Related Party Disclosed: {manifest.get('related_party_disclosed', False)}",
        f"Routing Countries: {', '.join(manifest.get('routing_countries', []))}",
        f"Port of Entry: {manifest.get('port_of_entry', 'N/A')}",
        f"Volume (CBM): {manifest.get('volume_cbm', 'N/A')}",
        f"Container Count: {manifest.get('container_count', 'N/A')}",
    ]

    lines = manifest_lines[:]

    if step >= 2 and detected_anomalies is not None:
        lines.append("")
        lines.append(f"Anomalies already detected: {detected_anomalies}")

    if step == 3 and assigned_channel is not None:
        lines.append(f"Channel assigned: {assigned_channel}")
        lines.append("")
        lines.append(
            "Now draft a complete Show Cause Notice (SCN) citing specific manifest "
            "figures and Customs Act 1962 section numbers. Include a specific demand "
            "amount in INR or USD."
        )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main: run all 3 task episodes
# ---------------------------------------------------------------------------

def run_episode(task_name: str) -> None:
    """Run one complete episode for a given task and emit required stdout lines."""
    max_steps = TASK_STEPS[task_name]
    rewards: List[float] = []
    error_msg: Optional[str] = None
    success = True

    # Print [START]
    print(
        f"[START] task={task_name} env=india-customs-inspection model={MODEL_NAME}",
        flush=True,
    )

    # --- POST /reset ---
    manifest: Dict[str, Any] = {}
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as http:
            reset_resp = http.post(
                f"{SERVER_URL}/reset",
                json={"task_name": task_name},
            )
            reset_resp.raise_for_status()
            reset_data = reset_resp.json()
            manifest = reset_data.get("manifest", {})
    except Exception as exc:
        error_msg = str(exc)
        success = False
        # Emit [END] immediately since we can't proceed
        steps_done = len(rewards)
        score = sum(rewards) / len(rewards) if rewards else 0.0
        rewards_str = ",".join(f"{r:.2f}" for r in rewards) if rewards else "0.00"
        print(
            f"[END] success=false steps={steps_done} rewards={rewards_str}",
            flush=True,
        )
        return

    detected_anomalies: List[str] = []
    assigned_channel: Optional[str] = None

    # --- Step loop ---
    for step_num in range(1, max_steps + 1):
        action_name = STEP_ACTION_NAMES[step_num]
        step_error: Optional[str] = None
        reward_val: float = 0.0
        done_val: bool = False

        try:
            # Build LLM prompt
            system_prompt = SYSTEM_PROMPTS[step_num]
            user_prompt = _build_user_prompt(
                step=step_num,
                manifest=manifest,
                detected_anomalies=detected_anomalies if step_num >= 2 else None,
                assigned_channel=assigned_channel if step_num == 3 else None,
            )

            # Call LLM
            llm_output = _call_llm(system_prompt, user_prompt, step_num)

            # Build /step payload
            payload = _build_step_payload(step_num, llm_output)

            # Call /step
            with httpx.Client(timeout=_HTTP_TIMEOUT) as http:
                step_resp = http.post(f"{SERVER_URL}/step", json=payload)
                step_resp.raise_for_status()
                step_data = step_resp.json()

            reward_val = float(step_data.get("reward", 0.0))
            done_val = bool(step_data.get("done", False))

            # Store state for later steps
            if step_num == 1:
                detected_anomalies = payload.get("anomalies", [])
            elif step_num == 2:
                assigned_channel = payload.get("channel", "ORANGE")

        except Exception as exc:
            step_error = str(exc)
            success = False
            done_val = step_num == max_steps

        rewards.append(reward_val)

        # Print [STEP]
        done_str = "true" if done_val else "false"
        error_str = step_error if step_error else "null"
        print(
            f"[STEP] step={step_num} action={action_name} "
            f"reward={reward_val:.2f} done={done_str} error={error_str}",
            flush=True,
        )

        if step_error:
            # Break on hard error so we can still print [END]
            break

    # Print [END]
    steps_done = len(rewards)
    score = sum(rewards) / len(rewards) if rewards else 0.0
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    success_str = "true" if success else "false"
    print(
        f"[END] success={success_str} steps={steps_done} "
        f"rewards={rewards_str}",
        flush=True,
    )


def main() -> None:
    """Run all 3 task episodes sequentially."""
    for task_name in TASKS:
        run_episode(task_name)


if __name__ == "__main__":
    main()
