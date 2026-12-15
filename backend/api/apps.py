from django.apps import AppConfig


class ApiConfig(AppConfig):
    name = 'api'

    def ready(self):
        from .ssl_certs import configure_system_ca_bundle
        configure_system_ca_bundle()
