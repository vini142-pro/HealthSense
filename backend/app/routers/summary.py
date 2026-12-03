"""Doctor-visit summary PDF export endpoint."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import TriageSession
from app.models.schemas import TriageResult
from app.services.summary_pdf import generate_doctor_summary_pdf
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/summary",
    tags=["summary"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.post("/pdf")
def export_stateless_summary_pdf(result: TriageResult) -> Response:
    """Generate PDF directly from a client-held TriageResult (used in Privacy Mode)."""
    pdf_bytes = generate_doctor_summary_pdf(result)
    filename = f"healthsense-summary-{result.session_id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{session_id}/pdf")
def export_summary_pdf(
    session_id: str,
    db: Session = Depends(get_db),
) -> Response:
    """Generate and return a downloadable PDF doctor-visit summary."""
    session = db.get(TriageSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")
    if not session.result_payload:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete follow-up questions before exporting summary PDF.",
        )

    result = TriageResult.model_validate(session.result_payload)
    pdf_bytes = generate_doctor_summary_pdf(result)
    filename = f"healthsense-summary-{session_id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
