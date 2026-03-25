import * as vscode from 'vscode';
import { AgentServer } from './server';

let server: AgentServer | undefined;

export function activate(context: vscode.ExtensionContext): void {
    server = new AgentServer(context);
    server.start(3000);

    context.subscriptions.push(
        vscode.commands.registerCommand('vscodeUiAgent.startServer', () => {
            server?.start(3000);
            vscode.window.showInformationMessage('UI Agent server started on port 3000');
        }),
        vscode.commands.registerCommand('vscodeUiAgent.stopServer', () => {
            server?.stop();
            vscode.window.showInformationMessage('UI Agent server stopped');
        }),
        { dispose: () => server?.stop() }
    );
}

export function deactivate(): void {
    server?.stop();
}
