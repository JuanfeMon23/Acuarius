"""Utilidades HTTP genericas compartidas por los routers."""

from typing import overload

from fastapi import Request


@overload
def client_ip(request: Request) -> str | None: ...
@overload
def client_ip(request: Request, default: str) -> str: ...
def client_ip(request: Request, default: str | None = None) -> str | None:
    """IP del cliente, o `default` si la conexion no la informa."""
    return request.client.host if request.client else default
