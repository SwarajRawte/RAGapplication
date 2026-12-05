from __future__ import annotations

from dataclasses import dataclass
import os
from urllib.parse import urlparse


class ConfigurationError(ValueError):
    """Raised when ServiceNow connection settings are incomplete or unsafe."""


def _optional(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _boolean(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    if value.strip().lower() in {"1", "true", "yes", "on"}:
        return True
    if value.strip().lower() in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"{name} must be true or false")


@dataclass(frozen=True)
class ServiceNowSettings:
    instance_url: str
    auth_mode: str = "basic"
    username: str | None = None
    password: str | None = None
    token: str | None = None
    cookie: str | None = None
    xsrf_token: str | None = None
    verify_ssl: bool = True
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> "ServiceNowSettings":
        instance = os.getenv("SN_INSTANCE", "").strip().rstrip("/")
        mode = os.getenv("SN_AUTH_MODE", "basic").strip().lower()
        settings = cls(
            instance_url=instance,
            auth_mode=mode,
            username=_optional("SN_USERNAME"),
            password=_optional("SN_PASSWORD"),
            token=_optional("SN_TOKEN"),
            cookie=_optional("SN_COOKIE"),
            xsrf_token=_optional("SN_XSRF_TOKEN"),
            verify_ssl=_boolean("SN_VERIFY_SSL", True),
            timeout_seconds=float(os.getenv("SN_TIMEOUT_SECONDS", "30")),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        parsed = urlparse(self.instance_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
            raise ConfigurationError("SN_INSTANCE must be an instance origin such as https://example.service-now.com")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ConfigurationError("SN_INSTANCE must not contain credentials, a query, or a fragment")
        if self.auth_mode not in {"basic", "bearer", "cookie"}:
            raise ConfigurationError("SN_AUTH_MODE must be basic, bearer, or cookie")
        required = {
            "basic": (("SN_USERNAME", self.username), ("SN_PASSWORD", self.password)),
            "bearer": (("SN_TOKEN", self.token),),
            "cookie": (("SN_COOKIE", self.cookie),),
        }[self.auth_mode]
        missing = [name for name, value in required if not value]
        if missing:
            raise ConfigurationError(f"Missing required setting(s) for {self.auth_mode} auth: {', '.join(missing)}")
        for value in (self.token, self.cookie, self.xsrf_token):
            if value and ("\r" in value or "\n" in value):
                raise ConfigurationError("Authentication values must not contain line breaks")
        if self.timeout_seconds <= 0 or self.timeout_seconds > 300:
            raise ConfigurationError("SN_TIMEOUT_SECONDS must be between 0 and 300")

    def require_write_auth(self) -> None:
        if self.auth_mode == "cookie" and not self.xsrf_token:
            raise ConfigurationError("SN_XSRF_TOKEN is required for PATCH/POST when SN_AUTH_MODE=cookie")
