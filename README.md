# IBM watsonx AI Interview Trainer

Production-ready interview practice platform for the AICTE IBM SkillsBuild Hackathon. The backend is FastAPI and the frontend is a dependency-free web app that consumes the existing API surface.

## What It Does

- Upload and parse PDF resumes.
- Index resume context for RAG-backed interview questions.
- Start role-specific mock interviews.
- Submit answers for eight-dimension evaluation.
- Generate feedback, history, analytics, reports, and PDF exports.
- Run with IBM Granite on watsonx.ai when credentials are configured.

## Project Structure

```text
InterviewTrainer/
  backend/          FastAPI app, routes, models, services
  frontend/         Static production frontend
  prompts/          Granite prompt templates
  database/         Runtime SQLite and ChromaDB storage, created locally
  documents/        Runtime uploaded resumes
  reports/          Runtime generated PDFs
  logs/             Runtime logs
```

## Environment

Create `InterviewTrainer/.env` from `.env.example`:

```env
IBM_API_KEY=your_ibm_cloud_api_key_here
IBM_PROJECT_ID=your_watsonx_project_id_here
WATSONX_URL=https://us-south.ml.cloud.ibm.com
GRANITE_MODEL_ID=ibm/granite-3-8b-instruct
DEBUG=false
```

The app starts without IBM credentials for local UI/backend validation. Granite-backed generation and evaluation require `IBM_API_KEY` and `IBM_PROJECT_ID`.

## Install Backend Dependencies

```bash
cd InterviewTrainer
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run Backend

```bash
cd InterviewTrainer
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs: http://localhost:8000/docs
Health: http://localhost:8000/health

## Run Frontend

```bash
cd InterviewTrainer/frontend
python -m http.server 8501
```

Open http://localhost:8501

The frontend API base URL defaults to `http://localhost:8000/api` and can be changed from Settings.

## Main API Routes

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Backend health check |
| POST | `/api/resume/upload` | Upload and parse PDF resume |
| GET | `/api/resume/{resume_id}` | Get parsed resume details |
| GET | `/api/resumes` | List uploaded resumes |
| DELETE | `/api/resume/{resume_id}` | Delete resume and related data |
| POST | `/api/interview/start` | Start interview session |
| GET | `/api/interview/{session_id}` | Get session progress |
| GET | `/api/interview/{session_id}/next-question` | Generate or fetch next question |
| POST | `/api/interview/{session_id}/answer` | Submit answer and receive evaluation |
| POST | `/api/interview/{session_id}/complete` | Complete session and generate report |
| GET | `/api/interview/{session_id}/report` | Get final report data |
| GET | `/api/interview/{session_id}/report/download` | Download PDF report |
| GET | `/api/report/{session_id}` | Report compatibility alias |
| GET | `/api/report/{session_id}/pdf` | PDF compatibility alias |
| GET | `/api/interviews` | Interview history |
| GET | `/api/dashboard/stats` | Dashboard analytics |

## Notes

- The backend architecture is preserved: routes delegate to service classes for parsing, RAG, Granite, evaluation, feedback, persistence, and PDFs.
- Runtime files under `database/`, `documents/`, `reports/`, and `logs/` are generated locally and ignored by git.
- The frontend intentionally has no build step, which keeps hackathon setup simple and reliable.
