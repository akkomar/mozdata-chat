"""Slack event handlers for app_mention and reaction_added events."""

import logging
import re
import uuid

from slack_receiver.grading import is_grade_reaction, process_grade
from slack_receiver import slack_client

logger = logging.getLogger(__name__)

# Regex to strip bot @mention from message text
BOT_MENTION_PATTERN = re.compile(r"<@\w+>\s*")
THINKING_EMOJI = "hourglass_flowing_sand"

_bot_user_id: str | None = None


def _get_bot_user_id() -> str:
    """Get and cache the bot's Slack user ID."""
    global _bot_user_id
    if _bot_user_id is None:
        _bot_user_id = slack_client.get_bot_user_id()
    return _bot_user_id


async def handle_app_mention(event: dict, get_agent, get_or_create_session) -> None:
    """Process an @mention event.

    1. Extract the question (strip bot @mention)
    2. Add thinking indicator (emoji)
    3. Query Agent Engine for an answer
    4. Post threaded reply with the answer
    5. Remove thinking indicator

    Args:
        event: The Slack event payload.
        get_agent: Callable that returns the Agent Engine instance.
        get_or_create_session: Async callable(thread_id, user_id) -> session_id.
    """
    channel = event.get("channel", "")
    thread_ts = event.get("thread_ts") or event.get("ts", "")
    user_ts = event.get("ts", "")
    user_id = event.get("user", "")
    raw_text = event.get("text", "")

    # Strip the bot @mention to get the actual question
    question = BOT_MENTION_PATTERN.sub("", raw_text).strip()
    if not question:
        slack_client.post_threaded_reply(
            channel,
            thread_ts,
            "I didn't catch a question. Try @mentioning me with your question.",
        )
        return

    # Add thinking indicator
    slack_client.add_reaction(channel, user_ts, THINKING_EMOJI)

    # If this is a reply inside a thread, fetch prior messages for context
    is_thread_reply = (
        event.get("thread_ts") is not None
        and event.get("thread_ts") != event.get("ts")
    )
    if is_thread_reply:
        thread_messages = slack_client.fetch_thread_messages(channel, thread_ts)
        context_parts = []
        for msg in thread_messages:
            if msg["text"] and msg["user"]:
                if msg["text"] == raw_text:
                    continue
                clean = BOT_MENTION_PATTERN.sub("", msg["text"]).strip()
                clean = re.sub(
                    r"\n*<!-- interaction_id:[a-f0-9-]+ -->", "", clean
                )
                if clean:
                    role = (
                        "assistant"
                        if msg["user"] == _get_bot_user_id()
                        else "user"
                    )
                    context_parts.append(f"[{role}]: {clean}")
        if context_parts:
            context = "\n".join(context_parts)
            question = (
                f"Previous conversation:\n{context}\n\nNew question: {question}"
            )

    # Generate interaction ID for tracking
    interaction_id = str(uuid.uuid4())

    # Use a Slack-specific thread ID for Agent Engine session mapping
    slack_thread_id = f"slack-{channel}-{thread_ts}"

    try:
        # Get or create an Agent Engine session for this Slack thread
        session_id = await get_or_create_session(slack_thread_id, f"slack:{user_id}")

        # Query Agent Engine and collect the full text response
        answer = await _query_agent_engine(get_agent(), question, f"slack:{user_id}", session_id)

        # Embed interaction ID in the reply for grade tracking
        reply_text = answer
        if not reply_text.endswith("\n"):
            reply_text += "\n"
        reply_text += f"\n<!-- interaction_id:{interaction_id} -->"

        # Post the answer as a threaded reply
        slack_client.post_threaded_reply(channel, thread_ts, reply_text)

        logger.info("Answered question in thread %s", thread_ts)

    except Exception:
        logger.exception("Error processing question: %s", question)
        slack_client.post_threaded_reply(
            channel,
            thread_ts,
            "Sorry, I ran into an error processing your question. "
            "Please try again or ask in #data-help.",
        )
    finally:
        # Remove thinking indicator
        slack_client.remove_reaction(channel, user_ts, THINKING_EMOJI)


async def _query_agent_engine(agent, message: str, user_id: str, session_id: str) -> str:
    """Query Agent Engine and return the full text response."""
    final_answer = ""

    async for event in agent.async_stream_query(
        message=message,
        user_id=user_id,
        session_id=session_id,
    ):
        # Extract text parts from events
        parts = []
        if isinstance(event, dict):
            content = event.get("content")
            if content and isinstance(content, dict):
                parts = content.get("parts", [])
        else:
            if hasattr(event, "content") and event.content:
                parts = getattr(event.content, "parts", []) or []

        for part in parts:
            text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if text:
                final_answer = text

    return final_answer or "I wasn't able to generate a response. Please try again."


async def handle_reaction_added(event: dict) -> None:
    """Process a reaction_added event for grading.

    When someone reacts to a bot reply with a grading emoji,
    look up the interaction_id and log the grade.
    """
    reaction = event.get("reaction", "")
    if not is_grade_reaction(reaction):
        return

    grader_id = event.get("user", "")
    item = event.get("item", {})
    channel = item.get("channel", "")
    message_ts = item.get("ts", "")

    if not channel or not message_ts:
        return

    # Fetch the message to extract the interaction_id
    try:
        client = slack_client.get_client()
        result = client.conversations_replies(
            channel=channel,
            ts=message_ts,
            limit=1,
            inclusive=True,
        )
        messages = result.get("messages", [])
        if not messages:
            return

        text = messages[0].get("text", "")

        # Extract interaction_id from the hidden metadata comment
        match = re.search(r"<!-- interaction_id:([a-f0-9-]+) -->", text)
        if not match:
            logger.debug("No interaction_id found in reacted message")
            return

        interaction_id = match.group(1)
        process_grade(reaction, grader_id, interaction_id)

    except Exception:
        logger.exception("Error processing reaction for grading")
