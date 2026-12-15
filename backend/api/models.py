from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.display_name or self.user.username


class Stock(models.Model):
    symbol = models.CharField(max_length=20, primary_key=True)
    name = models.CharField(max_length=160)
    currency = models.CharField(max_length=3, default="INR")
    exchange = models.CharField(max_length=8, default="NSE")
    yahoo_ticker = models.CharField(max_length=32, blank=True)
    is_demo = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.symbol


class StockPrice(models.Model):
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name="prices")
    timestamp = models.DateTimeField()
    price = models.DecimalField(max_digits=14, decimal_places=2)
    volume = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["timestamp"]
        constraints = [models.UniqueConstraint(fields=["stock", "timestamp"], name="unique_stock_price_timestamp")]


class PredictionRecord(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="predictions", null=True, blank=True)
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name="predictions")
    horizon_days = models.PositiveSmallIntegerField()
    reference_price = models.DecimalField(max_digits=14, decimal_places=2)
    predicted_price = models.DecimalField(max_digits=14, decimal_places=2)
    change_percent = models.DecimalField(max_digits=8, decimal_places=3)
    signal = models.CharField(max_length=12)
    created_at = models.DateTimeField(auto_now_add=True)


class WatchlistItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="watchlist_items")
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name="watchlist_items")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "stock"], name="unique_user_watchlist_stock")]


class UserActivity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activities")
    action = models.CharField(max_length=80)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
