from django.contrib import admin
from .models import PredictionRecord, Stock, StockPrice, UserActivity, UserProfile, WatchlistItem

admin.site.register((UserProfile, Stock, StockPrice, PredictionRecord, WatchlistItem, UserActivity))
