# ResQ Auto - Backend API

Intelligent automotive emergency response platform with multi-tenant SaaS architecture.

## Setup Instructions

### 1. Create Virtual Environment
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment
```bash
# Linux/macOS
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
# Edit .env with your database URL (Neon or local PostgreSQL)
```

### 4. Run Migrations
```bash
# First time setup
alembic upgrade head

# Or create initial migration
alembic revision --autogenerate -m "Initial migration"
alembic upgrade head
```

### 5. Run Development Server
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API will be available at: http://localhost:8000
Swagger UI: http://localhost:8000/docs
ReDoc: http://localhost:8000/redoc

## Database Setup (Neon)

1. Create account at https://neon.tech
2. Create new project
3. Copy connection string
4. Add to .env: `DATABASE_URL=<your-neon-connection-string>`
5. Run migrations: `alembic upgrade head`

## Project Structure

```
Backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       └── endpoints/          # Route handlers
│   ├── config/
│   │   └── settings.py            # Configuration
│   ├── core/
│   │   └── security.py            # JWT, auth
│   ├── db/
│   │   ├── base.py                # Multi-tenant base
│   │   └── session.py             # DB session
│   ├── middleware/
│   │   └── tenant.py              # Multi-tenancy middleware
│   ├── models/
│   │   └── *.py                   # SQLAlchemy models
│   ├── schemas/
│   │   └── *.py                   # Pydantic schemas
│   ├── utils/
│   │   └── *.py                   # Utilities
│   └── main.py                    # FastAPI app
├── migrations/
│   ├── env.py
│   └── versions/
├── alembic.ini
├── requirements.txt
└── .env.example
```

## Multi-Tenancy Architecture

Each request MUST include tenant identification:
- Header: `X-Tenant-ID: <organization-uuid>`
- Tenant context is available in request lifecycle for scoped queries/services
- Data isolation is enforced by including `tenant_id` in all tenant-scoped tables

## API Documentation

See http://localhost:8000/docs for interactive API documentation.
