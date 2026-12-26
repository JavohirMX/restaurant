"""
Tests for the public contact form.

The form is only a success when the message was stored *and* staff were
notified. These tests cover both paths, plus the failure paths a visitor would
otherwise be lied to about.
"""

from unittest.mock import patch

import pytest
from django.db import DatabaseError

from core.models import AuditEvent
from restaurant.models import ContactMessage, Restaurant, RestaurantSettings

URL = "/api/v1/public/restaurant/contact/"


@pytest.fixture
def restaurant(db):
    """The restaurant the site belongs to, with contact details to fall back on."""
    return Restaurant.objects.create(
        name="Test Bistro",
        phone="+1 555 0100",
        email="hello@example.com",
    )


@pytest.fixture
def payload():
    """A valid contact-form submission."""
    return {
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "phone": "+1 555 0111",
        "subject": "catering",
        "message": "We would like to book the terrace for twenty people.",
    }


@pytest.fixture
def staff_inbox(restaurant):
    """A restaurant with a staff inbox configured in the admin."""
    return RestaurantSettings.objects.create(
        restaurant=restaurant,
        staff_inbox_email="staff@example.com",
    )


@pytest.mark.django_db
class TestContactMessageStorage:
    """The message itself."""

    def test_valid_submission_is_stored_and_returns_201(self, client, payload, staff_inbox):
        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        assert response.json()["contact_message"]["subject"] == "catering"

        message = ContactMessage.objects.get()
        assert message.name == "Ada Lovelace"
        assert message.email == "ada@example.com"
        assert message.phone == "+1 555 0111"
        assert message.message == payload["message"]
        assert message.status == ContactMessage.Status.NEW

    def test_optional_phone_may_be_empty(self, client, payload, staff_inbox):
        payload.pop("phone")

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        assert ContactMessage.objects.get().phone == ""

    def test_ip_address_and_user_agent_are_recorded(self, client, payload, staff_inbox):
        client.post(
            URL,
            payload,
            content_type="application/json",
            HTTP_USER_AGENT="pytest-browser/1.0",
        )

        message = ContactMessage.objects.get()
        assert message.ip_address == "127.0.0.1"
        assert message.user_agent == "pytest-browser/1.0"

    def test_received_audit_event_is_written(self, client, payload, staff_inbox):
        client.post(URL, payload, content_type="application/json")

        event = AuditEvent.objects.get(event="contact_message.received")
        assert event.entity_type == "contact_message"
        assert event.entity_id == ContactMessage.objects.get().id

    def test_message_is_trimmed(self, client, payload, staff_inbox):
        payload["name"] = "  Ada Lovelace  "
        payload["message"] = "   Please call me about a booking.   "

        client.post(URL, payload, content_type="application/json")

        message = ContactMessage.objects.get()
        assert message.name == "Ada Lovelace"
        assert message.message == "Please call me about a booking."


@pytest.mark.django_db
class TestContactFormValidation:
    """Rejections that never reach storage."""

    @pytest.mark.parametrize(
        "field,value",
        [
            ("name", ""),
            ("name", "A"),
            ("email", "not-an-email"),
            ("subject", "spaceship"),
            ("message", "too short"),
            ("phone", "call me maybe"),
        ],
    )
    def test_invalid_field_returns_400_with_details(self, client, payload, field, value):
        payload[field] = value

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 400
        body = response.json()
        assert body["error"] == "VALIDATION_ERROR"
        assert field in body["details"]
        assert ContactMessage.objects.count() == 0

    def test_overlong_message_returns_400(self, client, payload):
        payload["message"] = "x" * 2001

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 400
        assert "message" in response.json()["details"]
        assert ContactMessage.objects.count() == 0

    def test_honeypot_is_answered_with_success_and_stores_nothing(self, client, payload):
        payload["website"] = "http://spam.example"

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        assert ContactMessage.objects.count() == 0


