"""
Staff notifications for public enquiries.

A contact message is stored before anyone is notified, so the database row is
the record of what a visitor sent. This module only answers one question: did
the notification to staff actually go out? The answer is written back onto the
message so the admin can see it and resend.
"""

import logging

from django.conf import settings
from django.utils import timezone

from core.email.service import send_email
from restaurant.models import ContactMessage, Restaurant, RestaurantSettings

logger = logging.getLogger(__name__)


def get_staff_inbox() -> str:
    """
    Resolve the inbox that receives staff notifications.

    RestaurantSettings.staff_inbox_email wins because it is editable from the
    admin; STAFF_EMAIL is the deployment-level fallback.
    """
    restaurant_settings = RestaurantSettings.objects.first()
    if restaurant_settings and restaurant_settings.staff_inbox_email:
        return restaurant_settings.staff_inbox_email
    return getattr(settings, "STAFF_EMAIL", "") or ""


def notify_staff_of_contact_message(message: ContactMessage) -> bool:
    """
    Email staff about a new contact message and record the outcome.

    Returns True only when the message was handed to the mail backend
    successfully. Any other outcome marks the message as failed, so the view
    can tell the visitor the truth instead of showing a success.
    """
    recipient = get_staff_inbox()
    if not recipient:
        return _mark_failed(
            message,
            "No staff inbox is configured. Set RestaurantSettings.staff_inbox_email "
            "or the STAFF_EMAIL environment variable.",
        )

    restaurant = Restaurant.get_instance()
    context = {
        "restaurant_name": restaurant.name if restaurant else "The restaurant",
        "name": message.name,
        "email": message.email,
        "phone": message.phone or "Not provided",
        "subject": message.get_subject_display(),
        "message": message.message,
        "received_at": message.created_at.isoformat() if message.created_at else "",
        "admin_url": f"/admin/restaurant/contactmessage/{message.id}/change/",
    }

    try:
        sent = send_email(recipient, "staff_contact_message", context)
    except Exception as exc:  # noqa: BLE001 - the visitor must hear about any failure
        logger.exception("Contact message notification raised for %s", message.id)
        return _mark_failed(message, f"Email backend error: {exc}")

    if not sent:
        return _mark_failed(message, "The email backend did not accept the notification.")

    message.notification_status = ContactMessage.NotificationStatus.SENT
    message.notified_at = timezone.now()
    message.notification_error = ""
    message.save(
        update_fields=[
            "notification_status",
            "notified_at",
            "notification_error",
            "updated_at",
        ]
    )
    return True


def _mark_failed(message: ContactMessage, error: str) -> bool:
    """Record a failed notification and return False."""
    logger.error("Contact message %s not notified: %s", message.id, error)
    message.notification_status = ContactMessage.NotificationStatus.FAILED
    message.notification_error = error[:1000]
    message.save(
        update_fields=["notification_status", "notification_error", "updated_at"]
    )
    return False
