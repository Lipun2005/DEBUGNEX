
import re

def extract_diagnostic_location(content):
    matches = list(re.finditer(
        r'File ["\']([^"\']+)["\'], line (\d+)',
        content
    ))

    if not matches:
        return {
            "error_line": None,
            "file_path": None,
            "source_context": None,
            "location_confidence": 0
        }

    # Select the final (innermost) traceback frame.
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

    confidence = 95 if source_context else 75

    return {
        "error_line": error_line,
        "file_path": file_path,
        "source_context": source_context,
        "location_confidence": confidence
    }


def detect_language(content, requested="auto"):
    if requested.lower() != "auto":
        return requested.lower()

    if re.search(r"Traceback \(most recent call last\)", content):
        return "python"

    if re.search(
        r"(TypeError|ReferenceError|SyntaxError|at .+\.js:)",
        content
    ):
        return "javascript"

    if re.search(r"\b(def |import |print\(|self\.)", content):
        return "python"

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

            # Generate a targeted correction when the traceback
            # contains the actual failing arithmetic source line.
            source_match = re.search(
                r"(?m)^\s*([A-Za-z_]\w*\s*\+=\s*.+)$",
                content
            )

            if source_match:
                original_line = source_match.group(1).strip()
                left_side, right_side = original_line.split("+=", 1)

                corrected_line = (
                    f"{left_side.strip()} += float({right_side.strip()})"
                )

                result["corrected_code"] = corrected_line



            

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

    return result
