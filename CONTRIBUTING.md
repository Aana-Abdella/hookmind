<div align="center">

  <img src="https://vercel.app" width="100%" alt="FlowForge Contributing Banner" />

  <a href="https://github.com">
    <img src="https://demolab.com" alt="Animated Typing Header" />
  </a>

  <p>
    <img src="https://shields.io" alt="PRs Welcome" />
    <img src="https://shields.io" alt="MIT License" />
    <img src="https://shields.io" alt="FastAPI" />
    <img src="https://shields.io" alt="Next.js" />
    <img src="https://shields.io" alt="Celery and Redis" />
  </p>

</div>

---

## Ways to Contribute

Whether you are an experienced engineer or making your first open-source contribution, you can help in several areas:

* **Bug Reports:** Open an issue with clear steps to reproduce unexpected behavior.
* **Feature Ideas:** Suggest new workflow triggers, AI steps, or dashboard improvements.
* **Code & PRs:** Claim `good first issue` or `help wanted` tasks such as worker HTTP actions or Docker path fixes.
* **Documentation:** Improve setup guides, update architecture notes, or add code comments.

---

## Project Architecture & Map

```mermaid
flowchart LR
    A[Next.js Dashboard] --> B[FastAPI Backend]
    B --> C[(PostgreSQL)]
    B --> D[(Redis Queue)]
    D --> E[Celery Worker]
    E --> F[AI Task Execution]
```

* **`apps/frontend/`** — Next.js, React, TypeScript, Tailwind CSS, Zustand
* **`apps/backend/`** — FastAPI, SQLAlchemy, PostgreSQL, Celery, Redis
* **`docs/`** — Architecture diagrams, API docs, and deployment notes
* **`infra/`** — Infrastructure configurations and legacy files

---

## Quick Local Setup

> **Prerequisites:** Node.js (v18+), Python (3.11+), PostgreSQL, and Redis. An OpenAI API key is optional because local fallback execution is built in.

<details>
<summary><b>Click to expand step-by-step terminal commands</b></summary>

### 1. Fork and Clone
```bash
git clone https://github.com<your-username>/AI-Powered-Workflow-Automation-Platform.git
cd AI-Powered-Workflow-Automation-Platform
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and set your database URL, Redis URL, and JWT secrets. Never commit real secrets.

### 3. Start Backend API & Worker
```bash
cd apps/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 4000
```

In a separate terminal:
```bash
cd apps/backend
source .venv/bin/activate
celery -A app.worker.celery_app.celery_app worker --loglevel=info
```

### 4. Start Frontend Dashboard
```bash
cd apps/frontend
npm ci
npm run dev
```

</details>

---

## Pre-PR Quality Checklist

Before opening a pull request, confirm that all checks pass locally:

- [ ] **Backend Tests:** Run `pytest` inside `apps/backend`
- [ ] **Frontend Checks:** Run type-check, lint, and build scripts inside `apps/frontend`
- [ ] **Clean Secrets:** Confirm no `.env` files or API keys are staged

---

## Pull Request Workflow

1. **Branch from `main`** using a clear prefix:
   * `feat/http-worker-action`
   * `fix/docker-compose-paths`
   * `docs/update-architecture`
2. **Write focused commits** with clear descriptions.
3. **Reference the issue** in your pull request description (for example, `Closes #12`).
4. **Request a review** from **@Aana-Abdella**.

---

## Code of Conduct

We are committed to maintaining a welcoming, respectful, and collaborative environment. Be constructive in reviews and discussions as we build together.

<div align="center">
  <img src="https://vercel.app" width="100%" alt="Footer Wave" />
</div>
