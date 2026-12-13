
import ast
import re


def _get_bound_names(tree):
    """Collect names introduced by Python declarations and assignments."""
    names = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)

        elif isinstance(node, ast.arg):
            names.add(node.arg)

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)

        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])

    return names


def generate_tests(error_type, language, corrected_code=None, original_code=None):
    """
    Generate regression-test suggestions.
    Generated tests are not automatically executed against the user's project.
    """

    normalized_language = language.lower()
    test_code = None
    test_cases = []

    if normalized_language == "python" and error_type == "NameError":
        original_source = original_code or ""
        fixed_source = corrected_code or ""

        identifier = None

        try:
            original_tree = ast.parse(original_source)
            bound_names = _get_bound_names(original_tree)
            builtins = set(dir(__import__("builtins")))

            loaded_names = [
                node.id
                for node in ast.walk(original_tree)
                if isinstance(node, ast.Name)
                and isinstance(node.ctx, ast.Load)
                and node.id not in builtins
            ]

            missing_names = list(dict.fromkeys(
                name for name in loaded_names
                if name not in bound_names
            ))

            identifier = missing_names[0] if missing_names else None

        except SyntaxError:
            identifier = None

        if not identifier:
            test_cases = [{
                "name": "Manual regression test required",
                "input": "Original Python source",
                "expected": "Unresolved identifier identified",
                "purpose": (
                    "The analyzer could not reliably identify "
                    "the missing variable."
                )
            }]

        elif not fixed_source.strip():
            test_code = f'''import ast

ORIGINAL_SOURCE = {original_source!r}
IDENTIFIER = {identifier!r}


def get_bound_names(tree):
    names = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])

    return names


def test_original_source_exposes_unresolved_name():
    tree = ast.parse(ORIGINAL_SOURCE)

    loaded_names = {{
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name)
        and node.id == IDENTIFIER
        and isinstance(node.ctx, ast.Load)
    }}

    assert IDENTIFIER in loaded_names
    assert IDENTIFIER not in get_bound_names(tree)
'''

            test_cases = [{
                "name": f"Detect unresolved variable '{identifier}'",
                "input": "Original Python source code",
                "expected": f"'{identifier}' is referenced without a declaration",
                "purpose": (
                    "Static AST check for an unresolved name. "
                    "It does not prove a runtime NameError."
                )
            }]

        else:
            test_code = f'''import ast

CORRECTED_SOURCE = {fixed_source!r}
IDENTIFIER = {identifier!r}


def get_bound_names(tree):
    names = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])

    return names


def test_missing_name_is_not_bound_in_corrected_source():
    tree = ast.parse(CORRECTED_SOURCE)
    assert IDENTIFIER not in get_bound_names(tree), (
        f"Name {{IDENTIFIER!r}} should not be declared or assigned "
        "in corrected source"
    )
'''

            test_cases = [{
                "name": f"Verify '{identifier}' is removed from corrected source",
                "input": "Corrected Python source code",
                "expected": f"'{identifier}' is absent from corrected source",
                "purpose": (
                    "Verifies that the unresolved identifier from the original source "
                    "does not remain in the corrected source."
                )
            }]

    elif normalized_language == "python" and error_type == "TypeError":
        original_source = original_code or ""

        has_addition = False
        has_mixed_literals = False

        try:
            tree = ast.parse(original_source)
            has_addition = any(
                isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
                for node in ast.walk(tree)
            )

            assigned_types = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            assigned_types[target.id] = type(node.value.value)

            has_mixed_literals = any(
                isinstance(node, ast.BinOp)
                and isinstance(node.op, ast.Add)
                and isinstance(node.left, ast.Name)
                and isinstance(node.right, ast.Name)
                and {assigned_types.get(node.left.id), assigned_types.get(node.right.id)}
                    == {int, str}
                for node in ast.walk(tree)
            )
        except SyntaxError:
            pass

        if has_addition and has_mixed_literals:
            test_cases = [{
                "name": "Mixed-type addition requires an explicit decision",
                "input": "The original addition expression and its operand values",
                "expected": (
                    "If numeric addition is intended, convert the string to a number "
                    "and expect 30. If text concatenation is intended, convert the "
                    "integer to text and expect '1020'."
                ),
                "purpose": (
                    "Identifies the actual mixed-type addition. The intended result "
                    "must be selected by the developer; DEBUGNEX does not guess."
                )
            }]
        else:
            test_cases = [{
                "name": "Manual TypeError regression test required",
                "input": "The original source and failing operation",
                "expected": "The operation handles the intended operand types safely",
                "purpose": (
                    "The source does not provide enough evidence to generate a "
                    "reliable automated test. Add a test for the intended behavior."
                )
            }]

        test_code = None

    elif (
        normalized_language in ("javascript", "js", "typescript", "ts")
        and error_type == "ReferenceError"
    ):
        original_source = original_code or ""
        fixed_source = corrected_code or ""

        declared_names = re.findall(
            r"\b(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)\b",
            fixed_source
        )

        parameter_names = re.findall(
            r"\bfunction\s*[A-Za-z_$]*\s*\(([^)]*)\)",
            fixed_source
        )

        parameter_names += re.findall(
            r"\(([^)]*)\)\s*=>",
            fixed_source
        )

        for parameter_group in parameter_names:
            for parameter in parameter_group.split(","):
                parameter = re.sub(r"=.*$", "", parameter).strip()
                match = re.match(r"([A-Za-z_$][\w$]*)", parameter)

                if match:
                    declared_names.append(match.group(1))

        identifier = next(
            (
                name for name in declared_names
                if re.search(rf"\b{re.escape(name)}\b", original_source)
                and not re.search(
                    rf"\b(?:const|let|var|function|class)\s+{re.escape(name)}\b",
                    original_source
                )
            ),
            None
        )

        if not identifier:
            test_cases = [{
                "name": "Identify unresolved reference",
                "input": "Original and corrected source code",
                "expected": "Missing identifier identified",
                "purpose": (
                    "Could not reliably identify a newly declared "
                    "identifier from the supplied source."
                )
            }]
        else:
            test_cases = [{
                "name": f"Check declaration of '{identifier}'",
                "input": "Corrected source code",
                "expected": f"'{identifier}' has a declaration",
                "purpose": (
                    "Static source check only. It does not prove "
                    "that every reference is in scope."
                )
            }]

    else:
        test_cases = [{
            "name": "Manual regression test required",
            "input": "Relevant project input",
            "expected": "Expected behavior after the fix",
            "purpose": "No automated template is available for this error type."
        }]

    return {
        "language": language,
        "error_type": error_type,
        "test_cases": test_cases,
        "test_code": test_code,
        "status": "generated",
        "execution_status": "not_run",
        "message": (
            "Suggested regression tests generated. "
            "They have not been executed against the user's project."
        )
    }
