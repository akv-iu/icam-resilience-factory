"""Release decisions are derived from mandatory cases, phase outcomes and cleanup."""
from collections import Counter

from lab.catalog import REQUIRED


def evaluate(report, cleanup_verified, *, finished=True, runner_error=None, required=REQUIRED):
    tests = report.get("tests", {})
    counts = Counter(case.get("outcome", "running") for case in tests.values())
    observed = Counter(node.split("[", 1)[0] for node in tests)
    missing = [f"{node}: {observed[node]}/{case['count']}" for node, case in required.items()
               if observed[node] != case["count"]]
    unexpected = [node for node in observed if node not in required]
    result = {"counts": {name: counts[name] for name in ("passed", "failed", "error", "skipped", "running")},
              "expected_count": sum(c["count"] for c in required.values()), "missing": missing,
              "unexpected": unexpected}
    if any(outcome not in ("passed", "failed", "error", "skipped", "running") for outcome in counts):
        gate, reason = "INCONCLUSIVE", "Evidence contains an unrecognized outcome."
    elif runner_error or counts["error"] or report.get("collection_errors"):
        gate, reason = "INCONCLUSIVE", runner_error or "Harness setup, teardown or collection error."
    elif not finished:
        gate, reason = "NOT READY", "Run has not finished; no release decision yet."
    elif not cleanup_verified or report.get("complete") is not True or type(report.get("exit_code")) is not int or report.get("exit_code") not in (0, 1) or counts["running"]:
        gate, reason = "INCONCLUSIVE", "Execution or cleanup could not be verified."
    elif set(report.get("collected", [])) != set(tests) or len(report.get("collected", [])) != len(tests):
        gate, reason = "INCONCLUSIVE", "Collected cases do not match the execution evidence."
    elif counts["failed"]:
        gate, reason = "BLOCKED", "A required assertion failed; this reference build is not shippable."
    elif missing or unexpected or counts["skipped"]:
        gate, reason = "NOT READY", "Mandatory cases are missing/skipped or the suite differs from its contract."
    elif report.get("exit_code") != 0:
        gate, reason = "INCONCLUSIVE", "Pytest's exit code contradicts the recorded outcomes."
    else:
        gate, reason = "READY", "Every mandatory assertion passed and cleanup was verified."
    return {**result, "gate": gate, "reason": reason}
