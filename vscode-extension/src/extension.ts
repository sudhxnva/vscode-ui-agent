import * as vscode from 'vscode';
import { AgentServer } from './server';

let server: AgentServer | undefined;

export function activate(context: vscode.ExtensionContext): void {
    server = new AgentServer(context);
    server.start(3000);

    context.subscriptions.push(
        vscode.commands.registerCommand('vscodeUiAgent.startServer', () => {
            const started = server?.start(3000);
            if (started) {
                vscode.window.showInformationMessage('UI Agent server started on port 3000');
            } else {
                vscode.window.showInformationMessage('UI Agent server is already running');
            }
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