@pytest.mark.django_db
class TestStaffNotification:
    """Staff have to actually hear about the message."""

    def test_notification_goes_to_the_admin_configured_inbox(
        self, client, payload, staff_inbox
    ):
        with patch("restaurant.notifications.send_email", return_value=True) as send:
            response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        send.assert_called_once()
        recipient, template_name, context = send.call_args.args
        assert recipient == "staff@example.com"
        assert template_name == "staff_contact_message"
        assert context["name"] == "Ada Lovelace"
        assert context["subject"] == "Catering"

        message = ContactMessage.objects.get()
        assert message.notification_status == ContactMessage.NotificationStatus.SENT
        assert message.notified_at is not None
        assert message.notification_error == ""

    def test_inbox_falls_back_to_the_deployment_setting(
        self, client, payload, restaurant, settings
    ):
        settings.STAFF_EMAIL = "deployment@example.com"

        with patch("restaurant.notifications.send_email", return_value=True) as send:
            response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        assert send.call_args.args[0] == "deployment@example.com"

    def test_console_backend_is_treated_as_delivered(
        self, client, payload, staff_inbox, settings
    ):
        """With the console backend the email really was produced, so this passes."""
        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 201
        assert (
            ContactMessage.objects.get().notification_status
            == ContactMessage.NotificationStatus.SENT
        )

    def test_failed_notification_returns_503_and_keeps_the_message(
        self, client, payload, staff_inbox, restaurant
    ):
        with patch("restaurant.notifications.send_email", return_value=False):
            response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 503
        body = response.json()
        assert body["error"] == "NOTIFICATION_FAILED"
        assert body["details"]["saved"] is True
        assert body["contact"] == {"phone": "+1 555 0100", "email": "hello@example.com"}

        message = ContactMessage.objects.get()
        assert message.notification_status == ContactMessage.NotificationStatus.FAILED
        assert message.notification_error
        assert message.notified_at is None

        assert AuditEvent.objects.filter(
            event="contact_message.notification_failed"
        ).exists()

    def test_notification_crash_returns_503(self, client, payload, staff_inbox):
        with patch(
            "restaurant.notifications.send_email", side_effect=RuntimeError("smtp down")
        ):
            response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 503
        assert response.json()["error"] == "NOTIFICATION_FAILED"
        message = ContactMessage.objects.get()
        assert "smtp down" in message.notification_error

    def test_missing_staff_inbox_returns_503(self, client, payload, restaurant, settings):
        settings.STAFF_EMAIL = ""

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 503
        assert response.json()["error"] == "NOTIFICATION_FAILED"
        message = ContactMessage.objects.get()
        assert message.notification_status == ContactMessage.NotificationStatus.FAILED
        assert "staff inbox" in message.notification_error.lower()


@pytest.mark.django_db
class TestContactFormFailures:
    """The visitor must never see a success that did not happen."""

    def test_storage_failure_returns_503_and_stores_nothing(
        self, client, payload, restaurant
    ):
        with patch.object(ContactMessage, "objects") as manager:
            manager.create.side_effect = DatabaseError("disk full")
            response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 503
        body = response.json()
        assert body["error"] == "STORAGE_FAILED"
        assert body["contact"] == {"phone": "+1 555 0100", "email": "hello@example.com"}
        assert ContactMessage.objects.count() == 0

    def test_no_notification_is_attempted_when_storage_fails(
        self, client, payload, restaurant
    ):
        with patch.object(ContactMessage, "objects") as manager:
            manager.create.side_effect = DatabaseError("disk full")
            with patch("restaurant.notifications.send_email") as send:
                client.post(URL, payload, content_type="application/json")

        send.assert_not_called()

    def test_rate_limit_returns_429(self, client, payload, staff_inbox):
        for _ in range(5):
            client.post(URL, payload, content_type="application/json")

        response = client.post(URL, payload, content_type="application/json")

        assert response.status_code == 429
        assert response.json()["error"] == "RATE_LIMITED"
        assert ContactMessage.objects.count() == 5
