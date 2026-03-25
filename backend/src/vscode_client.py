"""
VSCode extension HTTP client.

This module is the direct equivalent of JetBrains Driver usage in the IntelliJ version.
All communication with the VSCode extension goes through here.
"""
import httpx
from typing import Optional
from .models import ToolCatalog, EditorState, CommandRequest, CommandResult


class VSCodeClient:
    def __init__(self, base_url: str = "http://localhost:3000"):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=30.0)

    async def health(self) -> dict:
        """Check if the VSCode extension server is running."""
        resp = await self._client.get(f"{self.base_url}/health")
        resp.raise_for_status()
        return resp.json()

    async def get_tools(self) -> ToolCatalog:
        """Get the tool catalog from the VSCode extension."""
        resp = await self._client.get(f"{self.base_url}/tools")
        resp.raise_for_status()
        return ToolCatalog.model_validate(resp.json())

    async def get_state(self) -> EditorState:
        """Get the current editor state from the VSCode extension."""
        resp = await self._client.get(f"{self.base_url}/state")
        resp.raise_for_status()
        return EditorState.model_validate(resp.json())

    async def execute_command(self, req: CommandRequest) -> CommandResult:
        """Execute a VSCode command via the extension."""
        resp = await self._client.post(
            f"{self.base_url}/execute",
            json=req.model_dump(),
        )
        resp.raise_for_status()
        return CommandResult.model_validate(resp.json())

    async def close(self) -> None:
        await self._client.aclose()


# Module-level singleton for convenience
_default_client: Optional[VSCodeClient] = None


def get_client(base_url: str = "http://localhost:3000") -> VSCodeClient:
    """Get or create the default VSCode client."""
    global _default_client
    if _default_client is None:
        _default_client = VSCodeClient(base_url)
    return _default_client
