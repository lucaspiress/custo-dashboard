from fastapi import APIRouter, Depends

import dashboards_store
from deps import usuario_atual

router = APIRouter(prefix="/api", tags=["compartilhados"])


@router.get("/dashboards/compartilhados")
def listar(usuario: dict = Depends(usuario_atual)) -> list[dict]:
    """Lista dashboards com eh_interno=true respeitando o escopo do usuário."""
    escopo_cliente = usuario["id"] if usuario.get("papel") == "cliente" else None
    return dashboards_store.listar_internos(cliente_usuario_id=escopo_cliente)
