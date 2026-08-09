"""
Live integration tests for POST /api/admin/users and GET /api/admin/users.
Covers all 15 scenarios specified in the requirements.

Uses SUPABASE_PUBLISHABLE_KEY to sign in as SUPER001 (to get a JWT),
then calls the FastAPI server running on localhost:8001.

Passwords used are test-only strings -- not production credentials.
The SUPER001 password is read from TEST_SUPER001_PASSWORD in .env.
If not set, scenarios 1-13 that require a SUPER001 JWT are skipped.
"""
from __future__ import annotations
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

import httpx
from supabase import create_client

BASE         = "http://127.0.0.1:8001"
SUPABASE_URL = os.environ["SUPABASE_URL"]
PUB_KEY      = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
SVC_KEY      = os.environ["SUPABASE_SECRET_KEY"]
SUPER_PASS   = (
    os.environ.get("TEST_SUPER001_PASSWORD", "")
    or os.environ.get("TEST_USER_PASSWORD", "")
)

PASS_S = "PASS"
FAIL_S = "FAIL"
SKIP_S = "SKIP"
results: list[tuple[str, str, str]] = []


def check(label: str, ok: bool | None, detail: str = "") -> None:
    if ok is None:
        status = SKIP_S
        icon = "-"
    else:
        status = PASS_S if ok else FAIL_S
        icon = "+" if ok else "!"
    results.append((label, status, detail))
    suffix = f"  -- {detail}" if detail else ""
    print(f"  [{icon}] [{status}]  {label}{suffix}")


def get_jwt(email: str, password: str) -> str | None:
    """Sign in via Supabase Auth and return the access token."""
    try:
        auth_client = create_client(SUPABASE_URL, PUB_KEY)
        resp = auth_client.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        return resp.session.access_token if resp.session else None
    except Exception as e:
        print(f"    [sign-in error: {type(e).__name__}: {str(e)[:80]}]")
        return None


def api(
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
) -> httpx.Response:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url=BASE, timeout=15) as client:
        if method == "POST":
            return client.post(path, json=body, headers=headers)
        return client.get(path, headers=headers)


def cleanup_user(user_id: str) -> None:
    """Remove test user from profiles + Auth if it exists."""
    try:
        svc = create_client(SUPABASE_URL, SVC_KEY)
        rows = (
            svc.table("profiles")
            .select("id")
            .eq("user_id", user_id)
            .execute()
            .data
        )
        if rows:
            auth_uid = rows[0]["id"]
            svc.table("profiles").delete().eq("user_id", user_id).execute()
            try:
                svc.auth.admin.delete_user(auth_uid)
            except Exception:
                pass
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Locate SUPER001 internal email
# ---------------------------------------------------------------------------
super_email: str | None = None
super_jwt:   str | None = None


def find_super_email() -> tuple[str | None, str | None]:
    if not SUPER_PASS or not PUB_KEY:
        return None, None
    # TEST_SUPER001_EMAIL takes priority -- set it from probe_super001_email.py output.
    # Fallback candidates are tried only if the explicit override is absent.
    explicit = os.environ.get("TEST_SUPER001_EMAIL", "").strip()
    candidates = (
        [explicit] if explicit
        else [
            "super001@bengalwarriors.internal",
            "SUPER001@bengalwarriors.internal",
            "super001@internal.bengalwarriors.local",
        ]
    )
    for pattern in candidates:
        if not pattern:
            continue
        token = get_jwt(pattern, SUPER_PASS)
        if token:
            return pattern, token
    return None, None


# ---------------------------------------------------------------------------
# Helpers that create secondary test identities directly via service-role
# ---------------------------------------------------------------------------
admin_email   = "testadmin01@bengalwarriors.internal"
ADMIN_PASS    = "TestAdmin@9999"
captain_email = "testcaptain01@bengalwarriors.internal"
CAPTAIN_PASS  = "TestCaptain@9999"
reg_user_email = "testuser01@bengalwarriors.internal"
USER_PASS      = "TestUser@9999"


def _create_identity(email: str, password: str, user_id: str,
                     name: str, role: str) -> str | None:
    """Create Auth user + profile via service-role, return signed-in JWT."""
    try:
        svc = create_client(SUPABASE_URL, SVC_KEY)
        resp = svc.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"user_id": user_id, "name": name, "role": role},
        })
        auth_uid = str(resp.user.id)
        svc.table("profiles").insert({
            "id": auth_uid, "user_id": user_id,
            "name": name, "role": role,
        }).execute()
        auth_client = create_client(SUPABASE_URL, PUB_KEY)
        sr = auth_client.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        return sr.session.access_token if sr.session else None
    except Exception as e:
        print(f"  [_create_identity({user_id}) error: {type(e).__name__}: {str(e)[:80]}]")
        return None


# ===========================================================================
print("\n" + "=" * 65)
print("  Bengal Warriors -- User Management Integration Tests")
print("=" * 65)

# ---------------------------------------------------------------------------
# Prerequisite: missing env vars
# ---------------------------------------------------------------------------
print("\n--- Missing credentials check ---")
missing = []
if not SUPER_PASS:
    missing.append("TEST_USER_PASSWORD (or TEST_SUPER001_PASSWORD)")
