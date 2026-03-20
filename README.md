# WhatsApp Agent - Multi-Account AI Chatbot

A multi-tenant WhatsApp chatbot built with FastAPI that supports multiple WhatsApp Business accounts. Features AI-powered conversations using LangGraph with RAG (Retrieval-Augmented Generation) for knowledge base queries.

## Architecture

```
                          ┌─────────────────┐
                          │   Meta Cloud    │
                          └────────┬────────┘
                                   │
                    POST /{phone_number_id}/webhook
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────┐
│                      WhatsApp Agent                          │
│                                                              │
│  ┌────────────┐    ┌─────────────┐    ┌─────────────────┐   │
│  │   Cache    │───▶│   Backend   │    │  Message Queue  │   │
│  │  (5 min)   │    │   (NestJS)  │    │   (fallback)    │   │
│  └────────────┘    └─────────────┘    └─────────────────┘   │
│         │                                                    │
│         ▼                                                    │
│  ┌─────────────┐    ┌─────────────┐                         │
│  │ LangGraph   │───▶│  RAG-Vecs   │                         │
│  │   Agent     │    │  (function) │                         │
│  └─────────────┘    └─────────────┘                         │
└──────────────────────────────────────────────────────────────┘
```

## Features

- **Multi-Account Support**: Each WhatsApp Business account has its own webhook URL
- **Dynamic Credentials**: Credentials fetched from backend database per account
- **RAG Integration**: Function calling to search knowledge base (FAQ + scraped content)
- **Caching**: In-memory cache with TTL to reduce backend traffic
- **Message Queue**: Fallback queue with file backup for reliability
- **Conversation Memory**: Per-user conversation history using LangGraph checkpointer
- **Auto-save**: Conversations saved to backend database

## Project Structure

```
whatsapp-agent/
├── app/                        # Application package
│   ├── __init__.py
│   ├── main.py                 # FastAPI app entry point
│   ├── config.py               # Settings and environment
│   ├── api/                    # API routes
│   │   ├── __init__.py
│   │   └── routes.py           # Webhook endpoints
│   ├── core/                   # Core utilities
│   │   ├── __init__.py
│   │   ├── cache.py            # TTL cache
│   │   └── queue.py            # Message queue
│   ├── services/               # Business logic
│   │   ├── __init__.py
│   │   ├── agent.py            # LangGraph AI agent
│   │   ├── backend.py          # Backend API client
│   │   └── whatsapp.py         # Meta Graph API client
│   └── models/                 # Data models
│       ├── __init__.py
│       └── schemas.py          # Pydantic schemas
├── data/                       # Queue file storage
├── tests/                      # Test files
│   └── __init__.py
├── run.py                      # Application runner
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── docker-compose.dev.yml      # Development with hot reload
├── .env.example
├── .gitignore
└── README.md
```

## Quick Start

### 1. Setup Environment

```bash
# Clone the repository
cd whatsapp-agent

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings
```

### 2. Environment Variables

```env
# Backend API URL (NestJS)
BACKEND_URL=http://localhost:6001

# RAG Service URL
RAG_QA_API_URL=http://localhost:8000

# OpenAI Configuration
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o-mini

# Meta WhatsApp API Version
WHATSAPP_API_VERSION=v22.0

# Cache Settings (seconds)
CACHE_TTL_SECONDS=300

# Queue Settings
QUEUE_RETRY_INTERVAL=30

# Server Settings
HOST=0.0.0.0
PORT=8000
DEBUG=false
LOG_LEVEL=INFO
```

### 3. Run the Application

```bash
# Development
python run.py

# Or with uvicorn directly
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Or with Docker (production)
docker-compose up --build -d

# Or with Docker (development with hot reload)
docker-compose -f docker-compose.dev.yml up --build
```

### 4. Configure Meta WhatsApp Webhook

Each WhatsApp Business account needs its own webhook URL:

1. **Expose your server** (for local development):
   ```bash
   ngrok http 8002
   ```

2. **Configure in Meta App Dashboard**:
   - Go to Meta App Dashboard → WhatsApp → Configuration
   - **Webhook URL**: `https://your-domain.com/{phone_number_id}/webhook`
   - **Verify Token**: The token stored in your backend database
   - Subscribe to: `messages`

3. **Example**:
   - If your `phone_number_id` is `123456789`
   - Webhook URL: `https://abcd1234.ngrok.io/123456789/webhook`

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Service info |
| GET | `/health` | Health check |
| GET | `/docs` | Swagger documentation |
| GET | `/{phone_number_id}/webhook` | Meta webhook verification |
| POST | `/{phone_number_id}/webhook` | Incoming message handler |
| POST | `/cache/invalidate/{phone_number_id}` | Invalidate cached credentials |
| GET | `/queue/status` | View message queue status |

## Backend Requirements

The backend needs to provide an endpoint to fetch WhatsApp credentials:

```
GET /whatsapps/by-phone-number-id/{phone_number_id}
```

Expected response:
```json
{
  "id": 1,
  "phone_number_id": "123456789",
  "phone_number": "+1234567890",
  "access_token": "EAAxxxxx",
  "verify_token": "my_verify_token",
  "api_version": "v22.0",
  "agentId": 1,
  "agent": {
    "id": 1,
    "name": "Support Bot",
    "company_name": "Acme Inc",
    "userId": 1,
    "default_language_code": "EN",
    "gender": "FEMALE"
  }
}
```

## Testing

### Webhook Verification

```bash
curl -X GET "http://localhost:8002/123456789/webhook?hub.mode=subscribe&hub.verify_token=YOUR_VERIFY_TOKEN&hub.challenge=test_challenge"
```

### Simulate Incoming Message

```bash
curl -X POST http://localhost:8002/123456789/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "entry": [{
      "changes": [{
        "field": "messages",
        "value": {
          "messages": [{
            "id": "wamid.xxx",
            "from": "1234567890",
            "type": "text",
            "text": {"body": "What are your business hours?"}
          }],
          "metadata": {
            "phone_number_id": "123456789",
            "display_phone_number": "+1987654321"
          }
        }
      }]
    }]
  }'
```

### Health Check

```bash
curl http://localhost:8002/health
```

## How It Works

1. **Message Received**: Meta sends POST to `/{phone_number_id}/webhook`
2. **Get Credentials**: Fetch WhatsApp credentials from backend (cached for 5 min)
3. **Process with AI**: LangGraph agent processes message with RAG function calling
4. **Send Reply**: Reply sent via Meta Graph API
5. **Save Conversation**: Messages saved to backend database in background
6. **Fallback Queue**: If any step fails, message is queued for retry

## Docker Deployment

```bash
# Production build and run
docker-compose up --build -d

# Development with hot reload
docker-compose -f docker-compose.dev.yml up --build

# View logs
docker-compose logs -f whatsapp-agent

# Stop
docker-compose down
```

## License

MIT
