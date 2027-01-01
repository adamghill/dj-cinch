from django.apps import AppConfig

from dj_cinch.whitenoise import set_immutable_file_test


class CinchConfig(AppConfig):
    name = "dj_cinch"

    def ready(self) -> None:
        set_immutable_file_test()
