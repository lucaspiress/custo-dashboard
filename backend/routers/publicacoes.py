from fastapi import APIRouter, Depends, HTTPException

import dashboards_store
import publicacoes_store
from deps import exigir_projeto, usuario_atual

router = APIRouter(prefix="/api", tags=["publicacoes"])


def _dashboard_ou_404(dbid: int, usuario: dict) -> dict:
    dashboard = dashboards_store.obter_dashboard_por_id(dbid)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard não encontrado.")
    try:
        exigir_projeto(usuario, int(dashboard["projeto_id"]))
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail="Dashboard não encontrado.") from exc
        raise
    return dashboard


def _publicacao_ou_404(pid: int, usuario: dict) -> dict:
    publicacao = publicacoes_store.obter(pid)
    if publicacao is None:
        raise HTTPException(status_code=404, detail="Publicação não encontrada.")
    try:
        _dashboard_ou_404(int(publicacao["dashboard_id"]), usuario)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail="Publicação não encontrada.") from exc
        raise
    return publicacao


@router.post("/dashboards/{dbid}/publicar")
def publicar(dbid: int, usuario: dict = Depends(usuario_atual)) -> dict:
    _dashboard_ou_404(dbid, usuario)
    publicacao = publicacoes_store.criar(dbid, usuario["id"])
    return {"token": publicacao["token"], "url_publica": f"/p/{publicacao['token']}"}


@router.get("/publicacoes/{pid}")
def obter(pid: int, usuario: dict = Depends(usuario_atual)) -> dict:
    publicacao = _publicacao_ou_404(pid, usuario)
    # não expõe o token em plain
    return {
        "id": publicacao["id"],
        "dashboard_id": publicacao["dashboard_id"],
        "revogado_em": publicacao.get("revogado_em"),
        "criado_em": publicacao.get("criado_em"),
        "criado_por": publicacao.get("criado_por"),
    }


@router.delete("/publicacoes/{pid}", status_code=204)
def revogar(pid: int, usuario: dict = Depends(usuario_atual)) -> None:
    _publicacao_ou_404(pid, usuario)
    if not publicacoes_store.revogar(pid):
        raise HTTPException(status_code=404, detail="Publicação não encontrada ou já revogada.")
