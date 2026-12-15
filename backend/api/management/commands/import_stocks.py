import csv
from django.core.management.base import BaseCommand, CommandError
from api.models import Stock

class Command(BaseCommand):
    help = "Import NSE/BSE listings from a CSV file (symbol,name,exchange,yahoo_ticker)."

    def add_arguments(self, parser):
        parser.add_argument("csv_file")
    def handle(self, *args, **opts):
        count = 0
        try:
            with open(opts["csv_file"], newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                required = {"symbol", "name"}
                if not reader.fieldnames or not required.issubset({x.strip().lower() for x in reader.fieldnames}):
                    raise CommandError("CSV must include symbol and name headers; exchange and yahoo_ticker are optional.")
                for row in reader:
                    row = {str(k).strip().lower(): (v or "").strip() for k,v in row.items()}
                    symbol = row.get("symbol", "").upper()
                    if not symbol:
                        continue
                    ticker = row.get("yahoo_ticker") or (symbol + (".BO" if row.get("exchange","").upper()=="BSE" else ".NS"))
                    Stock.objects.update_or_create(symbol=symbol, defaults={
                        "name": row.get("name") or symbol, "exchange": row.get("exchange","NSE").upper(),
                        "yahoo_ticker": ticker, "is_demo": False
                    })
                    count += 1
        except OSError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Imported/updated {count} stock records."))
