import ast
from io import BytesIO
from pathlib import PurePosixPath
import stat
import re
import zipfile
import json
import subprocess
from pathlib import Path


from app.services.analyzer import analyze_content


MAX_ARCHIVE_SIZE = 10 * 1024 * 1024
MAX_FILE_SIZE = 100 * 1024
MAX_TOTAL_SIZE = 2 * 1024 * 1024
MAX_FILES = 100

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".cs",
    ".go", ".rs", ".php", ".rb", ".kt", ".kts",
    ".swift", ".dart", ".scala", ".sh", ".bash",
    ".r", ".lua", ".pl", ".ex", ".exs", ".hs",
    ".m", ".mm", ".vue", ".svelte",
    ".html", ".css", ".json", ".xml",
    ".yaml", ".yml", ".toml", ".sql"
}

IGNORED_DIRECTORIES = {
    "node_modules", ".git", ".venv", "venv",
    "__pycache__", "dist", "build"
}


def check_python_syntax(file_path: str, content: str) -> dict | None:
    try:
        ast.parse(content, filename=file_path)
        return None

    except SyntaxError as error:
        return {
            "file_path": file_path,
            "language": "python",
            "error_type": "Python Syntax Error",
            "severity": "high",
            "root_cause": error.msg,
            "suggested_fix": "Review and correct the Python syntax at the reported line.",
            "error_line": error.lineno,
            "source_context": error.text.strip() if error.text else None,
            "confidence": 100,
            "analysis_source": "Python AST"
        }


def check_python_static_issues(file_path: str, content: str) -> list[dict]:
    """Find only high-confidence Python errors provable from literal AST values."""
    try:
        tree = ast.parse(content, filename=file_path)
    except SyntaxError:
        return []

    lines = content.splitlines()
    findings = []

    def add_finding(node, error_type, root_cause, suggested_fix):
        line = getattr(node, "lineno", None)
        context = lines[line - 1].strip() if line and line <= len(lines) else None
        findings.append({
            "file_path": file_path,
            "language": "python",
            "error_type": error_type,
            "severity": "high",
            "root_cause": root_cause,
            "explanation": root_cause,
            "suggested_fix": suggested_fix,
            "error_line": line,
            "source_context": context,
            "confidence": 96,
            "analysis_source": "Python AST static rules"
        })

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod))
            and isinstance(node.right, ast.Constant)
            and node.right.value == 0
        ):
            add_finding(
                node,
                "ZeroDivisionError",
                "A division or modulo operation uses the literal value zero as its denominator.",
                "Check the denominator before the operation and handle the zero case explicitly."
            )
            continue

        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left = node.left
            right = node.right
            if (
                isinstance(left, ast.Constant)
                and isinstance(right, ast.Constant)
                and {type(left.value), type(right.value)} == {str, int}
            ):
                add_finding(
                    node,
                    "TypeError",
                    "The expression adds a string literal and an integer literal, which Python does not allow.",
                    "Choose the intended behavior: convert the numeric text to int/float for arithmetic, or convert the integer to str for concatenation."
                )
                continue

        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            index = node.slice.value
            target = node.value

            if isinstance(target, (ast.List, ast.Tuple)) and isinstance(index, int):
                length = len(target.elts)
                if index >= length or index < -length:
                    add_finding(
                        node,
                        "IndexError",
                        f"The literal sequence has {length} item(s), but index {index} is outside its valid range.",
                        "Use an index within the sequence bounds or check the sequence length before indexing."
                    )
                    continue

            if isinstance(target, ast.Dict):
                literal_keys = [
                    key.value for key in target.keys
                    if isinstance(key, ast.Constant)
                ]
                if (
                    len(literal_keys) == len(target.keys)
                    and index not in literal_keys
                ):
                    add_finding(
                        node,
                        "KeyError",
                        f"The literal dictionary does not contain the requested key {index!r}.",
                        "Use an existing key, check membership first, or use dict.get() with an appropriate default."
                    )
                    continue

        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"int", "float"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            value = node.args[0].value
            try:
                int(value) if node.func.id == "int" else float(value)
            except (ValueError, OverflowError):
                add_finding(
                    node,
                    "ValueError",
                    f"The literal string {value!r} cannot be converted using {node.func.id}().",
                    "Validate the input format or handle ValueError before converting."
                )

    return findings



