
import io
import unittest
import zipfile

from app.services.project_analyzer import (
    analyze_project_archive,
    build_dependency_map,
    analyze_function_flows,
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
        self.assertEqual(
            finding["analysis_source"],
            "TypeScript Compiler"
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
if __name__ == "__main__":
    unittest.main()
