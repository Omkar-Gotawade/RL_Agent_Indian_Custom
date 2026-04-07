"""
FastAPI server for the CBIC Customs Inspection RL Environment.

Endpoints:
  POST /reset   — start a new episode
  POST /step    — submit an action
  GET  /state   — inspect current episode state
  GET  /health  — liveness probe
  GET  /tasks   — list available tasks
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from environment.cases import get_all_cases
from environment.environment import CustomsEnvironment, ENV_SEED
from environment.models import EnvironmentState, ResetResponse, StepResponse

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan (replaces deprecated on_event)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app):
    cases = get_all_cases()
    logger.info(f"CBIC Customs RL Environment started. Cases loaded: {len(cases)}")
    yield


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
app = FastAPI(
    title="CBIC India Customs Inspection RL Environment",
    description=(
        "Reinforcement Learning environment simulating a CBIC customs officer "
        "reviewing import cargo manifests at Indian ports."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Single global environment instance
env = CustomsEnvironment(seed=ENV_SEED)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ResetRequest(BaseModel):
    # task_name has a default so the Dockerfile HEALTHCHECK (json={}) returns 200
    task_name: str = "manifest-anomaly-detection"
    case_id: Optional[str] = None


class StepRequest(BaseModel):
    task: str
    anomalies: Optional[List[str]] = None
    channel: Optional[str] = None
    notice_text: Optional[str] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/reset", response_model=ResetResponse)
def reset_endpoint(body: ResetRequest) -> ResetResponse:
    """Start a new episode for the given task."""
    try:
        response = env.reset(task_name=body.task_name, case_id=body.case_id)
        return response
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.exception("Error in /reset")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/step", response_model=StepResponse)
def step_endpoint(body: StepRequest) -> StepResponse:
    """Submit an action for the current episode step."""
    action: Dict[str, Any] = {"task": body.task}

    if body.anomalies is not None:
        action["anomalies"] = body.anomalies
    if body.channel is not None:
        action["channel"] = body.channel
    if body.notice_text is not None:
        action["notice_text"] = body.notice_text

    try:
        response = env.step(action)
        return response
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Error in /step")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/state", response_model=EnvironmentState)
def state_endpoint() -> EnvironmentState:
    """Return the current environment state."""
    return env.get_state()


@app.get("/health")
def health_endpoint() -> Dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@app.get("/tasks")
def tasks_endpoint() -> Dict[str, Any]:
    """List available tasks with descriptions."""
    return {
        "tasks": [
            {
                "name": "manifest-anomaly-detection",
                "steps": 1,
                "difficulty": "easy",
                "description": (
                    "Detect all anomaly types present in the cargo manifest. "
                    "Severity-weighted recall scoring."
                ),
            },
            {
                "name": "channel-assignment",
                "steps": 2,
                "difficulty": "medium",
                "description": (
                    "Detect anomalies then assign the correct CBIC inspection channel "
                    "(GREEN/ORANGE/RED). Cross-consistency penalty applies."
                ),
            },
            {
                "name": "show-cause-notice",
                "steps": 3,
                "difficulty": "hard",
                "description": (
                    "Full pipeline: detect anomalies, assign channel, then draft a "
                    "legally-grounded Show Cause Notice citing actual manifest figures "
                    "and Customs Act sections."
                ),
            },
        ]
    }


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.getenv("PORT", "7860"))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)
