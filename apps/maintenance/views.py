import json

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.viewsets import OrgScopedViewSet

from .models import MaintenanceRequest
from .serializers import MaintenanceRequestSerializer


class MaintenanceRequestViewSet(OrgScopedViewSet):
    queryset = MaintenanceRequest.objects.select_related("unit", "tenant", "assigned_to")
    serializer_class = MaintenanceRequestSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        req_status = self.request.query_params.get("status")
        if req_status:
            queryset = queryset.filter(status=req_status)

        priority = self.request.query_params.get("priority")
        if priority:
            queryset = queryset.filter(priority=priority)

        category = self.request.query_params.get("category")
        if category:
            queryset = queryset.filter(category=category)

        unit_id = self.request.query_params.get("unit_id")
        if unit_id:
            queryset = queryset.filter(unit_id=unit_id)

        tenant_id = self.request.query_params.get("tenant_id")
        if tenant_id:
            queryset = queryset.filter(tenant_id=tenant_id)

        return queryset

    @action(detail=False, methods=["post"], url_path="triage")
    def triage(self, request):
        title = (request.data.get("title") or "").strip()
        description = (request.data.get("description") or "").strip()
        if not title or not description:
            return Response(
                {"detail": "Both 'title' and 'description' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not settings.GEMINI_API_KEY:
            return Response(
                {"detail": "Gemini API key is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        from google import genai
        from google.genai import types

        valid_categories = list(MaintenanceRequest.Category.values)
        valid_priorities = list(MaintenanceRequest.Priority.values)

        prompt = (
            "You are a property maintenance triage assistant. "
            "Classify the following maintenance request and respond ONLY with a JSON object "
            "containing keys: 'category', 'priority', and 'reasoning'.\n"
            f"- 'category' must be one of: {valid_categories}\n"
            f"- 'priority' must be one of: {valid_priorities}\n"
            "- 'reasoning' should be a concise 1-sentence explanation.\n\n"
            f"Title: {title}\n"
            f"Description: {description}"
        )

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        ai_response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )

        try:
            suggestion = json.loads(ai_response.text)
        except (TypeError, ValueError):
            return Response(
                {"detail": "Failed to parse triage response from Gemini."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        suggested_category = suggestion.get("category")
        if suggested_category not in valid_categories:
            suggested_category = MaintenanceRequest.Category.OTHER

        suggested_priority = suggestion.get("priority")
        if suggested_priority not in valid_priorities:
            suggested_priority = MaintenanceRequest.Priority.MEDIUM

        return Response(
            {
                "category": suggested_category,
                "priority": suggested_priority,
                "reasoning": suggestion.get("reasoning", ""),
            },
            status=status.HTTP_200_OK,
        )
