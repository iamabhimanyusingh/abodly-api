from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    AcceptInviteView,
    ForgotPasswordView,
    MeView,
    OrganizationDetailView,
    OrganizationMemberViewSet,
    RegisterView,
    ResetPasswordView,
    StaffInviteViewSet,
)

router = DefaultRouter()
router.register(r"members", OrganizationMemberViewSet, basename="org-member")
router.register(r"invites", StaffInviteViewSet, basename="staff-invite")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", TokenObtainPairView.as_view(), name="auth-login"),
    path("refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("organization/", OrganizationDetailView.as_view(), name="auth-organization"),
    path("invites/accept/", AcceptInviteView.as_view(), name="auth-invite-accept"),
    path("forgot-password/", ForgotPasswordView.as_view(), name="auth-forgot-password"),
    path("reset-password/", ResetPasswordView.as_view(), name="auth-reset-password"),
    path("", include(router.urls)),
]
