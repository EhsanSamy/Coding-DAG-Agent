import os

from langchain.chat_models import init_chat_model


def get_model(tier: str):
    """tier is 'fast' or 'strong'. Set e.g. STRONG_MODEL=provider:model-name."""
    name = os.environ[f"{tier.upper()}_MODEL"]
    return init_chat_model(name)
