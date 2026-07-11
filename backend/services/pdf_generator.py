"""
PDF Report Generator - Professional Interview Performance Reports

Generates polished PDF reports using ReportLab with IBM-inspired branding.
Includes score breakdowns, strengths/weaknesses, question-by-question detail,
learning roadmap, and recommended topics.
"""

import os
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics import renderPDF

from backend.config import get_settings
from backend.services.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

# ---------------------------------------------------------------------------
# IBM-inspired colour palette
# ---------------------------------------------------------------------------
IBM_BLUE = colors.HexColor("#0f62fe")
IBM_DARK_BLUE = colors.HexColor("#002d9c")
IBM_LIGHT_BLUE = colors.HexColor("#d0e2ff")
IBM_GREY = colors.HexColor("#525252")
IBM_LIGHT_GREY = colors.HexColor("#f4f4f4")
IBM_GREEN = colors.HexColor("#198038")
IBM_ORANGE = colors.HexColor("#eb6200")
IBM_RED = colors.HexColor("#da1e28")
WHITE = colors.white
BLACK = colors.black

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 0.75 * inch
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN


class PDFReportGenerator:
    """Generates professional PDF interview performance reports."""

    def __init__(self) -> None:
        self.styles = getSampleStyleSheet()
        self._register_custom_styles()
        logger.info("PDFReportGenerator initialised.")

    # ==================================================================
    # Public API
    # ==================================================================

    def generate_report(
        self,
        report_data: dict[str, Any],
        session_data: dict[str, Any],
    ) -> str:
        """Build a complete PDF report and return the file path.

        Args:
            report_data: Report record dict (scores, strengths, etc.).
            session_data: dict containing ``session``, ``questions``,
                          and ``evaluations`` sub-dicts/lists.

        Returns:
            Absolute path to the generated PDF file.
        """
        # Ensure output directory exists
        reports_dir = os.path.abspath(settings.REPORTS_DIR)
        os.makedirs(reports_dir, exist_ok=True)

        session_id = report_data.get("session_id", "unknown")
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"report_{session_id}_{timestamp}.pdf"
        filepath = os.path.join(reports_dir, filename)

        logger.info("Generating PDF report at '%s'.", filepath)

        # Build document
        doc = BaseDocTemplate(
            filepath,
            pagesize=A4,
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=1.2 * inch,
            bottomMargin=0.8 * inch,
            title="Interview Performance Report",
            author="Interview Trainer Agent",
        )

        # Frames & page templates
        frame = Frame(
            doc.leftMargin,
            doc.bottomMargin,
            CONTENT_WIDTH,
            PAGE_HEIGHT - doc.topMargin - doc.bottomMargin,
            id="main",
        )
        template = PageTemplate(
            id="main",
            frames=[frame],
            onPage=lambda canvas, doc_: self._on_page(canvas, doc_, report_data),
        )
        doc.addPageTemplates([template])

        # Build flowable elements
        elements: list[Any] = []
        elements.append(Spacer(1, 0.1 * inch))

        self._create_title_section(elements, report_data, session_data)
        self._create_overall_score_section(elements, report_data)
        self._create_scores_section(elements, report_data)
        self._create_strengths_weaknesses(elements, report_data)
        self._create_summary_section(elements, report_data)
        self._create_question_details(elements, session_data)
        self._create_learning_roadmap(elements, report_data)
        self._create_recommended_topics(elements, report_data)

        # Render
        try:
            doc.build(elements)
            logger.info("PDF report successfully written to '%s'.", filepath)
        except Exception:
            logger.exception("Failed to build PDF document.")
            raise

        return filepath

    # ==================================================================
    # Page-level callbacks (header / footer)
    # ==================================================================

    def _on_page(self, canvas: Any, doc: Any, report_data: dict[str, Any]) -> None:
        """Draw header and footer on every page."""
        self._create_header(canvas, doc, report_data)
        self._create_footer(canvas, doc)

    def _create_header(self, canvas: Any, doc: Any, report_data: dict[str, Any]) -> None:
        """IBM-styled header band with title."""
        canvas.saveState()

        # Blue header band
        header_height = 0.9 * inch
        canvas.setFillColor(IBM_BLUE)
        canvas.rect(0, PAGE_HEIGHT - header_height, PAGE_WIDTH, header_height, fill=True, stroke=False)

        # Title text
        canvas.setFillColor(WHITE)
        canvas.setFont("Helvetica-Bold", 18)
        canvas.drawString(MARGIN, PAGE_HEIGHT - 0.45 * inch, "Interview Performance Report")

        # Subtitle
        canvas.setFont("Helvetica", 10)
        canvas.drawString(MARGIN, PAGE_HEIGHT - 0.7 * inch, "Powered by IBM Granite AI")

        # Page number on the right
        canvas.setFont("Helvetica", 9)
        page_num = canvas.getPageNumber()
        canvas.drawRightString(
            PAGE_WIDTH - MARGIN,
            PAGE_HEIGHT - 0.7 * inch,
            f"Page {page_num}",
        )

        canvas.restoreState()

    def _create_footer(self, canvas: Any, doc: Any) -> None:
        """Footer with branding."""
        canvas.saveState()

        # Thin line
        canvas.setStrokeColor(IBM_GREY)
        canvas.setLineWidth(0.5)
        y = 0.55 * inch
        canvas.line(MARGIN, y, PAGE_WIDTH - MARGIN, y)

        # Footer text
        canvas.setFillColor(IBM_GREY)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(
            MARGIN,
            0.38 * inch,
            "Generated by Interview Trainer Agent  |  Powered by IBM Granite",
        )
        canvas.drawRightString(
            PAGE_WIDTH - MARGIN,
            0.38 * inch,
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        )

        canvas.restoreState()

    # ==================================================================
    # Content sections (flowables)
    # ==================================================================

    def _create_title_section(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
        session_data: dict[str, Any],
    ) -> None:
        """Candidate info table: role, difficulty, date, total questions."""
        session = session_data.get("session", {})
        info_data = [
            ["Job Role", session.get("job_role", report_data.get("job_role", "N/A"))],
            ["Difficulty", session.get("difficulty", "N/A").capitalize()],
            ["Interview Type", session.get("interview_type", "N/A").capitalize()],
            ["Total Questions", str(session.get("total_questions", "N/A"))],
            ["Date", self._format_date(session.get("start_time", ""))],
        ]
        table = Table(info_data, colWidths=[1.8 * inch, 4.0 * inch])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), IBM_LIGHT_GREY),
            ("TEXTCOLOR", (0, 0), (0, -1), IBM_DARK_BLUE),
            ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 10),
            ("FONT", (1, 0), (1, -1), "Helvetica", 10),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, IBM_LIGHT_GREY),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 0.25 * inch))

    def _create_overall_score_section(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Prominent overall score display."""
        overall = report_data.get("overall_score", 0.0)
        try:
            overall = float(overall)
        except (ValueError, TypeError):
            overall = 0.0

        # Colour based on score
        if overall >= 7.5:
            score_color = IBM_GREEN
            label = "Excellent"
        elif overall >= 5.0:
            score_color = IBM_BLUE
            label = "Good"
        elif overall >= 3.0:
            score_color = IBM_ORANGE
            label = "Needs Improvement"
        else:
            score_color = IBM_RED
            label = "Poor"

        # Drawing for the score circle
        drawing = Drawing(CONTENT_WIDTH, 80)
        # Background rectangle
        drawing.add(Rect(0, 0, CONTENT_WIDTH, 80, fillColor=IBM_LIGHT_GREY, strokeColor=None))
        # Score text
        drawing.add(String(
            CONTENT_WIDTH / 2 - 30, 30,
            f"{overall:.1f} / 10",
            fontSize=28,
            fontName="Helvetica-Bold",
            fillColor=score_color,
        ))
        # Label
        drawing.add(String(
            CONTENT_WIDTH / 2 - 25, 10,
            label,
            fontSize=12,
            fontName="Helvetica",
            fillColor=IBM_GREY,
        ))
        # Heading
        drawing.add(String(
            CONTENT_WIDTH / 2 - 40, 60,
            "Overall Score",
            fontSize=14,
            fontName="Helvetica-Bold",
            fillColor=IBM_DARK_BLUE,
        ))

        elements.append(drawing)
        elements.append(Spacer(1, 0.2 * inch))

    def _create_scores_section(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Score breakdown with horizontal bars for each dimension."""
        elements.append(Paragraph("Score Breakdown", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.1 * inch))

        dimensions = [
            ("Technical Accuracy", report_data.get("technical_score", report_data.get("technical_accuracy", 5.0))),
            ("Communication", report_data.get("communication_score", report_data.get("communication", 5.0))),
            ("Grammar", report_data.get("grammar_score", report_data.get("grammar", 5.0))),
            ("Confidence", report_data.get("confidence_score", report_data.get("confidence", 5.0))),
            ("Problem Solving", report_data.get("problem_solving", 5.0)),
            ("Completeness", report_data.get("completeness", 5.0)),
            ("Professionalism", report_data.get("professionalism_score", report_data.get("professionalism", 5.0))),
            ("STAR Method", report_data.get("star_method", 5.0)),
        ]

        bar_max_width = 3.2 * inch
        bar_height = 14

        for dim_name, raw_score in dimensions:
            try:
                score = max(0.0, min(10.0, float(raw_score)))
            except (ValueError, TypeError):
                score = 5.0
            ratio = score / 10.0

            # Select bar colour
            if score >= 7.5:
                bar_color = IBM_GREEN
            elif score >= 5.0:
                bar_color = IBM_BLUE
            elif score >= 3.0:
                bar_color = IBM_ORANGE
            else:
                bar_color = IBM_RED

            drawing = Drawing(CONTENT_WIDTH, bar_height + 6)
            # Label
            drawing.add(String(0, 3, dim_name, fontSize=9, fontName="Helvetica", fillColor=IBM_GREY))
            # Background bar
            bar_x = 2.2 * inch
            drawing.add(Rect(bar_x, 0, bar_max_width, bar_height, fillColor=IBM_LIGHT_GREY, strokeColor=None))
            # Filled bar
            if ratio > 0:
                drawing.add(Rect(bar_x, 0, bar_max_width * ratio, bar_height, fillColor=bar_color, strokeColor=None))
            # Score label
            drawing.add(String(
                bar_x + bar_max_width + 8, 2,
                f"{score:.1f}",
                fontSize=9,
                fontName="Helvetica-Bold",
                fillColor=IBM_GREY,
            ))
            elements.append(drawing)

        elements.append(Spacer(1, 0.25 * inch))

    def _create_strengths_weaknesses(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Strengths and Areas for Improvement sections."""
        # Strengths
        strengths = self._ensure_list(report_data.get("strengths", []))
        elements.append(Paragraph("Strengths", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.05 * inch))
        if strengths:
            for item in strengths:
                elements.append(Paragraph(
                    f'<font color="#198038">\u2713</font>  {self._escape(str(item))}',
                    self.styles["BulletItem"],
                ))
        else:
            elements.append(Paragraph("No specific strengths identified yet.", self.styles["BodyCustom"]))
        elements.append(Spacer(1, 0.15 * inch))

        # Weaknesses
        weaknesses = self._ensure_list(report_data.get("weaknesses", []))
        elements.append(Paragraph("Areas for Improvement", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.05 * inch))
        if weaknesses:
            for item in weaknesses:
                elements.append(Paragraph(
                    f'<font color="#eb6200">\u2022</font>  {self._escape(str(item))}',
                    self.styles["BulletItem"],
                ))
        else:
            elements.append(Paragraph("No specific weaknesses identified.", self.styles["BodyCustom"]))
        elements.append(Spacer(1, 0.2 * inch))

    def _create_summary_section(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Summary paragraph."""
        summary = report_data.get("summary", "")
        if summary:
            elements.append(Paragraph("Summary", self.styles["SectionHeading"]))
            elements.append(Spacer(1, 0.05 * inch))
            elements.append(Paragraph(self._escape(str(summary)), self.styles["BodyCustom"]))
            elements.append(Spacer(1, 0.2 * inch))

    def _create_question_details(
        self,
        elements: list[Any],
        session_data: dict[str, Any],
    ) -> None:
        """Question-by-question breakdown table."""
        questions = session_data.get("questions", [])
        evaluations = session_data.get("evaluations", [])

        if not questions:
            return

        elements.append(PageBreak())
        elements.append(Paragraph("Question-by-Question Breakdown", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.1 * inch))

        # Build an evaluation lookup by matching question order
        eval_by_question: dict[int, dict[str, Any]] = {}
        for ev in evaluations:
            # Try to match via answer -> question relationship or index
            pass

        # Sort questions by number
        sorted_questions = sorted(questions, key=lambda q: q.get("question_number", 0))

        for idx, q in enumerate(sorted_questions):
            q_num = q.get("question_number", idx + 1)
            q_text = q.get("question_text", "N/A")
            q_type = q.get("question_type", "N/A")
            q_diff = q.get("difficulty", "N/A")

            # Find matching evaluation
            matching_eval: dict[str, Any] = {}
            for ev in evaluations:
                # Evaluations are stored per answer; for now match by index order
                if evaluations.index(ev) == idx:
                    matching_eval = ev
                    break

            eval_score = matching_eval.get("overall_score", "N/A")
            if isinstance(eval_score, (int, float)):
                eval_score_str = f"{eval_score:.1f}"
            else:
                eval_score_str = str(eval_score)

            # Question header
            elements.append(Paragraph(
                f'<b>Question {q_num}</b>  '
                f'<font color="#525252">[{q_type.capitalize()} | {q_diff.capitalize()}]</font>  '
                f'<font color="#0f62fe">Score: {eval_score_str}/10</font>',
                self.styles["QuestionHeader"],
            ))
            elements.append(Paragraph(self._escape(str(q_text)), self.styles["BodyCustom"]))

            # Evaluation detail if available
            if matching_eval:
                detail_data = [
                    ["Technical", self._score_str(matching_eval.get("technical_accuracy")),
                     "Communication", self._score_str(matching_eval.get("communication"))],
                    ["Grammar", self._score_str(matching_eval.get("grammar")),
                     "Confidence", self._score_str(matching_eval.get("confidence"))],
                    ["Problem Solving", self._score_str(matching_eval.get("problem_solving")),
                     "Completeness", self._score_str(matching_eval.get("completeness"))],
                    ["Professionalism", self._score_str(matching_eval.get("professionalism")),
                     "STAR Method", self._score_str(matching_eval.get("star_method"))],
                ]
                detail_table = Table(
                    detail_data,
                    colWidths=[1.5 * inch, 0.8 * inch, 1.5 * inch, 0.8 * inch],
                )
                detail_table.setStyle(TableStyle([
                    ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
                    ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 8),
                    ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 8),
                    ("TEXTCOLOR", (1, 0), (1, -1), IBM_BLUE),
                    ("TEXTCOLOR", (3, 0), (3, -1), IBM_BLUE),
                    ("BACKGROUND", (0, 0), (-1, -1), IBM_LIGHT_GREY),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e0e0e0")),
                ]))
                elements.append(detail_table)

                # Feedback
                fb = matching_eval.get("feedback", "")
                if fb:
                    elements.append(Spacer(1, 0.05 * inch))
                    elements.append(Paragraph(
                        f'<i><font color="#525252">Feedback: {self._escape(str(fb))}</font></i>',
                        self.styles["BodyCustom"],
                    ))

            elements.append(Spacer(1, 0.15 * inch))

    def _create_learning_roadmap(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Learning Roadmap section."""
        roadmap = self._ensure_list(report_data.get("learning_roadmap", []))
        if not roadmap:
            return

        elements.append(Paragraph("Learning Roadmap", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.05 * inch))
        for idx, item in enumerate(roadmap, 1):
            elements.append(Paragraph(
                f'<font color="#0f62fe"><b>{idx}.</b></font>  {self._escape(str(item))}',
                self.styles["BulletItem"],
            ))
        elements.append(Spacer(1, 0.2 * inch))

    def _create_recommended_topics(
        self,
        elements: list[Any],
        report_data: dict[str, Any],
    ) -> None:
        """Recommended Topics section."""
        topics = self._ensure_list(report_data.get("recommended_topics", []))
        if not topics:
            return

        elements.append(Paragraph("Recommended Topics", self.styles["SectionHeading"]))
        elements.append(Spacer(1, 0.05 * inch))
        for topic in topics:
            elements.append(Paragraph(
                f'<font color="#002d9c">\u25B8</font>  {self._escape(str(topic))}',
                self.styles["BulletItem"],
            ))
        elements.append(Spacer(1, 0.2 * inch))

    # ==================================================================
    # Style registration
    # ==================================================================

    def _register_custom_styles(self) -> None:
        """Add project-specific paragraph styles."""
        self.styles.add(ParagraphStyle(
            name="SectionHeading",
            parent=self.styles["Heading2"],
            fontSize=14,
            textColor=IBM_DARK_BLUE,
            spaceAfter=4,
            spaceBefore=8,
            fontName="Helvetica-Bold",
        ))
        self.styles.add(ParagraphStyle(
            name="BodyCustom",
            parent=self.styles["Normal"],
            fontSize=10,
            leading=14,
            textColor=IBM_GREY,
            alignment=TA_JUSTIFY,
            fontName="Helvetica",
        ))
        self.styles.add(ParagraphStyle(
            name="BulletItem",
            parent=self.styles["Normal"],
            fontSize=10,
            leading=14,
            leftIndent=12,
            spaceAfter=4,
            textColor=IBM_GREY,
            fontName="Helvetica",
        ))
        self.styles.add(ParagraphStyle(
            name="QuestionHeader",
            parent=self.styles["Normal"],
            fontSize=11,
            leading=16,
            spaceBefore=6,
            spaceAfter=4,
            textColor=BLACK,
            fontName="Helvetica-Bold",
        ))

    # ==================================================================
    # Utilities
    # ==================================================================

    @staticmethod
    def _escape(text: str) -> str:
        """Escape XML special characters for ReportLab Paragraph."""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    @staticmethod
    def _ensure_list(value: Any) -> list[Any]:
        """Coerce value to a list."""
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            try:
                import json
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except (ValueError, TypeError):
                pass
            if value.strip():
                return [value]
        return []

    @staticmethod
    def _score_str(value: Any) -> str:
        """Format a score value for display."""
        if value is None:
            return "N/A"
        try:
            return f"{float(value):.1f}"
        except (ValueError, TypeError):
            return str(value)

    @staticmethod
    def _format_date(value: Any) -> str:
        """Format a datetime or ISO string for display."""
        if not value:
            return "N/A"
        if isinstance(value, datetime):
            return value.strftime("%B %d, %Y at %H:%M UTC")
        if isinstance(value, str):
            try:
                dt = datetime.fromisoformat(value)
                return dt.strftime("%B %d, %Y at %H:%M UTC")
            except (ValueError, TypeError):
                return value
        return str(value)
