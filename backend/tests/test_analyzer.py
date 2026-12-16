
import unittest

from app.services.analyzer import (
    analyze_content,
    detect_language,
    extract_diagnostic_location
)


class TestLanguageDetection(unittest.TestCase):

    def test_detect_python_traceback(self):
        content = "Traceback (most recent call last):"
        self.assertEqual(detect_language(content), "python")

    def test_detect_javascript_error(self):
        content = "ReferenceError: x is not defined"
        self.assertEqual(detect_language(content), "javascript")

    def test_respect_requested_language(self):
        self.assertEqual(
            detect_language("some code", "python"),
            "python"
        )


class TestPythonAnalysis(unittest.TestCase):

    def test_detect_integer_string_type_error(self):
        content = """
TypeError: unsupported operand type(s) for +: 'int' and 'str'
total += item["price"]
"""
        result = analyze_content(content, "python")

        self.assertEqual(result["error_type"], "TypeError")
        self.assertEqual(result["severity"], "high")
        self.assertGreaterEqual(result["confidence"], 90)
        self.assertIsNone(result["corrected_code"])

    def test_detect_innermost_traceback_location(self):
        content = '''Traceback (most recent call last):
  File "app.py", line 18, in <module>
    result = calculate_total(items)
  File "app.py", line 12, in calculate_total
    total += item["price"]
TypeError: unsupported operand type(s) for +=
'''

        result = extract_diagnostic_location(content)

        self.assertEqual(result["error_line"], 12)
        self.assertEqual(result["file_path"], "app.py")
        self.assertEqual(
            result["source_context"],
            'total += item["price"]'
        )
        self.assertEqual(result["location_confidence"], 95)

    def test_detect_key_error(self):
        result = analyze_content("KeyError: 'name'", "python")
        self.assertEqual(result["error_type"], "KeyError")

    def test_detect_index_error(self):
        result = analyze_content(
            "IndexError: list index out of range",
            "python"
        )
        self.assertEqual(result["error_type"], "IndexError")

    def test_unknown_error_has_low_confidence(self):
        result = analyze_content(
            "Something unusual happened",
            "python"
        )
        self.assertEqual(result["error_type"], "Unknown error")
        self.assertLessEqual(result["confidence"], 30)


class TestJavaScriptAnalysis(unittest.TestCase):

    def test_detect_reference_error(self):
        result = analyze_content(
            "ReferenceError: userName is not defined",
            "javascript"
        )
        self.assertEqual(result["error_type"], "ReferenceError")

    def test_detect_syntax_error(self):
        result = analyze_content(
            "SyntaxError: Unexpected token",
            "javascript"
        )
        self.assertEqual(result["error_type"], "SyntaxError")


    def test_extended_python_errors(self):
        cases = {
            "ZeroDivisionError: division by zero": "ZeroDivisionError",
            "AttributeError: 'NoneType' object has no attribute 'name'": "AttributeError",
            "ValueError: invalid literal for int()": "ValueError",
            "FileNotFoundError: [Errno 2] No such file": "FileNotFoundError",
            "RecursionError: maximum recursion depth exceeded": "RecursionError",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(analyze_content(message, "python")["error_type"], expected)

    def test_extended_javascript_and_node_errors(self):
        cases = {
            "TypeError: Cannot read properties of null (reading 'id')": "TypeError",
            "RangeError: Maximum call stack size exceeded": "RangeError",
            "Error [ERR_MODULE_NOT_FOUND]: Cannot find module": "ModuleNotFoundError",
            "UnhandledPromiseRejection: request failed": "UnhandledPromiseRejection",
            "Error: connect ECONNREFUSED 127.0.0.1:8000": "ECONNREFUSED",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(analyze_content(message, "javascript")["error_type"], expected)

    def test_java_dotnet_and_database_errors(self):
        cases = [
            ("java", "java.lang.NullPointerException", "NullPointerException"),
            ("csharp", "System.InvalidOperationException", "InvalidOperationException"),
            ("sql", "ERROR: syntax error at or near SELECT", "SQL Syntax Error"),
            ("sql", "sqlite3.OperationalError: no such table: users", "Database Object Not Found"),
        ]
        for language, message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(analyze_content(message, language)["error_type"], expected)

    def test_extract_additional_stack_trace_locations(self):
        samples = [
            ("at com.example.App.run(App.java:42)", "App.java", 42),
            ("   at Example.Service.Run() in C:\\\\src\\\\Service.cs:line 17", "C:\\\\src\\\\Service.cs", 17),
            ("--> src/main.rs:12:5", "src/main.rs", 12),
            ("/var/www/index.php on line 31", "/var/www/index.php", 31),
            ("src/main.go:27:4: undefined: value", "src/main.go", 27),
        ]
        for trace, expected_file, expected_line in samples:
            with self.subTest(trace=trace):
                location = extract_diagnostic_location(trace)
                self.assertEqual(location["file_path"], expected_file)
                self.assertEqual(location["error_line"], expected_line)


if __name__ == "__main__":
    unittest.main()
