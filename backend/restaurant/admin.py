"""
Admin registration for the restaurant app.
"""

from django.contrib import admin

from restaurant.models import ContactMessage
from restaurant.notifications import notify_staff_of_contact_message


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    """Messages sent through the public contact form."""

    list_display = (
        "created_at",
        "name",
        "email",
        "subject",
        "status",
        "notification_status",
    )
    list_filter = ("status", "notification_status", "subject", "created_at")
    search_fields = ("name", "email", "phone", "message")
    date_hierarchy = "created_at"
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "notification_status",
        "notification_error",
        "notified_at",
        "ip_address",
        "user_agent",
    )
    actions = ("resend_staff_notification",)

    @admin.action(description="Resend the staff notification for the selected messages")
    def resend_staff_notification(self, request, queryset):
        """Re-send the staff email for messages whose notification failed."""
        sent = 0
        for message in queryset:
            if notify_staff_of_contact_message(message):
                sent += 1
        failed = queryset.count() - sent
        self.message_user(
            request,
            f"{sent} notification(s) sent, {failed} failed. "
            "Failed messages keep their error in the notification error field.",
        )
