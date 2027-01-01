from django.conf import settings
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.common.permissions import IsOrgAdminOrOwner, IsOrgMember
from apps.common.viewsets import OrgScopedViewSet

from .models import OrganizationMember, StaffInvite
from .serializers import (
    AcceptInviteSerializer,
    ForgotPasswordSerializer,
    GenericTokenObtainPairSerializer,
    OrganizationMemberDetailSerializer,
    OrganizationSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    StaffInviteSerializer,
    UserSerializer,
    UserUpdateSerializer,
)


class LoginView(TokenObtainPairView):
    serializer_class = GenericTokenObtainPairSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_login"


class RefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_refresh"


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "Refresh token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.save()
        return Response(data, status=status.HTTP_201_CREATED)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)

    def patch(self, request):
        serializer = UserUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)

    def delete(self, request):
        password = request.data.get("password")
        if not password or not request.user.check_password(password):
            return Response(
                {"detail": "Please provide your current password to delete your account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationDetailView(APIView):
    permission_classes = [IsOrgMember]

    def get(self, request):
        if request.organization_role == OrganizationMember.Role.TENANT:
            return Response(
                {
                    "id": str(request.organization.id),
                    "name": request.organization.name,
                    "currency": request.organization.currency,
                }
            )
        return Response(OrganizationSerializer(request.organization).data)

    def patch(self, request):
        if request.membership.role not in (
            OrganizationMember.Role.OWNER,
            OrganizationMember.Role.ADMIN,
        ):
            return Response(
                {"detail": "Only owners and admins can update organization settings."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = OrganizationSerializer(
            request.organization,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class OrganizationMemberViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrgAdminOrOwner]
    serializer_class = OrganizationMemberDetailSerializer
    queryset = OrganizationMember.objects.select_related("user")
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset().filter(organization_id=self.request.organization_id)
        include_tenants = self.request.query_params.get("include_tenants") == "true"
        role_filter = self.request.query_params.get("role")
        if role_filter:
            return queryset.filter(role=role_filter)
        if not include_tenants:
            queryset = queryset.exclude(role=OrganizationMember.Role.TENANT)
        return queryset


class StaffInviteViewSet(OrgScopedViewSet):
    permission_classes = [IsOrgAdminOrOwner]
    queryset = StaffInvite.objects.select_related("organization", "invited_by")
    serializer_class = StaffInviteSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(
            organization_id=self.request.organization_id,
            invited_by=self.request.user,
        )

    @action(detail=True, methods=["post"], url_path="revoke")
    def revoke(self, request, pk=None):
        invite = self.get_object()
        if invite.status == StaffInvite.Status.ACCEPTED:
            return Response(
                {"detail": "Cannot revoke an already accepted invitation."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invite.status = StaffInvite.Status.REVOKED
        invite.save(update_fields=["status"])
        return Response(StaffInviteSerializer(invite).data)


class AcceptInviteView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        token = request.query_params.get("token")
        if not token:
            return Response({"detail": "Token is required."}, status=status.HTTP_400_BAD_REQUEST)
        invite = StaffInvite.objects.select_related("organization", "invited_by").filter(
            token=token
        ).first()
        if not invite:
            return Response({"detail": "Invitation not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(StaffInviteSerializer(invite).data)

    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.save()
        return Response(data, status=status.HTTP_200_OK)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token_obj = serializer.save()

        payload = {
            "detail": "If an account exists for that email, a password reset link has been sent."
        }
        if token_obj and (settings.DEBUG or not settings.BREVO_API_KEY):
            payload["dev_token"] = str(token_obj.token)
        return Response(payload, status=status.HTTP_200_OK)


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Password has been reset successfully."}, status=status.HTTP_200_OK)
