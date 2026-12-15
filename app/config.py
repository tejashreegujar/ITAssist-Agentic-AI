import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    APP_NAME = "ITAssist - AI IT Support Assistant"

    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

    MODEL_NAME = os.getenv(
        "MODEL_NAME",
        "gpt-4.1-mini"
    )

    DATABASE_PATH = os.getenv(
        "DATABASE_PATH",
        "data/tickets.db"
    )

settings = Settings()

def get_approval_expiration_minutes() -> int:
    """
    Resolve and validate the approval expiration duration.

    Default: 30 minutes.
    Supported range: 1 to 1440 minutes.
    """

    raw_value = os.getenv(
        "ITASSIST_APPROVAL_EXPIRATION_MINUTES",
        "30"
    )

    try:
        minutes = int(raw_value)

    except (ValueError, TypeError):
        raise ValueError(
            "ITASSIST_APPROVAL_EXPIRATION_MINUTES "
            "must be an integer."
        ) from None

    if not 1 <= minutes <= 1440:
        raise ValueError(
            "ITASSIST_APPROVAL_EXPIRATION_MINUTES "
            "must be between 1 and 1440."
        )

    return minutes