if not PUB_KEY:
    missing.append("SUPABASE_PUBLISHABLE_KEY")

if missing:
    print(f"  MISSING env vars: {', '.join(missing)}")
    print("  Scenarios that need a SUPER001 JWT will be skipped.")
    print("  Add to .env to run them:")
    for v in missing:
        if v == "TEST_SUPER001_PASSWORD":
            print("    TEST_SUPER001_PASSWORD=<SUPER001 account password>")
        if v == "SUPABASE_PUBLISHABLE_KEY":
            print("    SUPABASE_PUBLISHABLE_KEY=<anon/public key from Supabase dashboard>")
    print("  Also ensure TEST_SUPER001_EMAIL=superwarrior@auth.bengalwarriors.in is set.")
else:
    print("  All prerequisite env vars present.")

# ---------------------------------------------------------------------------
# Obtain SUPER001 JWT
# ---------------------------------------------------------------------------
print("\n--- Prerequisite: obtain SUPER001 JWT ---")
if SUPER_PASS and PUB_KEY:
    super_email, super_jwt = find_super_email()
    if super_jwt:
        print("  SUPER001 signed in OK")
    else:
        print("  Could not sign in as SUPER001.")
        print("  If the internal email differs from 'super001@bengalwarriors.internal',")
        print("  add TEST_SUPER001_EMAIL=<actual-email> to .env")
else:
    print("  Skipped -- credentials not available.")

# ---------------------------------------------------------------------------
# Pre-test cleanup (idempotent)
# ---------------------------------------------------------------------------
CLEANUP_IDS = [
    "TESTADMIN01", "TESTCAPTAIN01", "TESTUSER01",
    "TESTCAPTAIN02", "TESTUSER02", "TESTCAPTAIN03", "TESTUSER03",
]
for tid in CLEANUP_IDS:
    cleanup_user(tid)

# ===========================================================================
print("\n--- Scenarios 1-4: superadmin creates various roles ---")
# ===========================================================================

if not super_jwt:
    for s in ["1", "2", "3", "4"]:
        check(f"Scenario {s}", None, "skipped -- SUPER001 JWT unavailable")
else:
    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "TESTCAPTAIN02", "name": "Test Cap2",
             "password": "Captain@8888", "role": "captain"})
    check("1. superadmin creates captain", r.status_code == 201,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "TESTUSER02", "name": "Test User2",
             "password": "User@88888", "role": "user"})
    check("2. superadmin creates user", r.status_code == 201,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "TESTADMIN01", "name": "Test Admin",
             "password": ADMIN_PASS, "role": "admin"})
    check("3. superadmin creates admin", r.status_code == 201,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "BADSUPERADMIN", "name": "Bad",
             "password": "BadPwd@999", "role": "superadmin"})
    check("4. superadmin attempts to create superadmin -- DENIED (422)",
          r.status_code == 422,
          f"HTTP {r.status_code}  body={r.text[:100]}")

# ===========================================================================
print("\n--- Scenarios 5-8: admin creates various roles ---")
# ===========================================================================

admin_jwt: str | None = None
if PUB_KEY:
    admin_jwt = get_jwt(admin_email, ADMIN_PASS)
    if not admin_jwt:
        admin_jwt = _create_identity(
            admin_email, ADMIN_PASS, "TESTADMIN01", "Test Admin", "admin"
        )

if not admin_jwt:
    for s in ["5", "6", "7", "8"]:
        check(f"Scenario {s}", None, "skipped -- admin JWT unavailable")
else:
    r = api("POST", "/api/admin/users", admin_jwt,
            {"userId": "TESTCAPTAIN03", "name": "Test Cap3",
             "password": "Captain@7777", "role": "captain"})
    check("5. admin creates captain", r.status_code == 201,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", admin_jwt,
            {"userId": "TESTUSER03", "name": "Test User3",
             "password": "User@77777", "role": "user"})
    check("6. admin creates user", r.status_code == 201,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", admin_jwt,
            {"userId": "BADADMIN01", "name": "Bad Admin",
             "password": "BadAdmin@77", "role": "admin"})
    check("7. admin attempts to create admin -- DENIED (403)",
          r.status_code == 403,
          f"HTTP {r.status_code}  body={r.text[:80]}")

    r = api("POST", "/api/admin/users", admin_jwt,
            {"userId": "BADSUPERADMIN2", "name": "Bad",
             "password": "BadPwd@999", "role": "superadmin"})
    check("8. admin attempts to create superadmin -- DENIED (422)",
          r.status_code == 422,
          f"HTTP {r.status_code}  body={r.text[:80]}")

# ===========================================================================
print("\n--- Scenarios 9-10: captain/user attempt to create ---")
# ===========================================================================

captain_jwt:      str | None = None
regular_user_jwt: str | None = None

if PUB_KEY:
    captain_jwt = _create_identity(
        captain_email, CAPTAIN_PASS, "TESTCAPTAIN01", "Test Captain", "captain"
    )
    regular_user_jwt = _create_identity(
        reg_user_email, USER_PASS, "TESTUSER01", "Test User", "user"
    )

