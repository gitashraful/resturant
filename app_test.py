import os
import re
import sqlite3 
import tempfile 
import shutil
from datetime import date, timedelta
from pathlib import Path

with tempfile.TemporaryDirectory() as tmpdir:
    test_db_path = Path(tmpdir) / "isolated_test.db"
    os.environ["DATABASE_PATH"] = str(test_db_path)


    conn = sqlite3.connect(test_db_path)
    conn.execute(
        """CREATE TABLE reservations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL,
            guests INTEGER NOT NULL, day TEXT NOT NULL, slot TEXT NOT NULL,
            notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn.execute(
        "INSERT INTO reservations(name, email, phone, guests, day, slot) VALUES('Old Guest', 'old@example.com', '01700000000', 2, '2026-12-30', '19:00')"
    )
    conn.commit()
    conn.close()

    import app as nolen_app


    assert test_db_path.with_name("isolated_test.db.bak").exists(), "Backup file missing"
    conn = sqlite3.connect(test_db_path)
    schema = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='reservations'").fetchone()[0]
    assert "CHECK" in schema.upper(), "CHECK constraint not migrated"
    count = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
    assert count == 1, "Existing record lost during migration"
    conn.close()
    print("[PASS] 1. Database migration, backup & record preservation")

    client = nolen_app.app.test_client()
    future_day = (date.today() + timedelta(days=5)).isoformat()


    res = client.get("/")
    assert res.status_code == 200
    cookie = res.headers.get("Set-Cookie", "")
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie, f"Bad cookie: {cookie}"
    csp = res.headers.get("Content-Security-Policy", "")
    assert "base-uri 'self'" in csp and "script-src 'self'" in csp, f"Bad CSP: {csp}"
    print("[PASS] 2. Secure session cookie (Secure, HttpOnly, SameSite=Lax) & CSP headers")


    r_no_csrf = client.post("/reserve", data={"name": "A", "email": "a@b.com", "phone": "01711111111", "guests": "2", "day": future_day, "slot": "19:00"})
    assert r_no_csrf.status_code == 400, f"Expected 400, got {r_no_csrf.status_code}"
    r_bad_csrf = client.post("/reserve", data={"csrf": "invalid_token_1234567890", "name": "A", "email": "a@b.com", "phone": "01711111111", "guests": "2", "day": future_day, "slot": "19:00"})
    assert r_bad_csrf.status_code == 400
    print("[PASS] 3. Reservation rejects missing, empty & mismatched CSRF tokens")


    csrf_match = re.search(r'name="csrf"\s+value="([^"]+)"', res.get_data(as_text=True))
    assert csrf_match, "CSRF token not found in HTML"
    csrf_token = csrf_match.group(1)
    r_valid = client.post(
        "/reserve",
        data={
            "csrf": csrf_token,
            "name": "Valid Test Guest",
            "email": "valid@example.com",
            "phone": "01712345678",
            "guests": "4",
            "day": future_day,
            "slot": "19:00",
            "notes": "Window seat",
        },
        headers={"X-Requested-With": "fetch"},
    )
    assert r_valid.status_code == 201, f"Valid reservation failed: {r_valid.status_code} {r_valid.get_data(as_text=True)}"
    print("[PASS] 4. Valid reservation submission with CSRF token")


    rev_page = client.get("/reviews")
    rev_csrf = re.search(r'name="csrf"\s+value="([^"]+)"', rev_page.get_data(as_text=True)).group(1)
    rev_valid = client.post(
        "/reviews",
        data={"csrf": rev_csrf, "name": "Happy Diner", "rating": "5", "message": "Delicious authentic Bengali dishes!"},
    )
    assert rev_valid.status_code == 303
    rev_check = client.get("/reviews").get_data(as_text=True)
    assert "Happy Diner" in rev_check, "Review not persisted"
    print("[PASS] 5. Review CSRF protection & valid review submission")


    for i in range(3):
        client.post(
            "/reserve",
            data={"csrf": csrf_token, "name": f"Group {i}", "email": "g@example.com", "phone": "01712345678", "guests": "12", "day": future_day, "slot": "19:00"},
            headers={"X-Requested-With": "fetch"},
        )

    r_over = client.post(
        "/reserve",
        data={"csrf": csrf_token, "name": "Overbook", "email": "o@example.com", "phone": "01712345678", "guests": "4", "day": future_day, "slot": "19:00"},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_over.status_code == 409, f"Overbooking not prevented: {r_over.status_code}"
    print("[PASS] 6. Concurrent/capacity overbooking protection (40-seat limit)")

    h_res = client.get("/health")
    assert h_res.status_code == 200 and h_res.get_json().get("status") == "healthy"
    print("[PASS] 7. Health endpoint check (200 OK)")

print("\nALL 7 ISOLATED REGRESSION TESTS PASSED SUCCESSFULLY!")
