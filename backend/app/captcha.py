from __future__ import annotations

import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import settings

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


class CaptchaRejected(ValueError):
    pass


class CaptchaUnavailable(RuntimeError):
    pass


def _siteverify(token: str, remote_ip: str | None) -> dict:
    fields = {
        "secret": settings.turnstile_secret_key,
        "response": token,
        "idempotency_key": str(uuid.uuid4()),
    }
    if remote_ip:
        fields["remoteip"] = remote_ip
    request = Request(
        SITEVERIFY_URL,
        data=urlencode(fields).encode(),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=settings.turnstile_timeout_seconds) as response:
            payload = json.loads(response.read(32 * 1024))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CaptchaUnavailable("CAPTCHA verification is unavailable") from exc
    if not isinstance(payload, dict):
        raise CaptchaUnavailable("CAPTCHA verification returned an invalid response")
    return payload


def verify_captcha(token: str, remote_ip: str | None, expected_action: str) -> None:
    if not token or len(token) > 2048:
        raise CaptchaRejected("Complete the security check")
    payload = _siteverify(token, remote_ip)
    if payload.get("success") is not True:
        raise CaptchaRejected("The security check expired or was rejected, try again")
    expected_hostname = settings.turnstile_expected_hostname
    if expected_hostname and payload.get("hostname") != expected_hostname:
        raise CaptchaRejected("The security check was issued for another website")
    action = payload.get("action")
    using_test_key = settings.turnstile_secret_key.startswith(
        ("1x000000", "2x000000", "3x000000")
    )
    if not using_test_key and action != expected_action:
        raise CaptchaRejected("The security check was issued for another action")
