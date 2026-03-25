# VSCode UI Agent

Research prototype for "Agentic Tool Discovery in IDE via GUI-Grounded Interaction."

This system adapts the IntelliJ GUI-grounded tool discovery approach to VSCode, replacing JetBrains Remote Robot/Driver with the VSCode Extension API (primary) and Playwright for Electron (fallback).

## Architecture

**VSCode Extension** (TypeScript, port 3000) — the "driver layer":
- Exposes available IDE tools via `vscode.commands.getCommands()`
- Provides editor state (document symbols, cursor position)
- Executes VSCode commands on behalf of the Python agents

**Python Backend** (FastAPI, port 8080) — the agent layer:
- DiscoveryAgent: enumerates VSCode tools via LangGraph
- PlannerAgent: maps refactoring goals to ordered VSCode commands
- ExecutorAgent: executes plans and verifies results

**Playwright** (optional fallback):
- Accesses VSCode's Electron accessibility tree
- Provides screenshots for visual verification

## Setup

### Extension
```bash
cd vscode-extension
npm install
npm run build
```
Install the extension in VSCode (F5 to launch Extension Development Host).

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Add OPENAI_API_KEY
python src/api.py
```

## Usage

1. Open a TypeScript/JavaScript project in VSCode
2. The extension activates automatically and starts the server on port 3000
3. Run the Python backend on port 8080
4. Use the API to discover tools and execute refactoring tasks:

```bash
# Discover available tools
curl -X POST http://localhost:8080/discover

# Plan a rename
curl -X POST http://localhost:8080/plan \
  -H "Content-Type: application/json" \
  -d '{"target_symbol": "calculateTotal", "new_name": "computeTotal", "file_path": "src/utils.ts"}'

# Execute the plan
curl -X POST http://localhost:8080/execute \
  -H "Content-Type: application/json" \
  -d '<plan_json>'
```

## Comparison with IntelliJ

See [docs/comparison.md](docs/comparison.md) for a detailed comparison of the two approaches.

## Research Context

Part of CSCI-7000-005 research project. Related repos:
- [tool-discovery-agent](https://github.com/sudhxnva/tool-discovery-agent) — IntelliJ version
