
import re


def extract_diagnostic_location(content):
    # 1. Python traceback location
    matches = list(re.finditer(
        r'File ["\']([^"\']+)["\'], line (\d+)',
        content
    ))

    if matches:
        match = matches[-1]
        file_path = match.group(1)
        error_line = int(match.group(2))

        lines = content.splitlines()
        header_line_index = content.count("\n", 0, match.start())

        source_context = None

        for following_line in lines[header_line_index + 1:]:
            if following_line.strip():
                source_context = following_line.strip()
                break

        return {
            "error_line": error_line,
            "file_path": file_path,
            "source_context": source_context,
            "location_confidence": 95 if source_context else 75
        }

    # 2. JavaScript/TypeScript runtime stack location
    js_stack_match = re.search(
        r'(?m)^\s*at\s+(?:.+?\s+\()?(.*?\.(?:js|jsx|ts|tsx|mjs|cjs)):(\d+):\d+\)?\s*$',
        content
    )

    if js_stack_match:
        return {
            "error_line": int(js_stack_match.group(2)),
            "file_path": js_stack_match.group(1),
            "source_context": None,
            "location_confidence": 95
        }

    # 3. JavaScript/TypeScript explicit ReferenceError
    error_match = re.search(
        r"ReferenceError:\s*([A-Za-z_$][\w$]*)\s+is not defined",
        content
    )

    if error_match:
        variable_name = error_match.group(1)

        for index, line in enumerate(content.splitlines()):
            if "ReferenceError:" in line:
                continue

            if re.search(rf"\b{re.escape(variable_name)}\b", line):
                return {
                    "error_line": index + 1,
                    "file_path": "Provided code",
                    "source_context": line.strip(),
                    "location_confidence": 85
                }

    # 4. JavaScript/TypeScript source-only ReferenceError detection
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_javascript
        import tree_sitter_typescript

        normalized_language = detect_language(content)

        if normalized_language in ("javascript", "typescript"):
            language_module = (
                tree_sitter_typescript.language_typescript()
                if normalized_language == "typescript"
                else tree_sitter_javascript.language()
            )

            parser = Parser(Language(language_module))
            tree = parser.parse(content.encode("utf-8"))

            if not tree.root_node.has_error:
                declarations = set()
                identifiers = []

                def walk(node):
                    yield node
                    for child in node.children:
                        yield from walk(child)

                for node in walk(tree.root_node):
                    if node.type in {
                        "variable_declarator",
                        "function_declaration",
                        "class_declaration",
                    }:
                        name_node = node.child_by_field_name("name")

                        if name_node:
                            declarations.add(
                                name_node.text.decode("utf-8")
                            )

                    elif node.type == "identifier":
                        identifiers.append(node)

                for node in identifiers:
                    name = node.text.decode("utf-8")

                    if name in declarations:
                        continue

                    parent = node.parent

                    # Ignore property names and declaration positions.
                    if parent and parent.type in {
                        "member_expression",
                        "property_identifier",
                        "variable_declarator",
                        "function_declaration",
                        "class_declaration",
                    }:
                        continue

                    if name in {
                        "console", "log", "window", "document",
                        "Math", "JSON", "Array", "Object",
                        "String", "Number", "Boolean", "Promise",
                        "Error", "undefined", "NaN", "Infinity"
                    }:
                        continue

                    row = node.start_point.row
                    lines = content.splitlines()

                    return {
                        "error_line": row + 1,
                        "file_path": "Provided code",
                        "source_context": lines[row].strip(),
                        "location_confidence": 80
                    }

    except Exception:
        pass

    # 5. Safe fallback
    return {
        "error_line": None,
        "file_path": None,
        "source_context": None,
        "location_confidence": 0
    }

