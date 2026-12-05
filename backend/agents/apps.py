from django.apps import AppConfig


class AgentsConfig(AppConfig):
    name = 'agents'

    def ready(self) -> None:
        import agents.checks  # noqa: F401
        from agents.events.s3_cleanup_consumers import register_s3_cleanup_consumers
        from agents.events.thread_summary_consumers import register_thread_summary_consumers

        register_thread_summary_consumers()
        register_s3_cleanup_consumers()
