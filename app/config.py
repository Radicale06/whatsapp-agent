# app/config.py - Application settings

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    """Application settings loaded from environment variables."""

    # Backend API
    BACKEND_URL: str = os.getenv("BACKEND_URL", "http://localhost:6001")

    # RAG Service
    RAG_QA_API_URL: str = os.getenv("RAG_QA_API_URL", "http://localhost:8000")

    # OpenAI
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # Meta WhatsApp API
    WHATSAPP_API_VERSION: str = os.getenv("WHATSAPP_API_VERSION", "v22.0")
    WHATSAPP_API_BASE_URL: str = f"https://graph.facebook.com/{WHATSAPP_API_VERSION}"

    # Cache settings
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))  # 5 minutes

    # Queue settings
    QUEUE_FILE_PATH: str = os.getenv(
        "QUEUE_FILE_PATH",
        str(BASE_DIR / "data" / "message_queue.json")
    )
    QUEUE_RETRY_INTERVAL: int = int(os.getenv("QUEUE_RETRY_INTERVAL", "30"))  # seconds

    # Server settings
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
