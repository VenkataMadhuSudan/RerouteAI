# Reroute AI

**Your plans change. Your trip adapts.**

Reroute AI is an agentic travel intelligence platform built for the **Product Space Agentic AI Hackathon** (PS5 — TravelPilot: Intelligent Trip Planning & Disruption Management Agent).

> **Current Status:** Phase 4.3 — Interactive Disruption Centre & What-If Simulation Laboratory (`/trips/[id]/simulate`), Before-and-After & Map Comparison, Infeasibility Diagnostics, Explicit Proposal Approval, and Decision & Immutable Version History (`/trips/[id]/decisions`) implemented alongside Neon PostgreSQL + FastAPI + OR-Tools + Agentic AI Backend. (Local/controlled demonstration build; authentication deferred.)

---

## Windows Quick Start (Phase 1 Backend)

All commands run natively on Windows 11 using PowerShell (no Docker or WSL required).

### 1. Create Virtual Environment & Install Dependencies
```powershell
cd C:\Projects\RerouteAI
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

### 2. Configure Environment
```powershell
Copy-Item backend\.env.example backend\.env
```

### 3. Initialize Database & Seed Kerala Demonstration Dataset
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.db.seed_demo
```

### 4. Run Automated Tests (Isolated Temporary DB)
```powershell
cd C:\Projects\RerouteAI\backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 5. Start FastAPI Server
```powershell
cd C:\Projects\RerouteAI\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- OpenAPI Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/v1/health`

---

## Documentation

- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [AI Agent Design](docs/AI_AGENT_DESIGN.md)
- [Optimization Methodology](docs/OPTIMIZATION_METHODOLOGY.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [API Contracts](docs/API_CONTRACTS.md)
- [UI/UX Design](docs/UI_UX_DESIGN.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Test Strategy](docs/TEST_STRATEGY.md)
- [Demo Strategy](docs/DEMO_STRATEGY.md)
- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Risk Register](docs/RISK_REGISTER.md)
