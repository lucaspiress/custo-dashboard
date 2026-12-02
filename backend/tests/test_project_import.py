from fixtures import planilha_base
import projetos_store
import history


def _upload(cliente, *, filename="template.xlsx", data=None, fields=None):
    return cliente.post(
        "/api/projetos/importar",
        files={"arquivo": (filename, data if data is not None else planilha_base().getvalue())},
        data=fields or {},
    )


def _snapshot_database():
    connection = history._conexao()
    try:
        return {
            table: [tuple(row) for row in connection.execute(f"select * from {table} order by id").fetchall()]
            for table in ("projetos", "locais", "itens")
        }
    finally:
        connection.close()


def _create_project_with_local_and_item(cliente, nome="Projeto preexistente"):
    projeto = cliente.post("/api/projetos", json={"nome": nome, "cliente": "Cliente existente"}).json()
    local = cliente.post(
        f"/api/projetos/{projeto['id']}/locais",
        json={"nome": "Local existente", "valor_mensal": 12345, "mao_de_obra": 345},
    ).json()
    item = cliente.post(
        f"/api/projetos/locais/{local['id']}/itens",
        json={"categoria": "CFTV", "cod": "EX-1", "material": "Item existente", "qtd": 2, "valor_unit": 75},
    ).json()
    return projeto, local, item


def test_importa_planilha_com_metadados_e_persiste_em_novo_projeto(cliente, admin):
    existente = _create_project_with_local_and_item(cliente)
    resposta_usuario = cliente.post(
        "/api/users",
        json={"nome": "Cliente Importação", "username": "cliente-importacao", "senha": "senha-importacao-123", "papel": "cliente"},
    )
    assert resposta_usuario.status_code == 200, resposta_usuario.text
    cliente_id = resposta_usuario.json()["id"]
    nome_escolhido = "Cliente X — Filiais 2026"
    response = _upload(
        cliente,
        filename="Orçamento_Original.xlsx",
        fields={"nome": nome_escolhido, "cliente": "Cliente importado", "cliente_usuario_id": str(cliente_id)},
    )

    assert response.status_code == 200, response.text
    imported = response.json()
    assert imported["nome"] == nome_escolhido
    assert imported["id"] != existente[0]["id"]
    projeto = projetos_store.get_projeto(imported["id"])
    assert projeto["cliente"] == "Cliente importado"
    assert projeto["cliente_usuario_id"] == cliente_id

    fresh = cliente.get(f"/api/projetos/{imported['id']}")
    assert fresh.status_code == 200
    dashboard = fresh.json()
    assert dashboard["filename"] == nome_escolhido
    assert [local["resumo"]["local"] for local in dashboard["locais"]] == ["SESC TESTE", "UNIDADE B"]
    local = dashboard["locais"][0]
    assert local["resumo"]["valor_mensal"] == 10000
    assert dashboard["locais"][1]["resumo"]["valor_mensal"] == 6000
    assert [(item["cod"], item["material"], item["qtd"], item["valor_unit"], item["valor_total"])
            for item in dashboard["locais"][1]["itens"]] == [("C1", "Câmera IP 2MP", 2, 850, 1700)]
    assert [(item["cod"], item["material"], item["qtd"], item["valor_unit"], item["valor_total"])
            for item in local["itens"]] == [
                ("A1", "Central de alarme", 1, 1500, 1500),
                ("A2", "Sensor de presença", 8, 120, 960),
                ("C1", "Câmera IP 2MP", 4, 850, 3400),
                ("C2", "DVR 8 canais", 1, 1400, 1400),
            ]
    preservado = cliente.get(f"/api/projetos/{existente[0]['id']}").json()
    assert preservado["filename"] == existente[0]["nome"]
    assert preservado["locais"][0]["resumo"]["local"] == existente[1]["nome"]
    assert preservado["locais"][0]["itens"][0]["material"] == existente[2]["material"]


def test_import_sem_nome_preserva_fallback_e_query_param_e_form_prioritario(cliente, admin):
    fallback = _upload(cliente, filename="Fallback.xlsx")
    query = cliente.post(
        "/api/projetos/importar?nome=Nome%20da%20query",
        files={"arquivo": ("outro.xlsx", planilha_base().getvalue())},
    )
    assert fallback.status_code == 200
    assert fallback.json()["nome"] == "Fallback"
    assert query.status_code == 200
    assert query.json()["nome"] == "Nome da query"
    form_prioritario = cliente.post(
        "/api/projetos/importar?nome=Nome%20da%20query",
        files={"arquivo": ("Orçamento_Original.xlsx", planilha_base().getvalue())},
        data={"nome": "Nome multipart"},
    )
    assert form_prioritario.status_code == 200, form_prioritario.text
    assert form_prioritario.json()["nome"] == "Nome multipart"


