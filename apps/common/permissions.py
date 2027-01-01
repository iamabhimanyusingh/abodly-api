from rest_framework.permissions import SAFE_METHODS, BasePermission

STAFF_ROLES = ("owner", "admin", "staff")
ADMIN_ROLES = ("owner", "admin")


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
        request.organization_role = membership.role
        return True


class IsOrgStaffOrAbove(IsOrgMember):
    """Requires active membership with owner, admin, or staff role."""

    message = "Only organization owners, admins, or staff can perform this action."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.membership.role in STAFF_ROLES


class IsOrgStaffOrAboveOrReadOnly(IsOrgMember):
    """Allows safe methods for org members; write operations require owner, admin, or staff."""

    message = "Only organization owners, admins, or staff can modify this resource."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.membership.role in STAFF_ROLES


class IsOrgAdminOrOwner(IsOrgMember):
    """Requires active membership with owner or admin role."""

    message = "Only organization owners and admins can perform this action."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.membership.role in ADMIN_ROLES


class IsOrgAdminOrOwnerOrReadOnly(IsOrgStaffOrAbove):
    """Allows safe methods for owner/admin/staff; writes require owner or admin."""

    message = "Only organization owners and admins can modify this resource."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.membership.role in ADMIN_ROLES
