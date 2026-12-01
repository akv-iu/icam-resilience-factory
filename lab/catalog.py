"""The fixed release suite and its mandatory assertions. Counts are eligibility, never results."""

CATALOG = {
    "tests/test_m1_keycloak.py": [
        ("test_t01_user_logs_in_and_reaches_protected_api", "T01", "R01", "Real login; /api/me returns 200 with Alice's fixed subject", 1),
        ("test_t02_user_gets_403_on_admin_resource", "T02", "R01", "Ordinary user receives 403 on /api/admin", 1),
        ("test_t02_admin_reaches_admin_resource", "T02", "R01", "Admin positive control receives 200", 1),
        ("test_t03_real_unacceptable_token_gets_401", "T03", "R01,R03", "Missing, ID or edited token receives the specific 401 reason", 3),
    ],
    "tests/test_m2_sync.py": [
        ("test_t04_new_hq_person_is_provisioned_once", "T04", "R02", "One mapped edge account; correct role; no copied password; repeat sync changes nothing", 1),
        ("test_r02_person_removed_at_hq_is_disabled_at_edge", "R02", "R02", "Deleted HQ identity is disabled at edge", 1),
        ("test_role_revoked_at_hq_stops_existing_edge_token", "T08", "R05", "Online revocation denies an unexpired old admin token", 1),
        ("test_person_disabled_at_hq_loses_edge_access", "T09", "R02,R05", "Online disabling denies existing token and new login", 1),
    ],
    "tests/test_m3_outage.py": [
        ("test_t05_new_local_login_survives_enterprise_outage", "T05", "R03,R04", "New edge login during verified outage; ordinary API returns 200", 1),
        ("test_t06_offline_admin_unknown_and_disabled_users_are_denied", "T06", "R04", "Offline admin gets 403; unknown/disabled logins refused; disabled token gets 401", 1),
        ("test_t07_freshness_expiry_and_recovery_with_valid_real_token", "T07", "R04", "At 120 seconds freshness: 403; successful recovery restores 200", 1),
        ("test_t08_revocation_during_outage_denies_old_admin_token", "T08", "R05,R12", "After recovery within 15 seconds, unexpired old admin token gets 403 insufficient_role", 1),
        ("test_t09_disabling_at_hq_during_outage_ends_edge_access", "T09", "R02,R05", "After recovery within 15 seconds, disabled user's old token gets 401 and new login is refused", 1),
        ("test_r06_latency_and_repeated_interruptions", "R06 subset", "R06", "Measured latency; two interruption/recovery cycles; no duplicate changes", 1),
        ("test_t05_expired_real_token_is_refused_offline", "T05", "R03", "Real Keycloak token expires during outage and gets 401 ExpiredSignatureError", 1),
    ],
    "tests/test_offline_policy.py": [
        ("test_policy_boundaries", "T07", "R04", "Exact freshness/health boundaries and future timestamps follow policy", 7),
        ("test_failed_sync_preserves_freshness_but_denies_admin", "T07", "R04", "Failed sync preserves freshness and denies admin; success restores access", 1),
        ("test_missing_or_invalid_state_fails_closed", "T07", "R04", "Missing or malformed sync state fails closed with 503", 6),
        ("test_real_sync_error_does_not_advance_freshness", "T07", "R04", "HQ failure raises before edge writes and cannot advance freshness", 1),
        ("test_only_fixed_reference_modes_are_accepted", "T11", "R12", "Unrecognized reference mode is rejected", 1),
    ],
    "tests/test_token_validation.py": [
        ("test_valid_token_is_accepted", "T01", "R01", "Valid token positive control receives 200", 1),
        ("test_t03_unacceptable_token_gets_401", "T03", "R01,R03", "Each invalid token receives its specific 401 reason", 11),
        ("test_t02_user_role_gets_403_on_admin", "T02", "R01", "User role receives 403", 1),
        ("test_t02_token_without_roles_gets_403_on_admin", "T02", "R01", "Missing roles receive 403", 1),
        ("test_t02_admin_role_gets_admin_resource", "T02", "R01", "Admin role positive control receives 200", 1),
        ("test_role_removed_at_edge_beats_old_token", "T08", "R05", "Removed local admin role defeats old token", 1),
        ("test_role_only_on_edge_is_not_granted_until_new_token", "T02", "R01", "Role absent from token cannot grant access", 1),
        ("test_inactive_user_gets_401", "T09", "R02", "Inactive local user receives 401", 1),
        ("test_edge_unreachable_fails_closed", "T03", "R01", "Unreachable edge receives 503 without protected data", 1),
    ],
}
REQUIRED = {
    f"{path}::{name}": {"scenario": scenario, "requirements": requirements.split(","),
                          "expected": expected, "count": count}
    for path, cases in CATALOG.items() for name, scenario, requirements, expected, count in cases
}
EXPECTED_COUNT = sum(case["count"] for case in REQUIRED.values())
