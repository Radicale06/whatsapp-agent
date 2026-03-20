# app/main.py - FastAPI Application Entry Point

import logging
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core import message_queue
from app.services import backend_client, whatsapp_client, process_message
from app.api.routes import router

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def process_queued_messages():
    """Background task to retry queued messages."""
    while True:
        await asyncio.sleep(settings.QUEUE_RETRY_INTERVAL)

        queued = message_queue.get_all()
        if not queued:
            continue

        logger.info(f"Processing {len(queued)} queued messages")

        for msg in queued:
            try:
                # Get credentials
                credentials = await backend_client.get_whatsapp_credentials(
                    msg.phone_number_id
                )
                if not credentials:
                    message_queue.update_retry(msg.id, "Credentials not found")
                    continue

                # Process the message
                response_text = await process_message(
                    message_text=msg.message_text,
                    thread_id=msg.from_number,
                    agent_id=credentials.agent_id,
                    user_id=credentials.user_id,
                    agent_name=credentials.agent_name,
                    company_name=credentials.company_name,
                )

                # Send reply
                result = await whatsapp_client.send_text_message(
                    phone_number_id=credentials.phone_number_id,
                    access_token=credentials.access_token,
                    to_number=msg.from_number,
                    message_text=response_text,
                )

                if result:
                    # Save conversation to backend
                    await backend_client.save_conversation_messages(
                        agent_id=credentials.agent_id,
                        from_number=msg.from_number,
                        to_number=credentials.phone_number,
                        user_message=msg.message_text,
                        assistant_message=response_text,
                    )
                    message_queue.remove(msg.id)
                    logger.info(f"Successfully processed queued message: {msg.id}")
                else:
                    message_queue.update_retry(msg.id, "Failed to send message")

            except Exception as e:
                logger.error(f"Error processing queued message {msg.id}: {e}")
                message_queue.update_retry(msg.id, str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Start background queue processor
    queue_task = asyncio.create_task(process_queued_messages())
    logger.info("WhatsApp Agent started")
    logger.info(f"Backend URL: {settings.BACKEND_URL}")
    logger.info(f"RAG URL: {settings.RAG_QA_API_URL}")

    yield

    # Cleanup
    queue_task.cancel()
    try:
        await queue_task
    except asyncio.CancelledError:
        pass
    logger.info("WhatsApp Agent stopped")


# Create FastAPI app
app = FastAPI(
    title="WhatsApp Agent API",
    description="Multi-account WhatsApp chatbot with RAG capabilities",
    version="2.0.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "WhatsApp Agent API",
        "version": "2.0.0",
        "status": "healthy",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    backend_healthy = await backend_client.health_check()
    queue_size = message_queue.size()

    return {
        "status": "healthy" if backend_healthy else "degraded",
        "backend": "connected" if backend_healthy else "disconnected",
        "queue_size": queue_size,
    }


# Entry point for running with python app/main.py
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
