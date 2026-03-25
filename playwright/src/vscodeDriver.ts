/**
 * VSCode Playwright Driver
 *
 * Launches VSCode as an Electron app via Playwright and provides:
 * - Accessibility tree extraction (mirrors IntelliJ's JetBrains Driver UI tree)
 * - Screenshots for visual verification
 * - Direct UI interaction as fallback
 *
 * This is the optional GUI-grounded fallback when VSCode Extension API is insufficient.
 */
import { _electron as electron, ElectronApplication, Page } from 'playwright';
import * as fs from 'fs';
import * as path from 'path';
import { A11yNode, flattenA11yTree, findNodeByName } from './accessibilityTree';

export interface VSCodeDriverOptions {
    workspacePath: string;
    vscodePath?: string;   // Path to 'code' executable; auto-detected if omitted
}

export class VSCodeDriver {
    private app: ElectronApplication | null = null;
    private page: Page | null = null;

    async launch(options: VSCodeDriverOptions): Promise<void> {
        const executablePath = options.vscodePath ?? detectVSCodePath();

        console.log(`[VSCodeDriver] Launching VSCode at ${executablePath}`);

        this.app = await electron.launch({
            executablePath,
            args: [
                options.workspacePath,
                '--no-sandbox',
                '--disable-gpu',
            ],
        });

        // Get the main window (editor window)
        this.page = await this.app.firstWindow();

        // Wait for VSCode to fully load
        await this.page.waitForLoadState('domcontentloaded');
        await this.page.waitForTimeout(3000);  // VSCode needs extra time to initialize extensions

        console.log('[VSCodeDriver] VSCode launched and ready');
    }

    async getAccessibilityTree(): Promise<A11yNode | null> {
        if (!this.page) {
            throw new Error('VSCodeDriver not launched — call launch() first');
        }
        // page.accessibility was removed in Playwright v1.47+.
        // ariaSnapshot() is now on Locator; capture from the root element.
        // Returns a YAML string which we parse into our A11yNode tree.
        const yamlSnapshot = await this.page.locator(':root').ariaSnapshot();
        if (!yamlSnapshot) return null;
        return parseAriaSnapshot(yamlSnapshot);
    }

    async screenshot(outputPath?: string): Promise<Buffer> {
        if (!this.page) {
            throw new Error('VSCodeDriver not launched — call launch() first');
        }
        const buffer = await this.page.screenshot({ fullPage: true });
        if (outputPath) {
            await fs.promises.writeFile(outputPath, buffer);
            console.log(`[VSCodeDriver] Screenshot saved to ${outputPath}`);
        }
        return buffer;
    }

    async close(): Promise<void> {
        if (this.app) {
            await this.app.close();
            this.app = null;
            this.page = null;
            console.log('[VSCodeDriver] VSCode closed');
        }
    }

    get isLaunched(): boolean {
        return this.app !== null;
    }
}

/**
 * Parse Playwright's ariaSnapshot() YAML string into our A11yNode tree.
 *
 * ariaSnapshot() replaced the removed page.accessibility API (Playwright v1.47+).
 * The YAML format uses indented lines like:
 *   - role "name"
 *     - role "child name"
 *
 * This mirrors what JetBrains Driver returns for IntelliJ — a traversable tree
 * of UI components with role, name, and children.
 */
function parseAriaSnapshot(yaml: string): A11yNode {
    const lines = yaml.split('\n');
    const root: A11yNode = { role: 'root', name: '', children: [] };
    // Stack entries: [node, indentLevel]
    const stack: Array<{ node: A11yNode; indent: number }> = [{ node: root, indent: -1 }];

    for (const line of lines) {
        const trimmed = line.replace(/^[\s-]*/, '');
        if (!trimmed) continue;
        const indent = line.search(/\S/);

        // Parse "role" or role "name" or role "name" [value], with optional trailing colon for container roles
        const match = trimmed.match(/^(\w[\w-]*):?(?:\s+"([^"]*)")?(?:\s+(.*))?$/);
        const role = match?.[1] ?? 'generic';
        const name = match?.[2] ?? '';
        const value = match?.[3] ? match[3].trim() : undefined;

        const node: A11yNode = { role, name, children: [], ...(value ? { value } : {}) };

        // Pop stack until we find a parent with smaller indent
        while (stack.length > 1 && stack[stack.length - 1].indent >= indent) {
            stack.pop();
        }
        stack[stack.length - 1].node.children.push(node);
        stack.push({ node, indent });
    }

    // If root has a single child, return that child as the tree root
    return root.children.length === 1 ? root.children[0] : root;
}

/**
 * Auto-detect the VSCode executable path.
 */
function detectVSCodePath(): string {
    // Common installation paths by platform
    const candidates = process.platform === 'darwin'
        ? [
            '/Applications/Visual Studio Code.app/Contents/MacOS/Electron',
            // Homebrew cask installs to same location
          ]
        : process.platform === 'win32'
        ? [
            'C:\\Program Files\\Microsoft VS Code\\Code.exe',
            process.env.LOCALAPPDATA
                ? path.join(process.env.LOCALAPPDATA, 'Programs', 'Microsoft VS Code', 'Code.exe')
                : '',
          ].filter(Boolean)
        : [
            '/usr/share/code/code',          // apt/rpm install
            '/snap/bin/code',                // snap install
            '/usr/lib/code/code',            // alternative
          ];

    for (const p of candidates) {
        if (fs.existsSync(p)) {
            return p;
        }
    }

    throw new Error(
        'VSCode executable not found. Pass vscodePath option or ensure "code" is in PATH.'
    );
}

// Re-export tree utilities so callers can import from this module if convenient
export { flattenA11yTree, findNodeByName };
