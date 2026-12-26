"""
Public views for the restaurant app.

Provides read-only access to restaurant information for the public website.
"""

import logging

from django.utils import timezone
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import AuditEvent
from core.pagination import CursorPagination
from restaurant.models import (
    BlogPost,
    ContactMessage,
    GalleryImage,
    Restaurant,
    ServicePeriod,
    Testimonial,
)
from restaurant.notifications import notify_staff_of_contact_message
from restaurant.serializers import ContactMessageSerializer

logger = logging.getLogger(__name__)


class RestaurantInfoView(APIView):
    """
    Public endpoint for restaurant information.
    
    Returns restaurant profile, contact info, location, and social links.
    """
    
    permission_classes = [AllowAny]
    
    def get(self, request: Request) -> Response:
        """Get restaurant information."""
        restaurant = Restaurant.get_instance()
        
        if not restaurant:
            return Response(
                {
                    "error": "NOT_FOUND",
                    "message": "Restaurant information not found.",
                    "details": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Get settings if available
        settings_data = {}
        if hasattr(restaurant, "settings"):
            settings = restaurant.settings
            settings_data = {
                "timezone": settings.timezone,
                "ga4_measurement_id": settings.ga4_measurement_id,
            }
        
        data = {
            "id": str(restaurant.id),
            "name": restaurant.name,
            "tagline": restaurant.tagline,
            "description": restaurant.description,
            "phone": restaurant.phone,
            "email": restaurant.email,
            "location": restaurant.location,
            "social": restaurant.social,
            "branding": restaurant.branding,
            "settings": settings_data,
        }
        
        return Response(data)


class ServicePeriodsListView(APIView):
    """
    Public endpoint for service periods (opening hours).
    
    Returns all service periods grouped by weekday.
    """
    
    permission_classes = [AllowAny]
    
    def get(self, request: Request) -> Response:
        """Get all service periods."""
        restaurant = Restaurant.get_instance()
        
        if not restaurant:
            return Response(
                {
                    "error": "NOT_FOUND",
                    "message": "Restaurant information not found.",
                    "details": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Get service periods
        periods = ServicePeriod.objects.filter(restaurant=restaurant)
        
        # Group by weekday
        weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        grouped_periods = {day: [] for day in weekdays}
        
        for period in periods:
            day_name = weekdays[period.weekday]
            grouped_periods[day_name].append({
                "id": str(period.id),
                "name": period.name,
                "opens_at": period.opens_at.strftime("%H:%M"),
                "closes_at": period.closes_at.strftime("%H:%M"),
            })
        
        # Remove empty days
        grouped_periods = {k: v for k, v in grouped_periods.items() if v}
        
        return Response({
            "timezone": restaurant.settings.timezone if hasattr(restaurant, "settings") else "UTC",
            "schedule": grouped_periods,
        })


class GalleryListView(generics.ListAPIView):
    """
    Public endpoint for gallery images.
    
    Returns published gallery images sorted by sort_order.
    """
    
    permission_classes = [AllowAny]
    pagination_class = CursorPagination
    
    def get_queryset(self):
        """Return published gallery images."""
        return GalleryImage.objects.filter(is_published=True)
    
    def list(self, request: Request, *args, **kwargs):
        """List gallery images."""
        queryset = self.get_queryset()
        
        # Manual serialization for public view
        images = []
        for img in queryset:
            images.append({
                "id": str(img.id),
                "url": request.build_absolute_uri(img.image.url) if img.image else None,
                "alt_text": img.alt_text,
                "sort_order": img.sort_order,
            })
        
        return Response({"images": images})


class TestimonialsListView(generics.ListAPIView):
    """
    Public endpoint for testimonials.
    
    Returns published testimonials sorted by sort_order.
    """
    
    permission_classes = [AllowAny]
    pagination_class = CursorPagination
    
    def get_queryset(self):
        """Return published testimonials."""
        return Testimonial.objects.filter(is_published=True)
    
    def list(self, request: Request, *args, **kwargs):
        """List testimonials."""
        queryset = self.get_queryset()
        
        # Manual serialization for public view
        testimonials = []
        for t in queryset:
            testimonials.append({
                "id": str(t.id),
                "name": t.name,
                "rating": t.rating,
                "text": t.text,
                "sort_order": t.sort_order,
            })
        
        return Response({"testimonials": testimonials})


class BlogListView(generics.ListAPIView):
    """
    Public endpoint for blog posts.
    
    Returns published blog posts with pagination.
    """
    
    permission_classes = [AllowAny]
    pagination_class = CursorPagination
    
    def get_queryset(self):
        """Return published blog posts."""
        return BlogPost.objects.filter(
            published_at__isnull=False,
            published_at__lte=timezone.now(),
        )
    
    def list(self, request: Request, *args, **kwargs):
        """List blog posts."""
        queryset = self.get_queryset()
        
        # Manual pagination
        page = self.paginate_queryset(queryset)
        if page is not None:
            posts = self._serialize_posts(page, request)
            return self.get_paginated_response(posts)
        
        posts = self._serialize_posts(queryset, request)
        return Response({"posts": posts})
    
    def _serialize_posts(self, posts, request: Request):
        """Serialize blog posts for public view."""
        result = []
        for post in posts:
            data = {
                "id": str(post.id),
                "title": post.title,
                "slug": post.slug,
                "excerpt": self._generate_excerpt(post.body_html),
                "cover_image_url": (
                    request.build_absolute_uri(post.cover_image.url)
                    if post.cover_image else None
                ),
                "published_at": post.published_at.isoformat() if post.published_at else None,
                "seo": post.seo,
            }
            result.append(data)
        return result
    
    def _generate_excerpt(self, html: str, max_length: int = 200) -> str:
        """Generate excerpt from HTML content."""
        import re
        
        if not html:
            return ""
        
        # Remove HTML tags
        text = re.sub(r"<[^>]+>", "", html)
        # Normalize whitespace
        text = re.sub(r"\s+", " ", text).strip()
        
        if len(text) <= max_length:
            return text
        
        # Truncate at word boundary
        truncated = text[:max_length]
        last_space = truncated.rfind(" ")
        if last_space > 0:
            truncated = truncated[:last_space]
        
        return truncated + "..."


class BlogDetailView(APIView):
    """
    Public endpoint for a single blog post.
    
    Returns full blog post details including HTML content.
    """
    
    permission_classes = [AllowAny]
    
    def get(self, request: Request, slug: str) -> Response:
        """Get blog post by slug."""
        try:
            post = BlogPost.objects.get(
                slug=slug,
                published_at__isnull=False,
                published_at__lte=timezone.now(),
            )
        except BlogPost.DoesNotExist:
            return Response(
                {
                    "error": "NOT_FOUND",
                    "message": "Blog post not found.",
                    "details": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        
        data = {
            "id": str(post.id),
            "title": post.title,
            "slug": post.slug,
            "body_html": post.body_html,
            "cover_image_url": (
                request.build_absolute_uri(post.cover_image.url)
                if post.cover_image else None
            ),
            "published_at": post.published_at.isoformat() if post.published_at else None,
            "seo": post.seo,
        }
        
        return Response(data)


class ContactMessageCreateView(APIView):
    """
    Public endpoint for the website contact form.

    Stores the message, then notifies staff. The response is only a success
    when both happened: if the message could not be stored, or the staff
    notification did not go out, the visitor is told it failed and given the
    restaurant's own phone and email instead of a success they cannot rely on.

    Rate limited to 5/min per IP.
    """

    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key="ip", rate="5/m", method="POST", block=False))
    def post(self, request: Request) -> Response:
        """Store a contact message and notify staff."""
        if getattr(request, "limited", False):
            return Response(
                {
                    "error": "RATE_LIMITED",
                    "message": (
                        "Too many messages from this connection. Please wait a "
                        "few minutes and try again, or contact us directly."
                    ),
                    "details": {},
                    "contact": self._fallback_contact(),
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        serializer = ContactMessageSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    "error": "VALIDATION_ERROR",
                    "message": "Please check the highlighted fields and try again.",
                    "details": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data

        # Honeypot: a bot filled a field no visitor can see. Answer like a
        # success so the bot learns nothing, but store nothing.
        if data.get("website"):
            logger.info("Contact form honeypot triggered from %s", self._client_ip(request))
            return Response(
                {"message": "Thanks, your message has been received."},
                status=status.HTTP_201_CREATED,
            )

        try:
            contact_message = ContactMessage.objects.create(
                name=data["name"],
                email=data["email"],
                phone=data.get("phone", ""),
                subject=data["subject"],
                message=data["message"],
                ip_address=self._client_ip(request),
                user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:300],
            )
        except Exception:
            logger.exception("Failed to store contact message")
            return Response(
                {
                    "error": "STORAGE_FAILED",
                    "message": (
                        "We could not save your message, so it has not reached us. "
                        "Please try again, or contact us directly."
                    ),
                    "details": {},
                    "contact": self._fallback_contact(),
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        AuditEvent.objects.create(
            event="contact_message.received",
            actor_type=AuditEvent.ActorType.GUEST,
            entity_type="contact_message",
            entity_id=contact_message.id,
            metadata={"subject": contact_message.subject},
            ip_address=contact_message.ip_address,
        )

        if not notify_staff_of_contact_message(contact_message):
            AuditEvent.objects.create(
                event="contact_message.notification_failed",
                actor_type=AuditEvent.ActorType.SYSTEM,
                entity_type="contact_message",
                entity_id=contact_message.id,
                metadata={"subject": contact_message.subject},
                ip_address=contact_message.ip_address,
            )
            return Response(
                {
                    "error": "NOTIFICATION_FAILED",
                    "message": (
                        "Your message was saved, but we could not alert our team, "
                        "so we cannot promise it will be read. Please contact us "
                        "directly to be sure."
                    ),
                    "details": {"saved": True},
                    "contact": self._fallback_contact(),
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "message": "Thanks, your message has been received.",
                "contact_message": {
                    "id": str(contact_message.id),
                    "subject": contact_message.subject,
                    "created_at": contact_message.created_at.isoformat(),
                },
            },
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def _client_ip(request: Request) -> str | None:
        """Best-effort client IP, honouring a single proxy hop."""
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
        return request.META.get("REMOTE_ADDR") or None

    @staticmethod
    def _fallback_contact() -> dict:
        """The restaurant's own contact details, for a visitor whose message failed."""
        restaurant = Restaurant.get_instance()
        if not restaurant:
            return {"phone": "", "email": ""}
        return {"phone": restaurant.phone, "email": restaurant.email}
