import pytest



def test_extended_rule_engine_covers_additional_runtime_and_build_errors():
    from app.services.analyzer import analyze_content

    cases = [
        ("IndentationError: unexpected indent", "python", "IndentationError"),
        ("java.lang.NoClassDefFoundError: com/example/Widget", "java", "NoClassDefFoundError"),
        ("error: undefined reference to `calculate_total`", "cpp", "Linker Error"),
        ("PHP Fatal error: Uncaught Error", "php", "PHP Fatal Error"),
        ("SQLSTATE[42S02]: Base table or view not found", "sql", "SQL Syntax Error"),
        ("Access to fetch at URL has been blocked by CORS policy", "javascript", "CORS Configuration Error"),
        ("Error [ERR_PACKAGE_PATH_NOT_EXPORTED]: package subpath is not defined", "javascript", "Node Package Export Error"),
    ]

    for message, language, expected in cases:
        result = analyze_content(message, language)
        assert result["error_type"] == expected, (message, result)


def test_typescript_compiler_diagnostic_reports_file_and_line():
    from app.services.analyzer import extract_diagnostic_location

    result = extract_diagnostic_location(
        "src/components/App.tsx(27,9): error TS1005: ';' expected."
    )

    assert result["file_path"] == "src/components/App.tsx"
    assert result["error_line"] == 27
    assert result["location_confidence"] == 90


def test_auto_language_detection_uses_java_stack_trace():
    from app.services.analyzer import detect_language

    diagnostic = (
        "Exception in thread \"main\" java.lang.NullPointerException\n"
        "    at com.example.App.main(App.java:42)"
    )
    assert detect_language(diagnostic) == "java"
