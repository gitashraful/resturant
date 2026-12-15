"""Flask application for the Nolen restaurant website."""

from __future__ import annotations

import logging
import os
import re
import secrets
import sqlite3 
import shutil
from contextlib import closing
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix

load_dotenv()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SESSION_COOKIE_SECURE", "true").lower() != "false"
)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=14)

try:
    RESTAURANT_TIMEZONE = ZoneInfo(os.environ.get("RESTAURANT_TIMEZONE", "Asia/Dhaka"))
except ZoneInfoNotFoundError as exc:
    raise RuntimeError("RESTAURANT_TIMEZONE must be a valid IANA timezone.") from exc

configured_database_path = os.environ.get("DATABASE_PATH")
configured_database_dir = os.environ.get("DATABASE_DIR")

if configured_database_path:
    database_path = Path(configured_database_path).expanduser()
elif configured_database_dir:
    database_path = Path(configured_database_dir).expanduser() / "reservations.db"
else:
    database_path = Path(app.instance_path) / "reservations.db"

if not database_path.is_absolute():
    database_path = Path(app.root_path) / database_path
database_path = database_path.resolve()
static_path = Path(app.static_folder).resolve()
if database_path == static_path or static_path in database_path.parents:
    raise RuntimeError("DATABASE_PATH must not be inside the public static directory.")
app.config["DATABASE"] = str(database_path)

secret_key = os.environ.get("SECRET_KEY")
if not secret_key:
    try:
        if not database_path.parent.exists():
            database_path.parent.mkdir(parents=True, exist_ok=True)
        secret_file = database_path.parent / ".secret_key"
        if secret_file.exists():
            secret_key = secret_file.read_text(encoding="utf-8").strip()
        else:
            secret_key = secrets.token_hex(32)
            secret_file.write_text(secret_key, encoding="utf-8")
        os.chmod(secret_file, 0o600)
    except OSError:
        secret_key = secrets.token_hex(32)
app.config["SECRET_KEY"] = secret_key


# Nginx should be the only proxy directly in front of Gunicorn.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

SEATS_PER_SLOT = 40
OPEN_HOURS = {
    **{weekday: (12, 23) for weekday in range(0, 4)},
    4: (12, 24),
    5: (12, 24),
    6: (12, 22),
}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+?[0-9 ()-]{7,18}$")

