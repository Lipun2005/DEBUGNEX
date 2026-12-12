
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
        self.assertIsNotNone(result["corrected_code"])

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


if __name__ == "__main__":
    unittest.main()
