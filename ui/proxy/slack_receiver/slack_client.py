"""Wrapper around slack_sdk WebClient for common bot operations."""

import logging
import os

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

logger = logging.getLogger(__name__)

_client: WebClient | None = None


def get_client() -> WebClient:
    """Get or create the Slack WebClient singleton."""
    global _client
    if _client is None:
        _client = WebClient(token=os.environ.get("SLACK_BOT_TOKEN", ""))
    return _client


def post_threaded_reply(channel: str, thread_ts: str, text: str) -> str | None:
    """Post a reply in a thread. Returns the message timestamp or None on error."""
    try:
        result = get_client().chat_postMessage(
            channel=channel,
            thread_ts=thread_ts,
            text=text,
        )
        return result.get("ts")
    except SlackApiError as e:
        logger.error("Failed to post reply: %s", e.response["error"])
        return None


def add_reaction(channel: str, timestamp: str, emoji: str) -> None:
    """Add a reaction emoji to a message."""
    try:
        get_client().reactions_add(
            channel=channel,
            timestamp=timestamp,
            name=emoji,
        )
    except SlackApiError as e:
        # "already_reacted" is fine
        if e.response["error"] != "already_reacted":
            logger.error("Failed to add reaction: %s", e.response["error"])


def remove_reaction(channel: str, timestamp: str, emoji: str) -> None:
    """Remove a reaction emoji from a message."""
    try:
        get_client().reactions_remove(
            channel=channel,
            timestamp=timestamp,
            name=emoji,
        )
    except SlackApiError as e:
        if e.response["error"] != "no_reaction":
            logger.error("Failed to remove reaction: %s", e.response["error"])


def fetch_thread_messages(channel: str, thread_ts: str) -> list[dict]:
    """Fetch all messages in a thread. Returns list of {user, text} dicts."""
    try:
        result = get_client().conversations_replies(
            channel=channel,
            ts=thread_ts,
            limit=50,
        )
        return [
            {"user": m.get("user", ""), "text": m.get("text", "")}
            for m in result.get("messages", [])
        ]
    except SlackApiError as e:
        logger.error("Failed to fetch thread: %s", e.response["error"])
        return []


def get_bot_user_id() -> str:
    """Get the bot's own Slack user ID (for stripping @mentions)."""
    try:
        result = get_client().auth_test()
        return result.get("user_id", "")
    except SlackApiError as e:
        logger.error("Failed to get bot user ID: %s", e.response["error"])
        return ""
