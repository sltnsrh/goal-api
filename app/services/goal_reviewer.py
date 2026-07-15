import json

from app.core.logging import log_ai_call
from app.core.openai_client import client, model
from app.schemas import GoalReviewResult

REVIEW_SYSTEM_PROMPT = (
    "You are a practical execution coach reviewing weekly progress toward a goal. "
    "Use only the supplied context. Be concise, specific, and realistic. "
    "Do not add motivational language or invent achievements. Return structured output only."
)


def generate_review(context: dict[str, object]) -> GoalReviewResult:
    """Generate a structured weekly progress review using OpenAI.

    Args:
        context: Goal, plan, task completion, and previous review context.

    Returns:
        Structured weekly review result from OpenAI.

    Raises:
        ValueError: If OpenAI response parsing fails.
    """
    with log_ai_call(operation="review", model=model):
        response = client.responses.parse(
            model=model,
            input=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        "Review the following weekly progress context and recommend a focused next week.\n\n"
                        f"{json.dumps(context, ensure_ascii=False)}"
                    ),
                },
            ],
            text_format=GoalReviewResult,
        )

        if response.output_parsed is None:
            raise ValueError("Failed to parse goal review response")
        return response.output_parsed
