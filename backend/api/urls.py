from django.urls import path
from . import views

urlpatterns = [
    path("csrf/", views.csrf_token, name="csrf-token"),
    path("auth/", views.auth_endpoint, name="auth"),
    path("profile/", views.profile_endpoint, name="profile"),
    path("stocks/", views.stocks_endpoint, name="stocks"),
    path("stocks/quotes/", views.quotes_endpoint, name="stock-quotes"),
    path("market/indices/", views.indices_endpoint, name="market-indices"),
    path("market/indices/history/", views.index_history_endpoint, name="market-index-history"),
    path("stocks/universe/status/", views.stock_universe_status_endpoint, name="stock-universe-status"),
    path("stocks/universe/refresh/", views.refresh_stock_universe_endpoint, name="stock-universe-refresh"),
    path("stocks/<str:symbol>/", views.stock_detail_endpoint, name="stock-detail"),
    path("stocks/<str:symbol>/history/", views.history_endpoint, name="stock-history"),
    path("stocks/<str:symbol>/intraday/", views.intraday_endpoint, name="stock-intraday"),
    path("stocks/<str:symbol>/indicators/", views.indicators_endpoint, name="stock-indicators"),
    path("watchlist/", views.watchlist_endpoint, name="watchlist"),
    path("predictions/", views.predictions_endpoint, name="predictions"),
]
