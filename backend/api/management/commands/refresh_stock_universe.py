from django.core.management.base import BaseCommand, CommandError
from api.models import Stock
from api.stock_universe import refresh_stock_universe


class Command(BaseCommand):
    help = "Refresh the NSE/BSE equity directory from exchange CSV files."

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Only refresh when no non-demo stocks are present in the database.",
        )

    def handle(self, *args, **options):
        if options.get("if_empty") and Stock.objects.filter(is_demo=False).exists():
            self.stdout.write("Stock directory already populated; skipping refresh.")
            return
        result = refresh_stock_universe()
        if result.get("success"):
            self.stdout.write(self.style.SUCCESS(result.get("message", "Directory refreshed.")))
            self.stdout.write(f"Imported: {result.get('counts', {})}")
            if result.get("errors"):
                self.stdout.write(self.style.WARNING("Source notes: " + " | ".join(result["errors"])))
        else:
            raise CommandError(result.get("message", "Refresh failed."))
