import * as vscode from 'vscode';
import { ToolEntry, ToolCatalog } from './types';

// Keywords that identify refactoring/editing commands relevant to the agent
const REFACTOR_KEYWORDS = [
    'rename', 'extract', 'refactor', 'inline', 'move', 'change.signature',
    'editor.action', 'codeAction', 'quickfix'
];

const CATEGORY_MAP: Record<string, ToolEntry['category']> = {
    rename: 'refactor',
    extract: 'refactor',
    refactor: 'refactor',
    inline: 'refactor',
    'change.signature': 'refactor',
    codeAction: 'refactor',
    quickfix: 'refactor',
    'editor.action': 'editor',
    workbench: 'workbench',
};

function inferCategory(commandId: string): ToolEntry['category'] {
    for (const [keyword, category] of Object.entries(CATEGORY_MAP)) {
        if (commandId.toLowerCase().includes(keyword.toLowerCase())) {
            return category;
        }
    }
    return 'other';
}

function inferLabel(commandId: string): string {
    // Convert "editor.action.rename" → "Editor Action Rename"
    return commandId
        .split('.')
        .map(part => part.charAt(0).toUpperCase() + part.slice(1))
        .join(' ');
}

export async function getAvailableTools(): Promise<ToolCatalog> {
    // Get all registered commands (true = include internal commands)
    const allCommands = await vscode.commands.getCommands(true);

    // Filter to commands relevant to refactoring/editing
    const relevantCommands = allCommands.filter(cmd =>
        REFACTOR_KEYWORDS.some(kw => cmd.toLowerCase().includes(kw.toLowerCase()))
    );

    const tools: ToolEntry[] = relevantCommands.map(cmd => ({
        id: cmd,
        label: inferLabel(cmd),
        category: inferCategory(cmd),
        keybinding: undefined,  // keybinding lookup is async/complex; omit for now
        requiresSelection: cmd.toLowerCase().includes('selected') ||
                          cmd.toLowerCase().includes('selection'),
        source: 'vscode-api' as const,
    }));

    // Always ensure editor.action.rename is included (it may not match keywords)
    if (!tools.find(t => t.id === 'editor.action.rename')) {
        tools.unshift({
            id: 'editor.action.rename',
            label: 'Rename Symbol',
            category: 'refactor',
            keybinding: 'F2',
            requiresSelection: false,
            source: 'vscode-api',
        });
    }

    return {
        tools,
        discoveredAt: new Date().toISOString(),
        vscodeVersion: vscode.version,
    };
}
