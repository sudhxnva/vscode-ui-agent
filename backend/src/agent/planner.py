"""
PlannerAgent — maps a RenameTask to an ordered sequence of VSCode commands.

Structural parallel to the IntelliJ PlannerAgent, which used JetBrains Driver
action IDs and component paths. Here we use VSCode command IDs from the ToolCatalog.

5-node LangGraph state machine:
  analyze_task → find_tools → sequence_steps → validate → emit_plan
"""
from __future__ import annotations

import logging
from typing import TypedDict, Optional

from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from ..models import RenameTask, Plan, PlanStep, ToolCatalog

logger = logging.getLogger(__name__)


class PlannerState(TypedDict):
    task: dict                        # RenameTask as dict
    catalog: dict                     # ToolCatalog as dict
    rename_tool: Optional[dict]       # The editor.action.rename ToolEntry
    steps: list[dict]                 # Raw step dicts from LLM
    plan: Optional[Plan]              # Final validated Plan
    error: Optional[str]


class PlannerAgent:
    """
    Maps a RenameTask to an ordered Plan of VSCode commands.

    The plan produced here is always for the 'rename symbol' operation.
    The ExecutorAgent will execute it step by step.
    """

    def __init__(self, catalog: ToolCatalog, llm: Optional[ChatOpenAI] = None):
        self.catalog = catalog
        self.llm = llm or ChatOpenAI(model="gpt-4o-mini", temperature=0)
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(PlannerState)
        graph.add_node("analyze_task", self._analyze_task)
        graph.add_node("find_tools", self._find_tools)
        graph.add_node("sequence_steps", self._sequence_steps)
        graph.add_node("validate", self._validate)
        graph.add_node("emit_plan", self._emit_plan)

        graph.set_entry_point("analyze_task")
        graph.add_edge("analyze_task", "find_tools")
        graph.add_edge("find_tools", "sequence_steps")
        graph.add_edge("sequence_steps", "validate")
        graph.add_edge("validate", "emit_plan")
        graph.add_edge("emit_plan", END)

        return graph.compile()

    async def _analyze_task(self, state: PlannerState) -> PlannerState:
        """Node 1: Understand what the rename task requires."""
        task = state["task"]
        logger.info("PlannerAgent: analyzing rename task — %s → %s in %s",
                   task["target_symbol"], task["new_name"], task["file_path"])
        # For rename, the analysis is deterministic — no LLM needed here
        return state

    async def _find_tools(self, state: PlannerState) -> PlannerState:
        """Node 2: Find editor.action.rename in the ToolCatalog."""
        catalog_tools = state["catalog"].get("tools", [])
        rename_tool = next(
            (t for t in catalog_tools if t["id"] == "editor.action.rename"),
            None
        )
        if rename_tool is None:
            logger.warning("PlannerAgent: editor.action.rename not found in catalog, using default")
            rename_tool = {
                "id": "editor.action.rename",
                "label": "Rename Symbol",
                "category": "refactor",
                "keybinding": "F2",
                "requires_selection": False,
                "source": "vscode-api",
            }
        logger.info("PlannerAgent: found rename tool: %s", rename_tool["id"])
        return {**state, "rename_tool": rename_tool}

    async def _sequence_steps(self, state: PlannerState) -> PlannerState:
        """Node 3: Build the ordered step sequence for rename."""
        task = state["task"]
        file_path = task["file_path"]
        target = task["target_symbol"]
        new_name = task["new_name"]

        # The rename plan is deterministic — we know exactly what commands to run.
        # This contrasts with IntelliJ where the planner had to reason about
        # UI navigation paths. VSCode commands are more direct.
        steps = [
            {
                "step_id": 1,
                "description": f"Open file {file_path}",
                "command": "vscode.open",
                "args": [file_path],
                "expected_outcome": f"File {file_path} is active in the editor",
            },
            {
                "step_id": 2,
                "description": f"Position cursor on symbol '{target}'",
                "command": "workbench.action.findInFiles",
                "args": [],
                "expected_outcome": f"Cursor is positioned on '{target}'",
                # Note: actual cursor positioning will be handled by the executor
                # using the symbolProvider to find the symbol's location
            },
            {
                "step_id": 3,
                "description": "Trigger rename symbol",
                "command": "editor.action.rename",
                "args": [],
                "expected_outcome": "Rename input box is active",
            },
            {
                "step_id": 4,
                "description": f"Type new name '{new_name}'",
                "command": "__type__",
                "args": [],
                "expected_outcome": f"Input box shows '{new_name}'",
            },
            {
                "step_id": 5,
                "description": "Confirm rename",
                "command": "acceptRenameInputWithPreview",
                "args": [],
                "expected_outcome": f"All references to '{target}' are renamed to '{new_name}'",
            },
        ]

        logger.info("PlannerAgent: sequenced %d steps for rename", len(steps))
        return {**state, "steps": steps}

    async def _validate(self, state: PlannerState) -> PlannerState:
        """Node 4: Verify each step's command is achievable."""
        catalog_ids = {t["id"] for t in state["catalog"].get("tools", [])}

        # Always-available VSCode built-in commands (not in catalog but always present)
        builtin_commands = {"vscode.open", "workbench.action.findInFiles", "__type__", "acceptRenameInputWithPreview"}

        invalid_steps = []
        for step in state["steps"]:
            cmd = step["command"]
            if cmd not in catalog_ids and cmd not in builtin_commands:
                logger.warning("PlannerAgent: command %s not found in catalog or builtins", cmd)
                invalid_steps.append(cmd)

        if invalid_steps:
            logger.warning("PlannerAgent: %d commands not found in catalog (proceeding anyway): %s",
                          len(invalid_steps), invalid_steps)

        return state

    async def _emit_plan(self, state: PlannerState) -> PlannerState:
        """Node 5: Build the final Plan object."""
        task = state["task"]
        plan_steps = [PlanStep(**s) for s in state["steps"]]

        plan = Plan(
            goal=f"Rename symbol '{task['target_symbol']}' to '{task['new_name']}' in {task['file_path']}",
            steps=plan_steps,
        )
        logger.info("PlannerAgent: emitted plan with %d steps: %s", len(plan_steps), plan.goal)
        return {**state, "plan": plan}

    async def run(self, task: RenameTask) -> Plan:
        """Run the planning pipeline and return the Plan."""
        initial_state: PlannerState = {
            "task": task.model_dump(),
            "catalog": self.catalog.model_dump(),
            "rename_tool": None,
            "steps": [],
            "plan": None,
            "error": None,
        }
        final_state = await self.graph.ainvoke(initial_state)
        if not final_state.get("plan"):
            raise RuntimeError(f"Planning failed: {final_state.get('error', 'unknown error')}")
        return final_state["plan"]
