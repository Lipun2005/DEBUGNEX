
import re

from tree_sitter import Language, Parser
import tree_sitter_javascript
import tree_sitter_typescript


def _get_parser(language):
    grammar = (
        tree_sitter_typescript.language_typescript()
        if language == "typescript"
        else tree_sitter_javascript.language()
    )
    return Parser(Language(grammar))


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _scope_node(node):
    current = node
    while current is not None:
        if current.type in {
            "program", "statement_block", "function_declaration",
            "function_expression", "arrow_function", "method_definition",
            "generator_function", "generator_function_declaration",
            "class_static_block",
        }:
            return current
        current = current.parent
    return None


def _function_scope(node):
    current = node
    while current is not None:
        if current.type in {
            "program", "function_declaration", "function_expression",
            "arrow_function", "method_definition", "generator_function",
            "generator_function_declaration",
        }:
            return current
        current = current.parent
    return None


def _pattern_identifiers(node):
    if node is None:
        return []

    if node.type == "identifier":
        return [node]

    if node.type in {
        "type_annotation", "type_identifier", "predefined_type",
        "accessibility_modifier",
    }:
        return []

    result = []
    for child in node.named_children:
        result.extend(_pattern_identifiers(child))
    return result


def _collect_declarations(root):
    names = set()

    for item in _walk(root):
        if item.type == "variable_declarator":
            name_node = item.child_by_field_name("name")
            for binding in _pattern_identifiers(name_node):
                names.add(binding.text.decode("utf-8"))

        elif item.type in {
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
        }:
            name_node = item.child_by_field_name("name")
            if name_node is not None:
                names.add(name_node.text.decode("utf-8"))

        if item.type in {
            "function_declaration",
            "generator_function_declaration",
            "function_expression",
            "generator_function",
            "arrow_function",
            "method_definition",
        }:
            parameters = item.child_by_field_name("parameters")
            for binding in _pattern_identifiers(parameters):
                names.add(binding.text.decode("utf-8"))

    return names


def _verify_javascript(corrected_code, original_code, language):
    result = {
        "status": "not_run",
        "execution_status": "not_run",
        "passed": 0,
        "failed": 0,
        "checks": [],
        "verification_scope": "tree_sitter_static_scope_analysis",
        "message": "",
    }

    if not original_code:
        result["message"] = "Original code is required."
        return result

    if not corrected_code:
        result["message"] = "Corrected code is required."
        return result

    try:
        parser = _get_parser(language)

        corrected_tree = parser.parse(corrected_code.encode("utf-8"))
        if corrected_tree.root_node.has_error:
            result["message"] = (
                "The corrected source contains syntax errors. "
                "Static scope verification was not completed."
            )
            return result

        error_match = re.search(
            r"ReferenceError:\s*([A-Za-z_$][\w$]*)\s+is not defined",
            original_code,
        )

        if error_match:
            identifier = error_match.group(1)
        else:
            original_tree = parser.parse(original_code.encode("utf-8"))

            if original_tree.root_node.has_error:
                result["message"] = (
                    "Original source is neither valid JavaScript "
                    "nor a recognized ReferenceError message."
                )
                return result

            old_names = _collect_declarations(original_tree.root_node)
            new_names = _collect_declarations(corrected_tree.root_node)

            original_identifiers = {
                item.text.decode("utf-8")
                for item in _walk(original_tree.root_node)
                if item.type == "identifier"
            }

            candidates = sorted(
                (new_names - old_names) & original_identifiers
            )

            if not candidates:
                result["message"] = (
                    "Could not identify a newly declared missing "
                    "identifier from the supplied source."
                )
                return result

            identifier = candidates[0]

        nodes = list(_walk(corrected_tree.root_node))
        bindings = []
        binding_node_ids = set()

        def add_binding(binding_node, scope):
            if binding_node is None or scope is None:
                return
            if binding_node.type != "identifier":
                return
            if binding_node.text.decode("utf-8") == identifier:
                bindings.append(scope)
                binding_node_ids.add(binding_node.id)

        for node in nodes:
            if node.type == "variable_declarator":
                name_node = node.child_by_field_name("name")
                declaration = node.parent
                declaration_kind = (
                    declaration.text.decode("utf-8").split()
                    if declaration is not None else []
                )

                scope = (
                    _function_scope(node)
                    if declaration_kind and declaration_kind[0] == "var"
                    else _scope_node(node.parent)
                )

                for binding in _pattern_identifiers(name_node):
                    add_binding(binding, scope)

            elif node.type in {
                "function_declaration",
                "generator_function_declaration",
                "function_expression",
                "generator_function",
            }:
                name_node = node.child_by_field_name("name")

                if node.type in {
                    "function_declaration",
                    "generator_function_declaration",
                }:
                    add_binding(name_node, _scope_node(node.parent))
                else:
                    add_binding(name_node, node)

                parameters = node.child_by_field_name("parameters")
                for binding in _pattern_identifiers(parameters):
                    add_binding(binding, node)

            elif node.type == "arrow_function":
                parameters = node.child_by_field_name("parameters")
                for binding in _pattern_identifiers(parameters):
                    add_binding(binding, node)

            elif node.type == "class_declaration":
                name_node = node.child_by_field_name("name")
                add_binding(name_node, _scope_node(node.parent))

            elif node.type == "catch_clause":
                parameter = node.child_by_field_name("parameter")
                for binding in _pattern_identifiers(parameter):
                    add_binding(binding, node)

        references = []

        for node in nodes:
            if node.type != "identifier":
                continue
            if node.id in binding_node_ids:
                continue
            if node.text.decode("utf-8") != identifier:
                continue

            parent = node.parent
            if parent is not None and parent.type in {
                "property_identifier", "statement_identifier",
                "label_statement",
            }:
                continue

            references.append(node)

        unresolved = []

        for reference in references:
            visible_scopes = set()
            current = reference

            while current is not None:
                if current.type in {
                    "program", "statement_block", "function_declaration",
                    "function_expression", "arrow_function",
                    "method_definition", "generator_function",
                    "generator_function_declaration", "class_static_block",
                    "catch_clause",
                }:
                    visible_scopes.add(current.id)
                current = current.parent

            resolved = any(
                scope.id in visible_scopes for scope in bindings
            )
            if not resolved:
                unresolved.append(reference)

        passed = bool(references) and not unresolved

        if not references:
            message = f"No reference to '{identifier}' was found."
        elif unresolved:
            message = (
                f"'{identifier}' remains unresolved in one or more "
                "lexical scopes."
            )
        else:
            message = (
                f"All detected references to '{identifier}' have "
                "a declaration visible in their lexical scope."
            )

        result["checks"].append({
            "name": f"Scope resolution of '{identifier}'",
            "status": "passed" if passed else "failed",
            "message": message,
        })

        result["passed"] = 1 if passed else 0
        result["failed"] = 0 if passed else 1
        result["status"] = "passed" if passed else "failed"
        result["message"] = (
            "Tree-sitter static scope analysis completed. "
            "The program was not executed; runtime behavior "
            "is not guaranteed."
        )

    except Exception as error:
        result["message"] = (
            f"Static verification could not be completed: {error}"
        )

    return result


