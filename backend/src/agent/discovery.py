"""
DiscoveryAgent — enumerates and categorizes available VSCode refactoring tools.

Structural parallel to the IntelliJ DiscoveryAgent, which walked the IDE's UI tree
(menus, tool windows, context actions) using JetBrains Driver. Here we call
vscode.commands.getCommands() via the extension's HTTP API and enrich with LLM classification.

5-node LangGraph state machine:
  initialize → categorize → enrich → filter → finalize
"""
from __future__ import annotations

import json
import logging
from typing import TypedDict, Optional, Annotated
import operator

from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from ..models import ToolEntry, ToolCatalog
from ..vscode_client import VSCodeClient

logger = logging.getLogger(__name__)

_LLM_BATCH_SIZE = 50


class DiscoveryState(TypedDict):
    """State flowing through the DiscoveryAgent graph."""
    raw_tools: list[dict]                 # Raw ToolEntry dicts from extension
    categorized: list[dict]               # After LLM classification
    enriched: list[dict]                  # After checking current applicability
    filtered: list[dict]                  # After deduplication/cleanup
    catalog: Optional[ToolCatalog]        # Final output
    error: Optional[str]                  # Set if something goes wrong
    vscode_version: str                   # VSCode version from catalog


class DiscoveryAgent:
    """
    Discovers available refactoring tools in VSCode.

    Calls the VSCode extension to enumerate commands, then uses an LLM to
    classify and enrich them into a ToolCatalog.
    """

    def __init__(self, client: VSCodeClient, llm: Optional[ChatOpenAI] = None):
        self.client = client
        self.llm = llm or ChatOpenAI(model="gpt-4o-mini", temperature=0)
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(DiscoveryState)
        graph.add_node("initialize", self._initialize)
        graph.add_node("categorize", self._categorize)
        graph.add_node("enrich", self._enrich)
        graph.add_node("filter", self._filter)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("initialize")
        graph.add_edge("initialize", "categorize")
        graph.add_edge("categorize", "enrich")
        graph.add_edge("enrich", "filter")
        graph.add_edge("filter", "finalize")
        graph.add_edge("finalize", END)

        return graph.compile()

    async def _initialize(self, state: DiscoveryState) -> DiscoveryState:
        """Node 1: Fetch the raw tool list from the VSCode extension."""
        logger.info("DiscoveryAgent: initializing — fetching tools from extension")
        try:
            catalog = await self.client.get_tools()
            raw = [t.model_dump() for t in catalog.tools]
            logger.info("DiscoveryAgent: fetched %d commands from extension", len(raw))
            return {**state, "raw_tools": raw, "vscode_version": catalog.vscode_version}
        except Exception as e:
            logger.error("DiscoveryAgent: failed to fetch tools: %s", e)
            return {**state, "raw_tools": [], "error": str(e)}

    async def _categorize(self, state: DiscoveryState) -> DiscoveryState:
        """Node 2: Use LLM to classify and enrich command categories."""
        if state.get("error") or not state["raw_tools"]:
            return state

        logger.info("DiscoveryAgent: categorizing %d commands with LLM", len(state["raw_tools"]))

        # Send the command IDs and labels to the LLM for classification
        command_items = [{"id": t["id"], "label": t["label"]} for t in state["raw_tools"]]
        # Batch into groups to stay within context limits
        batches = [command_items[i:i+_LLM_BATCH_SIZE] for i in range(0, len(command_items), _LLM_BATCH_SIZE)]

        categorized_map: dict[str, dict] = {}
        for batch in batches:
            prompt = f"""You are analyzing VSCode command IDs to identify refactoring tools.

For each command, provide:
1. A better human-readable label if you can improve it (or keep the provided one)
2. The category: "refactor", "editor", "workbench", or "other"
3. Whether it requires a text selection to work (true/false)

Commands to classify (id + current label):
{json.dumps(batch, indent=2)}

Respond with a JSON object mapping command ID to {{label, category, requiresSelection}}.
Only include commands that are clearly developer tools (skip internal/debug commands).
Focus especially on: rename, extract, inline, move, refactor, change signature commands."""

            try:
                response = await self.llm.ainvoke([HumanMessage(content=prompt)])
                # Parse JSON from the response
                content = response.content
                # Strip markdown code blocks if present
                if "```json" in content:
                    content = content.split("```json")[1].split("```")[0]
                elif "```" in content:
                    content = content.split("```")[1].split("```")[0]
                batch_result = json.loads(content.strip())
                categorized_map.update(batch_result)
            except Exception as e:
                logger.warning("DiscoveryAgent: LLM categorization failed for batch: %s", e)
                # Fall back to the extension's own categories for this batch
                for cmd_id in batch:
                    original = next((t for t in state["raw_tools"] if t["id"] == cmd_id), None)
                    if original:
                        categorized_map[cmd_id] = {
                            "label": original["label"],
                            "category": original["category"],
                            "requiresSelection": original["requires_selection"],
                        }

        # Merge LLM enrichment back into the tool dicts
        categorized = []
        for tool in state["raw_tools"]:
            enriched = categorized_map.get(tool["id"])
            if enriched:
                categorized.append({
                    **tool,
                    "label": enriched.get("label", tool["label"]),
                    "category": enriched.get("category", tool["category"]),
                    "requires_selection": enriched.get("requiresSelection", tool["requires_selection"]),
                })

        logger.info("DiscoveryAgent: categorized %d commands", len(categorized))
        return {**state, "categorized": categorized}

    async def _enrich(self, state: DiscoveryState) -> DiscoveryState:
        """Node 3: Check current editor state to determine which tools are applicable now."""
        if state.get("error") or not state.get("categorized"):
            return {**state, "enriched": state.get("raw_tools", [])}

        logger.info("DiscoveryAgent: enriching with current editor state")
        try:
            editor_state = await self.client.get_state()
            has_active_file = bool(editor_state.active_file)
            has_selection = bool(editor_state.selected_text)

            enriched = []
            for tool in state["categorized"]:
                # Mark tools as applicable based on current state
                applicable = True
                if tool.get("requires_selection") and not has_selection:
                    applicable = False
                if not has_active_file and tool.get("category") in ("refactor", "editor"):
                    applicable = False
                enriched.append({**tool, "applicable_now": applicable})

            logger.info("DiscoveryAgent: %d tools applicable in current state",
                       sum(1 for t in enriched if t.get("applicable_now")))
            return {**state, "enriched": enriched}
        except Exception as e:
            logger.warning("DiscoveryAgent: could not get editor state for enrichment: %s", e)
            return {**state, "enriched": state["categorized"]}

    async def _filter(self, state: DiscoveryState) -> DiscoveryState:
        """Node 4: Remove duplicates, internal-only commands, and non-developer tools."""
        source = state.get("enriched") or state.get("categorized") or state.get("raw_tools", [])

        seen_ids: set[str] = set()
        filtered = []
        for tool in source:
            cmd_id = tool["id"]
            if cmd_id in seen_ids:
                continue
            # Skip likely internal/debug commands
            if (
                "workbench.action.debug" in cmd_id or
                "workbench.action.terminal" in cmd_id or
                cmd_id.startswith("_")  # leading underscore = internal convention
            ):
                continue
            seen_ids.add(cmd_id)
            filtered.append(tool)

        # Ensure editor.action.rename is always present
        if not any(t["id"] == "editor.action.rename" for t in filtered):
            filtered.insert(0, {
                "id": "editor.action.rename",
                "label": "Rename Symbol",
                "category": "refactor",
                "keybinding": "F2",
                "requires_selection": False,
                "source": "vscode-api",
                "applicable_now": True,
            })

        logger.info("DiscoveryAgent: filtered to %d tools", len(filtered))
        return {**state, "filtered": filtered}

    async def _finalize(self, state: DiscoveryState) -> DiscoveryState:
        """Node 5: Build and store the final ToolCatalog."""
        from datetime import datetime, timezone

        source = state.get("filtered") or state.get("raw_tools", [])

        tools = []
        for t in source:
            # Validate category against allowed literals
            category = t.get("category", "other")
            if category not in ("refactor", "editor", "workbench", "other"):
                category = "other"
            tools.append(ToolEntry(
                id=t["id"],
                label=t.get("label", t["id"]),
                category=category,
                keybinding=t.get("keybinding"),
                requires_selection=t.get("requires_selection", False),
                source=t.get("source", "vscode-api"),
            ))

        vscode_version = state.get("vscode_version", "unknown")

        catalog = ToolCatalog(
            tools=tools,
            discovered_at=datetime.now(timezone.utc),
            vscode_version=vscode_version,
        )
        logger.info("DiscoveryAgent: finalized catalog with %d tools", len(tools))
        return {**state, "catalog": catalog}

    async def run(self) -> ToolCatalog:
        """Run the full discovery pipeline and return the ToolCatalog."""
        initial_state: DiscoveryState = {
            "raw_tools": [],
            "categorized": [],
            "enriched": [],
            "filtered": [],
            "catalog": None,
            "error": None,
        }
        final_state = await self.graph.ainvoke(initial_state)
        if final_state.get("error") and not final_state.get("catalog"):
            raise RuntimeError(f"Discovery failed: {final_state['error']}")
        return final_state["catalog"]