MENU = {
    "Mains": [
        {"name": "STEAMED BASMATI", "description": "Fragrant basmati rice, seasoned with aromatic spices and raisins", "price": 100, "image": "img_main/food-3.jpg"},
        {"name": "SHAHI MOROG POLAO", "description": "Aromatic chinigura rice, tender chicken roast, yogurt, and mild royal spices", "price": 180, "image": "img_main/food-2.jpg"},
        {"name": "BHUNA KHICHURI", "description": "Roasted moong lentils, fragrant rice, pure ghee, and warm whole spices", "price": 220, "image": "img_main/food-4.jpg"},
        {"name": "KACCHI BIRYANI", "description": "Marinated tender mutton, aged basmati rice, potatoes, and saffron", "price": 190, "image": "img_main/food-1.jpg"},
        {"name": "SHORSHE ILISH", "description": "Fresh hilsa fish, pungent mustard paste, green chilies, and mustard oil", "price": 150, "image": "img_main/food-5.jpg"},
        {"name": "CHINGRI MALAI CURRY", "description": "Jumbo prawns, creamy coconut milk, ghee, and aromatic spices", "price": 220, "image": "img_main/food-7.jpg"},
        {"name": "RUI MACHER KALIA", "description": "Rohu fish steaks, rich onion-tomato gravy, ginger, and garam masala", "price": 130, "image": "img_main/food-6.jpg"},
        {"name": "GRILLED RUPCHANDA", "description": "Whole pomfret, tangy chili-turmeric marinade, garlic, and mustard oil", "price": 130, "image": "img_main/grilled.jpg"},
        {"name": "BEEF KALA BHUNA", "description": "Slow-cooked tender beef, dark roasted spices, fried onions, and mustard oil", "price": 130, "image": "img_main/beef.jpg"},
        {"name": "MEZBANI BEEF", "description": "Traditional Chittagonian beef curry, bold roasted spices, and rich gravy", "price": 190, "image": "img_main/mazbani.jpg"},
        {"name": "MUTTON REZALA", "description": "Succulent mutton pieces, creamy yogurt-cashew gravy, kewra water, and white pepper", "price": 150, "image": "img_main/mutton.jpg"},
        {"name": "DESHI CHICKEN ROAST", "description": "Free-range local chicken, caramelized onions, rich gravy, and Bengali spices", "price": 120, "image": "img_main/deshi.jpg"},
        {"name": "SHUKTO & ALOO POSTO", "description": "Traditional bitter-sweet mixed vegetables, poppy seed potatoes, and panch phoron", "price": 100, "image": "img_main/shukto.jpg"},
        {"name": "MURI GHONTO", "description": "Spiced fish head, roasted moong dal, fragrant rice, and pure ghee", "price": 150, "image": "img_main/muri.jpg"},
    ],
    "Small plates": [
        {"name": "BHETKI FISH FRY", "description": "Crispy crumb-fried barramundi fillet, marinated with coriander, mint, and green chilies", "price": 90, "image": "img_small/bhetki.jpg"},
        {"name": "PRAWN CUTLET", "description": "Golden-fried spiced jumbo prawn patties, coated in crunchy breadcrumbs and herbs", "price": 80, "image": "img_small/prawn.jpg"},
        {"name": "CHICKEN KABIRAJI", "description": "Tender spiced chicken fillet, wrapped in a lacy, crispy beaten-egg net", "price": 90, "image": "img_small/chicken.jpg"},
        {"name": "SHAMI KABAB", "description": "Pan-seared minced beef and chana dal patties, infused with roasted garam masala", "price": 70, "image": "img_small/shami.jpg"},
        {"name": "JALI KABAB", "description": "Juicy minced meat patties, coated in egg wash and fried to a crisp golden finish", "price": 70, "image": "img_small/jali.jpg"},
        {"name": "ASSORTED BHORTA PLATTER", "description": "Traditional mashed delicacies of potato, roasted eggplant, dried fish, and prawns with mustard oil", "price": 80, "image": "img_small/bhorta.jpg"},
        {"name": "CRISPY BEGUNI & PEYAJU", "description": "Crunchy gram-flour battered eggplant slices and crispy spiced red lentil fritters", "price": 80, "image": "img_small/behuni.jpg"},
        {"name": "MOGLAI PARATHA", "description": "Flaky pan-fried flatbread stuffed with spiced minced meat, beaten eggs, and onions", "price": 80, "image": "img_small/moglai.jpg"},
        {"name": "LUCHI & ALOOR DUM", "description": "Puffy deep-fried refined flour flatbreads served with mildly spiced baby potatoes", "price": 70, "image": "img_small/luchi.jpg"},
        {"name": "CHICKEN PAKORA", "description": "Bite-sized boneless chicken pieces, marinated in ginger-garlic paste and fried crisp", "price": 70, "image": "img_small/pakora.jpg"},
    ],
    "Desserts": [
        {"name": "BOGURA MISHTI DOI", "description": "Traditional caramelized sweet yogurt, slow-fermented in earthenware pots", "price": 50, "image": "img_dessert/doi.jpg"},
        {"name": "ROSHOGOLLA", "description": "Soft, spongy cottage cheese balls soaked in light cardamom-infused sugar syrup", "price": 50, "image": "img_dessert/roshogolla.jpg"},
        {"name": "RASHMALAI", "description": "Delicate flattened paneer discs simmered in rich, saffron-scented thickened milk", "price": 50, "image": "img_dessert/roshmalai.jpg"},
        {"name": "CHOMCHOM", "description": "Oval-shaped dense sweet dumplings coated with grated mawa and roasted nuts", "price": 50, "image": "img_dessert/chomchom.jpg"},
        {"name": "KALOJAM", "description": "Deep-fried dark caramelized milk-solid dumplings soaked in rose-scented syrup", "price": 50, "image": "img_dessert/kalajam.jpg"},
        {"name": "CHANAR SANDESH", "description": "Smooth, lightly sweetened fresh cottage cheese fudge flavored with green cardamom", "price": 50, "image": "img_dessert/sandesh.jpg"},
        {"name": "SHAHI FIRNI", "description": "Creamy ground rice pudding slow-cooked with milk, saffron, pistachios, and rose water", "price": 50, "image": "img_dessert/firni.jpg"},
        {"name": "SHAHI TUKRA", "description": "Ghee-toasted bread slices soaked in saffron rabri and garnished with almonds", "price": 50, "image": "img_dessert/tukra.jpg"},
        {"name": "PAYESH", "description": "Traditional Bengali aromatic rice pudding simmered with date palm jaggery and raisins", "price": 50, "image": "img_dessert/payesh.jpg"},
        {"name": "MANGO CHUTNEY & PAPAD", "description": "Sweet and tangy raw mango relish served alongside crispy roasted lentil wafers", "price": 50, "image": "img_dessert/chutney.jpg"},
    ],
    "Drinks": [
        {"name": "TRADITIONAL BORHANI", "description": "Spiced yogurt drink blended with mint, coriander, black salt, and green chilies", "price": 40, "image": "img_drinks/borhani.jpg"},
        {"name": "AAM PANNA", "description": "Refreshing raw green mango cooler seasoned with roasted cumin and black salt", "price": 40, "image": "img_drinks/aam.jpg"},
        {"name": "BAEL SHARBAT", "description": "Chilled wood apple pulp drink lightly sweetened and infused with hints of citrus", "price": 40, "image": "img_drinks/bael.jpg"},
        {"name": "TAMARIND COOLER", "description": "Sweet and tangy tamarind nectar blended with roasted spices and crushed ice", "price": 40, "image": "img_drinks/tamarind.jpg"},
        {"name": "SWEET LASSI", "description": "Creamy whipped yogurt smoothie lightly scented with rose water and cardamom", "price": 40, "image": "img_drinks/lassi.jpg"},
        {"name": "SALTED LASSI", "description": "Chilled savory yogurt drink whisked with roasted cumin powder and fresh mint", "price": 40, "image": "img_drinks/salted.jpg"},
        {"name": "FRESH MINT LEMONADE", "description": "Zesty freshly squeezed lime juice shaken with crushed mint leaves and sparkling water", "price": 40, "image": "img_drinks/lemon.jpg"},
        {"name": "MASALA CHAI", "description": "Strong black tea brewed with milk, ginger, cardamom, cloves, and cinnamon", "price": 40, "image": "img_drinks/chai.jpg"},
        {"name": "ROOH AFZA MILK", "description": "Chilled rose-flavored milk drink topped with soaked basil seeds and crushed nuts", "price": 40, "image": "img_drinks/milk.jpg"},
        {"name": "GINGER LEMON TEA", "description": "Soothing hot infusion of fresh ginger root, lemon juice, and organic honey", "price": 40, "image": "img_drinks/tea.jpg"},
    ],
}


