from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel


class ToolEntry(BaseModel):
    id: str
    label: str
    category: str
    keybinding: Optional[str] = None
    requires_selection: bool
    source: Literal["vscode-api", "playwright"]


class ToolCatalog(BaseModel):
    tools: list[ToolEntry]
    discovered_at: datetime
    vscode_version: str


class EditorState(BaseModel):
    active_file: str
    language_id: str
    cursor_position: dict  # {line: int, character: int}
    selected_text: Optional[str] = None
    symbol_at_cursor: Optional[dict] = None
    all_symbols: list[dict] = []


class CommandRequest(BaseModel):
    command: str
    args: list = []
    input_text: Optional[str] = None
    wait_for_dialog: bool = False


class CommandResult(BaseModel):
    success: bool
    output: Optional[object] = None
    error: Optional[str] = None
    new_state: Optional[EditorState] = None


class RenameTask(BaseModel):
    target_symbol: str
    new_name: str
    file_path: str


class PlanStep(BaseModel):
    step_id: int
    description: str
    command: str
    args: list = []
    expected_outcome: str


class Plan(BaseModel):
    goal: str
    steps: list[PlanStep]


class ExecutionResult(BaseModel):
    plan: Plan
    steps_completed: int
    success: bool
    final_state: Optional[EditorState] = None
    error: Optional[str] = None
