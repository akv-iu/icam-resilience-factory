"""Seeded frontend faults F01-F03: reference faulty builds of the identity bench page.

Each fault is a small, realistic edit to the page's JavaScript, applied by the server
before the page is sent. The browser receives an ordinary page: no mode name, banner or
flag appears in it. Backend authorization is never touched; only what the screen says.
"""
FRONTEND_MODES = ("baseline", "F01", "F02", "F03")

FAULTS = {
    # F01: a 403 body names the missing role, and the faulty check reads that as success.
    "F01": [(
        'if (status === 200) return "Allowed',
        'if (status === 200 || body.required_role) return "Allowed',
    )],
    # F02: a "performance fix" caches the first userinfo answer, so revoked roles stay on screen.
    "F02": [(
        "async function refreshLiveRoles() {\n    try {\n      const info = await keycloak.loadUserInfo();",
        "let userInfoCache; // avoid asking Keycloak on every check\n"
        "  async function refreshLiveRoles() {\n    try {\n      const info = userInfoCache ??= await keycloak.loadUserInfo();",
    )],
    # F03: the old result is no longer cleared, and a failed request is swallowed silently.
    "F03": [(
        '    actualCell.textContent = "…";\n    resultCell.textContent = "";\n',
        "",
    ), (
        '      actualCell.textContent = "error";\n      resultCell.textContent = "Could not run (is the API running?)";',
        '      console.warn("check failed", error);',
    )],
}


def build_page(html, mode):
    """Return the bench page for a fixed reference mode. Fails loudly if a fault no longer applies."""
    if mode not in FRONTEND_MODES:
        raise ValueError(f"frontend mode must be one of {', '.join(FRONTEND_MODES)}")
    for old, new in FAULTS.get(mode, []):
        if html.count(old) != 1:
            raise RuntimeError(f"{mode} no longer matches the bench page; update lab/frontend_faults.py")
        html = html.replace(old, new)
    return html
