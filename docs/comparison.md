# IntelliJ vs VSCode: Feasibility Comparison

## Overview
This document compares the GUI-grounded tool discovery approach between IntelliJ IDEA (using JetBrains Remote Robot/Driver) and VSCode (using Extension API + Playwright).

## Architecture Comparison

| Dimension | IntelliJ | VSCode |
|---|---|---|
| Driver layer | JetBrains Remote Robot (JVM) | VSCode Extension API (Node.js) |
| UI tree access | Live HTML component tree, XPath | getCommands() flat list + a11y tree |
| Tool enumeration | Walk menu hierarchy + tool windows | getCommands(true) — immediate, flat |
| Semantic context | Component labels, enabled/disabled | Document symbols, when clause context |
| Action execution | Component.click(), keyboard events | executeCommand(), type command |
| Feedback channel | Component property read-back | GET /state (symbol re-query) |

## Findings

### Discovery
*[Fill in after running discovery agent]*

### Execution — Rename Symbol
*[Fill in after running rename task]*

### Known Challenges
1. Silent command failures
2. Rename inline widget handling
3. `when` clause inaccessibility
4. Flat vs hierarchical discovery

## Pros and Cons

### VSCode Pros
- TBD

### VSCode Cons
- TBD

### IntelliJ Pros
- TBD

### IntelliJ Cons
- TBD