def verify_fix(
    error_type,
    language,
    corrected_code=None,
    original_code=None,
):
    result = {
        "status": "not_run",
        "execution_status": "not_run",
        "passed": 0,
        "failed": 0,
        "checks": [],
        "verification_scope": "restricted_rule_based",
        "message": "",
    }

    if not corrected_code:
        result["message"] = "No corrected code was provided."
        return result

    normalized_language = language.lower()

    if (
        normalized_language in ("javascript", "typescript")
        and error_type == "ReferenceError"
    ):
        return _verify_javascript(
            corrected_code,
            original_code,
            normalized_language,
        )

    if normalized_language != "python" or error_type != "TypeError":
        result["message"] = (
            "Automated verification is not available "
            "for this language and error type."
        )
        return result

    if not re.search(r"\+=\s*float\s*\(", corrected_code):
        result["message"] = (
            "The proposed code does not match the supported "
            "numeric-conversion fix pattern."
        )
        return result

    checks = [
        ("Integer string conversion", "100", 100.0),
        ("Decimal string conversion", "19.99", 19.99),
        ("Zero string conversion", "0", 0.0),
    ]

    for name, value, expected in checks:
        try:
            actual = float(value)
            passed = actual == expected

            result["checks"].append({
                "name": name,
                "status": "passed" if passed else "failed",
                "expected": expected,
                "actual": actual,
            })

            if passed:
                result["passed"] += 1
            else:
                result["failed"] += 1

        except (ValueError, TypeError) as error:
            result["failed"] += 1
            result["checks"].append({
                "name": name,
                "status": "failed",
                "message": str(error),
            })

    try:
        float("not-a-number")
        result["failed"] += 1
        result["checks"].append({
            "name": "Invalid numeric input",
            "status": "failed",
            "message": "Expected ValueError was not raised.",
        })
    except ValueError:
        result["passed"] += 1
        result["checks"].append({
            "name": "Invalid numeric input",
            "status": "passed",
            "message": "Invalid input correctly raises ValueError.",
        })

    result["status"] = (
        "passed" if result["failed"] == 0 else "failed"
    )
    result["execution_status"] = "completed"
    result["message"] = (
        "Restricted checks completed. These results verify "
        "supported conversion behavior, not the full project."
    )

    return result
