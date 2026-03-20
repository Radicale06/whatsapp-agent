# app/api/routes.py - Webhook routes

import json
import logging

from fastapi import APIRouter, Request, BackgroundTasks
from fastapi.responses import JSONResponse, PlainTextResponse

from app.core import credentials_cache, message_queue
from app.services import backend_client, whatsapp_client, process_message

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{phone_number_id}/webhook")
async def verify_webhook(phone_number_id: str, request: Request):
    """
    Handle webhook verification from Meta.
    Each WhatsApp account has its own webhook URL: /{phone_number_id}/webhook
    """
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    logger.info(f"[VERIFY] phone_number_id={phone_number_id}, mode={mode}")

    if mode != "subscribe":
        logger.warning(f"[VERIFY] Invalid mode: {mode}")
        return JSONResponse(status_code=403, content={"error": "Invalid mode"})

    # Get credentials from backend to verify token
    credentials = await backend_client.get_whatsapp_credentials(phone_number_id)

    if not credentials:
        logger.error(f"[VERIFY] Credentials not found for {phone_number_id}")
        return JSONResponse(status_code=404, content={"error": "Account not found"})

    if token != credentials.verify_token:
        logger.warning(f"[VERIFY] Token mismatch for {phone_number_id}")
        return JSONResponse(status_code=403, content={"error": "Invalid verify token"})

    logger.info(f"[VERIFY] Success for {phone_number_id}")
    return PlainTextResponse(content=challenge)


@router.post("/{phone_number_id}/webhook")
async def handle_webhook(
    phone_number_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Handle incoming messages from Meta WhatsApp webhook.
    Each WhatsApp account has its own webhook URL: /{phone_number_id}/webhook
    """
    try:
        data = await request.json()
        logger.debug(f"Webhook received: {json.dumps(data, indent=2)}")

        # Extract message from Meta webhook format
        entry = data.get("entry", [{}])[0]
        change = entry.get("changes", [{}])[0]

        if change.get("field") != "messages":
            return {"status": "ok"}

        value = change.get("value", {})
        messages = value.get("messages", [])
        metadata = value.get("metadata", {})

        if not messages:
            return {"status": "ok"}

        # Verify phone_number_id matches
        webhook_phone_number_id = metadata.get("phone_number_id")
        if webhook_phone_number_id and webhook_phone_number_id != phone_number_id:
            logger.warning(
                f"Phone number ID mismatch: path={phone_number_id}, payload={webhook_phone_number_id}"
            )

        message = messages[0]
        from_number = message.get("from")
        to_number = metadata.get("display_phone_number", "")
        message_type = message.get("type")
        message_id = message.get("id")

        # Handle only text messages for now
        if message_type != "text":
            logger.info(f"Ignoring non-text message type: {message_type}")
            return {"status": "ok"}

        message_text = message.get("text", {}).get("body", "")
        logger.info(f"Message from {from_number} to {to_number}: {message_text[:50]}...")

        # Get credentials from backend (with caching)
        credentials = await backend_client.get_whatsapp_credentials(phone_number_id)

        if not credentials:
            logger.error(f"Credentials not found for {phone_number_id}")
            # Queue the message for retry
            message_queue.add(phone_number_id, from_number, message_text)
            return {"status": "queued", "reason": "credentials_not_found"}

        # Mark message as read
        background_tasks.add_task(
            whatsapp_client.mark_as_read,
            phone_number_id=credentials.phone_number_id,
            access_token=credentials.access_token,
            message_id=message_id,
        )

        # Process message with AI agent
        try:
            response_text = await process_message(
                message_text=message_text,
                thread_id=from_number,
                agent_id=credentials.agent_id,
                user_id=credentials.user_id,
                agent_name=credentials.agent_name,
                company_name=credentials.company_name,
            )
        except Exception as e:
            logger.error(f"Agent error: {e}")
            response_text = "I'm sorry, I encountered an error. Please try again later."

        # Send reply via WhatsApp
        result = await whatsapp_client.send_text_message(
            phone_number_id=credentials.phone_number_id,
            access_token=credentials.access_token,
            to_number=from_number,
            message_text=response_text,
        )

        if not result:
            # Queue for retry if sending failed
            message_queue.add(phone_number_id, from_number, message_text)
            return {"status": "queued", "reason": "send_failed"}

        # Save conversation to backend in background
        background_tasks.add_task(
            backend_client.save_conversation_messages,
            agent_id=credentials.agent_id,
            from_number=from_number,
            to_number=to_number or credentials.phone_number,
            user_message=message_text,
            assistant_message=response_text,
        )

        logger.info(f"Successfully processed message from {from_number}")
        return {"status": "success"}

    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@router.post("/cache/invalidate/{phone_number_id}")
async def invalidate_cache(phone_number_id: str):
    """Invalidate cached credentials for a phone_number_id."""
    cache_key = f"whatsapp:{phone_number_id}"
    deleted = credentials_cache.delete(cache_key)
    return {
        "status": "success" if deleted else "not_found",
        "phone_number_id": phone_number_id,
    }


@router.get("/queue/status")
async def queue_status():
    """Get the status of the message queue."""
    queued = message_queue.get_all()
    return {
        "size": len(queued),
        "messages": [
            {
                "id": msg.id,
                "phone_number_id": msg.phone_number_id,
                "from_number": msg.from_number,
                "retry_count": msg.retry_count,
                "created_at": msg.created_at,
                "last_error": msg.last_error,
            }
            for msg in queued
        ],
    }
