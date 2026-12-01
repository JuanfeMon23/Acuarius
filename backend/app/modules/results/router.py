"""Resultados: rutas HTTP (la logica vive en `controller.py`)."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.core.http import client_ip
from app.core.permissions import CanDownloadResults, CanViewResults
from app.modules.account.deps import CurrentPatient
from app.modules.results.dependencies import ResultsControllerDep

router = APIRouter(tags=["resultados"])

OrderNumber = Annotated[str, Path(pattern=r"^[A-Za-z0-9._-]{1,40}$")]
PatientIdQuery = Annotated[uuid.UUID | None, Query()]


@router.get("")
async def list_results(
    request: Request,
    controller: ResultsControllerDep,
    current_patient: CurrentPatient,
    user: CanViewResults,
    patient_id: PatientIdQuery = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1)] = 10,
) -> dict:
    return await controller.list_results(
        current_patient, user, patient_id, page, page_size, client_ip(request)
    )


@router.get("/{order_number}")
async def get_result(
    order_number: OrderNumber,
    request: Request,
    controller: ResultsControllerDep,
    current_patient: CurrentPatient,
    user: CanViewResults,
    patient_id: PatientIdQuery = None,
) -> dict:
    return await controller.get_result(
        current_patient, user, patient_id, order_number, client_ip(request)
    )


@router.get("/{order_number}/report.pdf")
async def download_report(
    order_number: OrderNumber,
    request: Request,
    controller: ResultsControllerDep,
    current_patient: CurrentPatient,
    user: CanDownloadResults,
    patient_id: PatientIdQuery = None,
) -> StreamingResponse:
    upstream = await controller.open_report(
        current_patient, user, patient_id, order_number, client_ip(request)
    )
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", order_number)
    return StreamingResponse(
        upstream.aiter_bytes(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="resultados-{safe}.pdf"'
        },
        background=BackgroundTask(upstream.aclose),
    )
