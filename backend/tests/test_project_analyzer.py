
import io
import unittest
import zipfile

from app.services.project_analyzer import (
    analyze_project_archive,
    build_dependency_map,
    analyze_function_flows,
    analyze_value_flows,
    get_related_project_context
)


def create_zip(files):
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        for filename, content in files.items():
            archive.writestr(filename, content)

    return buffer.getvalue()


class TestProjectAnalyzer(unittest.TestCase):

    def test_analyze_multiple_python_files(self):
        archive = create_zip({
            "app.py": """
TypeError: unsupported operand type(s) for +: 'int' and 'str'
total += item["price"]
""",
            "utils.py": """
def calculate_total(items):
    return sum(items)
"""
        })

        result = analyze_project_archive(archive)

        self.assertEqual(result["project_file_count"], 2)
        self.assertIn("app.py", result["analyzed_files"])
        self.assertIn("utils.py", result["analyzed_files"])
        self.assertGreaterEqual(result["findings_count"], 1)
        self.assertFalse(result["execution_performed"])

    def test_reject_invalid_zip(self):
        with self.assertRaises(ValueError):
            analyze_project_archive(b"not a valid zip file")

    def test_reject_empty_archive(self):
        with self.assertRaises(ValueError):
            analyze_project_archive(b"")

    def test_reject_unsafe_path(self):
        archive = create_zip({
            "../outside.py": "print('unsafe')"
        })

        with self.assertRaises(ValueError):
            analyze_project_archive(archive)

    def test_ignore_unsupported_files(self):
        archive = create_zip({
            "notes.txt": "This is a text file.",
            "image.png": "not an image"
        })

        with self.assertRaises(ValueError):
            analyze_project_archive(archive)

    def test_ignore_dependency_directories(self):
        archive = create_zip({
            "app.py": "print('hello')",
            "node_modules/package/index.js": "throw new Error('ignored')"
        })

        result = analyze_project_archive(archive)

        self.assertEqual(result["project_file_count"], 1)
        self.assertEqual(result["analyzed_files"], ["app.py"])

    def test_detect_python_syntax_error(self):
        archive = create_zip({
            "broken.py": (
                "def calculate_total():\n"
                "    total = 10\n"
                "    if total > 5\n"
                "        return total\n"
            )
        })

        result = analyze_project_archive(archive)

        self.assertEqual(result["findings_count"], 1)

        finding = result["findings"][0]

        self.assertEqual(
            finding["error_type"],
            "Python Syntax Error"
        )
        self.assertEqual(finding["error_line"], 3)
        self.assertEqual(finding["analysis_source"], "Python AST")

    def test_detect_typescript_syntax_error(self):
        archive = create_zip({
            "src/broken.ts": (
                "const total: number = 10;\n"
                "function calculate() {\n"
                "    return total + ;\n"
                "}\n"
            )
        })

        result = analyze_project_archive(archive)

        self.assertEqual(result["findings_count"], 1)

        finding = result["findings"][0]

        self.assertEqual(
            finding["error_type"],
            "JavaScript/TypeScript Syntax Error"
        )
        self.assertEqual(finding["error_line"], 3)
        self.assertIn(
            finding["analysis_source"],
            {"TypeScript Compiler", "Tree-sitter"}
        )

    def test_detect_javascript_file_dependencies(self):
        files = {
            "src/App.tsx": 'import { helper } from "./utils/helper";',
            "src/utils/helper.ts": "export const helper = () => 1;"
        }

        result = build_dependency_map(files)

        self.assertEqual(
            result["dependencies"]["src/App.tsx"],
            ["src/utils/helper.ts"]
        )
        self.assertEqual(result["dependency_count"], 1)
        self.assertEqual(result["files_with_dependencies"], 1)

    def test_detect_python_file_dependencies(self):
        files = {
            "main.py": "from utils import calculate",
            "utils.py": "def calculate():\n    return 1"
        }

        result = build_dependency_map(files)

        self.assertEqual(
            result["dependencies"]["main.py"],
            ["utils.py"]
        )
        self.assertEqual(result["dependency_count"], 1)
        self.assertEqual(result["files_with_dependencies"], 1)


    def test_get_related_project_context_finds_dependencies(self):
        files = {
            "src/app.py": "import service",
            "src/service.py": "def run(): pass",
            "src/other.py": "x = 1"
        }

        dependencies = {
            "src/app.py": ["src/service.py"],
            "src/service.py": [],
            "src/other.py": []
        }

        result = get_related_project_context(
            "src/app.py", files, dependencies
        )

        self.assertEqual(
            list(result.keys()),
            ["src/service.py"]
        )

    def test_get_related_project_context_finds_reverse_dependencies(self):
        files = {
            "src/app.py": "def run(): pass",
            "src/service.py": "import app",
            "src/other.py": "x = 1"
        }

        dependencies = {
            "src/app.py": [],
            "src/service.py": ["src/app.py"],
            "src/other.py": []
        }

        result = get_related_project_context(
            "src/app.py", files, dependencies
        )

        self.assertEqual(
            list(result.keys()),
            ["src/service.py"]
        )

    def test_get_related_project_context_limits_files(self):
        files = {
            f"src/module{i}.py": f"value = {i}"
            for i in range(12)
        }

        dependencies = {
            "src/main.py": list(files.keys())
        }

        result = get_related_project_context(
            "src/main.py", files, dependencies
        )

        self.assertEqual(len(result), 8)

    def test_get_related_project_context_finds_transitive_dependencies(self):
        files = {
            "src/app.py": "import service",
            "src/service.py": "import database",
            "src/database.py": "def connect(): pass"
        }

        dependencies = {
            "src/app.py": ["src/service.py"],
            "src/service.py": ["src/database.py"],
            "src/database.py": []
        }

        result = get_related_project_context(
            "src/app.py", files, dependencies
        )

        self.assertEqual(
            list(result.keys()),
            ["src/service.py", "src/database.py"]
        )

    def test_get_related_project_context_handles_cycles(self):
        files = {
            "app.py": "import service",
            "service.py": "import database",
            "database.py": "import app"
        }

        dependencies = {
            "app.py": ["service.py"],
            "service.py": ["database.py"],
            "database.py": ["app.py"]
        }

        result = get_related_project_context(
            "app.py", files, dependencies
        )

        self.assertEqual(
            set(result.keys()),
            {"service.py", "database.py"}
        )
        self.assertEqual(len(result), 2)

    def test_analyze_function_flows_detects_cross_file_call(self):
        files = {
            "src/app.py": (
                "from service import calculate\n"
                "def run():\n"
                "    result = calculate(10)\n"
            ),
            "src/service.py": (
                "def calculate(value):\n"
                "    return value * 2\n"
            )
        }

        dependencies = {
            "src/app.py": ["src/service.py"],
            "src/service.py": []
        }

        result = analyze_function_flows(files, dependencies)

        self.assertEqual(result["cross_file_call_count"], 1)

        call = result["cross_file_calls"][0]

        self.assertEqual(call["source_file"], "src/app.py")
        self.assertEqual(call["target_file"], "src/service.py")
        self.assertEqual(call["callee"], "calculate")
        self.assertEqual(call["line"], 3)
        self.assertEqual(call["arguments"], ["10"])

    def test_analyze_function_flows_detects_module_call(self):
        files = {
            "src/app.py": (
                "import service\n"
                "def run():\n"
                "    result = service.calculate(20)\n"
            ),
            "src/service.py": (
                "def calculate(value):\n"
                "    return value * 2\n"
            )
        }

        dependencies = {
            "src/app.py": ["src/service.py"],
            "src/service.py": []
        }

        result = analyze_function_flows(files, dependencies)

        self.assertEqual(result["cross_file_call_count"], 1)

        call = result["cross_file_calls"][0]

        self.assertEqual(call["target_file"], "src/service.py")
        self.assertEqual(call["callee"], "calculate")
        self.assertEqual(call["arguments"], ["20"])

    def test_analyze_function_flows_skips_invalid_python(self):
        files = {
            "src/app.py": "def broken(:\n    pass\n",
            "src/service.py": (
                "def calculate(value):\n"
                "    return value * 2\n"
            )
        }

        dependencies = {
            "src/app.py": ["src/service.py"],
            "src/service.py": []
        }

        result = analyze_function_flows(files, dependencies)

        self.assertEqual(result["function_definitions"], [
            {
                "file_path": "src/service.py",
                "function": "calculate",
                "line": 1,
                "parameters": ["value"]
            }
        ])
        self.assertEqual(result["cross_file_call_count"], 0)
    def test_project_archive_includes_cross_file_function_flow(self):
        archive = create_zip({
            "app.py": (
                "from service import calculate\n"
                "def run(:\n"
                "    return calculate(10, '20')\n"
            ),
            "service.py": (
                "from app import run\n"
                "def calculate(value, amount):\n"
                "    return run() + value + amount\n"
            )
        })

        result = analyze_project_archive(archive)

        self.assertEqual(result["findings_count"], 1)

        flow_map = result["_function_flow_map"]
        calls = flow_map["cross_file_calls"]

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["source_file"], "service.py")
        self.assertEqual(calls[0]["target_file"], "app.py")
        self.assertEqual(calls[0]["callee"], "run")

        finding = result["findings"][0]
        self.assertEqual(finding["file_path"], "app.py")
    def test_project_archive_includes_cross_file_value_flow(self):
        archive = create_zip({
            "app.py": (
                "from service import calculate\n"
                "def run(value):\n"
                "    result = calculate(value, amount=10)\n"
                "    return result\n"
            ),
            "service.py": (
                "def calculate(value, amount):\n"
                "    return value + amount\n"
            )
        })

        result = analyze_project_archive(archive)

        value_flow_map = result["_value_flow_map"]
        flows = value_flow_map["value_flows"]

        self.assertGreaterEqual(len(flows), 1)

        matching_flow = next(
            (
                flow for flow in flows
                if (
                    flow["source_file"] == "app.py"
                    and flow["target_file"] == "service.py"
                    and flow["callee"] == "calculate"
                )
            ),
            None
        )

        self.assertIsNotNone(matching_flow)

        bindings = matching_flow["argument_bindings"]

        self.assertIn(
            {
                "argument": "value",
                "parameter": "value",
                "binding_type": "positional"
            },
            bindings
        )

        self.assertIn(
            {
                "argument": "10",
                "parameter": "amount",
                "binding_type": "keyword"
            },
            bindings
        )

        self.assertIn("result", matching_flow["assigned_to"])


    def test_related_context_includes_file_with_cross_file_call(self):
        files = {
            "app.py": (
                "from service import calculate\n"
                "def run(:\n"
                "    return calculate(10, '20')\n"
            ),
            "service.py": (
                "from app import run\n"
                "def calculate(value, amount):\n"
                "    return run() + value + amount\n"
            )
        }

        dependency_map = build_dependency_map(files)["dependencies"]

        related = get_related_project_context(
            "app.py",
            files,
            dependency_map
        )

        self.assertIn("service.py", related)
        self.assertIn("def calculate", related["service.py"])

    def test_analyze_value_flows_maps_arguments_and_returns(self):
        files = {
            "app.py": (
                "from service import calculate\n"
                "def run(value):\n"
                "    result = calculate(value, amount=10)\n"
                "    return result\n"
            ),
            "service.py": (
                "def calculate(value, amount):\n"
                "    total = value + amount\n"
                "    return total\n"
            )
        }

        dependencies = build_dependency_map(files)["dependencies"]
        function_flows = analyze_function_flows(files, dependencies)

        result = analyze_value_flows(files, function_flows)

        self.assertEqual(result["value_flow_count"], 1)

        flow = result["value_flows"][0]

        self.assertEqual(flow["caller"], "run")
        self.assertEqual(flow["callee"], "calculate")
        self.assertEqual(flow["assigned_to"], ["result"])
        self.assertEqual(
            flow["argument_bindings"],
            [
                {
                    "argument": "value",
                    "parameter": "value",
                    "binding_type": "positional"
                },
                {
                    "argument": "10",
                    "parameter": "amount",
                    "binding_type": "keyword"
                }
            ]
        )
        self.assertIn("total", flow["return_expressions"])

    def test_analyze_value_flows_detects_positional_arguments(self):
        files = {
            "app.py": (
                "from service import calculate\n"
                "def run():\n"
                "    return calculate(5, 10)\n"
            ),
            "service.py": (
                "def calculate(first, second):\n"
                "    return first + second\n"
            )
        }

        dependencies = build_dependency_map(files)["dependencies"]
        function_flows = analyze_function_flows(files, dependencies)
        result = analyze_value_flows(files, function_flows)

        bindings = result["value_flows"][0]["argument_bindings"]

        self.assertEqual(bindings[0]["parameter"], "first")
        self.assertEqual(bindings[0]["argument"], "5")
        self.assertEqual(bindings[1]["parameter"], "second")
        self.assertEqual(bindings[1]["argument"], "10")

    def test_analyze_value_flows_detects_keyword_only_arguments(self):
        files = {
            "app.py": (
                "from service import calculate\n"
                "def run(value):\n"
                "    return calculate(value, amount=10)\n"
            ),
            "service.py": (
                "def calculate(value, *, amount):\n"
                "    return value + amount\n"
            )
        }

        dependencies = build_dependency_map(files)["dependencies"]
        function_flows = analyze_function_flows(files, dependencies)
        result = analyze_value_flows(files, function_flows)

        self.assertEqual(result["value_flow_count"], 1)
        self.assertIn(
            {
                "argument": "10",
                "parameter": "amount",
                "binding_type": "keyword"
            },
            result["value_flows"][0]["argument_bindings"]
        )

    def test_analyze_value_flows_skips_invalid_python_files(self):
        files = {
            "app.py": "def run(:\n    pass\n",
            "service.py": "def calculate(value):\n    return value\n"
        }

        function_flows = {
            "cross_file_calls": [
                {
                    "source_file": "app.py",
                    "target_file": "service.py",
                    "caller": "run",
                    "callee": "calculate",
                    "line": 2,
                    "arguments": ["5"]
                }
            ]
        }

        result = analyze_value_flows(files, function_flows)

        self.assertEqual(result["value_flow_count"], 0)
        self.assertEqual(result["value_flows"], [])

    def test_analyze_value_flows_respects_limit(self):
        result = analyze_value_flows(
            {},
            {"cross_file_calls": []},
            max_flows=0
        )

        self.assertEqual(result["value_flow_count"], 0)
        self.assertEqual(result["value_flows"], [])