def _check_tree_sitter_syntax(file_path: str, content: str) -> dict | None:
    """Fallback syntax diagnostics when the TypeScript npm compiler is absent."""
    extension = Path(file_path).suffix.lower()
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_javascript
        import tree_sitter_typescript

        if extension == ".tsx":
            grammar = tree_sitter_typescript.language_tsx()
            language = "typescript"
        elif extension == ".ts":
            grammar = tree_sitter_typescript.language_typescript()
            language = "typescript"
        else:
            grammar = tree_sitter_javascript.language()
            language = "javascript"

        parser = Parser(Language(grammar))
        tree = parser.parse(content.encode("utf-8"))
        if not tree.root_node.has_error:
            return None

        pending = [tree.root_node]
        error_node = None
        while pending:
            node = pending.pop(0)
            if node.type == "ERROR" or node.is_missing:
                error_node = node
                break
            pending[0:0] = node.children

        row = error_node.start_point.row if error_node else 0
        column = error_node.start_point.column if error_node else 0
        source_lines = content.splitlines()
        source_context = source_lines[row].strip() if row < len(source_lines) else None

        return {
            "file_path": file_path,
            "language": language,
            "error_type": "JavaScript/TypeScript Syntax Error",
            "severity": "high",
            "root_cause": (
                f"Tree-sitter found invalid or incomplete syntax near line {row + 1}."
            ),
            "suggested_fix": (
                "Review the reported line and its preceding statement for "
                "missing expressions, delimiters, or malformed syntax."
            ),
            "error_line": row + 1,
            "error_column": column + 1,
            "source_context": source_context,
            "confidence": 92,
            "analysis_source": "Tree-sitter"
        }
    except Exception:
        return None


def check_typescript_syntax(file_path: str, content: str) -> dict | None:
    project_root = Path(__file__).resolve().parents[3]
    typescript_path = (
        project_root
        / "frontend"
        / "node_modules"
        / "typescript"
    )

    if not typescript_path.exists():
        return _check_tree_sitter_syntax(file_path, content)

    extension = Path(file_path).suffix.lower()

    script_kind = {
        ".js": "JS",
        ".jsx": "JSX",
        ".ts": "TS",
        ".tsx": "TSX"
    }.get(extension, "TS")

    node_script = f"""
const ts = require({json.dumps(str(typescript_path))});
let input = "";

process.stdin.setEncoding("utf8");
process.stdin.on("data", chunk => input += chunk);
process.stdin.on("end", () => {{
    const data = JSON.parse(input);

    const kinds = {{
        JS: ts.ScriptKind.JS,
        JSX: ts.ScriptKind.JSX,
        TS: ts.ScriptKind.TS,
        TSX: ts.ScriptKind.TSX
    }};

    const result = ts.transpileModule(data.content, {{
        fileName: data.file_path,
        reportDiagnostics: true,
        compilerOptions: {{
            jsx: ts.JsxEmit.Preserve,
            target: ts.ScriptTarget.ES2020
        }}
    }});

    const diagnostics = (result.diagnostics || []).map(d => {{
        const position = d.file && d.start !== undefined
            ? d.file.getLineAndCharacterOfPosition(d.start)
            : null;

        return {{
            message: ts.flattenDiagnosticMessageText(d.messageText, "\\\\n"),
            line: position ? position.line + 1 : null
        }};
    }});

    process.stdout.write(JSON.stringify(diagnostics));
}});
"""

    try:
        completed = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({
                "file_path": file_path,
                "content": content,
                "script_kind": script_kind
            }),
            capture_output=True,
            text=True,
            timeout=10,
            check=True
        )

        diagnostics = json.loads(completed.stdout)

    except (subprocess.SubprocessError, json.JSONDecodeError):
        return _check_tree_sitter_syntax(file_path, content)

    if not diagnostics:
        return _check_tree_sitter_syntax(file_path, content)

    first_error = diagnostics[0]

    return {
        "file_path": file_path,
        "language": "typescript" if extension in {".ts", ".tsx"} else "javascript",
        "error_type": "JavaScript/TypeScript Syntax Error",
        "severity": "high",
        "root_cause": first_error["message"],
        "suggested_fix": "Review the reported syntax error and correct the source code.",
        "error_line": first_error["line"],
        "source_context": None,
        "confidence": 100,
        "analysis_source": "TypeScript Compiler"
    }



