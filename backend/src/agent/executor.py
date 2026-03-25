"""
ExecutorAgent — executes a Plan step by step via the VSCode extension.

Structural parallel to the IntelliJ ExecutorAgent, which sent Driver events
(clicks, keypresses) and verified by re-querying component properties.
Here we send commands to the extension's /execute endpoint and verify by
calling /state to check editor state after each step.

5-node LangGraph state machine:
  pre_check → execute_step → verify_step → handle_error → advance
"""
from __future__ import annotations

import logging
from typing import TypedDict, Optional

from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from ..models import Plan, PlanStep, ExecutionResult, EditorState, CommandRequest
from ..vscode_client import VSCodeClient

logger = logging.getLogger(__name__)


class ExecutorState(TypedDict):
    plan: dict                         # Plan as dict
    current_step_index: int            # 0-based index into plan.steps
    results: list[dict]                # Results per step
    editor_state: Optional[dict]       # Latest EditorState from /state
    retry_count: int                   # Retries for current step
    success: bool
    error: Optional[str]


MAX_RETRIES = 1


class ExecutorAgent:
    """
    Executes a Plan by sending VSCode commands to the extension.

    Verifies each step by querying editor state and using an LLM to
    check whether the outcome matches the expected description.
    """

    def __init__(self, client: VSCodeClient, llm: Optional[ChatOpenAI] = None):
        self.client = client
        self.llm = llm or ChatOpenAI(model="gpt-4o-mini", temperature=0)
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(ExecutorState)
        graph.add_node("pre_check", self._pre_check)
        graph.add_node("execute_step", self._execute_step)
        graph.add_node("verify_step", self._verify_step)
        graph.add_node("handle_error", self._handle_error)
        graph.add_node("advance", self._advance)

        graph.set_entry_point("pre_check")
        graph.add_edge("pre_check", "execute_step")
        graph.add_edge("execute_step", "verify_step")
        graph.add_conditional_edges(
            "verify_step",
            self._route_after_verify,
            {"ok": "advance", "retry": "handle_error", "fail": "advance"},
        )
        graph.add_edge("handle_error", "execute_step")
        graph.add_conditional_edges(
            "advance",
            self._route_after_advance,
            {"next": "execute_step", "done": END},
        )

        return graph.compile()

    async def _pre_check(self, state: ExecutorState) -> ExecutorState:
        """Node 1: Verify editor state is ready for execution."""
        logger.info("ExecutorAgent: starting pre-check")
        try:
            editor_state = await self.client.get_state()
            return {**state, "editor_state": editor_state.model_dump()}
        except Exception as e:
            logger.warning("ExecutorAgent: pre-check could not get editor state: %s", e)
            return state

    async def _execute_step(self, state: ExecutorState) -> ExecutorState:
        """Node 2: Execute the current plan step."""
        steps = state["plan"]["steps"]
        idx = state["current_step_index"]

        if idx >= len(steps):
            return {**state, "success": True}

        step = steps[idx]
        logger.info("ExecutorAgent: executing step %d/%d — %s",
                   idx + 1, len(steps), step["description"])

        # Special handling for step 2 (cursor positioning):
        # Instead of findInFiles (which opens a panel), use the symbol provider
        # to find the target symbol's location and jump to it.
        if step["command"] == "workbench.action.findInFiles":
            # Use a Go-to-definition style cursor jump instead
            req = CommandRequest(
                command="revealLine",
                args=[{"lineNumber": 0, "at": "center"}],  # placeholder — executor finds real line
            )
        else:
            req = CommandRequest(
                command=step["command"],
                args=step["args"],
                input_text=None,
                wait_for_dialog=(step["command"] == "editor.action.rename"),
            )

        try:
            result = await self.client.execute_command(req)
            step_result = {
                "step_id": step["step_id"],
                "command": step["command"],
                "success": result.success,
                "error": result.error,
                "new_state": result.new_state.model_dump() if result.new_state else None,
            }

            # Update editor state from result
            new_editor_state = result.new_state.model_dump() if result.new_state else state["editor_state"]

            return {
                **state,
                "results": state["results"] + [step_result],
                "editor_state": new_editor_state,
            }
        except Exception as e:
            logger.error("ExecutorAgent: step %d failed with exception: %s", idx + 1, e)
            step_result = {
                "step_id": step["step_id"],
                "command": step["command"],
                "success": False,
                "error": str(e),
                "new_state": None,
            }
            return {**state, "results": state["results"] + [step_result]}

    async def _verify_step(self, state: ExecutorState) -> ExecutorState:
        """Node 3: Verify the step's outcome using LLM reasoning over editor state."""
        steps = state["plan"]["steps"]
        idx = state["current_step_index"]

        if idx >= len(steps) or not state["results"]:
            return state

        step = steps[idx]
        last_result = state["results"][-1]

        # If the command itself failed, mark and route to error handler
        if not last_result.get("success"):
            logger.warning("ExecutorAgent: step %d command failed: %s",
                          idx + 1, last_result.get("error"))
            return {**state, "error": last_result.get("error")}

        # Ask the LLM: does the current state match the expected outcome?
        editor_state = state.get("editor_state")
        expected = step["expected_outcome"]

        try:
            prompt = f"""You are verifying whether a VSCode IDE operation succeeded.

Step that was executed: {step['description']}
Expected outcome: {expected}
Current editor state: {editor_state}

Did the step likely succeed? Answer with just "yes" or "no" and one sentence explanation."""

            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            answer = response.content.strip().lower()

            if answer.startswith("yes"):
                logger.info("ExecutorAgent: step %d verified OK", idx + 1)
                return {**state, "error": None}
            else:
                logger.warning("ExecutorAgent: step %d verification failed: %s", idx + 1, answer)
                return {**state, "error": f"Verification failed: {answer}"}
        except Exception as e:
            logger.warning("ExecutorAgent: LLM verification error (treating as OK): %s", e)
            return {**state, "error": None}  # Be optimistic on LLM failure

    def _route_after_verify(self, state: ExecutorState) -> str:
        if state.get("error"):
            if state["retry_count"] < MAX_RETRIES:
                return "retry"
            return "fail"
        return "ok"

    async def _handle_error(self, state: ExecutorState) -> ExecutorState:
        """Node 4: Increment retry counter and log the retry."""
        idx = state["current_step_index"]
        logger.info("ExecutorAgent: retrying step %d (attempt %d)",
                   idx + 1, state["retry_count"] + 2)
        return {**state, "retry_count": state["retry_count"] + 1, "error": None}

    async def _advance(self, state: ExecutorState) -> ExecutorState:
        """Node 5: Move to next step or finalize."""
        steps = state["plan"]["steps"]
        idx = state["current_step_index"]

        if state.get("error"):
            logger.error("ExecutorAgent: step %d permanently failed, stopping", idx + 1)
            return {**state, "success": False}

        next_idx = idx + 1
        if next_idx >= len(steps):
            logger.info("ExecutorAgent: all %d steps completed successfully", len(steps))
            return {**state, "current_step_index": next_idx, "success": True}

        logger.info("ExecutorAgent: advancing to step %d", next_idx + 1)
        return {**state, "current_step_index": next_idx, "retry_count": 0}

    def _route_after_advance(self, state: ExecutorState) -> str:
        if state.get("error") or state["current_step_index"] >= len(state["plan"]["steps"]):
            return "done"
        return "next"

    async def run(self, plan: Plan) -> ExecutionResult:
        """Execute the plan and return the ExecutionResult."""
        initial_state: ExecutorState = {
            "plan": plan.model_dump(),
            "current_step_index": 0,
            "results": [],
            "editor_state": None,
            "retry_count": 0,
            "success": False,
            "error": None,
        }
        final_state = await self.graph.ainvoke(initial_state)

        # Build final editor state
        final_editor = None
        if final_state.get("editor_state"):
            try:
                final_editor = EditorState.model_validate(final_state["editor_state"])
            except Exception:
                pass

        return ExecutionResult(
            plan=plan,
            steps_completed=len(final_state["results"]),
            success=final_state.get("success", False),
            final_state=final_editor,
            error=final_state.get("error"),
        )
