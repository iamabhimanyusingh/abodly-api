from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Organization, OrganizationMember, PasswordResetToken, StaffInvite, User


def _generate_unique_slug(name):
    base_slug = slugify(name) or "org"
    slug = base_slug
    counter = 1
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{counter}"
        counter += 1
    return slug


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "currency",
            "timezone",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_at", "updated_at"]


class OrganizationMemberSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)

    class Meta:
        model = OrganizationMember
        fields = [
            "id",
            "organization",
            "role",
            "is_active",
            "joined_at",
        ]
        read_only_fields = ["id", "joined_at"]


class UserSerializer(serializers.ModelSerializer):
    memberships = OrganizationMemberSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "is_active",
            "created_at",
            "updated_at",
            "memberships",
        ]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]


class GenericTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Prevents account enumeration by returning a generic auth failure message."""

    default_error_messages = {
        "no_active_account": "Invalid email or password.",
    }

    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except AuthenticationFailed:
            raise AuthenticationFailed(
                "Invalid email or password.",
                code="no_active_account",
            )


def _validate_strong_password(password):
    try:
        validate_password(password)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    full_name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    organization_name = serializers.CharField(max_length=255)
    role = serializers.ChoiceField(
        choices=(OrganizationMember.Role.OWNER, OrganizationMember.Role.TENANT),
        default=OrganizationMember.Role.OWNER,
    )

    def validate_password(self, value):
        _validate_strong_password(value)
        return value

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    @transaction.atomic
    def create(self, validated_data):
        organization_name = validated_data.pop("organization_name")
        password = validated_data.pop("password")
        role = validated_data.pop("role", OrganizationMember.Role.OWNER)

        user = User.objects.create_user(
            email=validated_data["email"],
            full_name=validated_data["full_name"],
            phone=validated_data.get("phone", ""),
            password=password,
        )

        organization = Organization.objects.create(
            name=organization_name,
            slug=_generate_unique_slug(organization_name),
        )

        OrganizationMember.objects.create(
            organization=organization,
            user=user,
            role=role,
        )

        if role == OrganizationMember.Role.TENANT:
            from apps.leases.models import Tenant

            Tenant.objects.create(
                organization=organization,
                user=user,
                full_name=user.full_name,
                email=user.email,
                phone=user.phone,
            )

        refresh = RefreshToken.for_user(user)
        return {
            "user": UserSerializer(user).data,
            "organization": OrganizationSerializer(organization).data,
            "tokens": {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
        }


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["full_name", "phone"]


class OrganizationMemberDetailSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)
    user_phone = serializers.CharField(source="user.phone", read_only=True)

    class Meta:
        model = OrganizationMember
        fields = [
            "id",
            "user",
            "user_email",
            "user_full_name",
            "user_phone",
            "role",
            "is_active",
            "joined_at",
        ]
        read_only_fields = ["id", "user", "user_email", "user_full_name", "user_phone", "joined_at"]


class StaffInviteSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    invited_by_name = serializers.CharField(source="invited_by.full_name", read_only=True, default=None)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = StaffInvite
        fields = [
            "id",
            "organization",
            "organization_name",
            "email",
            "role",
            "token",
            "invited_by",
            "invited_by_name",
            "status",
            "expires_at",
            "is_expired",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "organization_name",
            "token",
            "invited_by",
            "invited_by_name",
            "status",
            "expires_at",
            "is_expired",
            "created_at",
        ]

    def get_is_expired(self, obj):
        return obj.is_expired()

    def validate_email(self, value):
        return value.strip().lower()

    def create(self, validated_data):
        validated_data.setdefault("expires_at", timezone.now() + timedelta(days=7))
        return super().create(validated_data)


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.UUIDField()
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, min_length=8, required=False)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")

    def validate_password(self, value):
        if value:
            _validate_strong_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        invite = StaffInvite.objects.select_related("organization").filter(
            token=validated_data["token"]
        ).first()
        if not invite:
            raise serializers.ValidationError({"token": "Invitation not found."})
        if invite.status != StaffInvite.Status.PENDING or invite.is_expired():
            if invite.status == StaffInvite.Status.PENDING and invite.is_expired():
                invite.status = StaffInvite.Status.EXPIRED
                invite.save(update_fields=["status"])
            raise serializers.ValidationError({"token": "This invitation is no longer valid or has expired."})

        user = User.objects.filter(email=invite.email.lower()).first()
        if not user:
            password = validated_data.get("password")
            full_name = (validated_data.get("full_name") or "").strip()
            if not password or not full_name:
                raise serializers.ValidationError(
                    {"detail": "Full name and password are required for new accounts."}
                )
            user = User.objects.create_user(
                email=invite.email,
                full_name=full_name,
                phone=validated_data.get("phone", ""),
                password=password,
            )

        OrganizationMember.objects.update_or_create(
            organization=invite.organization,
            user=user,
            defaults={"role": invite.role, "is_active": True},
        )
        if invite.role == OrganizationMember.Role.TENANT:
            from apps.leases.models import Tenant

            Tenant.objects.update_or_create(
                organization=invite.organization,
                email=user.email.lower(),
                defaults={
                    "user": user,
                    "full_name": user.full_name,
                    "phone": user.phone,
                },
            )
        invite.status = StaffInvite.Status.ACCEPTED
        invite.save(update_fields=["status"])

        refresh = RefreshToken.for_user(user)
        return {
            "user": UserSerializer(user).data,
            "organization": OrganizationSerializer(invite.organization).data,
            "tokens": {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
        }


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def create(self, validated_data):
        email = validated_data["email"].strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()
        if not user:
            return None
        return PasswordResetToken.objects.create(
            user=user,
            expires_at=timezone.now() + timedelta(hours=1),
        )


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.UUIDField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value):
        _validate_strong_password(value)
        return value

    @transaction.atomic
    def save(self, **kwargs):
        reset_token = PasswordResetToken.objects.select_related("user").filter(
            token=self.validated_data["token"]
        ).first()
        if not reset_token or reset_token.is_expired():
            raise serializers.ValidationError({"token": "Reset link is invalid or has expired."})

        user = reset_token.user
        user.set_password(self.validated_data["password"])
        user.save(update_fields=["password", "updated_at"])

        reset_token.used_at = timezone.now()
        reset_token.save(update_fields=["used_at"])
        return user