def build_dependency_map(extracted_files: dict) -> dict:
    known_files = set(extracted_files.keys())
    dependencies = {}

    for file_path, content in extracted_files.items():
        extension = PurePosixPath(file_path).suffix.lower()
        imports = set()

        if extension == ".py":
            try:
                tree = ast.parse(content)

                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imports.add(alias.name)

                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            imports.add(node.module)

            except SyntaxError:
                pass

        elif extension in {".js", ".jsx", ".ts", ".tsx"}:
            patterns = [
                r'import\s+(?:[^"\']*?\s+from\s+)?["\']([^"\']+)["\']',
                r'require\(["\']([^"\']+)["\']\)',
                r'import\(["\']([^"\']+)["\']\)'
            ]

            for pattern in patterns:
                imports.update(re.findall(pattern, content))

        resolved_files = []

        for imported in sorted(imports):
            if imported.startswith("."):
                base = PurePosixPath(file_path).parent
                candidate = str(base.joinpath(imported))

                possible_paths = [
                    candidate,
                    candidate + ".py",
                    candidate + ".js",
                    candidate + ".jsx",
                    candidate + ".ts",
                    candidate + ".tsx",
                    candidate + "/index.js",
                    candidate + "/index.ts",
                    candidate + "/index.tsx"
                ]

                for possible in possible_paths:
                    normalized = str(PurePosixPath(possible))

                    if normalized in known_files:
                        resolved_files.append(normalized)
                        break

            elif extension == ".py":
                module_path = imported.replace(".", "/")

                for possible in (
                    module_path + ".py",
                    module_path + "/__init__.py"
                ):
                    if possible in known_files:
                        resolved_files.append(possible)
                        break

        dependencies[file_path] = sorted(set(resolved_files))

    return {
        "dependencies": dependencies,
        "dependency_count": sum(
            len(items) for items in dependencies.values()
        ),
        "files_with_dependencies": sum(
            bool(items) for items in dependencies.values()
        )
    }

