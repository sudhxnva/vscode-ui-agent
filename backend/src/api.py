"""
FastAPI backend for the VSCode UI Agent.

Mirrors the structure of the IntelliJ tool-discovery-agent's api.py.
Port 8080 (same as IntelliJ version).
"""
import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .models import ToolCatalog, RenameTask, Plan, ExecutionResult
from .vscode_client import VSCodeClient
from .agent.discovery import DiscoveryAgent
from .agent.planner import PlannerAgent
from .agent.executor import ExecutorAgent

logger = logging.getLogger(__name__)

# In-memory state (research prototype — no persistence needed)
_tool_catalog: Optional[ToolCatalog] = None
_vscode_client: Optional[VSCodeClient] = None


def get_vscode_client() -> VSCodeClient:
    global _vscode_client
    if _vscode_client is None:
        url = os.getenv("VSCODE_EXTENSION_URL", "http://localhost:3000")
        _vscode_client = VSCodeClient(url)
    return _vscode_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # Cleanup on shutdown
    if _vscode_client:
        await _vscode_client.close()


app = FastAPI(
    title="VSCode UI Agent",
    description="Agentic tool discovery for VSCode via GUI-grounded interaction",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """Health check — also verifies VSCode extension connectivity."""
    client = get_vscode_client()
    vscode_connected = False
    try:
        await client.health()
        vscode_connected = True
    except Exception:
        pass
    return {"status": "ok", "vscode_connected": vscode_connected}


@app.post("/discover", response_model=ToolCatalog)
async def discover():
    """Run the DiscoveryAgent to enumerate available VSCode refactoring tools."""
    global _tool_catalog
    client = get_vscode_client()
    agent = DiscoveryAgent(client)
    try:
        _tool_catalog = await agent.run()
        return _tool_catalog
    except Exception as e:
        logger.error("Discovery failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/tools", response_model=ToolCatalog)
async def get_tools():
    """Return the last discovered ToolCatalog."""
    if _tool_catalog is None:
        raise HTTPException(status_code=404, detail="No tools discovered yet — call POST /discover first")
    return _tool_catalog


@app.post("/plan", response_model=Plan)
async def plan(task: RenameTask):
    """Run the PlannerAgent to create an execution plan for a rename task."""
    if _tool_catalog is None:
        raise HTTPException(
            status_code=400,
            detail="No tools discovered yet — call POST /discover first"
        )
    agent = PlannerAgent(catalog=_tool_catalog)
    try:
        result = await agent.run(task)
        return result
    except Exception as e:
        logger.error("Planning failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/execute", response_model=ExecutionResult)
async def execute(plan_data: Plan):
    """Run the ExecutorAgent to execute a plan step by step."""
    client = get_vscode_client()
    agent = ExecutorAgent(client=client)
    try:
        result = await agent.run(plan_data)
        return result
    except Exception as e:
        logger.error("Execution failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_json({"type": "connected", "message": "VSCode UI Agent WebSocket"})
    await websocket.close()


if __name__ == "__main__":
    uvicorn.run("src.api:app", host="0.0.0.0", port=8080, reload=True)
