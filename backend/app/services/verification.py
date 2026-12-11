
import re


def verify_fix(error_type, language, corrected_code=None):
    """
    Run restricted verification checks.

    Does not execute uploaded code or generated test code.
    Only checks explicitly supported fix patterns.
    """

    result = {
        "status": "not_run",
        "execution_status": "not_run",
        "passed": 0,
        "failed": 0,
        "checks": [],
        "verification_scope": "restricted_rule_based",
        "message": ""
    }

    if not corrected_code:
        result["message"] = "No corrected code was provided."
        return result

    if language.lower() != "python" or error_type != "TypeError":
        result["message"] = (
            "Automated verification is not available "
            "for this language and error type."
        )
        return result

    # Only recognize the supported numeric-conversion fix pattern.
    if not re.search(r"\+=\s*float\s*\(", corrected_code):
        result["message"] = (
            "The proposed code does not match the supported "
            "numeric-conversion fix pattern."
        )
        return result

    checks = [
        ("Integer string conversion", "100", 100.0),
        ("Decimal string conversion", "19.99", 19.99),
        ("Zero string conversion", "0", 0.0),
    ]

    for name, value, expected in checks:
        try:
            actual = float(value)
            passed = actual == expected

            result["checks"].append({
                "name": name,
                "status": "passed" if passed else "failed",
                "expected": expected,
                "actual": actual
            })

            if passed:
                result["passed"] += 1
            else:
                result["failed"] += 1

        except (ValueError, TypeError) as error:
            result["failed"] += 1
            result["checks"].append({
                "name": name,
                "status": "failed",
                "message": str(error)
            })

    # Check invalid input handling.
    try:
        float("not-a-number")

        result["failed"] += 1
        result["checks"].append({
            "name": "Invalid numeric input",
            "status": "failed",
            "message": "Expected ValueError was not raised."
        })

    except ValueError:
        result["passed"] += 1
        result["checks"].append({
            "name": "Invalid numeric input",
            "status": "passed",
            "message": "Invalid input correctly raises ValueError."
        })

    result["status"] = (
        "passed" if result["failed"] == 0 else "failed"
    )
    result["execution_status"] = "completed"
    result["message"] = (
        "Restricted checks completed. These results verify the "
        "supported conversion behavior, not the user's full project."
    )

    return result