def analyze_function_flows(
    extracted_files: dict,
    dependency_map: dict,
    max_flows: int = 200
) -> dict:
    """Statically identify Python function definitions and cross-file calls."""

    if max_flows <= 0:
        return {
            "function_definitions": [],
            "cross_file_calls": [],
            "cross_file_call_count": 0
        }

    parsed_files = {}
    definitions = []
    definition_index = {}

    for file_path, content in extracted_files.items():
        if PurePosixPath(file_path).suffix.lower() != ".py":
            continue

        try:
            tree = ast.parse(content, filename=file_path)
        except SyntaxError:
            continue

        parsed_files[file_path] = tree

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parameters = [
                    arg.arg for arg in node.args.args
                ]

                definition = {
                    "file_path": file_path,
                    "function": node.name,
                    "line": node.lineno,
                    "parameters": parameters
                }

                definitions.append(definition)
                definition_index.setdefault(node.name, []).append(
                    definition
                )

    cross_file_calls = []

    for file_path, tree in parsed_files.items():
        dependencies = dependency_map.get(file_path, [])
        imported_symbols = {}
        imported_modules = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module_name = node.module or ""
                matching_file = next(
                    (
                        path for path in dependencies
                        if path.endswith(
                            module_name.replace(".", "/") + ".py"
                        )
                        or PurePosixPath(path).stem == module_name.split(".")[-1]
                    ),
                    None
                )

                if matching_file:
                    for alias in node.names:
                        imported_symbols[alias.asname or alias.name] = (
                            matching_file,
                            alias.name
                        )

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    module_name = alias.name.split(".")[0]
                    matching_file = next(
                        (
                            path for path in dependencies
                            if PurePosixPath(path).stem == module_name
                        ),
                        None
                    )

                    if matching_file:
                        imported_modules[
                            alias.asname or module_name
                        ] = matching_file

        class CallVisitor(ast.NodeVisitor):
            def __init__(self):
                self.current_function = "<module>"

            def visit_FunctionDef(self, node):
                previous = self.current_function
                self.current_function = node.name
                self.generic_visit(node)
                self.current_function = previous

            def visit_AsyncFunctionDef(self, node):
                self.visit_FunctionDef(node)

            def visit_Call(self, node):
                target_file = None
                target_function = None

                if isinstance(node.func, ast.Name):
                    called_name = node.func.id

                    if called_name in imported_symbols:
                        target_file, target_function = (
                            imported_symbols[called_name]
                        )
                    else:
                        matches = definition_index.get(called_name, [])
                        matches = [
                            item for item in matches
                            if item["file_path"] != file_path
                            and item["file_path"] in dependencies
                        ]

                        if len(matches) == 1:
                            target_file = matches[0]["file_path"]
                            target_function = called_name

                elif isinstance(node.func, ast.Attribute):
                    if isinstance(node.func.value, ast.Name):
                        module_alias = node.func.value.id

                        if module_alias in imported_modules:
                            target_file = imported_modules[module_alias]
                            target_function = node.func.attr

                if target_file and target_file != file_path:
                    cross_file_calls.append({
                        "source_file": file_path,
                        "caller": self.current_function,
                        "target_file": target_file,
                        "callee": target_function,
                        "line": node.lineno,
                        "arguments": [
                            ast.unparse(argument)
                            for argument in node.args
                        ]
                    })

                self.generic_visit(node)

        visitor = CallVisitor()
        visitor.visit(tree)

        if len(cross_file_calls) >= max_flows:
            cross_file_calls = cross_file_calls[:max_flows]
            break

    return {
        "function_definitions": definitions[:1000],
        "cross_file_calls": cross_file_calls,
        "cross_file_call_count": len(cross_file_calls)
    }