if not captain_jwt:
    check("9. captain attempts to create user -- DENIED", None,
          "skipped -- captain JWT unavailable")
else:
    r = api("POST", "/api/admin/users", captain_jwt,
            {"userId": "SHOULDFAIL1", "name": "X",
             "password": "Xpassword1", "role": "user"})
    check("9. captain attempts to create user -- DENIED (403)",
          r.status_code == 403,
          f"HTTP {r.status_code}  body={r.text[:80]}")

if not regular_user_jwt:
    check("10. user attempts to create user -- DENIED", None,
          "skipped -- user JWT unavailable")
else:
    r = api("POST", "/api/admin/users", regular_user_jwt,
            {"userId": "SHOULDFAIL2", "name": "X",
             "password": "Xpassword2", "role": "user"})
    check("10. user attempts to create user -- DENIED (403)",
          r.status_code == 403,
          f"HTTP {r.status_code}  body={r.text[:80]}")

# ===========================================================================
print("\n--- Scenario 11: unauthenticated requests ---")
# ===========================================================================

r = api("POST", "/api/admin/users", None,
        {"userId": "NOAUTH", "name": "X", "password": "Xpassword3", "role": "user"})
check("11.  unauthenticated POST /api/admin/users -- 401",
      r.status_code == 401,
      f"HTTP {r.status_code}")

r = api("GET", "/api/admin/users", None)
check("11b. unauthenticated GET  /api/admin/users -- 401",
      r.status_code == 401,
      f"HTTP {r.status_code}")

# ===========================================================================
print("\n--- Scenario 12: duplicate userId ---")
# ===========================================================================

if not super_jwt:
    check("12. duplicate userId -- 409", None,
          "skipped -- SUPER001 JWT unavailable")
else:
    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "TESTCAPTAIN02", "name": "Dup",
             "password": "Dup@password1", "role": "user"})
    check("12. duplicate userId -- 409 Conflict",
          r.status_code == 409,
          f"HTTP {r.status_code}  body={r.text[:80]}")

# ===========================================================================
print("\n--- Scenario 13: invalid role ---")
# ===========================================================================

if not super_jwt:
    check("13. invalid role -- 422", None, "skipped -- SUPER001 JWT unavailable")
else:
    r = api("POST", "/api/admin/users", super_jwt,
            {"userId": "BADROLE01", "name": "X",
             "password": "Xpassword4", "role": "wizard"})
    check("13. invalid role 'wizard' -- 422", r.status_code == 422,
          f"HTTP {r.status_code}")

# ===========================================================================
print("\n--- Scenario 14: new user can log in ---")
# ===========================================================================

if not PUB_KEY:
    check("14. new user can log in (userId+password)", None,
          "skipped -- SUPABASE_PUBLISHABLE_KEY not set")
else:
    token14 = get_jwt("testcaptain02@bengalwarriors.internal", "Captain@8888")
    check("14. TESTCAPTAIN02 can log in (userId+password)",
          token14 is not None,
          "JWT obtained" if token14 else "sign-in failed")

# ===========================================================================
print("\n--- Scenario 15: profile row exists with correct data ---")
# ===========================================================================

try:
    svc15 = create_client(SUPABASE_URL, SVC_KEY)
    row15 = (
        svc15.table("profiles")
        .select("user_id,name,role")
        .eq("user_id", "TESTCAPTAIN02")
        .execute()
        .data
    )
    if row15:
        r0 = row15[0]
        ok15 = r0["role"] == "captain" and r0["name"] == "Test Cap2"
        check("15. TESTCAPTAIN02 profile: correct role + name",
              ok15,
              f"name={r0['name']!r} role={r0['role']!r}")
    else:
        check("15. TESTCAPTAIN02 profile exists", False,
              "row not found -- scenario 1 may have been skipped")
except Exception as e:
    check("15. profile verification", False, str(e)[:80])

# ===========================================================================
print("\n--- Cleanup ---")
# ===========================================================================

ALL_CLEANUP = [
    "TESTADMIN01", "TESTCAPTAIN01", "TESTUSER01",
    "TESTCAPTAIN02", "TESTUSER02", "TESTCAPTAIN03", "TESTUSER03",
]
for tid in ALL_CLEANUP:
    cleanup_user(tid)
print("  Test users cleaned up.")

# ===========================================================================
# Summary
# ===========================================================================
print("\n" + "=" * 65)
passed  = sum(1 for _, s, _ in results if s == PASS_S)
failed  = sum(1 for _, s, _ in results if s == FAIL_S)
skipped = sum(1 for _, s, _ in results if s == SKIP_S)
print(
    f"  SUMMARY: {passed} passed  |  {failed} failed  "
    f"|  {skipped} skipped  |  {len(results)} total"
)
print("=" * 65)
if failed:
    print("\n  FAILED checks:")
    for label, s, detail in results:
        if s == FAIL_S:
            print(f"    [!] {label}  --  {detail}")
print()
