import re

from django.core.exceptions import ValidationError


class MixedCharactersValidator:
    """Require an upper-case letter, a lower-case letter and a digit.

    The rules of the original worker form, moved to AUTH_PASSWORD_VALIDATORS
    so they apply everywhere a password is set (admin, password change, API).
    """

    RULES = (
        (r"[A-Z]", "Password must contain at least one uppercase letter."),
        (r"[a-z]", "Password must contain at least one lowercase letter."),
        (r"\d", "Password must contain at least one digit."),
    )

    def validate(self, password, user=None):
        errors = [
            ValidationError(message, code="password_mixed_characters")
            for pattern, message in self.RULES
            if not re.search(pattern, password)
        ]
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return "Your password must contain an uppercase letter, a lowercase letter and a digit."
