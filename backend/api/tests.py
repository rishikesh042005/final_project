from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Stock, UserProfile, WatchlistItem

User = get_user_model()


class AuthenticationFlowTests(TestCase):
    password = "MangoTree!9472"

    def signup_data(self, **overrides):
        return {
            "display_name": "Taylor Stock",
            "username": "taylor",
            "email": "taylor@example.com",
            "password": self.password,
            "confirm_password": self.password,
            **overrides,
        }

    def test_signup_creates_hashed_user_profile_and_starts_session(self):
        response = self.client.post(reverse("signup"), self.signup_data())
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="taylor")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)
        self.assertEqual(user.profile.display_name, "Taylor Stock")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_signup_rejects_duplicate_username_and_email(self):
        User.objects.create_user("taylor", email="taylor@example.com", password=self.password)
        username_response = self.client.post(reverse("signup"), self.signup_data(email="other@example.com"))
        email_response = self.client.post(reverse("signup"), self.signup_data(username="other"))
        self.assertContains(username_response, "username is already registered")
        self.assertContains(email_response, "email address is already registered")
        self.assertEqual(User.objects.count(), 1)

    def test_signup_validates_password_confirmation_and_password_strength(self):
        mismatch = self.client.post(reverse("signup"), self.signup_data(confirm_password="Different123!"))
        weak = self.client.post(reverse("signup"), self.signup_data(password="password", confirm_password="password"))
        self.assertContains(mismatch, "passwords do not match")
        self.assertEqual(weak.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_login_accepts_valid_credentials_and_rejects_invalid_credentials(self):
        User.objects.create_user("taylor", email="taylor@example.com", password=self.password)
        wrong = self.client.post(reverse("login"), {"username": "taylor", "password": "wrong"})
        self.assertContains(wrong, "username or password is incorrect")
        correct = self.client.post(reverse("login"), {"username": "taylor", "password": self.password})
        self.assertRedirects(correct, reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), User.objects.get(username="taylor").pk)

    def test_dashboard_requires_login_and_shows_private_dashboard_for_owner(self):
        protected = self.client.get(reverse("dashboard"))
        self.assertRedirects(protected, f"{reverse('login')}?next={reverse('dashboard')}")
        user = User.objects.create_user("taylor", password=self.password)
        UserProfile.objects.create(user=user, display_name="Taylor Stock")
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Welcome, Taylor Stock")
        self.assertContains(response, "Prediction history")

    def test_logout_requires_post_and_clears_session(self):
        user = User.objects.create_user("taylor", password=self.password)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("frontend-home"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.get(reverse("dashboard")), f"{reverse('login')}?next={reverse('dashboard')}")

    def test_logout_post_requires_a_csrf_token(self):
        user = User.objects.create_user("taylor", password=self.password)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(user)
        dashboard_response = csrf_client.get(reverse("dashboard"))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertEqual(csrf_client.post(reverse("logout")).status_code, 403)
        token = csrf_client.cookies["csrftoken"].value
        response = csrf_client.post(reverse("logout"), {"csrfmiddlewaretoken": token})
        self.assertRedirects(response, reverse("frontend-home"))
        self.assertNotIn("_auth_user_id", csrf_client.session)

    def test_navigation_reflects_login_state(self):
        anonymous = self.client.get(reverse("frontend-home"))
        self.assertContains(anonymous, 'href="/login/"')
        self.assertContains(anonymous, 'href="/signup/"')
        user = User.objects.create_user("taylor", password=self.password)
        self.client.force_login(user)
        authenticated = self.client.get(reverse("frontend-home"))
        self.assertContains(authenticated, "taylor")
        self.assertContains(authenticated, 'action="/logout/"')
        self.assertContains(authenticated, "csrfmiddlewaretoken")

    def test_existing_public_pages_still_render_through_django(self):
        for page in ("market.html", "prediction.html", "watchlist.html", "analysis.html", "about.html"):
            with self.subTest(page=page):
                response = self.client.get(f"/{page}")
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'class="site-auth-nav"')

    def test_watchlist_api_is_session_protected_and_user_scoped(self):
        stock = Stock.objects.create(symbol="INFY", name="Infosys")
        owner = User.objects.create_user("owner", password=self.password)
        other = User.objects.create_user("other", password=self.password)
        WatchlistItem.objects.create(user=owner, stock=stock)
        self.assertEqual(self.client.get("/api/watchlist/").status_code, 401)
        self.client.force_login(other)
        response = self.client.get("/api/watchlist/")
        self.assertEqual(response.json()["results"], [])

    def test_original_stock_api_remains_available(self):
        response = self.client.get("/api/stocks/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(stock["symbol"] == "RELIANCE" for stock in response.json()["results"]))

    def test_auth_pages_and_styles_include_responsive_viewport(self):
        login_page = self.client.get(reverse("login"))
        signup_page = self.client.get(reverse("signup"))
        stylesheet = self.client.get("/auth.css")
        self.assertContains(login_page, 'name="viewport"')
        self.assertContains(signup_page, 'name="viewport"')
        self.assertEqual(stylesheet.status_code, 200)
        self.assertContains(stylesheet, "@media(max-width:650px)")


from unittest.mock import patch


class YahooQuoteApiTests(TestCase):
    def setUp(self):
        self.stock = Stock.objects.create(
            symbol="RELIANCE", name="Reliance Industries",
            exchange="NSE", yahoo_ticker="RELIANCE.NS", is_demo=False
        )

    @patch("api.views.download_quote")
    def test_quotes_endpoint_returns_yahoo_quote_payload(self, mocked_quote):
        mocked_quote.return_value = {
            "symbol": "RELIANCE", "name": "Reliance Industries",
            "yahooTicker": "RELIANCE.NS", "price": 1500.0,
            "previousClose": 1490.0, "change": 10.0, "changePct": 0.6711,
            "volume": 12345, "timestamp": "2026-12-04T15:29:00+05:30",
            "source": "Yahoo Finance via yfinance", "quoteType": "latest_available"
        }
        response = self.client.get("/api/stocks/quotes/?symbols=RELIANCE")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["price"], 1500.0)
        self.assertEqual(response.json()["source"], "Yahoo Finance via yfinance")
        mocked_quote.assert_called_once()

    @patch("api.views.download_intraday")
    def test_intraday_endpoint_returns_ohlcv_candles(self, mocked_intraday):
        mocked_intraday.return_value = [{
            "timestamp": "2026-12-04T09:15:00+05:30",
            "open": 1490.0, "high": 1502.0, "low": 1488.0,
            "close": 1500.0, "volume": 12345
        }]
        response = self.client.get("/api/stocks/RELIANCE/intraday/?period=1d&interval=5m")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["close"], 1500.0)

    def test_quotes_endpoint_limits_requested_symbols(self):
        response = self.client.get("/api/stocks/quotes/?symbols=" + ",".join(["RELIANCE"] * 21))
        self.assertEqual(response.status_code, 400)
