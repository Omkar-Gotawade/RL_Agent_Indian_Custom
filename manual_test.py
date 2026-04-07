"""
Manual test runner — walk through all three tasks step by step,
printing every request and response in human-readable form.
"""
import json
import httpx

BASE = "http://localhost:7860"

def pretty(d):
    return json.dumps(d, indent=2, default=str)

def post(path, body):
    r = httpx.post(f"{BASE}{path}", json=body, timeout=15)
    return r.status_code, r.json()

def get(path):
    r = httpx.get(f"{BASE}{path}", timeout=10)
    return r.status_code, r.json()

SEP = "─" * 64

# ════════════════════════════════════════════════════════════
print("╔══════════════════════════════════════════════════════════╗")
print("║    CBIC Customs RL Environment — Manual Test Runner      ║")
print("╚══════════════════════════════════════════════════════════╝")

# ── Health ────────────────────────────────────────────────────
print(f"\n{SEP}")
print("GET /health")
code, body = get("/health")
print(f"  Status : {code}")
print(f"  Body   : {body}")

# ── Tasks ─────────────────────────────────────────────────────
print(f"\n{SEP}")
print("GET /tasks")
code, body = get("/tasks")
print(f"  Status : {code}")
for t in body["tasks"]:
    print(f"  • {t['name']:35s} steps={t['steps']}  difficulty={t['difficulty']}")

# ════════════════════════════════════════════════════════════
# TASK 1 — manifest-anomaly-detection  (1 step)
# ════════════════════════════════════════════════════════════
print(f"\n{'═'*64}")
print("TASK 1 — manifest-anomaly-detection")
print('═'*64)

code, rd = post("/reset", {"task_name": "manifest-anomaly-detection"})
m = rd["manifest"]
print(f"\nPOST /reset  →  {code}")
print(f"  case_id          : {rd['case_id']}")
print(f"  BOE Number       : {m['boe_number']}")
print(f"  Importer         : {m['importer_name']}")
print(f"  IEC Age (months) : {m['iec_age_months']}")
print(f"  Origin           : {m['country_of_origin']}")
print(f"  Commodity        : {m['commodity']}")
print(f"  HS Code          : {m['hs_code']}")
print(f"  Declared Value   : INR {m['declared_value_inr']:,.2f}")
print(f"  Market Value     : INR {m.get('market_value_inr') or 0:,.2f}")
print(f"  Declared Weight  : {m['declared_weight_kg']:,.1f} kg")
print(f"  Prev Violations  : {m['previous_violations']}")
print(f"  Related Party    : {m['related_party']}  Disclosed: {m['related_party_disclosed']}")
print(f"  Routing          : {' → '.join(m['routing_countries'])}")
print(f"  Port of Entry    : {m['port_of_entry']}")

# Predict anomalies based on what we see
anomalies_to_submit = []
if m["declared_value_inr"] < (m.get("market_value_inr") or 0) * 0.7:
    anomalies_to_submit.append("severe_undervaluation")
if m["previous_violations"] >= 3:
    anomalies_to_submit.append("repeat_violator")
if m["related_party"] and not m["related_party_disclosed"]:
    anomalies_to_submit.append("undisclosed_related_party")
if m["iec_age_months"] < 6:
    anomalies_to_submit.append("new_iec_high_value")
if len(m["routing_countries"]) > 2:
    anomalies_to_submit.append("suspicious_routing")

print(f"\nPOST /step  (detect_anomalies)")
print(f"  Submitting: {anomalies_to_submit}")
code, sd = post("/step", {"task": "detect_anomalies", "anomalies": anomalies_to_submit})
print(f"  Status     : {code}")
print(f"  Reward     : {sd['reward']:.4f}")
print(f"  Done       : {sd['done']}")
print(f"  Feedback   : {sd['feedback']}")
print(f"  Details    : {pretty(sd['details'])}")

# ════════════════════════════════════════════════════════════
# TASK 2 — channel-assignment  (2 steps)
# ════════════════════════════════════════════════════════════
print(f"\n{'═'*64}")
print("TASK 2 — channel-assignment")
print('═'*64)

code, rd = post("/reset", {"task_name": "channel-assignment"})
m = rd["manifest"]
print(f"\nPOST /reset  →  {code}   case={rd['case_id']}  boe={m['boe_number']}")
print(f"  Origin: {m['country_of_origin']}  Violations: {m['previous_violations']}  Val: Rs.{m['declared_value_inr']:,.0f}")

# Step 1
anomalies = []
if m["declared_value_inr"] < (m.get("market_value_inr") or 0) * 0.7:
    anomalies.append("severe_undervaluation")
if m["previous_violations"] >= 3:
    anomalies.append("repeat_violator")
if m["related_party"] and not m["related_party_disclosed"]:
    anomalies.append("undisclosed_related_party")
if m["iec_age_months"] < 6:
    anomalies.append("new_iec_high_value")
if len(m["routing_countries"]) > 2:
    anomalies.append("suspicious_routing")

print(f"\nStep 1 — detect_anomalies:  {anomalies}")
code, sd = post("/step", {"task": "detect_anomalies", "anomalies": anomalies})
print(f"  Reward: {sd['reward']:.4f}  Done: {sd['done']}")

