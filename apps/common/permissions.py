from rest_framework.permissions import BasePermission


class IsOrgMember(BasePermission):
    """Validates X-Organization-ID header and attaches active membership to request."""

    message = "Valid X-Organization-ID header and active membership required."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        org_id = request.headers.get("X-Organization-ID")
        if not org_id:
            return False

        from apps.accounts.models import OrganizationMember

        membership = (
            OrganizationMember.objects.filter(
                organization_id=org_id,
                user=request.user,
                is_active=True,
            )
            .select_related("organization")
            .first()
        )
        if not membership:
            return False

        request.organization_id = membership.organization_id
        request.organization = membership.organization
        request.membership = membership
        return True