def test_import_rejeita_nome_explicitamente_vazio_sem_criar_projeto(cliente, admin):
    antes = len(projetos_store.listar_projetos())
    response = _upload(cliente, fields={"nome": "  "})
    assert response.status_code == 400
    empty = cliente.post(
        "/api/projetos/importar?nome=Nome%20da%20query",
        files={"arquivo": ("NomeFallback.xlsx", planilha_base().getvalue())},
        data={"nome": ""},
    )
    assert empty.status_code == 400
    assert len(projetos_store.listar_projetos()) == antes


def test_import_rejeita_arquivo_invalido_sem_criar_projeto(cliente, admin):
    antes = len(projetos_store.listar_projetos())
    casos = [
        ("arquivo.csv", b"PKsomething"),
        ("arquivo.xlsx", b"conteudo nao xlsx"),
        ("arquivo.xlsx", b"PK\x03\x04isso nao e um zip valido"),
        ("arquivo.xlsx", b""),
        ("arquivo.xlsx", b"PK" + b"x" * (10 * 1024 * 1024)),
    ]
    expected = [400, 400, 400, 400, 413]
    for (filename, data), status in zip(casos, expected):
        response = _upload(cliente, filename=filename, data=data)
        assert response.status_code == status, response.text
    assert projetos_store.listar_projetos() == []
    assert len(projetos_store.listar_projetos()) == antes


def test_import_falha_no_meio_da_persistencia_faz_rollback(cliente, admin, monkeypatch):
    _create_project_with_local_and_item(cliente)
    snapshot_before = _snapshot_database()
    original = projetos_store._isolar_valor
    calls = 0

    def falhar_apos_inserir_local(valor):
        nonlocal calls
        calls += 1
        if calls == 8:
            raise RuntimeError("detalhe interno que nao deve vazar")
        return original(valor)

    monkeypatch.setattr(projetos_store, "_isolar_valor", falhar_apos_inserir_local)
    response = _upload(cliente)
    assert response.status_code == 500
    assert response.json()["detail"] == "Não foi possível importar o projeto."
    assert _snapshot_database() == snapshot_before


def test_import_falha_no_commit_faz_rollback(cliente, admin, monkeypatch):
    _create_project_with_local_and_item(cliente)
    snapshot_before = _snapshot_database()
    connection_factory = projetos_store._conn

    class CommitFailure:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def commit(self):
            raise RuntimeError("falha de commit simulada")

    monkeypatch.setattr(projetos_store, "_conn", lambda: CommitFailure(connection_factory()))
    response = _upload(cliente)
    assert response.status_code == 500
    assert response.json()["detail"] == "Não foi possível importar o projeto."
    assert _snapshot_database() == snapshot_before


def test_import_requer_admin_e_cliente_fica_no_escopo_do_usuario(cliente, admin):
    resposta_usuario = cliente.post(
        "/api/users",
        json={"nome": "Cliente A", "username": "cliente-a", "senha": "senha-cliente-123", "papel": "cliente"},
    )
    assert resposta_usuario.status_code == 200, resposta_usuario.text
    cliente_id = resposta_usuario.json()["id"]
    resposta_outro_usuario = cliente.post(
        "/api/users",
        json={"nome": "Cliente B", "username": "cliente-b", "senha": "senha-cliente-456", "papel": "cliente"},
    )
    assert resposta_outro_usuario.status_code == 200, resposta_outro_usuario.text

    cliente.post("/api/auth/logout")
    assert _upload(cliente).status_code == 401
    login = cliente.post("/api/auth/login", json={"username": "cliente-a", "senha": "senha-cliente-123"})
    assert login.status_code == 200
    assert _upload(cliente).status_code == 403
    assert projetos_store.listar_projetos() == []

    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "admin", "senha": "admin123456"}).status_code == 200
    imported = _upload(cliente, fields={"nome": "Cliente A projeto", "cliente_usuario_id": str(cliente_id)})
    assert imported.status_code == 200, imported.text
    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "cliente-a", "senha": "senha-cliente-123"}).status_code == 200
    listing = cliente.get("/api/projetos")
    assert listing.status_code == 200
    assert [item["nome"] for item in listing.json()] == ["Cliente A projeto"]

    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "cliente-b", "senha": "senha-cliente-456"}).status_code == 200
    assert cliente.get(f"/api/projetos/{imported.json()['id']}").status_code == 404
    assert cliente.get("/api/projetos").json() == []
