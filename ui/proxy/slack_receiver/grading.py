"""Grade ingestion from Slack reactions.

Maps emoji reactions to grades and logs them.
"""

import logging

logger = logging.getLogger(__name__)

# Reaction emoji -> grade mapping
REACTION_GRADES: dict[str, str] = {
    "white_check_mark": "CORRECT",
    "heavy_check_mark": "CORRECT",
    "+1": "CORRECT",
    "x": "WRONG",
    "heavy_multiplication_x": "WRONG",
    "-1": "WRONG",
    "wave": "PARTIAL",
    "thinking_face": "PARTIAL",
}


def is_grade_reaction(reaction: str) -> bool:
    """Check if a reaction emoji is a grading reaction."""
    return reaction in REACTION_GRADES


def reaction_to_grade(reaction: str) -> str | None:
    """Convert a reaction emoji name to a grade string."""
    return REACTION_GRADES.get(reaction)


def process_grade(
    reaction: str,
    grader_user_id: str,
    interaction_id: str,
) -> None:
    """Process a grading reaction.

    Args:
        reaction: The emoji name (e.g., "white_check_mark").
        grader_user_id: The Slack user ID of the grader.
        interaction_id: The interaction ID to update.
    """
    grade = reaction_to_grade(reaction)
    if grade is None:
        return

    # Log the grade (BigQuery integration can be added later)
    logger.info(
        "Graded interaction %s as %s by %s",
        interaction_id,
        grade,
        grader_user_id,
    )
