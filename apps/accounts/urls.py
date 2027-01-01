from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcceptInviteView,
    ForgotPasswordView,
    LoginView,
    LogoutView,
    MeView,
    OrganizationDetailView,
    OrganizationMemberViewSet,
    RefreshView,
    RegisterView,
    ResetPasswordView,
    StaffInviteViewSet,
)

router = DefaultRouter()
router.register(r"members", OrganizationMemberViewSet, basename="org-member")
router.register(r"invites", StaffInviteViewSet, basename="staff-invite")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("organization/", OrganizationDetailView.as_view(), name="auth-organization"),
    path("invites/accept/", AcceptInviteView.as_view(), name="auth-invite-accept"),
    path("forgot-password/", ForgotPasswordView.as_view(), name="auth-forgot-password"),
    path("reset-password/", ResetPasswordView.as_view(), name="auth-reset-password"),
    path("", include(router.urls)),
]
