import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

SPECIAL_CHAR_PATTERN = re.compile(r"""[!@#$%^&*(),.?":{}|<>_\-+=\[\]\\/~`]""")


class PasswordComplexityValidator:
    """Enforces uppercase, lowercase, digit, special character, and min length 8."""

    def validate(self, password, user=None):
        errors = []
        if len(password) < 8:
            errors.append(_("Password must be at least 8 characters long."))
        if not re.search(r"[A-Z]", password):
            errors.append(_("Password must contain at least 1 uppercase letter."))
        if not re.search(r"[a-z]", password):
            errors.append(_("Password must contain at least 1 lowercase letter."))
        if not re.search(r"\d", password):
            errors.append(_("Password must contain at least 1 digit."))
        if not SPECIAL_CHAR_PATTERN.search(password):
            errors.append(_("Password must contain at least 1 special character."))
        if errors:
            raise ValidationError(errors, code="password_complexity")

    def get_help_text(self):
        return _(
            "Your password must be at least 8 characters long and include an "
            "uppercase letter, a lowercase letter, a digit, and a special character."
        )
