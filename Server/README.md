# Anfinity Backend

Production-ready backend for the Anfinity AI Knowledge Operating System.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   FastAPI   │────▶│   Celery    │────▶│    Redis    │
│   (API)     │     │  (Worker)   │     │   (Queue)   │
└─────────────┘     └─────────────┘     └─────────────┘
       │
       ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  PostgreSQL │     │   Qdrant    │     │    S3/MinIO │
│  (Metadata) │     │  (Vectors)  │     │   (Storage) │
└─────────────┘     └─────────────┘     └─────────────┘
```

## Quick Start

### 1. Clone and Setup

```bash
cd anfinity-backend
cp .env.example .env
# Edit .env with your API keys
```

### 2. Start Services

```bash
docker-compose up -d
```

This starts:
- FastAPI (http://localhost:8000)
- PostgreSQL (port 5432)
- Redis (port 6379)
- Qdrant (http://localhost:6333)
- MinIO (http://localhost:9000)
- Celery Worker
- Celery Beat

### 3. Run Migrations

```bash
docker-compose exec api alembic upgrade head
```

### 4. API Documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## API Endpoints

### Documents
- `POST /documents/upload` - Upload document
- `GET /documents` - List documents
- `GET /documents/{id}` - Get document
- `DELETE /documents/{id}` - Delete document

### Notes
- `POST /notes` - Create note
- `GET /notes` - List notes
- `GET /notes/{id}` - Get note
- `PATCH /notes/{id}` - Update note
- `DELETE /notes/{id}` - Delete note

### Workspaces
- `POST /workspaces` - Create workspace
- `GET /workspaces` - List workspaces
- `GET /workspaces/{id}` - Get workspace
- `PATCH /workspaces/{id}` - Update workspace

### Search
- `POST /search?workspace_id={id}` - Semantic search

## Ingestion Pipeline

1. **Upload** → S3 storage
2. **Parse** → Extract text (PDF, Word, Markdown)
3. **Chunk** → Smart chunking with overlap
4. **Embed** → Generate embeddings (OpenAI/Cohere/BGE)
5. **Index** → Store in Qdrant

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection | `postgresql://postgres:postgres@localhost:5432/anfinity` |
| `REDIS_URL` | Redis connection | `redis://localhost:6379/0` |
| `QDRANT_URL` | Qdrant connection | `http://localhost:6333` |
| `S3_ENDPOINT_URL` | S3 endpoint | `http://localhost:9000` |
| `OPENAI_API_KEY` | OpenAI API key | - |
| `EMBEDDING_PROVIDER` | Embedding provider | `openai` |

## Billing Model

Plan definitions live in `app/services/billing.py` and are served by `GET /billing/plans` for the pricing UI. Server-side entitlement checks use the same catalog, so visible limits and enforced limits stay aligned.

| Plan | Monthly price | Primary fit |
|------|---------------|-------------|
| Free | $0 | Solo testers and early adopters |
| Pro | $12 | Solo power users, researchers, founders |
| Team | $18/user | Startups, agencies, product teams, research teams |
| Business | $29/user | Growing teams that need governance and admin controls |
| Enterprise | Custom | SSO, compliance review, private deployment, custom support |

Configure Stripe price IDs with `STRIPE_PRICE_ID_*` variables before enabling self-serve upgrades.

## Development

### Local Setup (without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Start API
uvicorn app.main:app --reload

# Start Celery worker (in another terminal)
# NOTE: -A parameter must point to the Celery APP instance (app.celery_app), not a task module
# NOTE: Using --pool=solo on Windows to avoid billiard compatibility issues
python -m celery -A app.celery_app worker --pool=solo --loglevel=info
```

### Running Tests

```bash
pytest
```

## Production Deployment

See [../DEPLOYMENT.md](../DEPLOYMENT.md) for the current production setup:
Vercel frontend, Cloudflare PartyServer, and Dockerized FastAPI/Celery services backed
by managed PostgreSQL, Redis, Qdrant, and S3.

### Environment Variables

```bash
ENVIRONMENT=production
DEBUG=false
JWT_SECRET=<strong-random-secret>
DATABASE_URL=<postgres-url>
REDIS_URL=<redis-url>
QDRANT_URL=<qdrant-url>
QDRANT_API_KEY=<qdrant-api-key>
AWS_ACCESS_KEY_ID=<aws-key>
AWS_SECRET_ACCESS_KEY=<aws-secret>
S3_BUCKET_NAME=anfinity-prod
OPENAI_API_KEY=<openai-key>
```

### Password recovery

Apply the database migration with `alembic upgrade head` from `Server/` before
starting the updated API. Password recovery is disabled by default. To enable
it, set these API environment variables (in `Server/.env.production` for the
production Compose stack):

| Variable | Value |
| --- | --- |
| `PASSWORD_RESET_ENABLED` | `true` |
| `FRONTEND_URL` | Public Anfinity HTTPS origin, such as `https://anfinity.example.com`. Local development also accepts an HTTP loopback origin. |
| `PASSWORD_RESET_EMAIL_FROM` | Sender address on a domain verified in Resend |
| `PASSWORD_RESET_RESEND_API_KEY` | Resend sending API key stored as an environment secret |
| `PASSWORD_RESET_TTL_MINUTES` | Optional. Defaults to 30 and accepts 5–60. |

Recovery applies to active accounts with a password. Google-only users can
sign in through Google. The API accepts reset requests with a generic response
and limits email delivery to once per account per minute. A new link replaces
the previous link, and completing a reset revokes existing API sessions.

Both recovery endpoints have independent limits of five requests per client
IP per 60-second window, backed by Redis. Production recovery returns HTTP 503
if Redis protection is unavailable; local development uses a bounded in-memory
fallback. Configure the ASGI server to trust forwarded client addresses only
from known reverse proxies. Monitor Redis and Resend before enabling recovery.

### Docker Compose Production

```yaml
version: '3.8'
services:
  api:
    image: anfinity/api:latest
    environment:
      - ENVIRONMENT=production
    deploy:
      replicas: 3
  
  worker:
    image: anfinity/api:latest
    command: celery -A app.tasks.worker worker --concurrency=8
    deploy:
      replicas: 2
```

## Monitoring

- Flower (Celery monitoring): http://localhost:5555
- Qdrant Dashboard: http://localhost:6333/dashboard
- MinIO Console: http://localhost:9001

## License

MIT

Real-time deployment: [Cloudflare guide](../docs/cloudflare-deployment.md); [architecture and persistence](../docs/realtime-architecture.md).