def analyze_value_flows(
    extracted_files: dict,
    function_flow_map: dict,
    max_flows: int = 200
) -> dict:
    """Trace static argument, parameter, return, and assignment evidence."""

    if max_flows <= 0:
        return {
            "value_flows": [],
            "value_flow_count": 0
        }

    parsed_files = {}

    for file_path, content in extracted_files.items():
        if PurePosixPath(file_path).suffix.lower() != ".py":
            continue

        try:
            parsed_files[file_path] = ast.parse(
                content,
                filename=file_path
            )
        except SyntaxError:
            continue

    def find_function(tree, function_name):
        matches = [
            node for node in ast.walk(tree)
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef)
            )
            and node.name == function_name
        ]

        return matches[0] if len(matches) == 1 else None

    def collect_returns(function_node):
        expressions = []

        class ReturnVisitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                if node is function_node:
                    self.generic_visit(node)

            def visit_AsyncFunctionDef(self, node):
                if node is function_node:
                    self.generic_visit(node)

            def visit_ClassDef(self, node):
                return

            def visit_Return(self, node):
                if node.value is not None:
                    expressions.append(
                        ast.unparse(node.value)
                    )

        ReturnVisitor().visit(function_node)

        return expressions[:20]

    value_flows = []

    for call in function_flow_map.get("cross_file_calls", []):
        source_file = call.get("source_file")
        target_file = call.get("target_file")

        source_tree = parsed_files.get(source_file)
        target_tree = parsed_files.get(target_file)

        if source_tree is None or target_tree is None:
            continue

        target_function = find_function(
            target_tree,
            call.get("callee")
        )

        if target_function is None:
            continue

        parameters = [
            argument.arg
            for argument in (
                target_function.args.posonlyargs
                + target_function.args.args
            )
        ]
        keyword_parameters = {
            argument.arg
            for argument in (
                target_function.args.args
                + target_function.args.kwonlyargs
            )
        }

        argument_bindings = []

        for index, argument in enumerate(call.get("arguments", [])):
            if index < len(parameters):
                argument_bindings.append({
                    "argument": argument,
                    "parameter": parameters[index],
                    "binding_type": "positional"
                })

        caller_name = call.get("caller")
        caller_node = (
            find_function(source_tree, caller_name)
            if caller_name != "<module>"
            else source_tree
        )

        if caller_node is None:
            continue

        parent_map = {
            child: parent
            for parent in ast.walk(source_tree)
            for child in ast.iter_child_nodes(parent)
        }

        assigned_to = []
        matching_call = None

        for node in ast.walk(caller_node):
            if not isinstance(node, ast.Call):
                continue

            if node.lineno != call.get("line"):
                continue

            matching_call = node
            parent = parent_map.get(node)

            if isinstance(parent, ast.Assign):
                assigned_to.extend(
                    ast.unparse(target)
                    for target in parent.targets
                )
            elif isinstance(parent, ast.AnnAssign):
                assigned_to.append(
                    ast.unparse(parent.target)
                )
            elif isinstance(parent, ast.NamedExpr):
                assigned_to.append(
                    ast.unparse(parent.target)
                )

            break

        if matching_call is not None:
            argument_bindings = []

            for index, argument in enumerate(matching_call.args):
                if index < len(parameters):
                    argument_bindings.append({
                        "argument": ast.unparse(argument),
                        "parameter": parameters[index],
                        "binding_type": "positional"
                    })

            for keyword in matching_call.keywords:
                if keyword.arg in keyword_parameters:
                    argument_bindings.append({
                        "argument": ast.unparse(keyword.value),
                        "parameter": keyword.arg,
                        "binding_type": "keyword"
                    })

        value_flows.append({
            "source_file": source_file,
            "target_file": target_file,
            "caller": caller_name,
            "callee": call.get("callee"),
            "call_line": call.get("line"),
            "target_function_line": target_function.lineno,
            "argument_bindings": argument_bindings,
            "return_expressions": collect_returns(target_function),
            "assigned_to": assigned_to[:10]
        })

        if len(value_flows) >= max_flows:
            break

    return {
        "value_flows": value_flows,
        "value_flow_count": len(value_flows)
    }

def get_related_project_context(
    file_path: str,
    extracted_files: dict,
    dependency_map: dict,
    max_files: int = 8,
    max_chars: int = 8000
) -> dict:
    """Collect related files across multiple dependency levels."""

    if max_files <= 0 or max_chars <= 0:
        return {}

    related_paths = []
    visited = {file_path}
    queue = [file_path]

    while queue and len(related_paths) < max_files:
        current_path = queue.pop(0)

        # Files imported by the current file.
        dependencies = dependency_map.get(current_path, [])

        # Files that import the current file.
        dependents = [
            source_path
            for source_path, imports in dependency_map.items()
            if isinstance(imports, list)
            and current_path in imports
        ]

        neighbors = []

        if isinstance(dependencies, list):
            neighbors.extend(dependencies)

        neighbors.extend(sorted(dependents))

        for related_path in neighbors:
            if related_path in visited:
                continue

            visited.add(related_path)

            related_content = extracted_files.get(related_path)

            if not isinstance(related_content, str):
                continue

            related_paths.append(related_path)
            queue.append(related_path)

            if len(related_paths) >= max_files:
                break

    return {
        path: extracted_files[path][:max_chars]
        for path in related_paths
    }

