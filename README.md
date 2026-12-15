# StockRiz Django integration

The original HTML, CSS, and page JavaScript remain at the project root and Django serves those files directly alongside the API. No frontend files are copied or replaced.

## Development setup (PowerShell)

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python backend\manage.py migrate
python backend\manage.py runserver
```

Open `http://127.0.0.1:8000/`. If you choose to serve the frontend separately, define `window.STOCKRIZ_API_BASE` before `main.js` and add that frontend origin to the CORS and CSRF settings.

Create an administrator account when needed with `python backend\manage.py createsuperuser`.

Set `DJANGO_SECRET_KEY` in your shell before production use. Django's development server is not a production server. The API uses SQLite by default. No additional environment-file package is required; set the variables in the process environment (or IDE launch configuration).

## API overview

Browser authentication pages are `/signup/`, `/login/`, and `/dashboard/`. Dashboard access requires a login. Use the POST form at `/logout/` to end a session; it is CSRF protected.

- `GET /api/csrf/` provides the CSRF token for session-authenticated writes.
- `GET|POST /api/auth/` checks a session, logs in, registers (`{"action":"register", "username":"…", "email":"…", "password":"…"}`), or logs out (`{"action":"logout"}`).
- `GET|PATCH /api/profile/` reads/updates the authenticated user's display name and email.
- `GET /api/stocks/?q=inf&exchange=NSE&page=1&page_size=50` searches the exchange-backed directory; `GET /api/stocks/<symbol>/` returns a stock. `POST /api/stocks/universe/refresh/` refreshes NSE/BSE listings and `GET /api/stocks/universe/status/` reports the last result.
- `GET /api/stocks/<symbol>/history/` returns historical price points.
- `POST /api/predictions/` accepts `{"symbol":"INFY", "horizonDays":7}` and persists an illustrative scenario. `GET /api/predictions/` returns the signed-in user's history.
- `GET|POST|DELETE /api/watchlist/` returns, adds (`{"symbol":"INFY"}`), or removes (`?symbol=INFY`) items for a signed-in user.

Authentication uses Django sessions and CSRF protection. CORS origins are configured through `CORS_ALLOWED_ORIGINS`; the defaults allow local development servers at port 5500. Set both CORS and CSRF trusted origins to match any other frontend origin.

The root page navigation shows sign-in/sign-up links when logged out and the account/dashboard and sign-out controls when logged in. Registration validates matching passwords, password strength, and duplicate usernames/emails, and populates the existing `UserProfile`. User-specific dashboard, watchlist API, profile API, and prediction history are session protected and scoped to the current user.

Run the authentication and integration checks with `python backend\manage.py test api.tests`. See `README_UPGRADED.md` for the automatic exchange-directory refresh and full Markets UI. Exchange listings and Yahoo Finance price coverage are separate; prices are not a guaranteed real-time feed. Anonymous watchlists continue using localStorage.
