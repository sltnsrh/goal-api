from openai import OpenAI

from app.core.config import settings

api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
client = OpenAI(api_key=api_key, timeout=settings.openai_timeout_seconds)
model = settings.openai_model