def detect_language(content, requested="auto"):
    if requested and requested.lower() != "auto":
        return requested.lower()

    # Error traceback detection
    if re.search(r"Traceback \(most recent call last\)", content):
        return "python"

    if re.search(r"\.js:\d+|ReferenceError|Cannot read properties", content):
        return "javascript"

    # C#
    if re.search(r"\busing\s+System\b", content):
        return "csharp"

    # Kotlin
    if re.search(r"\bfun\s+main\s*\(", content) or re.search(r"\bval\s+\w+\s*=", content):
        return "kotlin"

    # Swift
    if re.search(r"\bimport\s+(Foundation|UIKit)\b", content):
        return "swift"

    # PHP
    if "<?php" in content:
        return "php"

    # SQL
    if re.search(r"\b(SELECT|INSERT INTO|UPDATE\s+\w+\s+SET|DELETE FROM|CREATE TABLE)\b", content, re.I):
        return "sql"

    # Rust
    if re.search(r"\bfn\s+main\s*\(", content) or "println!(" in content:
        return "rust"

    # Go
    if re.search(r"\bpackage\s+main\b", content) and re.search(r"\bfunc\s+main\s*\(", content):
        return "go"

    # C++
    if "#include <iostream>" in content or "std::cout" in content or "std::cin" in content:
        return "cpp"

    # Java
    if re.search(r"\bpublic\s+class\s+\w+", content) and "static void main" in content:
        return "java"

    # TypeScript
    if re.search(r"\binterface\s+\w+", content) or re.search(r":\s*(string|number|boolean)\b", content):
        return "typescript"

    # JavaScript
    if re.search(r"\b(const|let|var)\s+\w+\s*=", content) or "console.log(" in content:
        return "javascript"

    # C
    if "#include <stdio.h>" in content or "printf(" in content:
        return "c"

    # Python
    if re.search(r"\bdef\s+\w+\s*\(", content) or re.search(r"\bprint\s*\(", content):
        return "python"

    # Ruby
    if re.search(r"^\s*puts\s+", content, re.M):
        return "ruby"

    return "unknown"


