"""
Interview Trainer Agent - API Routes
Complete FastAPI router with all endpoints for resume management,
interview sessions, evaluations, and reporting.
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional
import os
import json
from datetime import datetime

from backend.config import get_settings
from backend.services.logger import get_logger
from backend.services.utils import generate_uuid, sanitize_filename
from backend.services.granite_service import GraniteService
from backend.services.resume_parser import ResumeParser
from backend.services.vector_store import VectorStore
from backend.services.rag_service import RAGService
from backend.services.question_generator import QuestionGenerator
from backend.services.evaluation_engine import EvaluationEngine
from backend.services.feedback_engine import FeedbackEngine
from backend.services.interview_engine import InterviewEngine
from backend.services.pdf_generator import PDFReportGenerator
from backend.services.database_service import DatabaseService

router = APIRouter(prefix="/api", tags=["Interview Trainer"])
logger = get_logger(__name__)
settings = get_settings()


# ─────────────────────────────────────────────
# Request / Response Models
# ─────────────────────────────────────────────

class StartInterviewRequest(BaseModel):
    resume_id: str
    job_role: str
    difficulty: str = "Medium"
    interview_type: str = "Technical"
    num_questions: int = Field(default=10, ge=3, le=20)


class SubmitAnswerRequest(BaseModel):
    question_id: str
    answer_text: str


class ResumeResponse(BaseModel):
    resume_id: str
    filename: str
    uploaded_at: str
    parsed_data: dict
    message: str = "Success"


class InterviewStartResponse(BaseModel):
    session_id: str
    job_role: str
    difficulty: str
    interview_type: str
    num_questions: int
    first_question: dict
    message: str = "Interview started successfully"


class AnswerEvaluationResponse(BaseModel):
    question_id: str
    evaluation: dict
    feedback: dict
    has_next_question: bool
    message: str = "Answer evaluated successfully"


class ErrorResponse(BaseModel):
    detail: str


# ─────────────────────────────────────────────
# Lazy Singleton Service Initialization
# ─────────────────────────────────────────────

_services = {}


def get_services() -> dict:
    """Initialize and return all service instances using lazy singleton pattern."""
    if not _services:
        logger.info("Initializing services...")
        try:
            db = DatabaseService()
            granite = GraniteService()
            parser = ResumeParser()
            vector_store = VectorStore()
            rag = RAGService(vector_store)
            question_gen = QuestionGenerator(granite, rag)
            evaluator = EvaluationEngine(granite)
            feedback = FeedbackEngine(granite)
            pdf_gen = PDFReportGenerator()
            interview = InterviewEngine(
                granite_service=granite,
                question_generator=question_gen,
                evaluation_engine=evaluator,
                feedback_engine=feedback,
                rag_service=rag,
                database_service=db,
            )

            _services["db"] = db
            _services["granite"] = granite
            _services["parser"] = parser
            _services["vector_store"] = vector_store
            _services["rag"] = rag
            _services["question_gen"] = question_gen
            _services["evaluator"] = evaluator
            _services["feedback"] = feedback
            _services["pdf_gen"] = pdf_gen
            _services["interview"] = interview

            logger.info("All services initialized successfully")
        except Exception as exc:
            logger.error(f"Failed to initialize services: {exc}")
            raise RuntimeError(f"Service initialization failed: {exc}") from exc
    return _services


def svc(name: str):
    """Shortcut to retrieve a single service by key."""
    return get_services()[name]


# ─────────────────────────────────────────────
# 1. POST /api/resume/upload
# ─────────────────────────────────────────────

@router.post("/resume/upload", response_model=dict, status_code=200)
async def upload_resume(file: UploadFile = File(...)):
    """Upload a PDF resume, parse it, store metadata in DB, and index in vector store."""
    try:
        # Validate file type
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")

        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are accepted. Please upload a .pdf file.",
            )

        services = get_services()
        db: DatabaseService = services["db"]
        parser: ResumeParser = services["parser"]
        rag: RAGService = services["rag"]

        # Generate unique ID and save file
        resume_id = generate_uuid()
        upload_dir = settings.UPLOAD_DIR
        os.makedirs(upload_dir, exist_ok=True)

        original_filename = sanitize_filename(file.filename)
        safe_filename = f"{resume_id}_{original_filename}"
        file_path = os.path.join(upload_dir, safe_filename)

        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)

        logger.info(f"Resume saved: {file_path}")

        # Parse the resume
        parsed_data = parser.parse(file_path)
        logger.info(f"Resume parsed successfully: {resume_id}")

        # Index in vector store for RAG. Resume persistence should still
        # succeed even if local embedding setup is unavailable.
        indexed = rag.index_resume(resume_id, parsed_data)
        if indexed:
            logger.info(f"Resume indexed in vector store: {resume_id}")
        else:
            logger.warning(f"Resume vector indexing skipped or failed: {resume_id}")

        # Save to database
        resume_record = {
            "id": resume_id,
            "filename": original_filename,
            "raw_text": parsed_data.get("raw_text", ""),
            "skills": parsed_data.get("skills", []),
            "education": parsed_data.get("education", []),
            "experience": parsed_data.get("experience", []),
            "projects": parsed_data.get("projects", []),
            "certifications": parsed_data.get("certifications", []),
            "languages": parsed_data.get("programming_languages", []),
            "frameworks": parsed_data.get("frameworks", []),
            "tools_used": parsed_data.get("tools", []),
            "summary": parsed_data.get("summary", ""),
            "is_embedded": indexed,
            "upload_date": datetime.utcnow(),
        }
        db.create_resume(resume_record)
        logger.info(f"Resume record created in DB: {resume_id}")

        return {
            "resume_id": resume_id,
            "filename": original_filename,
            "uploaded_at": resume_record["upload_date"].isoformat(),
            "parsed_data": parsed_data,
            "message": "Resume uploaded and processed successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Resume upload failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to upload resume: {str(exc)}")


# ─────────────────────────────────────────────
# 2. GET /api/resume/{resume_id}
# ─────────────────────────────────────────────

@router.get("/resume/{resume_id}", response_model=dict)
async def get_resume(resume_id: str):
    """Retrieve full details of a previously uploaded resume."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        resume = db.get_resume(resume_id)
        if not resume:
            raise HTTPException(status_code=404, detail=f"Resume not found: {resume_id}")

        parsed_data = resume.get("parsed_data", {})

        return {
            "resume_id": resume["id"],
            "filename": resume.get("filename", ""),
            "uploaded_at": resume.get("uploaded_at", ""),
            "parsed_data": parsed_data,
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to get resume {resume_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve resume: {str(exc)}")


# ─────────────────────────────────────────────
# 3. GET /api/resumes
# ─────────────────────────────────────────────

@router.get("/resumes", response_model=dict)
async def list_resumes():
    """List all uploaded resumes."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        resumes = db.get_all_resumes()
        result = []
        for resume in resumes:
            parsed_data = resume.get("parsed_data", {})

            result.append({
                "resume_id": resume["id"],
                "filename": resume.get("filename", ""),
                "uploaded_at": resume.get("uploaded_at", ""),
                "skills_count": len(parsed_data.get("skills", [])),
                "experience_count": len(parsed_data.get("experience", [])),
                "summary": parsed_data.get("summary", ""),
            })

        return {"resumes": result, "total": len(result)}

    except Exception as exc:
        logger.error(f"Failed to list resumes: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to list resumes: {str(exc)}")


# ─────────────────────────────────────────────
# 4. POST /api/interview/start
# ─────────────────────────────────────────────

@router.delete("/resume/{resume_id}", response_model=dict)
async def delete_resume(resume_id: str):
    """Delete a resume, its uploaded file, vector collection, and related sessions."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        vector_store: VectorStore = services["vector_store"]

        resume = db.get_resume(resume_id)
        if not resume:
            raise HTTPException(status_code=404, detail=f"Resume not found: {resume_id}")

        if os.path.isdir(settings.UPLOAD_DIR):
            for filename in os.listdir(settings.UPLOAD_DIR):
                if filename.startswith(f"{resume_id}_"):
                    path = os.path.join(settings.UPLOAD_DIR, filename)
                    if os.path.isfile(path):
                        os.remove(path)

        collection_name = f"resume_{resume_id.replace('-', '_').replace(' ', '_')}"[:63]
        if vector_store.collection_exists(collection_name):
            vector_store.delete_collection(collection_name)

        db.delete_resume(resume_id)
        logger.info(f"Resume deleted: {resume_id}")

        return {
            "resume_id": resume_id,
            "message": "Resume deleted successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to delete resume {resume_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to delete resume: {str(exc)}")


@router.post("/interview/start", response_model=dict, status_code=200)
async def start_interview(request: StartInterviewRequest):
    """Start a new interview session. Returns session ID and the first question."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        interview_engine: InterviewEngine = services["interview"]

        # Verify resume exists
        resume = db.get_resume(request.resume_id)
        if not resume:
            raise HTTPException(
                status_code=404,
                detail=f"Resume not found: {request.resume_id}. Please upload a resume first.",
            )

        # Start the interview
        session = interview_engine.start_interview(
            resume_id=request.resume_id,
            job_role=request.job_role,
            difficulty=request.difficulty,
            interview_type=request.interview_type,
            num_questions=request.num_questions,
        )

        logger.info(
            f"Interview started: session={session['session_id']}, "
            f"role={request.job_role}, difficulty={request.difficulty}"
        )

        return {
            "session_id": session["session_id"],
            "job_role": request.job_role,
            "difficulty": request.difficulty,
            "interview_type": request.interview_type,
            "num_questions": request.num_questions,
            "first_question": session.get("first_question") or session.get("question", {}),
            "message": "Interview session started successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to start interview: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to start interview: {str(exc)}")


# ─────────────────────────────────────────────
# 5. GET /api/interview/{session_id}
# ─────────────────────────────────────────────

@router.get("/interview/{session_id}", response_model=dict)
async def get_interview_session(session_id: str):
    """Get interview session details including progress."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        questions = db.get_session_questions(session_id)
        answers = db.get_session_answers(session_id)

        answered_count = len(answers) if answers else 0
        total_questions = session.get("num_questions") or session.get("total_questions", 10)

        return {
            "session_id": session_id,
            "resume_id": session.get("resume_id", ""),
            "job_role": session.get("job_role", ""),
            "difficulty": session.get("difficulty", ""),
            "interview_type": session.get("interview_type", ""),
            "num_questions": total_questions,
            "answered_count": answered_count,
            "status": session.get("status", "in_progress"),
            "started_at": session.get("started_at", ""),
            "completed_at": session.get("completed_at", ""),
            "questions": questions if questions else [],
            "progress_percent": round((answered_count / max(total_questions, 1)) * 100, 1),
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to get session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve session: {str(exc)}")


# ─────────────────────────────────────────────
# 6. POST /api/interview/{session_id}/answer
# ─────────────────────────────────────────────

@router.post("/interview/{session_id}/answer", response_model=dict)
async def submit_answer(session_id: str, request: SubmitAnswerRequest):
    """Submit an answer for a question, receive evaluation and feedback."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        interview_engine: InterviewEngine = services["interview"]

        # Verify session exists
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        if session.get("status") == "completed":
            raise HTTPException(status_code=400, detail="This interview session is already completed")

        # Validate answer text
        if not request.answer_text or not request.answer_text.strip():
            raise HTTPException(status_code=400, detail="Answer text cannot be empty")

        # Submit the answer and get evaluation
        result = interview_engine.submit_answer(
            session_id=session_id,
            question_id=request.question_id,
            answer_text=request.answer_text.strip(),
        )

        logger.info(
            f"Answer submitted: session={session_id}, question={request.question_id}, "
            f"score={result.get('evaluation', {}).get('overall_score', 'N/A')}"
        )

        # Check if there are more questions
        answered_count = len(db.get_session_answers(session_id))
        total_questions = session.get("num_questions") or session.get("total_questions", 10)
        has_next = result.get("has_next_question", answered_count < total_questions)

        return {
            "question_id": request.question_id,
            "evaluation": result.get("evaluation", {}),
            "feedback": result.get("feedback", {}),
            "has_next_question": has_next,
            "answered_count": answered_count,
            "total_questions": total_questions,
            "message": "Answer evaluated successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to submit answer for session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to evaluate answer: {str(exc)}")


# ─────────────────────────────────────────────
# 7. GET /api/interview/{session_id}/next-question
# ─────────────────────────────────────────────

@router.get("/interview/{session_id}/next-question", response_model=dict)
async def get_next_question(session_id: str):
    """Get the next unanswered question for the session."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        interview_engine: InterviewEngine = services["interview"]

        # Verify session
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        if session.get("status") == "completed":
            raise HTTPException(status_code=400, detail="Interview session is already completed")

        # Get next question
        question = interview_engine.get_next_question(session_id)

        if question is None or question.get("status") == "completed":
            return {
                "question": None,
                "is_last": True,
                "question_number": session.get("num_questions") or session.get("total_questions", 10),
                "total_questions": session.get("num_questions") or session.get("total_questions", 10),
                "message": "All questions have been answered. Please complete the interview.",
            }

        return {
            "question": question,
            "is_last": question.get("question_number", 0) >= (session.get("num_questions") or session.get("total_questions", 10)),
            "question_number": question.get("question_number", 1),
            "total_questions": session.get("num_questions") or session.get("total_questions", 10),
            "message": "Next question retrieved successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to get next question for session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to get next question: {str(exc)}")


# ─────────────────────────────────────────────
# 8. POST /api/interview/{session_id}/complete
# ─────────────────────────────────────────────

@router.post("/interview/{session_id}/complete", response_model=dict)
async def complete_interview(session_id: str):
    """Complete the interview session and generate the final report."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        interview_engine: InterviewEngine = services["interview"]

        # Verify session
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        if session.get("status") == "completed":
            # Return existing report if already completed
            report = db.get_report(session_id)
            if report:
                report_data = report.get("report_data", "{}")
                if isinstance(report_data, str):
                    report_data = json.loads(report_data)
                return {
                    "session_id": session_id,
                    "report": report_data,
                    "status": "completed",
                    "message": "Interview was already completed. Returning existing report.",
                }

        # Complete the interview and generate report. The interview engine
        # already persists the report and generates the PDF.
        result = interview_engine.complete_interview(session_id)

        logger.info(f"Interview completed: session={session_id}")

        report_data = result.get("report") or result
        pdf_path = report_data.get("pdf_path") or ""

        return {
            "session_id": session_id,
            "report": report_data,
            "pdf_available": bool(pdf_path and os.path.exists(pdf_path)),
            "status": "completed",
            "message": "Interview completed and report generated successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to complete interview {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to complete interview: {str(exc)}")


# ─────────────────────────────────────────────
# 9. GET /api/interview/{session_id}/report
# ─────────────────────────────────────────────

@router.get("/report/{session_id}", response_model=dict)
@router.get("/interview/{session_id}/report", response_model=dict)
async def get_report(session_id: str):
    """Get the full interview report data."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        # Verify session exists
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        report = db.get_report(session_id)
        if not report:
            raise HTTPException(
                status_code=404,
                detail="Report not found. Please complete the interview first.",
            )

        report_data = report.get("report_data", "{}")
        if isinstance(report_data, str):
            report_data = json.loads(report_data)

        # Gather evaluations
        evaluations = db.get_session_evaluations(session_id)
        questions = db.get_session_questions(session_id)
        answers = db.get_session_answers(session_id)

        return {
            "session_id": session_id,
            "job_role": session.get("job_role", ""),
            "difficulty": session.get("difficulty", ""),
            "interview_type": session.get("interview_type", ""),
            "started_at": session.get("started_at", ""),
            "completed_at": session.get("completed_at", ""),
            "report": report_data,
            "evaluations": evaluations if evaluations else [],
            "questions": questions if questions else [],
            "answers": answers if answers else [],
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to get report for session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve report: {str(exc)}")


# ─────────────────────────────────────────────
# 10. GET /api/interview/{session_id}/report/download
# ─────────────────────────────────────────────

@router.get("/report/{session_id}/pdf")
@router.get("/interview/{session_id}/report/download")
async def download_report(session_id: str):
    """Download the PDF report for an interview session."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]
        pdf_gen: PDFReportGenerator = services["pdf_gen"]

        # Verify session
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        # Get report from DB
        report = db.get_report(session_id)
        if not report:
            raise HTTPException(
                status_code=404,
                detail="Report not found. Please complete the interview first.",
            )

        pdf_path = report.get("pdf_path", "")

        # If no PDF exists or file was deleted, regenerate it
        if not pdf_path or not os.path.exists(pdf_path):
            logger.info(f"PDF not found, regenerating for session {session_id}")
            report_data = report.get("report_data", "{}")
            if isinstance(report_data, str):
                report_data = json.loads(report_data)

            os.makedirs(settings.REPORTS_DIR, exist_ok=True)
            questions = db.get_session_questions(session_id)
            evaluations = db.get_session_evaluations(session_id)
            pdf_path = pdf_gen.generate_report(
                report_data=report_data,
                session_data={
                    "session": session,
                    "questions": questions,
                    "evaluations": evaluations,
                },
            )
            db.update_report_pdf_path(session_id, pdf_path)

        if not os.path.exists(pdf_path):
            raise HTTPException(status_code=500, detail="Failed to generate PDF report")

        job_role = session.get("job_role", "Interview").replace(" ", "_")
        download_filename = f"Interview_Report_{job_role}_{session_id[:8]}.pdf"

        return FileResponse(
            path=pdf_path,
            filename=download_filename,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{download_filename}"'},
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to download report for session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to download report: {str(exc)}")


# ─────────────────────────────────────────────
# 11. GET /api/interviews
# ─────────────────────────────────────────────

@router.get("/interviews", response_model=dict)
async def list_interviews(
    status: Optional[str] = Query(None, description="Filter by status: in_progress, completed"),
    job_role: Optional[str] = Query(None, description="Filter by job role"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
):
    """List all interview sessions with optional filtering."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        sessions = db.get_all_interview_sessions(
            status=status,
            job_role=job_role,
            limit=limit,
            offset=offset,
        )

        result = []
        for session in sessions:
            # Get evaluation summary for each session
            evaluations = db.get_session_evaluations(session.get("id", ""))
            avg_score = 0.0
            if evaluations:
                scores = [
                    e.get("overall_score", 0)
                    for e in evaluations
                    if e.get("overall_score") is not None
                ]
                avg_score = round(sum(scores) / max(len(scores), 1), 1)

            result.append({
                "session_id": session.get("id", ""),
                "resume_id": session.get("resume_id", ""),
                "job_role": session.get("job_role", ""),
                "difficulty": session.get("difficulty", ""),
                "interview_type": session.get("interview_type", ""),
                "num_questions": session.get("num_questions", 0),
                "status": session.get("status", ""),
                "started_at": session.get("started_at", ""),
                "completed_at": session.get("completed_at", ""),
                "average_score": avg_score,
            })

        total_count = db.count_interview_sessions(status=status, job_role=job_role)

        return {
            "interviews": result,
            "total": total_count,
            "limit": limit,
            "offset": offset,
        }

    except Exception as exc:
        logger.error(f"Failed to list interviews: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to list interviews: {str(exc)}")


# ─────────────────────────────────────────────
# 12. GET /api/dashboard/stats
# ─────────────────────────────────────────────

@router.get("/dashboard/stats", response_model=dict)
async def get_dashboard_stats():
    """Get aggregated dashboard statistics."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        stats = db.get_dashboard_stats()

        return {
            "total_interviews": stats.get("total_interviews", 0),
            "completed_interviews": stats.get("completed_interviews", 0),
            "in_progress_interviews": stats.get("in_progress_interviews", 0),
            "total_resumes": stats.get("total_resumes", 0),
            "average_score": round(stats.get("average_score", 0.0), 1),
            "total_questions_answered": stats.get("total_questions_answered", 0),
            "highest_score": round(stats.get("highest_score", 0.0), 1),
            "lowest_score": round(stats.get("lowest_score", 0.0), 1),
            "recent_interviews": stats.get("recent_interviews", []),
            "score_distribution": stats.get("score_distribution", {}),
            "role_distribution": stats.get("role_distribution", {}),
            "difficulty_distribution": stats.get("difficulty_distribution", {}),
        }

    except Exception as exc:
        logger.error(f"Failed to get dashboard stats: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve dashboard stats: {str(exc)}")


# ─────────────────────────────────────────────
# 13. DELETE /api/interview/{session_id}
# ─────────────────────────────────────────────

@router.delete("/interview/{session_id}", response_model=dict)
async def delete_interview(session_id: str):
    """Delete an interview session and all associated data."""
    try:
        services = get_services()
        db: DatabaseService = services["db"]

        # Verify session exists
        session = db.get_interview_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Interview session not found: {session_id}")

        # Delete associated PDF report file if it exists
        report = db.get_report(session_id)
        if report:
            pdf_path = report.get("pdf_path", "")
            if pdf_path and os.path.exists(pdf_path):
                try:
                    os.remove(pdf_path)
                    logger.info(f"Deleted PDF report: {pdf_path}")
                except OSError as rm_err:
                    logger.warning(f"Could not delete PDF file {pdf_path}: {rm_err}")

        # Delete from database (cascading)
        db.delete_interview_session(session_id)

        logger.info(f"Interview session deleted: {session_id}")

        return {
            "session_id": session_id,
            "message": "Interview session deleted successfully",
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to delete session {session_id}: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(exc)}")
