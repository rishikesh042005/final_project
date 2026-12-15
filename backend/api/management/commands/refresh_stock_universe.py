from django.core.management.base import BaseCommand, CommandError
from api.stock_universe import refresh_stock_universe

class Command(BaseCommand):
    help = "Refresh the NSE/BSE equity directory from exchange CSV files."

    def handle(self, *args, **options):
        result = refresh_stock_universe()
        if result.get("success"):
            self.stdout.write(self.style.SUCCESS(result.get("message", "Directory refreshed.")))
            self.stdout.write(f"Imported: {result.get('counts', {})}")
            if result.get("errors"):
                self.stdout.write(self.style.WARNING("Source notes: " + " | ".join(result["errors"])))
        else:
            raise CommandError(result.get("message", "Refresh failed."))
