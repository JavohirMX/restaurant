"""
Serializers for the public restaurant endpoints.
"""

import re

from rest_framework import serializers

from restaurant.models import ContactMessage

PHONE_PATTERN = re.compile(r"^[0-9+()\-.\s]{5,32}$")


class ContactMessageSerializer(serializers.Serializer):
    """
    Validates a submission from the public contact form.

    `website` is a honeypot: it is never shown to a real visitor and must stay
    empty. It is accepted here so the view can answer a bot with the same
    response a human gets.
    """

    name = serializers.CharField(max_length=100, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(
        max_length=32,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    subject = serializers.ChoiceField(
        choices=ContactMessage.Subject.choices,
        default=ContactMessage.Subject.GENERAL,
    )
    message = serializers.CharField(max_length=2000, trim_whitespace=True)
    website = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        write_only=True,
        help_text="Honeypot field. Leave empty.",
    )

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return value

    def validate_message(self, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise serializers.ValidationError("Message must be at least 10 characters.")
        if len(value) > 2000:
            raise serializers.ValidationError("Message must be 2000 characters or fewer.")
        return value

    def validate_phone(self, value: str) -> str:
        value = value.strip()
        if value and not PHONE_PATTERN.match(value):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value
