/**
 * Accessibility tree utilities for VSCode Playwright driver.
 *
 * The A11yNode shape mirrors what JetBrains Driver returns for IntelliJ IDEA:
 * a traversable tree of UI components with role, name, and value.
 *
 * Key research comparison:
 * - IntelliJ: HTML-based tree with XPath navigation, component class names, enabled/disabled state
 * - VSCode: ARIA accessibility tree with roles and names, no DOM/XPath access
 *
 * The VSCode tree is less structured for programmatic navigation (no XPath, no component IDs)
 * but more semantically meaningful for screen-reader-level interaction.
 */

export interface A11yNode {
    role: string;
    name: string;
    value?: string;
    focused?: boolean;
    expanded?: boolean;
    checked?: boolean | string;
    disabled?: boolean;
    children: A11yNode[];
}

/**
 * Flatten a nested A11yNode tree into a flat array.
 * Mirrors IntelliJ's component list format.
 */
export function flattenA11yTree(root: A11yNode): A11yNode[] {
    const result: A11yNode[] = [];
    function walk(node: A11yNode): void {
        result.push(node);
        for (const child of node.children) {
            walk(child);
        }
    }
    walk(root);
    return result;
}

/**
 * Find the first node matching by name (case-insensitive substring).
 */
export function findNodeByName(nodes: A11yNode[], name: string): A11yNode | undefined {
    const lower = name.toLowerCase();
    return nodes.find(n => n.name.toLowerCase().includes(lower));
}

/**
 * Find all nodes matching a role.
 */
export function findNodesByRole(nodes: A11yNode[], role: string): A11yNode[] {
    return nodes.filter(n => n.role === role);
}

/**
 * Find the rename input box in the accessibility tree.
 * The VSCode rename inline widget appears as a textbox near the cursor.
 */
export function findRenameInputBox(nodes: A11yNode[]): A11yNode | undefined {
    // The rename input box is typically a focused textbox
    return nodes.find(n =>
        n.role === 'textbox' &&
        (n.focused === true || n.name.toLowerCase().includes('rename'))
    );
}

/**
 * Summarize the tree for LLM consumption.
 * Prunes children-only-nodes and returns a compact representation.
 * This mirrors the "UI tree pruning" challenge noted in the IntelliJ research.
 */
export function summarizeTree(root: A11yNode, maxDepth: number = 4): object {
    function prune(node: A11yNode, depth: number): object {
        if (depth === 0) {
            return { role: node.role, name: node.name, childCount: node.children.length };
        }
        return {
            role: node.role,
            name: node.name,
            ...(node.value !== undefined ? { value: node.value } : {}),
            ...(node.focused ? { focused: true } : {}),
            ...(node.children.length > 0
                ? { children: node.children.map(c => prune(c, depth - 1)) }
                : {}),
        };
    }
    return prune(root, maxDepth);
}