def analyze_project_archive(archive_bytes: bytes) -> dict:
    if not archive_bytes:
        raise ValueError("The uploaded ZIP file is empty.")

    if len(archive_bytes) > MAX_ARCHIVE_SIZE:
        raise ValueError("ZIP file exceeds the 10 MB upload limit.")

    extracted_files = {}
    total_size = 0

    try:
        with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
            entries = archive.infolist()

            if len(entries) > MAX_FILES:
                raise ValueError("Project contains too many files. Maximum: 100.")

            for entry in entries:
                if entry.is_dir():
                    continue

                normalized_name = entry.filename.replace("\\", "/")
                path = PurePosixPath(normalized_name)

                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or ":" in normalized_name
                    or not path.parts
                ):
                    raise ValueError("ZIP contains an unsafe file path.")

                if any(part in IGNORED_DIRECTORIES for part in path.parts):
                    continue

                extension = path.suffix.lower()

                if extension not in ALLOWED_EXTENSIONS:
                    continue

                unix_mode = entry.external_attr >> 16

                if stat.S_ISLNK(unix_mode):
                    raise ValueError("ZIP contains a symbolic link.")

                if entry.file_size > MAX_FILE_SIZE:
                    raise ValueError(
                        f"File exceeds the 100 KB limit: {normalized_name}"
                    )

                total_size += entry.file_size

                if total_size > MAX_TOTAL_SIZE:
                    raise ValueError(
                        "Extracted project files exceed the 2 MB limit."
                    )

                content_bytes = archive.read(entry)

                if len(content_bytes) > MAX_FILE_SIZE:
                    raise ValueError("A project file exceeded its size limit.")

                try:
                    content = content_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    continue

                extracted_files[normalized_name] = content

    except zipfile.BadZipFile as error:
        raise ValueError("The uploaded file is not a valid ZIP archive.") from error

    if not extracted_files:
        raise ValueError("No supported source files were found in the ZIP.")

    
    findings = []

    language_by_extension = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".c": "c",
        ".cc": "cpp",
        ".cpp": "cpp",
        ".cxx": "cpp",
        ".h": "c",
        ".hpp": "cpp",
        ".cs": "csharp",
        ".go": "go",
        ".rs": "rust",
        ".php": "php",
        ".rb": "ruby",
        ".kt": "kotlin",
        ".kts": "kotlin",
        ".swift": "swift",
        ".dart": "dart",
        ".scala": "scala",
        ".sh": "bash",
        ".bash": "bash",
        ".r": "r",
        ".lua": "lua",
        ".pl": "perl",
        ".ex": "elixir",
        ".exs": "elixir",
        ".hs": "haskell",
        ".m": "objective-c",
        ".mm": "objective-c++",
        ".vue": "javascript",
        ".svelte": "javascript"
    }

    for file_path, content in extracted_files.items():
        extension = PurePosixPath(file_path).suffix.lower()
        requested_language = language_by_extension.get(
            extension, "auto"
        )



        if requested_language == "python":
            syntax_finding = check_python_syntax(file_path, content)

            if syntax_finding:
                findings.append(syntax_finding)
                continue

            static_findings = check_python_static_issues(file_path, content)
            if static_findings:
                findings.extend(static_findings[:20])
                continue

        elif extension in {".js", ".jsx", ".ts", ".tsx"}:
            syntax_finding = check_typescript_syntax(file_path, content)

            if syntax_finding:
                findings.append(syntax_finding)
                continue

        result = analyze_content(content, requested_language)


        if result.get("error_type") != "Unknown error":

            findings.append({
                "file_path": file_path,
                "language": result.get("language"),
                "error_type": result.get("error_type"),
                "severity": result.get("severity"),
                "root_cause": result.get("root_cause"),
                "suggested_fix": result.get("suggested_fix"),
                "error_line": result.get("error_line"),
                "source_context": result.get("source_context"),
                "confidence": result.get("confidence")
            })

    
    project_map = build_dependency_map(extracted_files)

    function_flow_map = analyze_function_flows(
        extracted_files,
        project_map["dependencies"]
    )
    value_flow_map = analyze_value_flows(
    extracted_files,
    function_flow_map
)

    return {

        "project_file_count": len(extracted_files),
        "analyzed_files": list(extracted_files.keys()),
        "findings_count": len(findings),
        "findings": findings,
        "dependency_map": project_map["dependencies"],
        "_function_flow_map": function_flow_map,
        "_value_flow_map": value_flow_map,
        "dependency_count": project_map["dependency_count"],
        "files_with_dependencies": project_map["files_with_dependencies"],
        "analysis_mode": "static multi-file analysis",
        "execution_performed": False,
        "_file_contents": extracted_files
    }
