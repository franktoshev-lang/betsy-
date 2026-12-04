"""Settings from .env, and the chat model the agent uses."""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

MODEL_NAME = os.getenv("BETSY_MODEL", "gemma-4-12b")
SPENDING_LIMIT = float(os.getenv("SPENDING_LIMIT", "1000"))


def get_chat_model():
    # ChatOpenAI reads OPENAI_BASE_URL and OPENAI_API_KEY from .env,
    # so the same code works with the local Gemma server or an API model.
    return ChatOpenAI(model=MODEL_NAME)
