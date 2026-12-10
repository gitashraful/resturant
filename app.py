"""Nolen – Flask backend: landing page + validated reservations stored in SQLite."""
import os, re, secrets, sqlite3
from datetime import date, datetime, timedelta
from flask import Flask, flash, g, jsonify, redirect, render_template, request, session, url_for

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(16)),
                  DATABASE=os.path.join(BASE, "reservations.db"))

SEATS_PER_SLOT = 40
OPEN_HOURS = {  # weekday(): (open, close) – last seating is 90 min before close
    **{d: (12, 23) for d in range(0, 4)}, 4: (12, 24), 5: (12, 24), 6: (12, 22)}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+?[0-9 ()-]{7,18}$")

MENU = {
    "Mains": [
        ("STEAMED BASMATI", "Fragrant basmati rice, seasoned with aromatic spices and raisins", 100, "plate-d"),
        ("SHAHI MOROG POLAO", "Aromatic chinigura rice, tender chicken roast, yogurt, and mild royal spices", 180, "plate-d"),
        ("BHUNA KHICHURI", "Roasted moong lentils, fragrant rice, pure ghee, and warm whole spices", 220, "plate-d"),
        ("KACCHI BIRYANI", "Marinated tender mutton, aged basmati rice, potatoes, and saffron", 190, "plate-d"),
        ("SHORSHE ILISH", "Fresh hilsa fish, pungent mustard paste, green chilies, and mustard oil", 150, "plate-d"),
        ("CHINGRI MALAI CURRY", "Jumbo prawns, creamy coconut milk, ghee, and aromatic spices", 220, "plate-d"),
        ("RUI MACHER KALIA", "Rohu fish steaks, rich onion-tomato gravy, ginger, and garam masala", 130, "plate-d"),
        ("GRILLED RUPCHANDA", "Whole pomfret, tangy chili-turmeric marinade, garlic, and mustard oil", 130, "plate-d"),
        ("BEEF KALA BHUNA", "Slow-cooked tender beef, dark roasted spices, fried onions, and mustard oil", 130, "plate-d"),
        ("MEZBANI BEEF", "Traditional Chittagonian beef curry, bold roasted spices, and rich gravy", 190, "plate-d"),
        ("MUTTON REZALA", "Succulent mutton pieces, creamy yogurt-cashew gravy, kewra water, and white pepper", 150, "plate-d"),
        ("DESHI CHICKEN ROAST", "Free-range local chicken, caramelized onions, rich gravy, and Bengali spices", 120, "plate-d"),
        ("SHUKTO & ALOO POSTO", "Traditional bitter-sweet mixed vegetables, poppy seed potatoes, and panch phoron", 100, "plate-d"),
        ("MURI GHONTO", "Spiced fish head, roasted moong dal, fragrant rice, and pure ghee", 150, "plate-d"),],
    "Small plates": [
        ("BHETKI FISH FRY", "Crispy crumb-fried barramundi fillet, marinated with coriander, mint, and green chilies", 90, "plate-d"),
        ("PRAWN CUTLET", "Golden-fried spiced jumbo prawn patties, coated in crunchy breadcrumbs and herbs", 80, "plate-d"),
        ("CHICKEN KABIRAJI", "Tender spiced chicken fillet, wrapped in a lacy, crispy beaten-egg net", 90, "plate-d"),
        ("SHAMI KABAB", "Pan-seared minced beef and chana dal patties, infused with roasted garam masala", 70, "plate-d"),
        ("JALI KABAB", "Juicy minced meat patties, coated in egg wash and fried to a crisp golden finish", 70, "plate-d"),
        ("ASSORTED BHORTA PLATTER", "Traditional mashed delicacies of potato, roasted eggplant, dried fish, and prawns with mustard oil", 80, "plate-d"),
        ("CRISPY BEGUNI & PEYAJU", "Crunchy gram-flour battered eggplant slices and crispy spiced red lentil fritters", 80, "plate-d"),
        ("MOGLAI PARATHA", "Flaky pan-fried flatbread stuffed with spiced minced meat, beaten eggs, and onions", 80, "plate-d"),
        ("LUCHI & ALOOR DUM", "Puffy deep-fried refined flour flatbreads served with mildly spiced baby potatoes", 70, "plate-d"),
        ("CHICKEN PAKORA", "Bite-sized boneless chicken pieces, marinated in ginger-garlic paste and fried crisp", 70, "plate-d"),],
    "Desserts": [
        ("BOGURA MISHTI DOI", "Traditional caramelized sweet yogurt, slow-fermented in earthenware pots", 50, "plate-d"),
        ("ROSHOGOLLA", "Soft, spongy cottage cheese balls soaked in light cardamom-infused sugar syrup", 50, "plate-d"),
        ("RASHMALAI", "Delicate flattened paneer discs simmered in rich, saffron-scented thickened milk", 50, "plate-d"),
        ("CHOMCHOM", "Oval-shaped dense sweet dumplings coated with grated mawa and roasted nuts", 50, "plate-d"),
        ("KALOJAM", "Deep-fried dark caramelized milk-solid dumplings soaked in rose-scented syrup", 50, "plate-d"),
        ("CHANAR SANDESH", "Smooth, lightly sweetened fresh cottage cheese fudge flavored with green cardamom", 50, "plate-d"),
        ("SHAHI FIRNI", "Creamy ground rice pudding slow-cooked with milk, saffron, pistachios, and rose water", 50, "plate-d"),
        ("SHAHI TUKRA", "Ghee-toasted bread slices soaked in saffron rabri and garnished with almonds", 50, "plate-d"),
        ("PAYESH", "Traditional Bengali aromatic rice pudding simmered with date palm jaggery and raisins", 50, "plate-d"),
        ("MANGO CHUTNEY & PAPAD", "Sweet and tangy raw mango relish served alongside crispy roasted lentil wafers", 50, "plate-d"),],
    "Drinks": [
        ("TRADITIONAL BORHANI", "Spiced yogurt drink blended with mint, coriander, black salt, and green chilies", 40, "plate-d"),
        ("AAM PANNA", "Refreshing raw green mango cooler seasoned with roasted cumin and black salt", 40, "plate-d"),
        ("BAEL SHARBAT", "Chilled wood apple pulp drink lightly sweetened and infused with hints of citrus", 40, "plate-d"),
        ("TAMARIND COOLER", "Sweet and tangy tamarind nectar blended with roasted spices and crushed ice", 40, "plate-d"),
        ("SWEET LASSI", "Creamy whipped yogurt smoothie lightly scented with rose water and cardamom", 40, "plate-d"),
        ("SALTED LASSI", "Chilled savory yogurt drink whisked with roasted cumin powder and fresh mint", 40, "plate-d"),
        ("FRESH MINT LEMONADE", "Zesty freshly squeezed lime juice shaken with crushed mint leaves and sparkling water", 40, "plate-d"),
        ("MASALA CHAI", "Strong black tea brewed with milk, ginger, cardamom, cloves, and cinnamon", 40, "plate-d"),
        ("ROOH AFZA MILK", "Chilled rose-flavored milk drink topped with soaked basil seeds and crushed nuts", 40, "plate-d"),
        ("GINGER LEMON TEA", "Soothing hot infusion of fresh ginger root, lemon juice, and organic honey", 40, "plate-d"),],
}
FEATURED = {"name": "Hilsa in mustard leaf", "text": "Our signature, available only while the river season lasts."}
OFFERS = [("Weekday lunch", "Three courses, 38 per guest, Monday to Thursday until 15:00."),
          ("Tasting table", "Seven courses for the whole table, Sunday evenings, 85 per guest."),
          ("Birthdays", "A nolen gur dessert on us when you mention it in your note.")]
