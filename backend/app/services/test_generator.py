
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
        test_code = '''import pytest


def convert_price(value):
    return float(value)


def test_integer_price():
    assert convert_price("100") == 100.0


def test_decimal_price():
    assert convert_price("19.99") == 19.99


def test_zero_price():
    assert convert_price("0") == 0.0


def test_invalid_price():
    with pytest.raises(ValueError):
        convert_price("not-a-number")
'''

        test_cases = [
            {
                "name": "Integer price conversion",
                "input": '"100"',
                "expected": "100.0",
                "purpose": "Checks conversion of an integer string."
            },
            {
                "name": "Decimal price conversion",
                "input": '"19.99"',
                "expected": "19.99",
                "purpose": "Checks conversion of a decimal string."
            },
            {
                "name": "Zero price conversion",
                "input": '"0"',
                "expected": "0.0",
                "purpose": "Checks conversion of zero."
            },
            {
                "name": "Invalid price handling",
                "input": '"not-a-number"',
                "expected": "ValueError",
                "purpose": "Checks that invalid numeric input is rejected."
            }
        ]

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
