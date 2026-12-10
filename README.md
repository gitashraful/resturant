# Nolen – Restaurant Landing Page (Flask)

    pip install -r requirements.txt
    python app.py          # http://127.0.0.1:5000

- Reservations are validated server-side and stored in `reservations.db` (SQLite, auto-created).
- Menu and homepage photos are stored in `static/img_main/`, `static/img_small/`, `static/img_dessert/`, and `static/img_drinks/`. Filenames are mapped in `templates/menu.html`.
- Guest reviews submitted on `/reviews` are stored in `reservations.db` and displayed immediately. Replace the clearly marked demo placeholders in `app.py` with genuine reviews before publishing.
- Production: set `SECRET_KEY`, run behind gunicorn (`gunicorn app:app`).
