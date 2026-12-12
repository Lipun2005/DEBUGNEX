import * as vscode from "vscode";

const TOKEN_KEY = "debugnex.accessToken";

interface AnalysisResult {
    id?: number;
    language?: string;
    error_type?: string;
    severity?: string;
    root_cause?: string;
    explanation?: string;
    suggested_fix?: string;
    corrected_code?: string;
    confidence?: number;
    engine?: string;
    error_line?: number;
    file_path?: string;
    source_context?: string;
    prevention_tips?: string[];
}

let pendingFix: {
    editor: vscode.TextEditor;
    originalVersion: number;
    correctedCode: string;
} | undefined;

let pendingReport: number | undefined;

async function downloadLatestReport(
    context: vscode.ExtensionContext
): Promise<void> {
    if (pendingReport === undefined) {
        vscode.window.showWarningMessage(
            "Run an analysis first. No report is available to download."
        );
        return;
    }

    const token = await context.secrets.get(TOKEN_KEY);
    if (!token) {
        vscode.window.showWarningMessage("Please log in to DEBUGNEX first.");
        return;
    }

    const analysisId = pendingReport;

    try {
        await vscode.window.withProgress({
            location: vscode.ProgressLocation.Notification,
            title: "DEBUGNEX is preparing your PDF report..."
        }, async () => {
            const response = await fetch(
                `${apiUrl()}/api/analyses/${analysisId}/report`,
                {
                    method: "GET",
                    headers: {
                        Authorization: `Bearer ${token}`
                    }
                }
            );

            if (!response.ok) {
                const detail = await response.text();
                throw new Error(
                    `Report download failed (${response.status}): ${detail.slice(0, 300)}`
                );
            }

            const contentType = response.headers.get("content-type") || "";
            if (!contentType.toLowerCase().includes("application/pdf")) {
                throw new Error("The server did not return a PDF report.");
            }

            const bytes = new Uint8Array(await response.arrayBuffer());
            if (bytes.length === 0) {
                throw new Error("The downloaded PDF is empty.");
            }

            const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
            const defaultUri = workspaceFolder
                ? vscode.Uri.joinPath(
                    workspaceFolder.uri,
                    `DEBUGNEX_Report_${analysisId}.pdf`
                )
                : undefined;

            const destination = await vscode.window.showSaveDialog({
                defaultUri,
                saveLabel: "Save DEBUGNEX PDF",
                filters: { "PDF document": ["pdf"] }
            });

            if (!destination) return;

            await vscode.workspace.fs.writeFile(destination, bytes);
            vscode.window.showInformationMessage(
                `DEBUGNEX PDF report saved: ${destination.fsPath}`
            );
        });
    } catch (error) {
        vscode.window.showErrorMessage(
            `DEBUGNEX PDF: ${error instanceof Error ? error.message : String(error)}`
        );
    }
}

function apiUrl(): string {
    return (vscode.workspace.getConfiguration("debugnex")
        .get<string>("apiUrl") || "http://127.0.0.1:8000").replace(/\/+$/, "");
}