class ReservationData(TypedDict):
    name: str
    email: str
    phone: str
    guests: int
    day: str
    slot: str
    notes: str


def local_now() -> datetime:
    return datetime.now(RESTAURANT_TIMEZONE)


def db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(app.config["DATABASE"], timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


@app.teardown_appcontext
def close_db(_error: BaseException | None) -> None:
    del _error
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db() -> None:
    database = Path(app.config["DATABASE"])
    if not database.parent.exists():
        database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=10)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        table_row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='reservations'"
        ).fetchone()

        if table_row is None:
            with connection:
                connection.execute(
                    """CREATE TABLE reservations(
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL,
                        phone TEXT NOT NULL,
                        guests INTEGER NOT NULL CHECK(guests BETWEEN 1 AND 12),
                        day TEXT NOT NULL,
                        slot TEXT NOT NULL,
                        notes TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
        elif "CHECK" not in (table_row[0] or "").upper():
            backup_path = database.with_name(f"{database.name}.bak")
            if database.exists() and not backup_path.exists():
                shutil.copy2(database, backup_path)
            with connection:
                connection.execute("ALTER TABLE reservations RENAME TO reservations_old")
                connection.execute(
                    """CREATE TABLE reservations(
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL,
                        phone TEXT NOT NULL,
                        guests INTEGER NOT NULL CHECK(guests BETWEEN 1 AND 12),
                        day TEXT NOT NULL,
                        slot TEXT NOT NULL,
                        notes TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
                connection.execute(
                    """INSERT INTO reservations(id, name, email, phone, guests, day, slot, notes, created_at)
                       SELECT id, name, email, phone, guests, day, slot, notes, created_at
                       FROM reservations_old"""
                )
                connection.execute("DROP TABLE reservations_old")

        with connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS reviews(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                    message TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS reservations_day_slot ON reservations(day, slot)"
            )


@app.cli.command("init-db")
def init_db_command() -> None:
    """Create the application tables in the configured persistent database."""
    init_db()
    app.logger.info("Database initialized at %s", app.config["DATABASE"])


def _slots_between(opening: int, closing: int) -> list[str]:
    times = []
    minute = opening * 60
    while minute <= closing * 60 - 90:
        times.append(f"{minute // 60:02d}:{minute % 60:02d}")
        minute += 30
    return times


def slots_for(day: date) -> list[str]:
    return _slots_between(*OPEN_HOURS[day.weekday()])


def all_slot_options() -> list[str]:
    return sorted(
        {
            slot
            for opening, closing in OPEN_HOURS.values()
            for slot in _slots_between(opening, closing)
        }
    )


def parse_reservation(form: Mapping[str, str]) -> tuple[dict[str, str], ReservationData]:
    errors: dict[str, str] = {}
    name = form.get("name", "").strip()
    email = form.get("email", "").strip()
    phone = form.get("phone", "").strip()

    if not 2 <= len(name) <= 80:
        errors["name"] = "Enter your full name (2–80 characters)."
    if len(email) > 120 or not EMAIL.fullmatch(email):
        errors["email"] = "Enter a valid email address, like name@example.com."
    digits = sum(character.isdigit() for character in phone)
    if not PHONE.fullmatch(phone) or not 7 <= digits <= 15:
        errors["phone"] = "Enter a phone number with 7–15 digits."

    try:
        guests = int(form.get("guests", ""))
        if not 1 <= guests <= 12:
            raise ValueError
    except (TypeError, ValueError):
        guests = 0
        errors["guests"] = "Choose between 1 and 12 guests. For larger groups, call us."

    day_value = form.get("day", "")
    try:
        booking_day = datetime.strptime(day_value, "%Y-%m-%d").date()
        if booking_day.isoformat() != day_value:
            raise ValueError
        today = local_now().date()
        if not today <= booking_day <= today + timedelta(days=90):
            errors["day"] = "Choose a date within the next 90 days."
    except (TypeError, ValueError):
        booking_day = None
        errors["day"] = "Choose a valid date."

    slot = form.get("slot", "").strip()
    if booking_day and "day" not in errors:
        if slot not in slots_for(booking_day):
            errors["slot"] = "Choose a time within opening hours."
        elif booking_day == local_now().date() and slot <= local_now().strftime("%H:%M"):
            errors["slot"] = "Choose a time that has not passed."

    notes = form.get("notes", "").strip()
    if len(notes) > 300:
        errors["notes"] = "Keep notes to 300 characters or fewer."
    return errors, {
        "name": name,
        "email": email,
        "phone": phone,
        "guests": guests,
        "day": booking_day.isoformat() if booking_day else "",
        "slot": slot,
        "notes": notes,
    }


def home_context(
    form_data: dict[str, str] | None = None,
    form_errors: dict[str, str] | None = None,
    status_message: str = "",
) -> dict[str, object]:
    today = local_now().date()
    session.setdefault("csrf", secrets.token_urlsafe(32))
    return {
        "menu": MENU,
        "today": today.isoformat(),
        "max_day": (today + timedelta(days=90)).isoformat(),
        "csrf": session["csrf"],
        "slot_options": all_slot_options(),
        "form_data": form_data or {},
        "form_errors": form_errors or {},
        "status_message": status_message,
    }


def wants_json() -> bool:
    return (
        request.headers.get("X-Requested-With", "").lower() in {"fetch", "xmlhttprequest"}
        or request.accept_mimetypes.best == "application/json"
    )

def valid_csrf() -> bool:
    submitted = request.form.get("csrf", "")
    expected = session.get("csrf", "")
    if not isinstance(submitted, str) or not isinstance(expected, str):
        return False
    if len(submitted) < 16 or len(expected) < 16:
        return False
    return secrets.compare_digest(submitted, expected)

def reservation_error(
    errors: dict[str, str],
    data: Mapping[str, object],
    status_code: int,
) -> tuple[object, int] | tuple[object, int, dict[str, str]]:
    if wants_json():
        return jsonify(ok=False, errors=errors), status_code
    form_data = {key: str(value) for key, value in data.items()}
    return (
        render_template(
            "index.html",
            **home_context(
                form_data=form_data,
                form_errors=errors,
                status_message=errors.get("form")
                or "Please correct the highlighted reservation details.",
            ),
        ),
        status_code,
    )


@app.get("/")
def index():
    return render_template("index.html", **home_context())

@app.get("/health")
def health():
    return jsonify(status="healthy"), 200


@app.get("/menu")
def menu():
    return render_template("menu.html", menu=MENU)


@app.get("/reviews")
def review():
    session.setdefault("csrf", secrets.token_urlsafe(32))
    reviews = db().execute(
        "SELECT name, rating, message, created_at FROM reviews ORDER BY id DESC"
    ).fetchall()
    return render_template("review.html", reviews=reviews, csrf=session["csrf"])


@app.post("/reviews")
def add_review():
    if not valid_csrf():
        flash("Your session expired. Refresh the page and try again.", "error")
        return redirect(url_for("review"), code=303)
    if request.form.get("website"):
        return redirect(url_for("review"), code=303)

    name = request.form.get("name", "").strip()
    message = request.form.get("message", "").strip()
    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        rating = 0

    if not 2 <= len(name) <= 80:
        flash("Name must be between 2 and 80 characters.", "error")
    elif any(ord(character) < 32 and character not in "\n\t" for character in name):
        flash("Name contains unsupported characters.", "error")
    elif not 1 <= rating <= 5:
        flash("Please choose a rating from 1 to 5.", "error")
    elif not 10 <= len(message) <= 1000:
        flash("Review must be between 10 and 1000 characters.", "error")
    else:
        db().execute(
            "INSERT INTO reviews(name, rating, message) VALUES(?,?,?)",
            (name, rating, message),
        )
        db().commit()
        flash("Thanks! Your review has been added.", "success")
    return redirect(url_for("review"), code=303)


@app.get("/api/slots")
def api_slots():
    day_value = request.args.get("day", "")
    try:
        selected_day = datetime.strptime(day_value, "%Y-%m-%d").date()
        if selected_day.isoformat() != day_value:
            raise ValueError
    except ValueError:
        return jsonify(error="Provide a valid date in YYYY-MM-DD format.", slots=[]), 400

    today = local_now().date()
    if not today <= selected_day <= today + timedelta(days=90):
        return jsonify(slots=[])

    scheduled_slots = slots_for(selected_day)
    if selected_day == today:
        current_time = local_now().strftime("%H:%M")
        scheduled_slots = [slot for slot in scheduled_slots if slot > current_time]
    if not scheduled_slots:
        return jsonify(slots=[])

    placeholders = ",".join("?" for _ in scheduled_slots)
    booked_rows = db().execute(
        f"""SELECT slot, COALESCE(SUM(guests), 0) AS booked
            FROM reservations
            WHERE day = ? AND slot IN ({placeholders})
            GROUP BY slot""",
        [selected_day.isoformat(), *scheduled_slots],
    ).fetchall()
    booked = {row["slot"]: row["booked"] for row in booked_rows}
    available_slots = [
        {"time": slot, "remaining": SEATS_PER_SLOT - booked.get(slot, 0)}
        for slot in scheduled_slots
        if booked.get(slot, 0) < SEATS_PER_SLOT
    ]
    return jsonify(slots=available_slots)


@app.post("/reserve")
def reserve():
    if request.form.get("website"):
        if wants_json():
            return jsonify(ok=True, message="Reservation request received.")
        return redirect(url_for("index"), code=303)

    data = {
        key: request.form.get(key, "").strip()
        for key in ("name", "email", "phone", "guests", "day", "slot", "notes")
    }
    if not valid_csrf():
        return reservation_error(
            {"form": "Your session expired. Refresh the page and try again."},
            data,
            400,
        )

    errors, reservation = parse_reservation(request.form)
    if errors:
        return reservation_error(errors, data, 422)

    connection = db()
    connection.execute("BEGIN IMMEDIATE")
    if (
        reservation["day"] == local_now().date().isoformat()
        and reservation["slot"] <= local_now().strftime("%H:%M")
    ):
        connection.rollback()
        return reservation_error(
            {"slot": "That time has already passed. Please choose another time."},
            data,
            422,
        )
    booked = connection.execute(
        "SELECT COALESCE(SUM(guests), 0) FROM reservations WHERE day = ? AND slot = ?",
        (reservation["day"], reservation["slot"]),
    ).fetchone()[0]
    if booked + reservation["guests"] > SEATS_PER_SLOT:
        connection.rollback()
        return reservation_error(
            {"slot": "That time no longer has enough seats. Please choose another time."},
            data,
            409,
        )

    connection.execute(
        """INSERT INTO reservations(name, email, phone, guests, day, slot, notes)
           VALUES(?, ?, ?, ?, ?, ?, ?)""",
        tuple(
            reservation[key]
            for key in ("name", "email", "phone", "guests", "day", "slot", "notes")
        ),
    )
    connection.commit()

    confirmation = (
        f"Reservation request received for {reservation['guests']} guests on "
        f"{reservation['day']} at {reservation['slot']}. The restaurant will contact "
        "you to confirm."
    )
    if wants_json():
        return jsonify(ok=True, message=confirmation), 201
    flash(confirmation, "success")
    return redirect(url_for("index"), code=303)


@app.errorhandler(404)
def not_found(_error):
    del _error
    return render_template(
        "error.html", code=404, message="The page you're looking for can't be found."
    ), 404


@app.errorhandler(500)
def internal_error(error):
    app.logger.error("Unhandled application error: %s", error, exc_info=True)
    return render_template(
        "error.html",
        code=500,
        message="Something went wrong. Please try again in a moment.",
    ), 500


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    csp = (
        "default-src 'self'; "
        "img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )

    response.headers["Content-Security-Policy"] = csp
    return response


logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper())

init_db()
if __name__ == "__main__":
    app.run(debug=False)