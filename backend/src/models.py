from datetime import datetime
from typing import Optional, Literal, Any
from pydantic import BaseModel


class CursorPosition(BaseModel):
    line: int
    character: int


class SymbolRange(BaseModel):
    start: CursorPosition
    end: CursorPosition


class SymbolInfo(BaseModel):
    name: str
    kind: int
    detail: Optional[str] = None
    range: SymbolRange
    children: list["SymbolInfo"] = []


SymbolInfo.model_rebuild()


class ToolEntry(BaseModel):
    id: str
    label: str
    category: Literal["refactor", "editor", "workbench", "other"]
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
    cursor_position: CursorPosition
    selected_text: Optional[str] = None
    symbol_at_cursor: Optional[SymbolInfo] = None
    all_symbols: list[SymbolInfo] = []


class CommandRequest(BaseModel):
    command: str
    args: list[object] = []
    input_text: Optional[str] = None
    wait_for_dialog: bool = False


class CommandResult(BaseModel):
    success: bool
    output: Optional[Any] = None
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
    args: list[object] = []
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
