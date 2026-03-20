# app/models/schemas.py - Pydantic models and data classes

from typing import Optional, List
from dataclasses import dataclass, asdict
from pydantic import BaseModel


@dataclass
class WhatsAppCredentials:
    """WhatsApp account credentials from backend."""
    id: int
    phone_number_id: str
    phone_number: str
    access_token: str
    verify_token: str
    api_version: str
    agent_id: int
    user_id: int
    agent_name: Optional[str] = None
    company_name: Optional[str] = None
    language: Optional[str] = None
    gender: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class QueuedMessage:
    """A message queued for retry."""
    id: str
    phone_number_id: str
    from_number: str
    message_text: str
    created_at: str
    retry_count: int = 0
    last_error: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "QueuedMessage":
        return cls(**data)


class TextMessage(BaseModel):
    """WhatsApp text message."""
    body: str


class MessageData(BaseModel):
    """Incoming message data from webhook."""
    id: str
    from_number: str = ""
    to_number: str = ""
    type: str
    text: Optional[TextMessage] = None
    timestamp: Optional[str] = None


class WebhookMetadata(BaseModel):
    """Webhook metadata."""
    phone_number_id: str
    display_phone_number: Optional[str] = None


class WebhookValue(BaseModel):
    """Webhook change value."""
    messages: Optional[List[dict]] = None
    metadata: Optional[WebhookMetadata] = None


class WebhookChange(BaseModel):
    """Webhook change entry."""
    field: str
    value: WebhookValue


class WebhookEntry(BaseModel):
    """Webhook entry."""
    changes: List[WebhookChange]


class WebhookPayload(BaseModel):
    """Meta WhatsApp webhook payload."""
    entry: List[WebhookEntry]


# Response models
class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    backend: str
    queue_size: int


class WebhookResponse(BaseModel):
    """Webhook response."""
    status: str
    message: Optional[str] = None
    reason: Optional[str] = None


class QueueStatusResponse(BaseModel):
    """Queue status response."""
    size: int
    messages: List[dict]
