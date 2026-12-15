from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0002_stock_exchange_ticker")]
    operations = [
        migrations.CreateModel(
            name="UniverseRefresh",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("last_attempt", models.DateTimeField(blank=True, null=True)),
                ("last_success", models.DateTimeField(blank=True, null=True)),
                ("status", models.CharField(default="never", max_length=16)),
                ("message", models.TextField(blank=True)),
                ("nse_count", models.PositiveIntegerField(default=0)),
                ("bse_count", models.PositiveIntegerField(default=0)),
            ],
        ),
    ]
