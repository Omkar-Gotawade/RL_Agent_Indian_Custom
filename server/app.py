from typing import Dict, Optional

import uvicorn
from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from environment import CustomsEnvironment


env = CustomsEnvironment(seed=42)

app = FastAPI(
    title="India Customs Cargo Inspection RL Environment",
    description="OpenEnv submission for Meta hackathon",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/reset")
async def reset_endpoint(
    task_name: str = "manifest-anomaly-detection",
    case_id: Optional[str] = None,
    payload: Dict = Body(default={}),
):
    try:
        task_name = payload.get("task_name", task_name)
        case_id = payload.get("case_id", case_id)
        response = env.reset(task_name, case_id)
        return response.model_dump()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.post("/step")
async def step_endpoint(action: Dict):
    try:
        response = env.step(action)
        return response.model_dump()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/state")
async def state_endpoint():
    state = env.get_state()
    return state.model_dump()


@app.get("/health")
async def health_endpoint():
    return {"status": "ok"}


@app.get("/")
async def root_endpoint():
    return {
        "name": "india-customs-inspection",
        "status": "running",
        "endpoints": ["/reset", "/step", "/state", "/health", "/tasks", "/details"],
    }


@app.get("/details")
async def details_endpoint():
    state = env.get_state()
    return {
        "status": "ok",
        "state": state.model_dump(),
    }


@app.get("/tasks")
async def tasks_endpoint():
    return {
        "tasks": [
            {
                "name": "manifest-anomaly-detection",
                "steps": 1,
                "difficulty": "easy",
            },
            {
                "name": "channel-assignment",
                "steps": 2,
                "difficulty": "medium",
            },
            {
                "name": "show-cause-notice",
                "steps": 3,
                "difficulty": "hard",
            },
        ]
    }


def main():
    uvicorn.run(app, host="0.0.0.0", port=7860)


if __name__ == "__main__":
    main()