def test_archive_accepts_additional_common_source_languages():
    archive = create_zip({
        "src/Main.kt": 'fun main() { println("hello") }',
        "src/App.swift": 'import Foundation\nprint("hello")',
        "src/main.dart": "void main() { print('hello'); }",
        "scripts/check.sh": "echo hello",
    })

    result = analyze_project_archive(archive)

    assert result["project_file_count"] == 4
    assert "src/Main.kt" in result["analyzed_files"]
    assert "src/App.swift" in result["analyzed_files"]
    assert "src/main.dart" in result["analyzed_files"]
    assert "scripts/check.sh" in result["analyzed_files"]


def test_python_ast_static_rules_detect_literal_runtime_errors_with_lines():
    archive = create_zip({
        "src/bugs.py": (
            "ratio = 10 / 0\\n"
            "total = '10' + 5\\n"
            "bad_index = [1, 2][3]\\n"
            "missing_key = {'name': 'Ada'}['age']\\n"
            "count = int('abc')\\n"
        )
    })

    result = analyze_project_archive(archive)
    findings = result["findings"]
    errors_by_type = {item["error_type"]: item["error_line"] for item in findings}

    assert errors_by_type["ZeroDivisionError"] == 1
    assert errors_by_type["TypeError"] == 2
    assert errors_by_type["IndexError"] == 3
    assert errors_by_type["KeyError"] == 4
    assert errors_by_type["ValueError"] == 5

if __name__ == "__main__":
    unittest.main()
