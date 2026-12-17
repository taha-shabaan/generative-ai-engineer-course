# assistant/serializers.py
from rest_framework import serializers

from assistant.models import ConversationThread, Turn


class TurnSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    audio_url = serializers.SerializerMethodField()

    class Meta:
        model = Turn
        fields = [
            "id",
            "role",
            "action_mode",
            "text",
            "structured_output",
            "image_url",
            "audio_url",
            "created_at",
        ]

    def get_image_url(self, obj: Turn) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.image.url) if request else obj.image.url

    def get_audio_url(self, obj: Turn) -> str | None:
        if not obj.audio:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.audio.url) if request else obj.audio.url


class ConversationThreadSerializer(serializers.ModelSerializer):
    turns = TurnSerializer(many=True, read_only=True)

    class Meta:
        model = ConversationThread
        fields = ["id", "title", "created_at", "updated_at", "turns"]
