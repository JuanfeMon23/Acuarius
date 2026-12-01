"""Dependencias del modulo familia."""

from typing import Annotated

from fastapi import Depends

from app.core.document_types import DocumentTypesDep
from app.modules.account.deps import Session
from app.modules.family.controller import FamilyController
from app.modules.family.names import DisplayNamesDep


def get_family_controller(
    session: Session, names: DisplayNamesDep, document_types: DocumentTypesDep
) -> FamilyController:
    return FamilyController(session, names, document_types)


FamilyControllerDep = Annotated[FamilyController, Depends(get_family_controller)]
