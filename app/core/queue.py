# app/core/queue.py - Message queue with file backup

import json
import threading
import logging
from typing import List
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.models.schemas import QueuedMessage

logger = logging.getLogger(__name__)


class MessageQueue:
    """Thread-safe message queue with file backup."""

    def __init__(self, file_path: str = None):
        self._queue: List[QueuedMessage] = []
        self._lock = threading.RLock()
        self._file_path = Path(file_path or settings.QUEUE_FILE_PATH)
        self._ensure_directory()
        self._load_from_file()

    def _ensure_directory(self) -> None:
        """Ensure the queue file directory exists."""
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_from_file(self) -> None:
        """Load queued messages from file on startup."""
        if self._file_path.exists():
            try:
                with open(self._file_path, "r") as f:
                    data = json.load(f)
                    self._queue = [QueuedMessage.from_dict(item) for item in data]
                logger.info(f"Loaded {len(self._queue)} messages from queue file")
            except Exception as e:
                logger.error(f"Failed to load queue from file: {e}")
                self._queue = []

    def _save_to_file(self) -> None:
        """Save queued messages to file for persistence."""
        try:
            with open(self._file_path, "w") as f:
                json.dump([msg.to_dict() for msg in self._queue], f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save queue to file: {e}")

    def add(self, phone_number_id: str, from_number: str, message_text: str) -> str:
        """Add a message to the queue. Returns the message ID."""
        msg_id = f"{phone_number_id}_{from_number}_{datetime.utcnow().timestamp()}"
        message = QueuedMessage(
            id=msg_id,
            phone_number_id=phone_number_id,
            from_number=from_number,
            message_text=message_text,
            created_at=datetime.utcnow().isoformat(),
        )
        with self._lock:
            self._queue.append(message)
            self._save_to_file()
        logger.info(f"Message queued: {msg_id}")
        return msg_id

    def get_all(self) -> List[QueuedMessage]:
        """Get all queued messages."""
        with self._lock:
            return list(self._queue)

    def remove(self, msg_id: str) -> bool:
        """Remove a message from the queue. Returns True if found."""
        with self._lock:
            for i, msg in enumerate(self._queue):
                if msg.id == msg_id:
                    del self._queue[i]
                    self._save_to_file()
                    logger.info(f"Message removed from queue: {msg_id}")
                    return True
        return False

    def update_retry(self, msg_id: str, error: str) -> bool:
        """Update retry count and error for a message."""
        with self._lock:
            for msg in self._queue:
                if msg.id == msg_id:
                    msg.retry_count += 1
                    msg.last_error = error
                    self._save_to_file()
                    return True
        return False

    def size(self) -> int:
        """Get the number of messages in the queue."""
        with self._lock:
            return len(self._queue)

    def clear(self) -> None:
        """Clear all messages from the queue."""
        with self._lock:
            self._queue.clear()
            self._save_to_file()


# Global queue instance
message_queue = MessageQueue()
