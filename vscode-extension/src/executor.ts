import * as vscode from 'vscode';
import { CommandRequest, CommandResult, EditorState, SymbolInfo } from './types';
import { getEditorState } from './symbolProvider';

/**
 * Executes a VSCode command on behalf of the Python agent backend.
 *
 * This is the VSCode equivalent of JetBrains Driver's component.click() /
 * keyboard event synthesis in the IntelliJ version.
 */
export async function executeCommand(req: CommandRequest): Promise<CommandResult> {
    try {
        // Special pseudo-command: type text (for inline rename input box)
        if (req.command === '__type__') {
            return await typeText(req.inputText ?? '');
        }

        // Special pseudo-command: position cursor on a named symbol
        if (req.command === '__position__') {
            return await positionOnSymbol(req.args?.[0] as string);
        }

        // vscode.open requires a vscode.Uri, not a raw string
        if (req.command === 'vscode.open' && req.args && typeof req.args[0] === 'string') {
            const uri = vscode.Uri.file(req.args[0] as string);
            const output = await vscode.commands.executeCommand(req.command, uri);
            const newState = await getEditorState();
            return { success: true, output, newState };
        }

        // Execute the VSCode command
        const output = await vscode.commands.executeCommand(req.command, ...(req.args ?? []));

        // Give VSCode a moment to process async UI changes (e.g., rename dialog appearing)
        if (req.waitForDialog) {
            await delay(300);
        }

        // Capture state after execution for verification
        const newState = await getEditorState();

        return {
            success: true,
            output,
            newState,
        };
    } catch (err) {
        return {
            success: false,
            error: String(err),
        };
    }
}

async function positionOnSymbol(symbolName: string): Promise<CommandResult> {
    try {
        const state = await getEditorState();

        // Find the symbol in the document
        function findInSymbols(symbols: SymbolInfo[]): SymbolInfo | undefined {
            for (const sym of symbols) {
                if (sym.name === symbolName) return sym;
                const found = findInSymbols(sym.children ?? []);
                if (found) return found;
            }
            return undefined;
        }

        const target = findInSymbols(state.allSymbols);
        if (!target) {
            return { success: false, error: `Symbol '${symbolName}' not found in document` };
        }

        // Move cursor to the start of the symbol's range
        const { line, character } = target.range.start;
        await vscode.commands.executeCommand('revealLine', { lineNumber: line, at: 'center' });
        await vscode.commands.executeCommand('cursorMove', {
            to: 'wrappedLineStart',
        });
        // Position at the exact character
        const editor = vscode.window.activeTextEditor;
        if (editor) {
            const position = new vscode.Position(line, character);
            editor.selection = new vscode.Selection(position, position);
        }

        const newState = await getEditorState();
        return { success: true, newState };
    } catch (err) {
        return { success: false, error: String(err) };
    }
}

/**
 * Types text into the rename inline widget.
 * TIMING SENSITIVE: This must be called after editor.action.rename with waitForDialog=true
 * (300ms delay). On slower machines, the inline widget may not be focused yet.
 * The selectAll + type sequence will clobber the wrong context if focus shifts.
 */
async function typeText(text: string): Promise<CommandResult> {
    try {
        // Clear existing content first (select all), then type new name
        await vscode.commands.executeCommand('selectAll');
        await vscode.commands.executeCommand('type', { text });
        const newState = await getEditorState();
        return { success: true, newState };
    } catch (err) {
        return { success: false, error: String(err) };
    }
}

function delay(ms: number): Promise<void> {
    return new Promise(resolve => setTimeout(resolve, ms));
}
