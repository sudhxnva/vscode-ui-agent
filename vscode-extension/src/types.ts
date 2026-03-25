export interface SymbolInfo {
    name: string;
    kind: number;       // maps to vscode.SymbolKind enum values
    detail?: string;
    range: {
        start: { line: number; character: number };
        end: { line: number; character: number };
    };
    children?: SymbolInfo[];
}

export interface ToolEntry {
    id: string;               // e.g. "editor.action.rename"
    label: string;            // e.g. "Rename Symbol"
    category: "refactor" | "editor" | "workbench" | "other";
    keybinding?: string;      // e.g. "F2"
    requiresSelection: boolean;
    source: "vscode-api" | "playwright";
}

export interface ToolCatalog {
    tools: ToolEntry[];
    discoveredAt: string;     // ISO datetime
    vscodeVersion: string;
}

export interface EditorState {
    activeFile: string;
    languageId: string;
    cursorPosition: { line: number; character: number };
    selectedText: string | null;
    symbolAtCursor: SymbolInfo | null;
    allSymbols: SymbolInfo[];
}

export interface CommandRequest {
    command: string;
    args?: unknown[];
    inputText?: string;        // for __type__ pseudo-command
    waitForDialog?: boolean;
}

export interface CommandResult {
    success: boolean;
    output?: unknown;
    error?: string;
    newState?: EditorState;
}

export interface RenameTask {
    targetSymbol: string;
    newName: string;
    filePath: string;
}

export interface PlanStep {
    stepId: number;
    description: string;
    command: string;
    args: unknown[];
    expectedOutcome: string;
}

export interface Plan {
    goal: string;
    steps: PlanStep[];
}

export interface ExecutionResult {
    plan: Plan;
    stepsCompleted: number;
    success: boolean;
    finalState?: EditorState;
    error?: string;
}
