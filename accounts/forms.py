"""Authentication forms; labels and messages come from locales/*.json."""

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from core.forms import I18nFormMixin
from core.i18n import t, t_lazy

PASSWORD_ERROR_KEYS = {
    "password_too_short": "auth.password_change.too_short",
    "password_too_similar": "auth.password_change.too_similar",
    "password_too_common": "auth.password_change.too_common",
    "password_entirely_numeric": "auth.password_change.entirely_numeric",
}


class LoginForm(I18nFormMixin, AuthenticationForm):
    mono_fields = ("username",)

    error_messages = {
        "invalid_login": t_lazy("auth.login.invalid_credentials"),
        "inactive": t_lazy("auth.login.inactive_account"),
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = t_lazy("auth.login.identifier_label")
        self.fields["username"].help_text = t_lazy("auth.login.identifier_help")
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "spellcheck": "false", "autocapitalize": "none"}
        )
        self.fields["password"].label = t_lazy("auth.login.password_label")


class PasswordChangeForm(I18nFormMixin, forms.Form):
    current_password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    new_password1 = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    new_password2 = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["current_password"].label = t_lazy(
            "auth.password_change.current_password_label"
        )
        self.fields["new_password1"].label = t_lazy("auth.password_change.new_password_label")
        self.fields["new_password1"].help_text = t_lazy("auth.password_change.new_password_help")
        self.fields["new_password2"].label = t_lazy("auth.password_change.confirm_password_label")

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user.check_password(value):
            raise ValidationError(t("auth.password_change.wrong_current_password"), code="wrong")
        return value

    def clean(self):
        cleaned = super().clean()
        new1 = cleaned.get("new_password1")
        new2 = cleaned.get("new_password2")
        if not new1 or not new2:
            return cleaned
        if new1 != new2:
            self.add_error("new_password2", t("auth.password_change.mismatch"))
            return cleaned
        if self.user.check_password(new1):
            self.add_error("new_password1", t("auth.password_change.same_as_current"))
            return cleaned
        try:
            password_validation.validate_password(new1, self.user)
        except ValidationError as exc:
            for error in exc.error_list:
                key = PASSWORD_ERROR_KEYS.get(error.code, "auth.password_change.invalid_password")
                params = error.params or {}
                self.add_error("new_password1", t(key, **params))
        return cleaned

    def save(self):
        self.user.set_password(self.cleaned_data["new_password1"])
        self.user.must_change_password = False
        self.user.save(update_fields=["password", "must_change_password", "updated_at"])
        return self.user
