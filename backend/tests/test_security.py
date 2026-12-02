import os
from datetime import datetime, timedelta, timezone
import jwt
import pytest
from fastapi import Response

import security


def test_producao_vercel_segredo_ausente_falha_explicita(monkeypatch):
    monkeypatch.setenv("VERCEL", "true")
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        security.criar_token(1)

    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        security.ler_token("token.fake.qualquer")


def test_producao_vercel_segredo_curto_falha_explicita(monkeypatch):
    monkeypatch.setenv("VERCEL", "true")
    monkeypatch.setenv("SESSION_SECRET", "curto_menos_de_32_chars")

    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        security.criar_token(1)


def test_producao_render_segredo_ausente_falha_explicita(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("SESSION_SECRET", "")

    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        security.criar_token(1)


def test_producao_segredo_valido_sucesso(monkeypatch):
    segredo_seguro = "uma-chave-longa-e-segura-com-mais-de-32-caracteres-12345"
    monkeypatch.setenv("VERCEL", "true")
    monkeypatch.setenv("SESSION_SECRET", segredo_seguro)

    token = security.criar_token(42)
    assert token is not None
    assert isinstance(token, str)

    user_id = security.ler_token(token)
    assert user_id == 42


def test_desenvolvimento_segredo_ausente_fallback_permitido(monkeypatch, capsys):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    token = security.criar_token(100)
    assert token is not None
    captured = capsys.readouterr()
    assert "Aviso: SESSION_SECRET ausente ou curta" in captured.out

    user_id = security.ler_token(token)
    assert user_id == 100


def test_token_adulterado_rejeitado(monkeypatch):
    segredo = "segredo-extenso-para-teste-de-tampering-1234567890"
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("SESSION_SECRET", segredo)

    token = security.criar_token(7)
    partes = token.split(".")
    assert len(partes) == 3

    # Adulterar assinatura
    token_adulterado = f"{partes[0]}.{partes[1]}.assinatura_invalida"
    assert security.ler_token(token_adulterado) is None


def test_token_expirado_rejeitado(monkeypatch):
    segredo = "segredo-extenso-para-teste-de-expiracao-1234567890"
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("SESSION_SECRET", segredo)

    passado = datetime.now(timezone.utc) - timedelta(days=2)
    token_expirado = jwt.encode(
        {"sub": "88", "iat": passado - timedelta(days=7), "exp": passado},
        segredo,
        algorithm="HS256",
    )

    assert security.ler_token(token_expirado) is None


def test_definir_e_limpar_cookie(monkeypatch):
    segredo = "segredo-extenso-para-teste-de-cookies-1234567890"
    monkeypatch.setenv("VERCEL", "true")
    monkeypatch.setenv("SESSION_SECRET", segredo)

    resposta = Response()
    security.definir_cookie(resposta, 50)
    set_cookie = resposta.headers.get("set-cookie", "")
    assert security.SESSION_COOKIE in set_cookie
    assert "Secure" in set_cookie
    assert "HttpOnly" in set_cookie

    resposta_logout = Response()
    security.limpar_cookie(resposta_logout)
    logout_cookie = resposta_logout.headers.get("set-cookie", "")
    assert security.SESSION_COOKIE in logout_cookie