def analyze_content(content, requested_language="auto"):
    language = detect_language(content, requested_language)
    text = content.lower()

    result = {
        "language": language,
        "error_type": "Unknown error",
        "severity": "medium",
        "root_cause": "The analyzer could not confidently identify the root cause.",
        "explanation": (
            "The supplied input does not match a supported diagnostic rule. "
            "Provide the complete error message and relevant source code."
        ),
        "suggested_fix": (
            "Inspect the complete stack trace and the source code around "
            "the reported location."
        ),
        "corrected_code": None,
        "confidence": 25,
        "engine": "rule-based",
        "prevention_tips": [
            "Include the complete stack trace.",
            "Provide the relevant source code.",
            "Add the language and framework version."
        ]
    }

    if language == "python":
        if (
    "unsupported operand type(s)" in text
    and "'int'" in text
    and "'str'" in text
):
            result.update({
                "error_type": "TypeError",
                "severity": "high",
                "root_cause": (
                    "An integer and a string are being added together."
                ),
                "explanation": (
                    "Python does not allow direct addition between an "
                    "integer and a string. Convert the value to the "
                    "appropriate type before adding."
                ),
                "suggested_fix": (
                    "If the value represents a number, convert it using "
                    "int() or float(). If it represents text, convert the "
                    "integer using str()."
                ),
                "confidence": 96,
                "prevention_tips": [
                    "Validate input types before arithmetic.",
                    "Use explicit conversions at input boundaries.",
                    "Add tests for mixed-type values."
                ]
            })

            # Do not guess whether mixed values should be converted to numbers or text.
            # Leave corrected_code unset until intent is established.



            

        elif "nameerror" in text or "is not defined" in text:
            result.update({
                "error_type": "NameError",
                "severity": "medium",
                "root_cause": (
                    "A variable or function is being used before it has "
                    "been defined, or its name is misspelled."
                ),
                "explanation": (
                    "Python cannot find the referenced name in the "
                    "current scope."
                ),
                "suggested_fix": (
                    "Check the spelling, define the variable before use, "
                    "and verify its scope."
                ),
                "confidence": 88
            })

        elif "indexerror" in text:
            result.update({
                "error_type": "IndexError",
                "severity": "medium",
                "root_cause": (
                    "The code is accessing a list or sequence index "
                    "that does not exist."
                ),
                "explanation": (
                    "The requested index is outside the available "
                    "sequence positions."
                ),
                "suggested_fix": (
                    "Check the sequence length before accessing the "
                    "index, and verify loop boundaries."
                ),
                "confidence": 90
            })

        elif "keyerror" in text:
            result.update({
                "error_type": "KeyError",
                "severity": "medium",
                "root_cause": (
                    "The code is accessing a dictionary key that "
                    "does not exist."
                ),
                "explanation": (
                    "The requested key is missing from the dictionary."
                ),
                "suggested_fix": (
                    "Check whether the key exists or use dict.get() "
                    "with a suitable default."
                ),
                "confidence": 90
            })

        elif "modulenotfounderror" in text:
            result.update({
                "error_type": "ModuleNotFoundError",
                "severity": "high",
                "root_cause": (
                    "Python cannot locate an imported module."
                ),
                "explanation": (
                    "The module may not be installed or the active "
                    "Python environment may be incorrect."
                ),
                "suggested_fix": (
                    "Install the required package in the active "
                    "environment and verify the interpreter."
                ),
                "confidence": 92
            })

        elif "syntaxerror" in text:
            result.update({
                "error_type": "SyntaxError",
                "severity": "high",
                "root_cause": (
                    "The Python parser encountered invalid syntax."
                ),
                "explanation": (
                    "The source code contains a syntax issue, such as "
                    "a missing colon, bracket, quote, or invalid statement."
                ),
                "suggested_fix": (
                    "Inspect the reported line and the line immediately "
                    "before it for missing or mismatched syntax."
                ),
                "confidence": 85
            })

    elif language in ("javascript", "js"):
        if "cannot read properties of undefined" in text:
            result.update({
                "error_type": "TypeError",
                "severity": "high",
                "root_cause": (
                    "The code is trying to access a property on an "
                    "undefined value."
                ),
                "explanation": (
                    "The object does not contain a usable value at "
                    "the point where the property is accessed."
                ),
                "suggested_fix": (
                    "Check the value before accessing its property. "
                    "Use optional chaining where appropriate."
                ),
                "confidence": 91
            })

        elif "referenceerror" in text:
            result.update({
                "error_type": "ReferenceError",
                "severity": "medium",
                "root_cause": (
                    "The code references a variable that is not "
                    "available in the current scope."
                ),
                "explanation": (
                    "JavaScript cannot resolve the referenced identifier."
                ),
                "suggested_fix": (
                    "Check variable spelling, declaration, and scope."
                ),
                "confidence": 88
            })

        elif "syntaxerror" in text:
            result.update({
                "error_type": "SyntaxError",
                "severity": "high",
                "root_cause": (
                    "The JavaScript parser encountered invalid syntax."
                ),
                "explanation": (
                    "A statement, expression, or delimiter is malformed."
                ),
                "suggested_fix": (
                    "Inspect the reported line for missing brackets, "
                    "quotes, commas, or invalid syntax."
                ),
                "confidence": 85
            })

    result.update(extract_diagnostic_location(content))


    # Additional common error coverage. Keep existing confident diagnoses unchanged.
    if isinstance(result, dict):
        error_text = str(content).lower()
        current_error = str(result.get("error_type", "")).lower()

        # Give both valid choices when Python mixes numbers and text.
        if (
            current_error == "typeerror"
            and "unsupported operand type(s)" in error_text
            and "'int'" in error_text
            and "'str'" in error_text
        ):
            result["suggested_fix"] = (
                "Choose the result you want:\n"
                "1. Numeric addition: return a + int(b)  # gives 30\n"
                "2. Text joining: return str(a) + b  # gives '1020'\n"
                "Use the first option for arithmetic and the second for text."
            )
            result["explanation"] = (
                "Python cannot directly add an integer and a string. "
                "Convert one value so both operands have the intended type."
            )

        # Add a diagnosis only when the existing analyzer did not recognise one.
        elif current_error in ("", "unknown error"):
            extra_errors = [
                (
                    "ZeroDivisionError",
                    ("zerodivisionerror", "division by zero"),
                    "Your code tried to divide a number by zero.",
                    "Check that the denominator is not zero before dividing."
                ),
                (
                    "AttributeError",
                    ("attributeerror",),
                    "Your code tried to use an attribute or method that the object does not have.",
                    "Check the object's type and spelling of the attribute. Make sure the object is not None."
                ),
                (
                    "ValueError",
                    ("valueerror", "invalid literal for int", "could not convert string to float"),
                    "A value has the right general type but is not valid for this operation.",
                    "Validate the input before converting it. For example: try: number = int(value) except ValueError: handle_invalid_input()"
                ),
                (
                    "FileNotFoundError",
                    ("filenotfounderror", "no such file or directory"),
                    "The program tried to open a file that could not be found.",
                    "Check the file path and filename. Use an absolute path or confirm the file exists."
                ),
                (
                    "ImportError",
                    ("importerror", "cannot import name"),
                    "Python could not import the requested name from a module.",
                    "Check the imported name, module location, and package version."
                ),
                (
                    "PermissionError",
                    ("permissionerror", "permission denied"),
                    "The program does not have permission to access this file or resource.",
                    "Check file permissions and whether another application is locking the file."
                ),
                (
                    "RangeError",
                    ("rangeerror",),
                    "JavaScript received a value outside the allowed range.",
                    "Check the value and keep it within the range accepted by the function."
                ),
            ]

            for name, patterns, explanation, fix in extra_errors:
                if any(pattern in error_text for pattern in patterns):
                    result.update({
                        "error_type": name,
                        "root_cause": explanation,
                        "explanation": explanation,
                        "suggested_fix": fix,
                        "severity": "high",
                        "confidence": 90
                    })
                    break

    return result
