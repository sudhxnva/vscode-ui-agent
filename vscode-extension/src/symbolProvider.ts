import * as vscode from 'vscode';
import { EditorState, SymbolInfo } from './types';

function convertSymbol(sym: vscode.DocumentSymbol): SymbolInfo {
    return {
        name: sym.name,
        kind: sym.kind,
        detail: sym.detail || undefined,
        range: {
            start: { line: sym.range.start.line, character: sym.range.start.character },
            end: { line: sym.range.end.line, character: sym.range.end.character },
        },
        children: sym.children?.map(convertSymbol) ?? [],
    };
}

function findSymbolAtPosition(
    symbols: vscode.DocumentSymbol[],
    position: vscode.Position
): vscode.DocumentSymbol | undefined {
    for (const sym of symbols) {
        if (sym.range.contains(position)) {
            // Check children first (more specific)
            const child = findSymbolAtPosition(sym.children ?? [], position);
            return child ?? sym;
        }
    }
    return undefined;
}

export async function getEditorState(): Promise<EditorState> {
    const editor = vscode.window.activeTextEditor;

    if (!editor) {
        return {
            activeFile: '',
            languageId: '',
            cursorPosition: { line: 0, character: 0 },
            selectedText: null,
            symbolAtCursor: null,
            allSymbols: [],
        };
    }

    const position = editor.selection.active;
    const selectedText = editor.selection.isEmpty
        ? null
        : editor.document.getText(editor.selection);

    // Get document symbols via LSP
    let allVscodeSymbols: vscode.DocumentSymbol[] = [];
    try {
        const result = await vscode.commands.executeCommand<vscode.DocumentSymbol[]>(
            'vscode.executeDocumentSymbolProvider',
            editor.document.uri
        );
        allVscodeSymbols = result ?? [];
    } catch {
        // Symbol provider may not be available for all languages
        allVscodeSymbols = [];
    }

    const symbolAtCursorVscode = findSymbolAtPosition(allVscodeSymbols, position);

    return {
        activeFile: editor.document.uri.fsPath,
        languageId: editor.document.languageId,
        cursorPosition: { line: position.line, character: position.character },
        selectedText,
        symbolAtCursor: symbolAtCursorVscode ? convertSymbol(symbolAtCursorVscode) : null,
        allSymbols: allVscodeSymbols.map(convertSymbol),
    };
}
