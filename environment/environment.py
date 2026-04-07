"""
CustomsEnvironment — Gymnasium-style RL environment for CBIC customs inspection.

Supports three task flavours:
  manifest-anomaly-detection  (1 step)
  channel-assignment          (2 steps)
  show-cause-notice           (3 steps)
"""
from __future__ import annotations

import os
import random
from typing import Any, Dict, List, Optional, Tuple

from environment.cases import get_all_cases, get_case_by_id
from environment.graders import (
    AnomalyDetectionGrader,
    ChannelAssignmentGrader,
    SCNGrader,
)
from environment.models import (
    CargoManifest,
    CaseMetadata,
    EnvironmentState,
    InspectionChannel,
    ResetResponse,
    StepResponse,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ENV_SEED: int = int(os.getenv("ENV_SEED", "42"))

_VALID_TASKS = {
    "manifest-anomaly-detection": 1,
    "channel-assignment": 2,
    "show-cause-notice": 3,
}

_STEP_ACTION_NAMES = {
    1: "detect_anomalies",
    2: "assign_channel",
    3: "draft_scn",
}


# ---------------------------------------------------------------------------
# Environment class
# ---------------------------------------------------------------------------

class CustomsEnvironment:
    """
    Single-instance RL environment for CBIC customs inspection tasks.

    Episode flow:
      reset(task_name) → step(action) → [step(action) ...] → done=True
    """

    def __init__(self, seed: int = ENV_SEED) -> None:
        self._seed = seed
        self._rng = random.Random(seed)
        self._cases: List[Tuple[CargoManifest, CaseMetadata]] = get_all_cases()
        self._episode_count: int = 0

        # Graders (stateless, reusable)
        self._anomaly_grader = AnomalyDetectionGrader()
        self._channel_grader = ChannelAssignmentGrader()
        self._scn_grader = SCNGrader()

        # Episode state (reset on each reset())
        self._episode_state: Dict[str, Any] = {}
        self._step_count: int = 0
        self._done: bool = True  # starts done until reset is called

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(
        self,
        task_name: str,
        case_id: Optional[str] = None,
    ) -> ResetResponse:
        """
        Begin a new episode for the given task.

        Parameters
        ----------
        task_name : str
            One of: 'manifest-anomaly-detection', 'channel-assignment',
            'show-cause-notice'
        case_id : str, optional
            If provided, use this specific case; otherwise pick randomly.

        Returns
        -------
        ResetResponse
        """
        if task_name not in _VALID_TASKS:
            raise ValueError(
                f"Unknown task '{task_name}'. Valid tasks: {list(_VALID_TASKS.keys())}"
            )

        max_steps = _VALID_TASKS[task_name]

        # Select case
        if case_id is not None:
            manifest, metadata = get_case_by_id(case_id)
        else:
            manifest, metadata = self._rng.choice(self._cases)

        # Increment episode counter
        self._episode_count += 1
        self._step_count = 0
        self._done = False

        # Initialise episode state
        self._episode_state = {
            "task_name": task_name,
            "max_steps": max_steps,
            "manifest": manifest,
            "metadata": metadata,
            "agent_anomalies": [],       # populated after step 1
            "agent_channel": "",         # populated after step 2
            "cumulative_reward": 0.0,
        }

        return ResetResponse(
            task_name=task_name,
            manifest=manifest,
            env_name="india-customs-inspection",
            case_id=metadata.case_id,
            step=0,
            done=False,
        )

    def step(self, action: Dict[str, Any]) -> StepResponse:
        """
        Process one agent action.

        Parameters
        ----------
        action : dict
            Keys vary by step:
              step 1: {'task': 'detect_anomalies', 'anomalies': [...]}
              step 2: {'task': 'assign_channel', 'channel': 'GREEN|ORANGE|RED'}
              step 3: {'task': 'draft_scn', 'notice_text': '...'}

        Returns
        -------
        StepResponse
        """
        if self._done:
            raise RuntimeError("Episode is done. Call reset() before step().")

        if not self._episode_state:
            raise RuntimeError("No active episode. Call reset() first.")

        self._step_count += 1
        current_step = self._step_count
        max_steps: int = self._episode_state["max_steps"]

        manifest: CargoManifest = self._episode_state["manifest"]
        metadata: CaseMetadata = self._episode_state["metadata"]
        task_name: str = self._episode_state["task_name"]

        reward: float
        feedback: str
        details: Dict[str, Any]

        # ------------------------------------------------------------------
        # Step 1: Anomaly Detection
        # ------------------------------------------------------------------
        if current_step == 1:
            predicted = action.get("anomalies", [])
            if not isinstance(predicted, list):
                predicted = []

            reward, details = self._anomaly_grader.grade(predicted, metadata)
            feedback = self._build_anomaly_feedback(details)

            # Store for downstream steps
            self._episode_state["agent_anomalies"] = [
                str(a) for a in predicted if isinstance(a, str)
            ]

        # ------------------------------------------------------------------
        # Step 2: Channel Assignment
        # ------------------------------------------------------------------
        elif current_step == 2:
            assigned_channel = action.get("channel", "")
            agent_anomalies: List[str] = self._episode_state.get("agent_anomalies", [])

            reward, feedback, details = self._channel_grader.grade(
                assigned_channel, metadata, agent_anomalies
            )
            self._episode_state["agent_channel"] = assigned_channel

        # ------------------------------------------------------------------
        # Step 3: Show Cause Notice
        # ------------------------------------------------------------------
        elif current_step == 3:
            scn_text = action.get("notice_text", "")
            if not isinstance(scn_text, str):
                scn_text = ""

            agent_anomalies = self._episode_state.get("agent_anomalies", [])
            reward, feedback, details = self._scn_grader.grade(
                scn_text, manifest, metadata, agent_anomalies
            )

        else:
            raise RuntimeError(
                f"Step {current_step} exceeds max_steps {max_steps} for task '{task_name}'."
            )

        # ------------------------------------------------------------------
        # Update cumulative reward and done flag
        # ------------------------------------------------------------------
        self._episode_state["cumulative_reward"] = round(
            self._episode_state["cumulative_reward"] + reward, 4
        )
        done = current_step >= max_steps
        if done:
            self._done = True

        action_name = _STEP_ACTION_NAMES.get(current_step, f"step_{current_step}")

        return StepResponse(
            step=current_step,
            action=action_name,
            reward=round(reward, 4),
            done=done,
            feedback=feedback,
            details=details,
            cumulative_reward=self._episode_state["cumulative_reward"],
        )

    def get_state(self) -> EnvironmentState:
        """Return the current environment state (for GET /state)."""
        manifest = self._episode_state.get("manifest") if self._episode_state else None
        task_name = self._episode_state.get("task_name") if self._episode_state else None
        cumulative_reward = (
            self._episode_state.get("cumulative_reward", 0.0) if self._episode_state else 0.0
        )
        return EnvironmentState(
            episode=self._episode_count,
            step=self._step_count,
            done=self._done,
            cumulative_reward=cumulative_reward,
            task_name=task_name,
            manifest=manifest,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_anomaly_feedback(details: Dict[str, Any]) -> str:
        parts = []
        if details.get("true_positives"):
            parts.append(f"Correctly detected: {details['true_positives']}.")
        if details.get("false_positives"):
            parts.append(f"False positives: {details['false_positives']}.")
        if details.get("false_negatives"):
            parts.append(f"Missed anomalies: {details['false_negatives']}.")
        if details.get("invalid_predictions"):
            parts.append(f"Invalid anomaly strings: {details['invalid_predictions']}.")
        if not parts:
            total = details.get("total_true_anomalies", 0)
            parts.append(
                "All anomalies correctly detected (clean case)."
                if total == 0
                else "All anomalies correctly detected."
            )
        return " ".join(parts)
