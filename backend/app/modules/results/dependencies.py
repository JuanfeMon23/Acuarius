"""Dependencias del modulo de resultados."""

from typing import Annotated

from fastapi import Depends

from app.core.incubus import Incubus
from app.modules.account.deps import Session
from app.modules.results.controller import ResultsController


def get_results_controller(session: Session, incubus: Incubus) -> ResultsController:
    return ResultsController(session, incubus)


ResultsControllerDep = Annotated[ResultsController, Depends(get_results_controller)]
