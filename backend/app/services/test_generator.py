
def generate_tests(error_type, language, corrected_code=None):
    """
    Generate suggested regression tests for supported fixes.
    These tests are generated as text and are not executed here.
    """

    if language.lower() == "python" and error_type == "TypeError":
        test_code = '''import pytest


def convert_price(value):
    return float(value)


def test_integer_price():
    assert convert_price("100") == 100.0


def test_decimal_price():
    assert convert_price("19.99") == 19.99


def test_zero_price():
    assert convert_price("0") == 0.0


def test_invalid_price():
    with pytest.raises(ValueError):
        convert_price("not-a-number")
'''

        test_cases = [
            {
                "name": "Integer price conversion",
                "input": '"100"',
                "expected": "100.0",
                "purpose": "Checks conversion of an integer string."
            },
            {
                "name": "Decimal price conversion",
                "input": '"19.99"',
                "expected": "19.99",
                "purpose": "Checks conversion of a decimal string."
            },
            {
                "name": "Zero price conversion",
                "input": '"0"',
                "expected": "0.0",
                "purpose": "Checks conversion of zero."
            },
            {
                "name": "Invalid price handling",
                "input": '"not-a-number"',
                "expected": "ValueError",
                "purpose": "Checks that invalid numeric input is rejected."
            }
        ]

    else:
        test_code = None
        test_cases = [
            {
                "name": "Manual regression test required",
                "input": "Relevant project input",
                "expected": "Expected behavior after the fix",
                "purpose": (
                    "No automated template is available for this error type."
                )
            }
        ]

    return {
        "language": language,
        "error_type": error_type,
        "test_cases": test_cases,
        "test_code": test_code,
        "status": "generated",
        "execution_status": "not_run",
        "message": (
            "Suggested regression tests generated. "
            "They have not been executed against the user's project."
        )
    }
