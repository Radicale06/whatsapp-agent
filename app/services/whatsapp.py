# app/services/whatsapp.py - Meta WhatsApp Graph API client

import logging
from typing import Optional, List

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class WhatsAppClient:
    """Client for Meta WhatsApp Cloud API."""

    def __init__(self, api_version: str = None):
        self.api_version = api_version or settings.WHATSAPP_API_VERSION
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
        self.timeout = 10.0

    async def send_text_message(
        self,
        phone_number_id: str,
        access_token: str,
        to_number: str,
        message_text: str,
    ) -> Optional[dict]:
        """
        Send a text message via WhatsApp.

        Args:
            phone_number_id: The WhatsApp business phone number ID
            access_token: The access token for this account
            to_number: Recipient phone number (without whatsapp: prefix)
            message_text: The message to send

        Returns:
            Response dict from Meta API or None on failure
        """
        url = f"{self.base_url}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to_number,
            "type": "text",
            "text": {"body": message_text},
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)

                if response.status_code != 200:
                    logger.error(
                        f"Failed to send message: {response.status_code} - {response.text}"
                    )
                    return None

                result = response.json()
                logger.info(f"Message sent to {to_number}")
                return result

        except httpx.TimeoutException:
            logger.error(f"Timeout sending message to {to_number}")
            return None
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            return None

    async def send_template_message(
        self,
        phone_number_id: str,
        access_token: str,
        to_number: str,
        template_name: str,
        language_code: str = "en",
        components: List[dict] = None,
    ) -> Optional[dict]:
        """
        Send a template message via WhatsApp.
        Useful for sending messages outside the 24-hour window.
        """
        url = f"{self.base_url}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to_number,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code},
            },
        }

        if components:
            payload["template"]["components"] = components

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)

                if response.status_code != 200:
                    logger.error(
                        f"Failed to send template: {response.status_code} - {response.text}"
                    )
                    return None

                result = response.json()
                logger.info(f"Template message sent to {to_number}")
                return result

        except Exception as e:
            logger.error(f"Error sending template message: {e}")
            return None

    async def mark_as_read(
        self,
        phone_number_id: str,
        access_token: str,
        message_id: str,
    ) -> bool:
        """Mark a message as read."""
        url = f"{self.base_url}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                return response.status_code == 200
        except Exception as e:
            logger.error(f"Error marking message as read: {e}")
            return False


# Global client instance
whatsapp_client = WhatsAppClient()
