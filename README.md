# Nolen restaurant website

Flask application for the Nolen restaurant website, including the menu, guest reviews, and table reservations.

## Requirements

- Python 3.9 or newer
- A writable persistent directory for the SQLite database
- HTTPS termination and a reverse proxy for production

Install the pinned dependencies:

```sh
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` for local setup, then replace `SECRET_KEY` with a unique random value. Generate one with:

```sh
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The application loads `.env` when present. Do not commit the real `.env` file.

## Local setup

Initialize the database and start the local application:

```sh
python -m flask --app app init-db
python app.py
```

The local server listens on port 5000 with debug mode disabled. The database defaults to `instance/reservations.db`, outside Flask's public static directory. `DATABASE_PATH` selects the database file and takes precedence over `DATABASE_DIR`; relative paths resolve from the project directory. If neither is set, the default path is used. For production, configure an absolute persistent writable path (or directory) outside `static/`. Run the database initialization command before starting the application.

Run the automated checks:

```sh
python -m unittest discover -s tests -v
```

## Production deployment

1. Install the project and pinned dependencies in the deployment environment.
2. Provide production environment variables. At minimum configure:
   - `SECRET_KEY` with a unique, high-entropy value
   - `DATABASE_PATH` pointing to a persistent writable file outside `static/` (or `DATABASE_DIR` pointing to its parent directory)
   - `RESTAURANT_TIMEZONE=Asia/Dhaka`
   - `SESSION_COOKIE_SECURE=true`
3. Create the database directory with ownership restricted to the application service account. Initialize it before starting workers:

   ```sh
   python -m flask --app app init-db
   ```

4. Start the production WSGI server:

   ```sh
   gunicorn --workers 2 --bind 127.0.0.1:8000 --access-logfile - --error-logfile - wsgi:app
   ```

   Run Gunicorn under a process manager such as systemd or the hosting platform's service manager. Do not use `python app.py` or Flask's development server in production.

### Nginx and HTTPS

For `ashraful-trial.jfsolution-bd.com`, configure Nginx to terminate HTTPS and proxy to Gunicorn. Install and maintain the TLS certificate at the proxy. The application trusts one proxy hop for forwarded host, protocol, and client address, so keep Gunicorn bound to loopback or otherwise inaccessible to untrusted clients.

Example server locations (use the certificate paths managed by the host):

```nginx
server {
    listen 443 ssl;
    server_name ashraful-trial.jfsolution-bd.com;
    ssl_certificate /etc/letsencrypt/live/ashraful-trial.jfsolution-bd.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/ashraful-trial.jfsolution-bd.com/privkey.pem;

    location /static/ {
        alias /app/website/static/;
        expires 7d;
        add_header Cache-Control "public";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
    }
}
```

Flask also serves static assets if Nginx is not configured to serve them directly. Do not place database files, `.env`, or production secrets in the `static/` directory. The configured database path is rejected if it points inside that public directory.

## Database and application behavior

- SQLite tables and an index are created by `flask --app app init-db`. Initialize the database before starting Gunicorn.
- `/` serves the restaurant homepage, `/menu` shows the menu, and `/reviews` displays and accepts guest reviews.
- `GET /health` returns a simple JSON health status. `GET /api/slots?day=YYYY-MM-DD` returns available reservation times and remaining capacity for a date within the next 90 days.
- Reservation dates use the explicitly configured IANA timezone (`Asia/Dhaka` by default). Slot availability excludes elapsed times and reservations with no remaining seats.
- Reservation capacity is rechecked and written under a SQLite `BEGIN IMMEDIATE` transaction, preventing concurrent requests from exceeding the 40-seat limit.
- `/reserve` returns JSON to AJAX clients and a rendered, accessible form response or redirect for regular browser submissions. The form includes usable time choices without JavaScript.
- `/reviews` supports `GET` and `POST`; submitted reviews are stored in SQLite and survive application restarts. No demonstration reviews are displayed.
- CSRF tokens, a honeypot field, server-side validation, secure production session cookies, safe error pages, and application logging are enabled.

## Revision and test report

- Removed the obsolete `/ass` routes, the unused homepage data structures, duplicate menu-tab handling, and unused legacy menu styles.
- Reworked all 44 menu entries to carry their own image paths; the menu template now renders these entries directly and lazily loads their images. Replaced the watermarked Rupchanda photo with the newly supplied grilled-fish image.
- Reduced the two largest JPEG assets by about 10% at unchanged dimensions and added lazy/async image loading.
- Added responsive form error associations, JavaScript-disabled reservation support, live slot capacity, timezone-aware booking validation, and transaction-safe capacity enforcement.
- Added production configuration, pinned dependencies, database initialization, a Gunicorn WSGI entry point, reverse-proxy guidance, and packaging exclusions for databases, caches, virtual environments, and secrets.
- Automated coverage checks every menu image, both review persistence and reservation response modes, expired/full slot behavior, the removed route, and simultaneous capacity contention. Run the test command above before deployment.
