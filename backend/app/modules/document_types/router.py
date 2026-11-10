"""`GET /api/v1/document-types`: catalogo de Leo para formularios (publico: la
activacion ocurre antes de iniciar sesion). El frontend no habla con Leo."""

from fastapi import APIRouter, Response

from app.core.document_types import DocumentTypeOut, DocumentTypesDep

router = APIRouter(tags=["tipos de documento"])


@router.get("", response_model=list[DocumentTypeOut])
async def list_document_types(
    document_types: DocumentTypesDep, response: Response
) -> list[DocumentTypeOut]:
    """Tipos de documento activos, ordenados. Cacheable 60 s."""
    items = await document_types.list_active()
    response.headers["Cache-Control"] = "public, max-age=60"
    return items
