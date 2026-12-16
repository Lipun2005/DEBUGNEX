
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


    java_match = re.search(r'\bat\s+.*?\(([^()\s]+\.java):(\d+)\)', content)
    if java_match:
        return {"error_line": int(java_match.group(2)), "file_path": java_match.group(1), "source_context": None, "location_confidence": 95}

    dotnet_match = re.search(r'\bin\s+(.+?\.(?:cs|fs|vb)):\s*line\s+(\d+)', content, re.IGNORECASE)
    if dotnet_match:
        return {"error_line": int(dotnet_match.group(2)), "file_path": dotnet_match.group(1).strip(), "source_context": None, "location_confidence": 95}

    go_match = re.search(r'(?m)^\s*(.+?\.go):(\d+)(?::\d+)?(?::|\s|$)', content)
    if go_match:
        return {"error_line": int(go_match.group(2)), "file_path": go_match.group(1).strip(), "source_context": None, "location_confidence": 90}

    rust_match = re.search(r'(?m)^\s*-->\s+(.+?\.rs):(\d+):\d+', content)
    if rust_match:
        return {"error_line": int(rust_match.group(2)), "file_path": rust_match.group(1).strip(), "source_context": None, "location_confidence": 95}

    php_match = re.search(r'(?:\bin\s+)?(.+?\.php)\s+on\s+line\s+(\d+)', content, re.IGNORECASE)
    if php_match:
        return {"error_line": int(php_match.group(2)), "file_path": php_match.group(1).strip(), "source_context": None, "location_confidence": 95}

    ruby_match = re.search(r'(?m)^\s*(.+?\.rb):(\d+)(?::in\b|$)', content)
    if ruby_match:
        return {"error_line": int(ruby_match.group(2)), "file_path": ruby_match.group(1).strip(), "source_context": None, "location_confidence": 90}

    native_match = re.search(r'(?m)^\s*(.+?\.(?:c|cc|cpp|cxx|h|hpp)):(\d+):\d+:\s*(?:fatal\s+)?error:', content, re.IGNORECASE)
    if native_match:
        return {"error_line": int(native_match.group(2)), "file_path": native_match.group(1).strip(), "source_context": None, "location_confidence": 95}

    # Compiler and linter diagnostics (TypeScript, ESLint, GCC/Clang, Python).
    compiler_patterns = [
        (r"(?m)^(.+?\.(?:ts|tsx|js|jsx))\((\d+),(\d+)\):\s*error\s+TS\d+", 2, 90),
        (r"(?m)^(.+?\.(?:py|pyi)):(\d+):(\d+):\s*(?:error|warning):", 2, 90),
        (r"(?m)^(.+?\.(?:js|jsx|ts|tsx)):(\d+):(\d+):\s*(?:error|warning)", 2, 90),
        (r"(?m)^(.+?\.(?:c|cc|cpp|cxx|h|hpp)):(\d+):(\d+):\s*(?:fatal\s+)?error:", 2, 95),
        (r"(?m)^(.+?\.(?:js|jsx|ts|tsx))\s+(\d+):(\d+)\s+error", 2, 85),
    ]
    for pattern, line_group, confidence in compiler_patterns:
        diagnostic = re.search(pattern, content, re.IGNORECASE)
        if diagnostic:
            line_number = int(diagnostic.group(line_group))
            source_lines = content.splitlines()
            context = (
                source_lines[line_number - 1].strip()
                if 0 < line_number <= len(source_lines)
                else None
            )
            return {
                "error_line": line_number,
                "file_path": diagnostic.group(1).strip(),
                "source_context": context,
                "location_confidence": confidence
            }

    # Browser/dev-server stack frames that omit the "at" prefix.
    generic_frame = re.search(
        r"(?m)^\s*((?:[A-Za-z]:)?[^\n]*?\.(?:js|jsx|ts|tsx|mjs|cjs)):(\d+):(\d+)\s*$",
        content
    )
    if generic_frame:
        return {
            "error_line": int(generic_frame.group(2)),
            "file_path": generic_frame.group(1).strip(),
            "source_context": None,
            "location_confidence": 85
        }

    # Safe fallback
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

    # Infer languages from diagnostic formats when the user leaves language on auto.
    if re.search(r"(?i)(?:java\.lang\.[A-Za-z]+Exception|Exception in thread \"|\.java:\d+)", content):
        return "java"
    if re.search(r"(?i)(?:unhandled exception\.\s+system\.|\.cs:\s*line\s+\d+)", content):
        return "csharp"
    if re.search(r"(?i)(?:panic:|runtime error:.*(?:nil pointer|index out of range))", content) and re.search(r"\.go:\d+", content):
        return "go"
    if re.search(r"(?i)(?:panicked at|error\[E\d+\])", content) and re.search(r"\.rs:\d+", content):
        return "rust"
    if re.search(r"(?i)(?:php fatal error:|uncaught (?:error|typeerror):|\.php on line \d+)", content):
        return "php"
    if re.search(r"(?i)(?:no method error|loaderror:|\.rb:\d+:in)", content):
        return "ruby"
    if re.search(r"(?i)(?:sqlstate\[|syntax error at or near|no such table|duplicate key value violates)", content):
        return "sql"
    if re.search(r"(?i)(?:undefined reference to|collect2: error:|ld returned \d+ exit status)", content):
        return "cpp" if re.search(r"\.cpp|\.cc|\.cxx", content) else "c"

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

    result = _apply_extended_error_rules(result, content)
    return result


