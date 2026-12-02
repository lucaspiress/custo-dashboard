from fastapi import APIRouter, Depends

import audit_store
from deps import admin_obrigatorio

router = APIRouter(prefix="/api", tags=["audit-log"])


@router.get("/audit-log")
def listar(evento: str | None = None, limit: int = 100, offset: int = 0,
           usuario: dict = Depends(admin_obrigatorio)) -> list[dict]:
    return audit_store.listar(evento=evento, limit=limit, offset=offset)
