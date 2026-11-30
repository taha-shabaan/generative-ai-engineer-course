from django.apps import AppConfig


class AgentsConfig(AppConfig):
    name = 'agents'

    def ready(self) -> None:
        import agents.checks  # noqa: F401
