# app/services/backend.py - Backend API client

import logging
from typing import Optional

import httpx

from app.config import settings
from app.core.cache import credentials_cache
from app.models.schemas import WhatsAppCredentials

logger = logging.getLogger(__name__)


class BackendClient:
    """Client for communicating with the NestJS backend."""

    def __init__(self, base_url: str = None):
        self.base_url = (base_url or settings.BACKEND_URL).rstrip("/")
        self.timeout = 10.0

    async def get_whatsapp_credentials(
        self, phone_number_id: str
    ) -> Optional[WhatsAppCredentials]:
        """
        Get WhatsApp credentials by phone_number_id.
        Uses cache to reduce backend traffic.
        """
        # Check cache first
        cache_key = f"whatsapp:{phone_number_id}"
        cached = credentials_cache.get(cache_key)
        if cached:
            logger.debug(f"Cache hit for {phone_number_id}")
            return cached

        # Fetch from backend
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/whatsapps/by-phone-number-id/{phone_number_id}"
                )

                if response.status_code == 404:
                    logger.warning(f"WhatsApp account not found: {phone_number_id}")
                    return None

                response.raise_for_status()
                data = response.json()

                # Extract agent data
                agent_data = data.get("agent", {})

                credentials = WhatsAppCredentials(
                    id=data.get("id"),
                    phone_number_id=data.get("phone_number_id"),
                    phone_number=data.get("phone_number"),
                    access_token=data.get("access_token"),
                    verify_token=data.get("verify_token"),
                    api_version=data.get("api_version", settings.WHATSAPP_API_VERSION),
                    agent_id=data.get("agentId") or agent_data.get("id"),
                    user_id=data.get("userId") or agent_data.get("userId"),
                    agent_name=agent_data.get("name"),
                    company_name=agent_data.get("company_name"),
                    language=agent_data.get("default_language_code"),
                    gender=agent_data.get("gender"),
                )

                # Cache the credentials
                credentials_cache.set(cache_key, credentials)
                logger.info(f"Fetched and cached credentials for {phone_number_id}")
                return credentials

        except httpx.TimeoutException:
            logger.error(f"Timeout fetching credentials for {phone_number_id}")
            return None
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error fetching credentials: {e.response.status_code}")
            return None
        except Exception as e:
            logger.error(f"Error fetching credentials: {e}")
            return None

    async def save_conversation_messages(
        self,
        agent_id: int,
        from_number: str,
        to_number: str,
        user_message: str,
        assistant_message: str,
    ) -> bool:
        """
        Save conversation messages to the backend.
        Creates conversation if it doesn't exist.
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/conversations",
                    json={
                        "agentId": agent_id,
                        "from": from_number,
                        "to": to_number,
                        "messages": [
                            {"content": user_message, "role": "user"},
                            {"content": assistant_message, "role": "assistant"},
                        ],
                    },
                )
                response.raise_for_status()
                logger.info(f"Saved conversation for agent {agent_id}")
                return True

        except Exception as e:
            logger.error(f"Error saving conversation: {e}")
            return False

    async def health_check(self) -> bool:
        """Check if backend is healthy."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/health")
                return response.status_code == 200
        except Exception:
            return False


# Global client instance
backend_client = BackendClient()