def _apply_extended_error_rules(result, content):
    """Recognise common runtime, compiler, framework, and database errors."""
    if result.get("error_type") != "Unknown error":
        return result
    text = str(content).lower()
    rules = [
        ("ZeroDivisionError", ("zerodivisionerror", "division by zero"), "A division operation used a zero denominator.", "Validate the denominator before division and handle the zero case.", "high"),
        ("AttributeError", ("attributeerror",), "An object does not provide the requested attribute or method.", "Check the object's type, value, and attribute name; guard against None where appropriate.", "medium"),
        ("ValueError", ("valueerror", "invalid literal for int", "could not convert string to float"), "A value is incompatible with the requested conversion or operation.", "Validate and normalise input before conversion; handle invalid values explicitly.", "medium"),
        ("FileNotFoundError", ("filenotfounderror", "no such file or directory"), "A requested file or directory could not be found.", "Check the path, working directory, spelling, and file-existence assumptions.", "medium"),
        ("ImportError", ("importerror", "cannot import name"), "A requested symbol could not be imported from a module.", "Check the symbol name, package version, module path, and circular imports.", "high"),
        ("PermissionError", ("permissionerror", "permission denied"), "The process does not have permission to access a resource.", "Check operating-system permissions and run with only the minimum required access.", "high"),
        ("OSError", ("oserror",), "The operating system reported a file or resource operation failure.", "Inspect the underlying OS error, resource path, and permissions.", "medium"),
        ("RecursionError", ("recursionerror", "maximum recursion depth exceeded"), "Recursive calls exceeded the interpreter's recursion limit.", "Find the recursive cycle and add a correct base case or use iteration.", "high"),
        ("OverflowError", ("overflowerror",), "A numeric operation exceeded the supported range.", "Review numeric bounds and use an appropriate numeric representation.", "medium"),
        ("AssertionError", ("assertionerror",), "An assertion condition evaluated to false.", "Check the violated invariant and the input/state that reached the assertion.", "medium"),
        ("UnicodeDecodeError", ("unicodedecodeerror",), "Bytes could not be decoded using the selected character encoding.", "Confirm the file encoding and decode with the correct encoding; handle malformed bytes.", "medium"),
        ("ConnectionError", ("connectionerror", "connection refused", "connectionreseterror"), "A network connection could not be established or maintained.", "Check host, port, service availability, network access, and retry policy.", "high"),
        ("TimeoutError", ("timeouterror", "timed out"), "An operation did not complete before its timeout.", "Check service latency and network conditions; use bounded retries and suitable timeouts.", "medium"),
        ("MemoryError", ("memoryerror", "out of memory"), "The process could not allocate the required memory.", "Reduce data size, stream large inputs, and inspect retained objects.", "high"),
        ("TypeError", ("cannot read properties of undefined", "cannot read properties of null", "is not a function", "err_invalid_arg_type"), "An operation received a value of an unexpected type or attempted to access an unavailable value.", "Validate the value before use, check asynchronous data, and confirm the expected type.", "high"),
        ("ReferenceError", ("referenceerror", "is not defined"), "The runtime cannot resolve an identifier in the current scope.", "Check spelling, declaration order, imports, and lexical scope.", "medium"),
        ("RangeError", ("rangeerror", "invalid array length", "maximum call stack size exceeded"), "A value or operation exceeded an allowed range.", "Validate bounds and input sizes; inspect recursion for stack overflow.", "high"),
        ("URIError", ("urierror",), "A URI encoding or decoding operation received malformed input.", "Validate URI input and use matching encode/decode operations.", "medium"),
        ("ModuleNotFoundError", ("err_module_not_found", "cannot find module"), "Node.js could not resolve a requested module.", "Check the package installation, import path, package exports, and module type.", "high"),
        ("UnhandledPromiseRejection", ("unhandledpromiserejection", "unhandled promise rejection"), "A Promise rejected without a handled rejection path.", "Await the Promise or attach a catch handler and handle expected failures.", "high"),
        ("ENOENT", ("enoent:",), "Node.js could not find a requested filesystem path.", "Verify the path and working directory, and handle missing files explicitly.", "medium"),
        ("EACCES", ("eacces:",), "Node.js was denied access to a filesystem resource.", "Check ownership and permissions without granting unnecessary privileges.", "high"),
        ("ECONNREFUSED", ("econnrefused",), "The target service refused the network connection.", "Confirm the service is running and the host and port are correct.", "high"),
        ("NullPointerException", ("nullpointerexception",), "Java code dereferenced a null reference.", "Identify the null value at the reported frame and validate or initialise it before use.", "high"),
        ("ArrayIndexOutOfBoundsException", ("arrayindexoutofboundsexception",), "An array was accessed outside its valid index range.", "Check the array length and loop bounds before indexing.", "high"),
        ("IndexOutOfBoundsException", ("indexoutofboundsexception",), "A collection or sequence was accessed outside its valid range.", "Validate the index against the collection size.", "high"),
        ("NumberFormatException", ("numberformatexception",), "A string could not be parsed as the requested numeric type.", "Validate the input format and handle parsing failures.", "medium"),
        ("ClassCastException", ("classcastexception",), "A value was cast to an incompatible runtime type.", "Check the actual type and use safe type checks or polymorphism.", "high"),
        ("IllegalArgumentException", ("illegalargumentexception",), "A method received an argument outside its accepted contract.", "Validate arguments at the call site and inspect the method's preconditions.", "medium"),
        ("IllegalStateException", ("illegalstateexception",), "An operation was invoked while an object was in an invalid state.", "Check the object's lifecycle and call order.", "medium"),
        ("ConcurrentModificationException", ("concurrentmodificationexception",), "A collection was structurally modified while it was being iterated.", "Use an iterator's supported mutation methods or a suitable concurrent collection.", "high"),
        ("NullReferenceException", ("nullreferenceexception",), "Code attempted to access a member through a null reference.", "Inspect the value at the reported frame and validate or initialise it before access.", "high"),
        ("IndexOutOfRangeException", ("indexoutofrangeexception",), "An array index was outside the valid range.", "Check array bounds and collection length before indexing.", "high"),
        ("ArgumentNullException", ("argumentnullexception",), "A required method argument was null.", "Validate required arguments at the boundary and provide a meaningful error.", "medium"),
        ("InvalidOperationException", ("invalidoperationexception",), "An operation is invalid for the object's current state.", "Check the object's state and the method's documented preconditions.", "medium"),
        ("FormatException", ("formatexception",), "An input string was not in the expected format.", "Validate input and use safe parsing methods with explicit error handling.", "medium"),
        ("UnauthorizedAccessException", ("unauthorizedaccessexception",), "The process lacks permission to access the requested resource.", "Check resource permissions and application identity.", "high"),
        ("GoPanic", ("panic:", "runtime error: invalid memory address or nil pointer dereference", "slice bounds out of range", "index out of range"), "The Go program panicked because an operation violated a runtime safety condition.", "Inspect the panic message and first application frame; validate pointers and slice/index bounds.", "high"),
        ("RustPanic", ("panicked at", "index out of bounds", "called result::unwrap() on an err value"), "The Rust program panicked after an operation encountered an invalid state.", "Inspect the panic location and replace unchecked assumptions with explicit error handling where appropriate.", "high"),
        ("PHP Fatal Error", ("fatal error:", "uncaught error:", "uncaught typeerror:"), "PHP terminated after an uncaught fatal error or exception.", "Read the first application frame and inspect the reported file and line; handle the underlying exception.", "high"),
        ("NoMethodError", ("nomethoderror",), "Ruby attempted to call a method that is unavailable on the receiver.", "Check the receiver's value and type before invoking the method.", "medium"),
        ("LoadError", ("loaderror",), "Ruby could not load the requested file or library.", "Check the require path, gem installation, and active Ruby environment.", "high"),
        ("SQL Syntax Error", ("syntax error at or near", "you have an error in your sql syntax", "sqlite_error: near"), "The database parser rejected the SQL statement.", "Inspect the reported token and nearby SQL; use parameterised queries for values.", "high"),
        ("Database Object Not Found", ("no such table", "undefined table", "invalid object name"), "The query references a table or database object that is unavailable.", "Check schema, migrations, database selection, and exact object naming.", "high"),
        ("Database Column Not Found", ("no such column", "unknown column", "undefined column"), "The query references a column that is unavailable in the selected table or view.", "Check the schema and migrations, then confirm the column name.", "high"),
        ("Unique Constraint Violation", ("unique constraint failed", "duplicate key value violates unique constraint", "duplicate entry"), "The operation violates a uniqueness constraint.", "Check for an existing record or use a deliberate upsert/conflict strategy.", "medium"),
        ("Foreign Key Constraint Violation", ("foreign key constraint failed", "violates foreign key constraint"), "The operation references a related record that does not satisfy a foreign-key constraint.", "Create or select the referenced record first and verify relationship identifiers.", "high"),
        ("Database Connection Error", ("could not connect to server", "connection to server", "database is locked"), "The application could not access the database reliably.", "Check database availability, connection settings, locking, and transaction duration.", "high"),
        ("IndentationError", ("indentationerror", "unexpected indent", "unindent does not match"), "Python indentation is inconsistent or invalid for the surrounding block.", "Use consistent indentation (prefer four spaces) and align statements with their intended block.", "high"),
        ("TabError", ("taberror", "inconsistent use of tabs and spaces"), "Python source mixes tabs and spaces for indentation.", "Convert indentation to spaces consistently and configure the editor to insert spaces.", "high"),
        ("StopIteration", ("stopiteration",), "An iterator was exhausted or StopIteration escaped from a generator.", "Check iterator exhaustion and use a normal termination condition; inside generators return instead of raising StopIteration.", "medium"),
        ("NotImplementedError", ("notimplementederror",), "A method or code path is intentionally unimplemented or uses an abstract placeholder.", "Implement the required method or avoid calling the placeholder until it is implemented.", "medium"),
        ("UnboundLocalError", ("unboundlocalerror",), "A local variable is read before it has been assigned in the current function scope.", "Assign the variable on every path before reading it, and check for accidental local shadowing.", "high"),
        ("AssertionError", ("assertionerror",), "An assertion condition evaluated to false.", "Inspect the violated invariant and the input or state that reached the assertion.", "medium"),
        ("NoClassDefFoundError", ("noclassdeffounderror",), "The Java runtime could not load a class required at runtime.", "Check runtime dependencies, classpath/module-path configuration, and version compatibility.", "high"),
        ("ClassNotFoundException", ("classnotfoundexception",), "The Java class loader could not locate a requested class.", "Add the dependency to the runtime classpath and verify the fully qualified class name.", "high"),
        ("StackOverflowError", ("stackoverflowerror",), "The Java call stack was exhausted, commonly due to unbounded recursion.", "Find the recursive cycle and add a correct base case or replace recursion with iteration.", "high"),
        ("OutOfMemoryError", ("outofmemoryerror", "java heap space"), "The Java virtual machine could not allocate the required memory.", "Inspect retained objects and data volume; optimise memory use before changing heap limits.", "high"),
        ("SQLException", ("sqlexception", "sqlstate"), "A database operation failed and the database driver reported an SQL exception.", "Inspect the SQL state and nested database message; validate schema, parameters, and transaction state.", "high"),
        ("Linker Error", ("undefined reference to", "unresolved external symbol", "ld returned", "linker command failed"), "The linker could not resolve a required symbol or library.", "Check function definitions, linked libraries, build configuration, and compatible compiler/toolchain versions.", "high"),
        ("Segmentation Fault", ("segmentation fault", "segfault", "access violation"), "The process accessed memory outside a valid region.", "Inspect pointer lifetime, array bounds, and ownership; reproduce with a debugger and memory-safety tooling.", "high"),
        ("C++ Standard Library Range Error", ("std::out_of_range", "basic_string::substr", "vector::_m_range_check"), "A C++ standard-library operation received an index or range outside valid bounds.", "Validate indices against container size and check iterator validity before access.", "high"),
        ("C++ Allocation Failure", ("std::bad_alloc",), "A C++ allocation request could not be satisfied.", "Reduce peak allocations, release unused resources, and inspect unexpectedly large data structures.", "high"),
        ("Node Package Export Error", ("err_package_path_not_exported", "package path not exported"), "A Node.js import targets a package subpath that the package does not expose.", "Use a documented exported entry point or update the package version/import path.", "medium"),
        ("Node ESM Compatibility Error", ("err_require_esm", "require() of es module"), "CommonJS require() attempted to load an ES module.", "Use import syntax or a compatible dynamic import, and align the project module configuration.", "medium"),
        ("Node DNS Resolution Error", ("enotfound", "getaddrinfo enotfound"), "DNS could not resolve the requested host name.", "Verify the hostname, DNS configuration, and network connectivity.", "high"),
        ("Node Network Timeout", ("etimedout", "econnreset", "socket hang up"), "A network operation timed out or the connection was reset.", "Check service availability and network conditions; use bounded retries and suitable timeouts.", "high"),
        ("Node HTTP Headers Sent Error", ("err_http_headers_sent", "headers already sent"), "The server attempted to modify a response after headers had already been sent.", "Ensure each request path sends exactly one response and returns after sending it.", "high"),
        ("Node Invalid URL", ("err_invalid_url", "invalid url"), "A URL parser rejected the supplied URL or its components.", "Validate and encode URL components, and include the required scheme and host.", "medium"),
        ("Django Missing Model or Table", ("doesnotexist", "programmingerror: relation", "operationalerror: no such table"), "The Django ORM or database query references a missing record or database object.", "Check migrations, model filters, database selection, and whether the expected record exists.", "high"),
        ("Django Template Missing", ("templatedoesnotexist", "template does not exist"), "The framework could not locate the requested template.", "Check the template filename, configured template directories, and application registration.", "medium"),
        ("HTTP Authentication Error", ("401 unauthorized", "http 401"), "The request was rejected because valid authentication credentials were missing or invalid.", "Check the token or credentials, expiry, authentication header, and server-side identity configuration.", "high"),
        ("HTTP Permission Error", ("403 forbidden", "http 403"), "The authenticated request is not authorised to access the resource.", "Check role/permission policy and resource ownership; do not bypass access controls.", "high"),
        ("HTTP Resource Not Found", ("404 not found", "http 404"), "The requested route or resource could not be found.", "Check the URL, route registration, resource identifier, and deployment base path.", "medium"),
        ("HTTP Rate Limit", ("429 too many requests", "http 429", "rate limit exceeded"), "The service rejected the request because a rate limit was exceeded.", "Respect Retry-After when supplied, reduce request frequency, and apply bounded backoff.", "medium"),
        ("HTTP Server Error", ("500 internal server error", "http 500"), "The server failed while processing the request; the status alone does not identify the root cause.", "Inspect the server-side traceback and request correlation logs; avoid exposing secrets in logs.", "high"),
        ("Authentication Token Expired", ("token has expired", "jwt expired", "expired signature"), "The authentication token is expired or outside its validity window.", "Obtain a fresh token through the supported authentication flow and check clock synchronisation.", "medium"),
        ("CORS Configuration Error", ("cors policy", "access-control-allow-origin", "blocked by cors"), "The browser blocked a cross-origin request because the server's CORS policy did not permit it.", "Allow only the required frontend origin and verify preflight methods and headers on the API.", "high"),
    ]
    for error_name, patterns, explanation, fix, severity in rules:
        if any(pattern in text for pattern in patterns):
            result.update({
                "error_type": error_name,
                "severity": severity,
                "root_cause": explanation,
                "explanation": explanation,
                "suggested_fix": fix,
                "confidence": 88,
                "prevention_tips": [
                    "Keep the complete error message and stack trace.",
                    "Validate inputs and assumptions at system boundaries.",
                    "Add a regression test for the failure scenario."
                ],
                "analysis_source": "Extended rule engine"
            })
            break
    return result
