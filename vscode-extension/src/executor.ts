import * as vscode from 'vscode';
import { CommandRequest, CommandResult, EditorState } from './types';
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

/**
 * Types text into the currently focused input (used for the rename inline widget).
 * VSCode's rename input box is not a standard showInputBox — it's an inline editor
 * widget that receives keyboard input via the 'type' command.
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