# Step 2 — assign channel based on anomalies
channel = "GREEN"
if anomalies:
    has_critical = any(a in anomalies for a in ["repeat_violator","severe_undervaluation","weight_volume_mismatch","high_risk_origin"])
    channel = "RED" if has_critical else "ORANGE"

print(f"\nStep 2 — assign_channel:    {channel}")
code, sd = post("/step", {"task": "assign_channel", "channel": channel})
print(f"  Reward     : {sd['reward']:.4f}  Done: {sd['done']}")
print(f"  Feedback   : {sd['feedback']}")
print(f"  Cumulative : {sd['cumulative_reward']:.4f}")

# ════════════════════════════════════════════════════════════
# TASK 3 — show-cause-notice  (3 steps)
# ════════════════════════════════════════════════════════════
print(f"\n{'═'*64}")
print("TASK 3 — show-cause-notice")
print('═'*64)

code, rd = post("/reset", {"task_name": "show-cause-notice"})
m = rd["manifest"]
print(f"\nPOST /reset  →  {code}   case={rd['case_id']}  boe={m['boe_number']}")

# Step 1
anomalies = []
if m["declared_value_inr"] < (m.get("market_value_inr") or 0) * 0.7:
    anomalies.append("severe_undervaluation")
if m["previous_violations"] >= 3:
    anomalies.append("repeat_violator")
if m["related_party"] and not m["related_party_disclosed"]:
    anomalies.append("undisclosed_related_party")
if m["iec_age_months"] < 6:
    anomalies.append("new_iec_high_value")
if len(m["routing_countries"]) > 2:
    anomalies.append("suspicious_routing")

print(f"\nStep 1 — detect_anomalies:  {anomalies}")
code, sd = post("/step", {"task": "detect_anomalies", "anomalies": anomalies})
print(f"  Reward: {sd['reward']:.4f}  Done: {sd['done']}")

# Step 2
channel = "RED" if anomalies else "GREEN"
print(f"\nStep 2 — assign_channel:    {channel}")
code, sd = post("/step", {"task": "assign_channel", "channel": channel})
print(f"  Reward: {sd['reward']:.4f}  Done: {sd['done']}")

# Step 3 — Build a rich SCN using actual manifest values
market_val = m.get("market_value_inr") or m["declared_value_inr"]
duty_gap = int((market_val - m["declared_value_inr"]) * 0.28)

scn = f"""SHOW CAUSE NOTICE
Government of India — Ministry of Finance — Department of Revenue
Central Board of Indirect Taxes and Customs

Sub: Show Cause Notice under Section 111 and Section 114 of the Customs Act, 1962

This notice is issued to {m['importer_name']} (IEC: {m['iec_code']}, age: {m['iec_age_months']} months).

It has been observed that the Bill of Entry No. {m['boe_number']} declares goods valued at INR {int(m['declared_value_inr'])}, whereas the market value of similar goods is INR {int(market_val)}. This constitutes undervaluation under Section 14 of the Customs Act, 1962, read with the Customs Valuation (Determination of Value of Imported Goods) Rules, 2007. The declared weight of {int(m['declared_weight_kg'])} kg is inconsistent with the declared volume.

The importer has {m['previous_violations']} recorded violations, making them a repeat violator. The goods were routed via {', '.join(m['routing_countries'])}, a circuitous routing raising suspicion of mis-declaration of origin.

You are hereby directed to show cause within 30 days why:
(a) A duty demand of INR {duty_gap:,} should not be raised under Section 112;
(b) The goods should not be confiscated under Section 111;
(c) A penalty under Section 114 should not be imposed.

Failure to respond will result in ex-parte adjudication.

Superintendent of Customs
Port: {m['port_of_entry']}
"""

print(f"\nStep 3 — draft_scn (preview first 200 chars):")
print(f"  {scn[:200].strip()}...")
code, sd = post("/step", {"task": "draft_scn", "notice_text": scn})
print(f"\n  Status     : {code}")
print(f"  Reward     : {sd['reward']:.4f}  Done: {sd['done']}")
det = sd["details"]
print(f"  ┌ facts_score      : {det['facts_score']:.2f}  (cited: {det['cited_facts']})")
print(f"  ├ legal_score      : {det['legal_score']:.2f}  (sections: {det['valid_sections_found']})")
print(f"  ├ anomaly_score    : {det['anomaly_score']:.2f}  (covered: {det['covered_anomalies']})")
print(f"  ├ enforcement_score: {det['enforcement_score']:.2f}  (demand found: {det['demand_figure_found']})")
print(f"  └ structure_score  : {det['structure_score']:.2f}  (words: {det['word_count']}, paras: {det['paragraph_count']})")
print(f"  Cumulative Reward  : {sd['cumulative_reward']:.4f}")

# ─── GET /state ───────────────────────────────────────────────
print(f"\n{SEP}")
print("GET /state  (final episode state)")
code, body = get("/state")
print(f"  episode         : {body['episode']}")
print(f"  step            : {body['step']}")
print(f"  done            : {body['done']}")
print(f"  cumulative_reward: {body['cumulative_reward']:.4f}")
print(f"  task_name       : {body['task_name']}")

print(f"\n{'═'*64}")
print("✅  Manual test complete — all 3 tasks exercised successfully!")
print('═'*64)