REVIEWS = [("The hilsa alone is worth the trip. Quietly the best meal I had all year.", "Farhana R.", "Food writer"),
           ("Warm service, a room that feels like an evening on the veranda.", "Daniel M.", "Visiting from Lisbon"),
           ("They treat the old recipes with respect and still surprise you.", "Tahmina A.", "Regular since opening")]
SAMPLE_REVIEWS = [
    {"name": f"Example {i}", "rating": 5,
     "message": "Demo placeholder only. Replace this with a real review from a guest before publishing."}
    for i in range(1, 9)
]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"]); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    with sqlite3.connect(app.config["DATABASE"]) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS reservations(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL,
            phone TEXT NOT NULL, guests INTEGER NOT NULL, day TEXT NOT NULL, slot TEXT NOT NULL,
            notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS reviews(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            message TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

def slots_for(d):
    o, c = OPEN_HOURS[d.weekday()]
    out, t = [], o * 60
    while t <= c * 60 - 90:
        out.append(f"{t // 60:02d}:{t % 60:02d}"); t += 30
    return out

def validate(f):
    e = {}
    name, email, phone = f.get("name", "").strip(), f.get("email", "").strip(), f.get("phone", "").strip()
    if not 2 <= len(name) <= 80: e["name"] = "Enter your full name (2–80 characters)."
    if not EMAIL.match(email) or len(email) > 120: e["email"] = "Enter a valid email address, like name@example.com."
    if not PHONE.fullmatch(phone) or not 7 <= sum(char.isdigit() for char in phone) <= 15:
        e["phone"] = "Enter a phone number with 7–15 digits."
    try:
        guests = int(f.get("guests", ""))
        if not 1 <= guests <= 12: raise ValueError
    except ValueError:
        guests = 0; e["guests"] = "Choose between 1 and 12 guests. For larger groups, call us."
    day = slot = None
    try:
        day = datetime.strptime(f.get("day", ""), "%Y-%m-%d").date()
        if not date.today() <= day <= date.today() + timedelta(days=90):
            e["day"] = "Choose a date within the next 90 days."
    except ValueError:
        e["day"] = "Choose a date."
    slot = f.get("slot", "")
    if day and "day" not in e and slot not in slots_for(day):
        e["slot"] = "Choose a time within opening hours."
    if day and "day" not in e and "slot" not in e and "guests" not in e:
        taken = db().execute("SELECT COALESCE(SUM(guests),0) FROM reservations WHERE day=? AND slot=?",
                             (day.isoformat(), slot)).fetchone()[0]
        if taken + guests > SEATS_PER_SLOT: e["slot"] = "That time is full. Please pick another."
    notes = f.get("notes", "").strip()[:300]
    return e, dict(name=name, email=email, phone=phone, guests=guests,
                   day=day.isoformat() if day else "", slot=slot, notes=notes)

def has_img(name, folder="img"):
    return os.path.exists(os.path.join(BASE, "static", folder, f"{name}.jpg"))

@app.route("/")
def index():
    session.setdefault("csrf", secrets.token_hex(16))
    return render_template("index.html", menu=MENU, featured=FEATURED, offers=OFFERS, reviews=REVIEWS,
                           today=date.today().isoformat(), max_day=(date.today() + timedelta(days=90)).isoformat(),
                           csrf=session["csrf"], has_img=has_img, ok=request.args.get("ok"))

@app.route("/menu")
def menu():
    return render_template("menu.html", menu=MENU, has_img=has_img)
@app.route("/ass")
@app.route("/reviews")
def review():
    session.setdefault("csrf", secrets.token_hex(16))
    reviews = db().execute(
        "SELECT name, rating, message, created_at FROM reviews ORDER BY id DESC"
    ).fetchall()
    return render_template("review.html", menu=MENU, has_img=has_img, reviews=reviews,
                           sample_reviews=SAMPLE_REVIEWS, csrf=session["csrf"])

@app.route("/ass/reviews", methods=["POST"])
def add_review():
    if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        flash("Session expired. Refresh the page and try again.", "error")
        return redirect(url_for("review"))
    if request.form.get("website"):
        return redirect(url_for("review"))

    name = request.form.get("name", "").strip()
    message = request.form.get("message", "").strip()
    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        rating = 0

    if not 2 <= len(name) <= 80:
        flash("Name must be between 2 and 80 characters.", "error")
    elif not 1 <= rating <= 5:
        flash("Please choose a rating from 1 to 5.", "error")
    elif not 10 <= len(message) <= 1000:
        flash("Review must be between 10 and 1000 characters.", "error")
    else:
        db().execute("INSERT INTO reviews(name, rating, message) VALUES(?,?,?)",
                     (name, rating, message))
        db().commit()
        flash("Thanks! Your review has been added.", "success")
    return redirect(url_for("review"))

@app.route("/api/slots")
def api_slots():
    try:
        return jsonify(slots_for(datetime.strptime(request.args.get("day", ""), "%Y-%m-%d").date()))
    except ValueError:
        return jsonify([]), 400

@app.route("/reserve", methods=["POST"])
def reserve():
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    if request.form.get("website"):  # honeypot
        return jsonify(ok=True) if wants_json else redirect(url_for("index"))
    if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        return (jsonify(ok=False, errors={"form": "Session expired. Refresh the page and try again."}), 400)
    errors, data = validate(request.form)
    if errors:
        return jsonify(ok=False, errors=errors), 422
    db().execute("INSERT INTO reservations(name,email,phone,guests,day,slot,notes) VALUES(?,?,?,?,?,?,?)",
                 tuple(data[k] for k in ("name", "email", "phone", "guests", "day", "slot", "notes")))
    db().commit()
    return jsonify(ok=True, message=f"Reservation saved for {data['guests']} on {data['day']} at {data['slot']}. "
                                    "The restaurant will contact you to confirm.")

init_db()
if __name__ == "__main__":
    app.run(debug=True)
