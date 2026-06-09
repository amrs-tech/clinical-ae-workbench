from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import Response

from app.api.dependencies import enforce_no_pii
from app.models.schemas import ReportExportRequest
from app.services.report_service import ReportService


router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/excel")
async def download_excel_report(payload: ReportExportRequest):
    enforce_no_pii(payload)
    export = await ReportService().export_excel(payload)
    return _download_response(export.content, export.filename, export.media_type)


@router.post("/pdf")
async def download_pdf_report(payload: ReportExportRequest):
    enforce_no_pii(payload)
    export = await ReportService().export_pdf(payload)
    return _download_response(export.content, export.filename, export.media_type)


def _download_response(content: bytes, filename: str, media_type: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
