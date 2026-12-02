import audit_store


def _login(cliente, username="admin", senha="admin123456"):
    resposta = cliente.post("/api/auth/login", json={"username": username, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_registrar_e_listar(cliente, admin):
    audit_store.registrar("teste_evento", admin["id"], 1, "dashboard", {"k": "v"})
    audit_store.registrar("outro_evento", admin["id"], 2, "dashboard")
    lista = cliente.get("/api/audit-log").json()
    assert len(lista) == 2
    assert any(e["evento"] == "teste_evento" for e in lista)


def test_filtrar_por_evento(cliente, admin):
    audit_store.registrar("evento_a", admin["id"], 1, "dashboard")
    audit_store.registrar("evento_b", admin["id"], 2, "dashboard")
    lista = cliente.get("/api/audit-log?evento=evento_a").json()
    assert len(lista) == 1
    assert lista[0]["evento"] == "evento_a"


def test_metadata_json(cliente, admin):
    audit_store.registrar("evento_meta", admin["id"], 1, "dashboard", {"campo": "valor"})
    lista = cliente.get("/api/audit-log?evento=evento_meta").json()
    assert lista[0]["metadata_json"]["campo"] == "valor"


def test_audit_sem_login_401(cliente):
    resposta = cliente.get("/api/audit-log")
    assert resposta.status_code == 401
    corpo = resposta.json()
    assert "detail" in corpo
    assert not isinstance(corpo, list)


def test_audit_rbac_usuario_403(cliente, admin):
    audit_store.registrar("evento_privado", admin["id"], 1, "dashboard", {"sigilo": "alto"})
    cliente.post("/api/users", json={"nome": "Consultor", "username": "consultor1", "senha": "senha12345", "papel": "usuario"})
    _login(cliente, "consultor1", "senha12345")

    resposta = cliente.get("/api/audit-log")
    assert resposta.status_code == 403
    corpo = resposta.json()
    assert corpo == {"detail": "Acesso restrito a administradores."}
    assert "evento_privado" not in str(corpo)


def test_audit_rbac_cliente_403(cliente, admin):
    audit_store.registrar("evento_privado", admin["id"], 1, "dashboard", {"sigilo": "alto"})
    cliente.post("/api/users", json={"nome": "Cliente Externo", "username": "cliente1", "senha": "senha12345", "papel": "cliente"})
    _login(cliente, "cliente1", "senha12345")

    resposta = cliente.get("/api/audit-log")
    assert resposta.status_code == 403
    corpo = resposta.json()
    assert corpo == {"detail": "Acesso restrito a administradores."}
    assert "evento_privado" not in str(corpo)


def test_audit_rbac_admin_200(cliente, admin):
    audit_store.registrar("evento_admin", admin["id"], 1, "dashboard")
    _login(cliente, "admin", "admin123456")

    resposta = cliente.get("/api/audit-log")
    assert resposta.status_code == 200
    lista = resposta.json()
    assert isinstance(lista, list)
    assert any(e["evento"] == "evento_admin" for e in lista)