async function request(
    path: string,
    token: string,
    body?: unknown
): Promise<any> {
    const response = await fetch(`${apiUrl()}${path}`, {
        method: body === undefined ? "GET" : "POST",
        headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`
        },
        ...(body === undefined ? {} : { body: JSON.stringify(body) })
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.detail || `Backend request failed (${response.status})`);
    }
    return data;
}

async function getToken(context: vscode.ExtensionContext): Promise<string | undefined> {
    let token = await context.secrets.get(TOKEN_KEY);
    if (token) return token;

    const email = await vscode.window.showInputBox({
        title: "DEBUGNEX Login",
        prompt: "Enter your DEBUGNEX account email",
        ignoreFocusOut: true
    });
    if (!email) return undefined;

    const password = await vscode.window.showInputBox({
        title: "DEBUGNEX Login",
        prompt: "Enter your password",
        password: true,
        ignoreFocusOut: true
    });
    if (!password) return undefined;

    const result = await vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: "Signing in to DEBUGNEX..."
    }, async () => request("/api/auth/login", "", { email, password }));

    token = result.access_token;
    if (!token) throw new Error("Login response did not contain an access token.");

    await context.secrets.store(TOKEN_KEY, token);
    vscode.window.showInformationMessage("Signed in to DEBUGNEX.");
    return token;
}

function escapeHtml(value: unknown): string {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;"
    })[char]!);
}

function showReport(
    context: vscode.ExtensionContext,
    title: string,
    content: string
): void {
    const panel = vscode.window.createWebviewPanel(
        "debugnexReport",
        title,
        vscode.ViewColumn.Beside,
        { enableScripts: false }
    );

    panel.webview.html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:var(--vscode-font-family);color:var(--vscode-foreground);
padding:22px;line-height:1.6;max-width:1000px;margin:auto}
h1{font-size:23px}pre{white-space:pre-wrap;overflow-wrap:anywhere;
padding:14px;background:var(--vscode-textCodeBlock-background);
border:1px solid var(--vscode-panel-border);border-radius:8px}
.card{padding:14px;margin:12px 0;border:1px solid var(--vscode-panel-border);
border-radius:8px}h2{font-size:16px;color:var(--vscode-textLink-foreground)}
</style>
</head>
<body>
<h1>DEBUGNEX Intelligence Report</h1>
${content}
</body></html>`;
}

function reportSection(label: string, value: unknown): string {
    if (value === undefined || value === null || value === "") return "";
    return `<section class="card"><h2>${escapeHtml(label)}</h2><pre>${escapeHtml(value)}</pre></section>`;
}

function languageFor(document: vscode.TextDocument): string {
    const map: Record<string, string> = {
        javascript: "javascript",
        javascriptreact: "javascript",
        typescript: "typescript",
        typescriptreact: "typescript",
        python: "python",
        java: "java",
        c: "c",
        cpp: "cpp",
        csharp: "csharp",
        php: "php",
        go: "go",
        rust: "rust",
        ruby: "ruby",
        kotlin: "kotlin",
        swift: "swift",
        sql: "sql"
    };
    return map[document.languageId] || "auto";
}

async function analyze(
    context: vscode.ExtensionContext,
    generateTests: boolean
): Promise<void> {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
        vscode.window.showWarningMessage("Open a code file first.");
        return;
    }

    const code = editor.document.getText();
    if (code.trim().length < 3) {
        vscode.window.showWarningMessage("The active file is empty or too short.");
        return;
    }
    if (code.length > 50000) {
        vscode.window.showErrorMessage("DEBUGNEX currently accepts up to 50,000 characters.");
        return;
    }

    try {
        const token = await getToken(context);
        if (!token) return;

        const result = await vscode.window.withProgress({
            location: vscode.ProgressLocation.Notification,
            title: "DEBUGNEX is analyzing your file..."
        }, async () => {
            const analysis: AnalysisResult = await request("/api/analyze", token, {
                content: code,
                language: languageFor(editor.document),
                project_name: vscode.workspace.name || "VS Code project",
                input_type: "code"
            });

            let tests: any = undefined;
            if (generateTests) {
                tests = await request("/api/tests/generate", token, {
                    language: analysis.language || languageFor(editor.document),
                    error_type: analysis.error_type || "Unknown error",
                    original_code: code,
                    corrected_code: analysis.corrected_code || null
                });
            }
            return { analysis, tests };
        });

        const a = result.analysis;
        pendingReport = Number.isInteger(a.id) && a.id! > 0
            ? a.id
            : undefined;

        const sections = [
            reportSection("Error", a.error_type),
            reportSection("Severity", a.severity),
            reportSection("Root cause", a.root_cause),
            reportSection("Explanation", a.explanation),
            reportSection("Suggested fix", a.suggested_fix),
            reportSection("Diagnostic location",
                `${a.file_path || editor.document.fileName}\nLine: ${a.error_line ?? "Not identified"}\nConfidence: ${a.confidence ?? "N/A"}%`),
            reportSection("Source context", a.source_context),
            reportSection("Corrected code", a.corrected_code),
            reportSection("Analysis engine", a.engine),
            reportSection("Regression tests", result.tests ?
                JSON.stringify(result.tests, null, 2) : undefined)
        ];

        if (a.corrected_code) {
            pendingFix = {
                editor,
                originalVersion: editor.document.version,
                correctedCode: a.corrected_code
            };
        }

        showReport(context, "DEBUGNEX Analysis", sections.join(""));
        if (a.corrected_code) {
            const choice = await vscode.window.showInformationMessage(
                "DEBUGNEX found a proposed fix. Review it before applying.",
                "Preview fix",
                "Apply fix",
                "Not now"
            );
            if (choice === "Preview fix") {
                await previewFix();
            } else if (choice === "Apply fix") {
                await applyFix();
            }
        } else {
            vscode.window.showInformationMessage("DEBUGNEX analysis completed.");
        }
    } catch (error) {
        vscode.window.showErrorMessage(
            `DEBUGNEX: ${error instanceof Error ? error.message : String(error)}`
        );
    }
}

async function previewFix(): Promise<void> {
    if (!pendingFix) return;
    const fix = pendingFix;
    const preview = await vscode.workspace.openTextDocument({
        language: fix.editor.document.languageId,
        content: fix.correctedCode
    });
    await vscode.commands.executeCommand(
        "vscode.diff",
        fix.editor.document.uri,
        preview.uri,
        "DEBUGNEX: Original ↔ Proposed Fix"
    );
}

async function applyFix(): Promise<void> {
    if (!pendingFix) {
        vscode.window.showWarningMessage("There is no proposed fix to apply.");
        return;
    }
    const fix = pendingFix;
    if (fix.editor.document.isClosed ||
        fix.editor.document.version !== fix.originalVersion) {
        vscode.window.showErrorMessage(
            "The source file changed after analysis. Analyze it again before applying the fix."
        );
        pendingFix = undefined;
        return;
    }

    const confirmation = await vscode.window.showWarningMessage(
        "Apply the DEBUGNEX proposed fix to the active file?",
        { modal: true },
        "Apply"
    );
    if (confirmation !== "Apply") return;

    const fullRange = new vscode.Range(
        fix.editor.document.positionAt(0),
        fix.editor.document.positionAt(fix.editor.document.getText().length)
    );
    const applied = await fix.editor.edit(edit => {
        edit.replace(fullRange, fix.correctedCode);
    });

    if (applied) {
        pendingFix = undefined;
        vscode.window.showInformationMessage("DEBUGNEX fix applied.");
    } else {
        vscode.window.showErrorMessage("VS Code could not apply the proposed fix.");
    }
}

export function activate(context: vscode.ExtensionContext): void {
    context.subscriptions.push(
        vscode.commands.registerCommand("debugnex.login", async () => {
            try {
                await context.secrets.delete(TOKEN_KEY);
                await getToken(context);
            } catch (error) {
                vscode.window.showErrorMessage(String(error));
            }
        }),
        vscode.commands.registerCommand("debugnex.analyze", () =>
            analyze(context, false)
        ),
        vscode.commands.registerCommand("debugnex.generateTests", () =>
            analyze(context, true)
        ),
        vscode.commands.registerCommand("debugnex.downloadReport", () =>
            downloadLatestReport(context)
        ),
        vscode.commands.registerCommand("debugnex.logout", async () => {
            await context.secrets.delete(TOKEN_KEY);
            pendingFix = undefined;
            pendingReport = undefined;
            vscode.window.showInformationMessage("Logged out of DEBUGNEX.");
        })
    );
}

export function deactivate(): void {}
