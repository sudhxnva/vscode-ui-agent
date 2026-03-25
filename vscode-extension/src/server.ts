import * as http from 'http';
import * as vscode from 'vscode';
import express, { Request, Response, NextFunction } from 'express';
import { WebSocketServer, WebSocket } from 'ws';
import * as toolCatalog from './toolCatalog';
import * as symbolProvider from './symbolProvider';
import { executeCommand } from './executor';
import { CommandRequest } from './types';

export class AgentServer {
    private app: express.Application;
    private httpServer: http.Server | undefined;
    private wss: WebSocketServer | undefined;
    private clients: Set<WebSocket> = new Set();

    constructor(private context: vscode.ExtensionContext) {
        this.app = express();
        this.app.use(express.json());

        // CORS for all responses
        this.app.use((_req: Request, res: Response, next: NextFunction) => {
            res.setHeader('Access-Control-Allow-Origin', '*');
            next();
        });

        this.registerRoutes();
    }

    private registerRoutes(): void {
        this.app.get('/health', (_req: Request, res: Response) => {
            res.json({ status: 'ok', timestamp: new Date().toISOString() });
        });

        this.app.get('/tools', async (_req: Request, res: Response) => {
            try {
                const catalog = await toolCatalog.getAvailableTools();
                res.json(catalog);
            } catch (err) {
                res.status(500).json({ error: String(err) });
            }
        });

        this.app.get('/state', async (_req: Request, res: Response) => {
            try {
                const state = await symbolProvider.getEditorState();
                res.json(state);
            } catch (err) {
                res.status(500).json({ error: String(err) });
            }
        });

        this.app.get('/accessibility-tree', async (_req, res) => {
            try {
                // Return a simplified accessibility snapshot using VS Code's built-in
                // information. Full Playwright-based tree requires an external process.
                // This endpoint provides a lightweight alternative using what the
                // extension API can access.
                const editor = vscode.window.activeTextEditor;
                const accessibilityInfo = {
                    source: 'extension-api',
                    type: 'editor-metadata',
                    note: 'Full ARIA accessibility tree requires the Playwright driver (playwright/src/vscodeDriver.ts)',
                    activeEditor: editor ? {
                        fileName: editor.document.fileName,
                        languageId: editor.document.languageId,
                        lineCount: editor.document.lineCount,
                        cursorLine: editor.selection.active.line,
                    } : null,
                    visibleEditors: vscode.window.visibleTextEditors.map(e => ({
                        fileName: e.document.fileName,
                        languageId: e.document.languageId,
                    })),
                };
                res.json(accessibilityInfo);
            } catch (err) {
                res.status(500).json({ error: String(err) });
            }
        });

        this.app.post('/execute', async (req: Request, res: Response) => {
            try {
                if (!req.body || typeof req.body.command !== 'string') {
                    res.status(400).json({ error: 'Invalid request: command (string) is required' });
                    return;
                }
                const commandReq = req.body as CommandRequest;
                const result = await executeCommand(commandReq);
                res.json(result);
            } catch (err) {
                res.status(500).json({ error: String(err) });
            }
        });
    }

    start(port: number): boolean {
        if (this.httpServer) {
            // Already running — no-op
            return false;
        }

        this.httpServer = http.createServer(this.app);

        this.wss = new WebSocketServer({ server: this.httpServer });
        this.wss.on('connection', (ws: WebSocket) => {
            this.clients.add(ws);
            ws.on('close', () => this.clients.delete(ws));
            ws.on('error', (err) => {
                console.error('[vscode-ui-agent] WebSocket error:', err);
                this.clients.delete(ws);
            });
        });

        this.httpServer.listen(port, () => {
            console.log(`[vscode-ui-agent] HTTP server listening on port ${port}`);
        });
        return true;
    }

    stop(): void {
        // Terminate open WebSocket connections first
        for (const client of this.clients) {
            client.terminate();
        }
        this.clients.clear();

        if (this.wss) {
            this.wss.close();
            this.wss = undefined;
        }

        if (this.httpServer) {
            this.httpServer.close();
            this.httpServer = undefined;
        }
    }

    broadcast(msg: object): void {
        const payload = JSON.stringify(msg);
        for (const client of this.clients) {
            if (client.readyState === WebSocket.OPEN) {
                client.send(payload);
            }
        }
    }
}
