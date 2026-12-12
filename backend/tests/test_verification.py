
from app.services.verification import verify_fix


def test_javascript_reference_error_passes_when_identifier_is_declared():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code=(
            'const userName = "Alex";\n'
            "console.log(userName);"
        )
    )

    assert result["status"] == "passed"
    assert result["passed"] == 1
    assert result["failed"] == 0
    assert result["execution_status"] == "not_run"


def test_javascript_reference_error_fails_without_declaration():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code="console.log(userName);"
    )

    assert result["status"] == "failed"
    assert result["passed"] == 0
    assert result["failed"] == 1


def test_javascript_verification_requires_original_code():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        corrected_code='const userName = "Alex";'
    )

    assert result["status"] == "not_run"
    assert result["execution_status"] == "not_run"


def test_typescript_reference_error_supports_declaration():
    result = verify_fix(
        error_type="ReferenceError",
        language="typescript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code=(
            'const userName: string = "Alex";\n'
            "console.log(userName);"
        )
    )

    assert result["status"] == "passed"
def test_javascript_reference_error_rejects_declaration_in_comment():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code=(
            '// const userName = "Alex";\n'
            "console.log(userName);"
        )
    )

    assert result["status"] == "failed"
    assert result["failed"] == 1
    assert result["execution_status"] == "not_run"


def test_javascript_reference_error_accepts_real_declaration():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code=(
            'const userName = "Alex";\n'
            "console.log(userName);"
        )
    )

    assert result["status"] == "passed"
    assert result["passed"] == 1
def test_javascript_reference_error_rejects_declaration_in_string():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code=(
            "ReferenceError: userName is not defined\n"
            "console.log(userName);"
        ),
        corrected_code=(
            'const message = "const userName = \'Alex\';";\n'
            "console.log(userName);"
        )
    )

    assert result["status"] == "failed"
    assert result["failed"] == 1
    assert result["execution_status"] == "not_run"
def test_javascript_rejects_declaration_inside_unrelated_function():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code="ReferenceError: userName is not defined",
        corrected_code=(
            "function setup() {\n"
            '    const userName = "Alex";\n'
            "}\n"
            "console.log(userName);"
        )
    )

    assert result["status"] == "failed"


def test_javascript_accepts_global_declaration():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code="ReferenceError: userName is not defined",
        corrected_code=(
            'const userName = "Alex";\n'
            "function setup() {\n"
            "    console.log(userName);\n"
            "}"
        )
    )

    assert result["status"] == "passed"


def test_javascript_accepts_function_parameter():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code="ReferenceError: userName is not defined",
        corrected_code=(
            "function greet(userName) {\n"
            "    console.log(userName);\n"
            "}\n"
            'greet("Alex");'
        )
    )

    assert result["status"] == "passed"


def test_javascript_accepts_arrow_function_parameter():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code="ReferenceError: userName is not defined",
        corrected_code=(
            "const greet = (userName) => {\n"
            "    console.log(userName);\n"
            "};\n"
            'greet("Alex");'
        )
    )

    assert result["status"] == "passed"


def test_javascript_rejects_declaration_in_nested_block():
    result = verify_fix(
        error_type="ReferenceError",
        language="javascript",
        original_code="ReferenceError: userName is not defined",
        corrected_code=(
            "{\n"
            '    const userName = "Alex";\n'
            "}\n"
            "console.log(userName);"
        )
    )

    assert result["status"] == "failed"

def test_python_typeerror_fix_is_not_claimed_verified():
    result = verify_fix(
        error_type="TypeError",
        language="python",
        original_code='total += item["price"]',
        corrected_code='total += float(item["price"])',
    )

    assert result["status"] == "not_run"
    assert result["execution_status"] == "not_run"
    assert result["passed"] == 0
    assert result["failed"] == 0
    assert result["checks"] == []
    assert result["verification_scope"] == "python_fix_not_executed"
    assert "does not execute submitted Python code" in result["message"]
