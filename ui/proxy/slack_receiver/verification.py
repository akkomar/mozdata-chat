"""Slack request signature verification using HMAC-SHA256."""

import hashlib
import hmac
import time


def verify_slack_signature(
    signing_secret: str,
    timestamp: str,
    body: bytes,
    signature: str,
) -> bool:
    """Verify a Slack request signature.

    Args:
        signing_secret: The Slack app's signing secret.
        timestamp: The X-Slack-Request-Timestamp header value.
        body: The raw request body bytes.
        signature: The X-Slack-Signature header value.

    Returns:
        True if the signature is valid and the timestamp is recent.
    """
    # Reject requests older than 5 minutes (replay attack protection)
    try:
        ts = int(timestamp)
    except (ValueError, TypeError):
        return False

    if abs(time.time() - ts) > 300:
        return False

    # Compute expected signature
    sig_basestring = f"v0:{timestamp}:{body.decode('utf-8')}"
    expected = (
        "v0="
        + hmac.new(
            signing_secret.encode("utf-8"),
            sig_basestring.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    )

    return hmac.compare_digest(expected, signature)
