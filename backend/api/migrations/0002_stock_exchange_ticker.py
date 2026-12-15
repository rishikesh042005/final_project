from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("api", "0001_initial")]
    operations = [
        migrations.AddField(model_name="stock", name="exchange", field=models.CharField(default="NSE", max_length=8)),
        migrations.AddField(model_name="stock", name="yahoo_ticker", field=models.CharField(blank=True, max_length=32)),
    ]
