import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta

from app import MENU, SEATS_PER_SLOT, app, init_db, local_now


class RestaurantAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.original_database = app.config["DATABASE"]
        app.config.update(TESTING=True, DATABASE=os.path.join(cls.temp_dir.name, "test.db"))
        init_db()

    @classmethod
    def tearDownClass(cls):
        app.config["DATABASE"] = cls.original_database
        cls.temp_dir.cleanup()

    def setUp(self):
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            connection.execute("DELETE FROM reservations")
            connection.execute("DELETE FROM reviews")
            connection.commit()
        self.client = app.test_client()
        self.set_csrf(self.client)

    @staticmethod
    def set_csrf(client):
        with client.session_transaction() as session:
            session["csrf"] = "test-csrf-token"

    def reservation_form(self, **overrides):
        values = {
            "csrf": "test-csrf-token",
            "name": "A Guest",
            "email": "guest@example.com",
            "phone": "+880 1700 123456",
            "guests": "2",
            "day": (local_now().date() + timedelta(days=1)).isoformat(),
            "slot": "12:00",
            "notes": "",
        }
        values.update(overrides)
        return values

    def test_menu_has_44_dishes_with_existing_images(self):
        dishes = [dish for category in MENU.values() for dish in category]
        self.assertEqual(len(dishes), 44)
        for dish in dishes:
            with self.subTest(dish=dish["name"]):
                image_path = os.path.join(app.static_folder, dish["image"])
                self.assertTrue(os.path.isfile(image_path), image_path)

        response = self.client.get("/menu")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b'class="menu-card"'), 44)

    def test_legacy_route_is_removed(self):
        self.assertEqual(self.client.get("/ass").status_code, 404)

    def test_reservation_form_has_no_script_fallback_and_accessible_errors(self):
        response = self.client.get("/")
        self.assertIn(b'<option value="12:00" >12:00</option>', response.data)
        self.assertIn(b'aria-describedby="email-error"', response.data)

        invalid_response = self.client.post(
            "/reserve",
            data=self.reservation_form(email=""),
        )
        self.assertEqual(invalid_response.status_code, 422)
        self.assertIn(b"Enter a valid email address", invalid_response.data)
        self.assertIn(b'aria-describedby="email-error"', invalid_response.data)

    def test_slots_report_remaining_capacity_and_hide_full_slots(self):
        booking_day = self.reservation_form()["day"]
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            connection.executemany(
                "INSERT INTO reservations(name, email, phone, guests, day, slot) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                [
                    ("Booked", "guest@example.com", "1234567", 31, booking_day, "12:00"),
                    ("Booked", "guest@example.com", "1234567", 40, booking_day, "12:30"),
                ],
            )
            connection.commit()

        response = self.client.get(f"/api/slots?day={booking_day}")
        slots = response.get_json()["slots"]
        available = {item["time"]: item["remaining"] for item in slots}
        self.assertEqual(available["12:00"], 9)
        self.assertNotIn("12:30", available)

    def test_slots_for_today_exclude_expired_times(self):
        today = local_now()
        response = self.client.get(f"/api/slots?day={today.date().isoformat()}")
        slots = response.get_json()["slots"]
        self.assertTrue(all(item["time"] > today.strftime("%H:%M") for item in slots))

    def test_regular_reservation_post_returns_html_and_saves(self):
        response = self.client.post("/reserve", data=self.reservation_form())
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/")
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            count = connection.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
        self.assertEqual(count, 1)

    def test_ajax_reservation_returns_json(self):
        response = self.client.post(
            "/reserve",
            data=self.reservation_form(),
            headers={"X-Requested-With": "fetch"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.get_json()["ok"])

    def test_simultaneous_requests_cannot_overbook_a_slot(self):
        form = self.reservation_form(guests="8")
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            connection.execute(
                "INSERT INTO reservations(name, email, phone, guests, day, slot) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                ("Existing", "guest@example.com", "1234567", 30, form["day"], form["slot"]),
            )
            connection.commit()

        def submit_reservation(_):
            client = app.test_client()
            self.set_csrf(client)
            response = client.post(
                "/reserve",
                data=form,
                headers={"X-Requested-With": "fetch"},
            )
            return response.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(submit_reservation, range(2)))

        self.assertCountEqual(statuses, [201, 409])
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            booked = connection.execute(
                "SELECT SUM(guests) FROM reservations WHERE day = ? AND slot = ?",
                (form["day"], form["slot"]),
            ).fetchone()[0]
        self.assertEqual(booked, SEATS_PER_SLOT - 2)

    def test_review_submission_is_persistent_and_demo_content_is_absent(self):
        response = self.client.post(
            "/reviews",
            data={
                "csrf": "test-csrf-token",
                "name": "A Guest",
                "rating": "5",
                "message": "A lovely meal and thoughtful service.",
            },
        )
        self.assertEqual(response.status_code, 303)
        review_page = self.client.get("/reviews")
        self.assertIn(b"A lovely meal and thoughtful service.", review_page.data)
        self.assertNotIn(b"Demo placeholder", review_page.data)


if __name__ == "__main__":
    unittest.main()
