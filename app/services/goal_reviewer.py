import json
import os

from dotenv import load_dotenv
from openai import OpenAI

from app.schemas import GoalReviewResult

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    timeout=20.0,
)
MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5-mini")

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
    response = client.responses.parse(
        model=MODEL,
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
