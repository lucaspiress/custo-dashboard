import os

import agendamentos_store
import history
import publicacoes_store
import relatorios_store


def _login(cliente, username="admin", senha="admin123456"):
    resposta = cliente.post("/api/auth/login", json={"username": username, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _criar_projeto(cliente, nome="Projeto Cron"):
    resposta = cliente.post("/api/projetos", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _criar_dashboard(cliente, projeto_id, nome="Dashboard Cron"):
    resposta = cliente.post(f"/api/projetos/{projeto_id}/dashboards", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _publicar(cliente, dbid):
    resposta = cliente.post(f"/api/dashboards/{dbid}/publicar", json={})
    assert resposta.status_code == 200, resposta.text
    import publicacoes_store
    return publicacoes_store.obter_por_token(resposta.json()['token'])


def _criar_agendamento_pendente(cliente, publicacao_id, periodicidade="diaria"):
    resposta = cliente.post(
        "/api/agendamentos",
        json={"publicacao_id": publicacao_id, "periodicidade": periodicidade},
    )
    assert resposta.status_code == 200, resposta.text
    agendamento = resposta.json()
    # força proxima_execucao no passado para o cron encontrar como pendente
    agendamentos_store.atualizar(agendamento["id"], proxima_execucao="2000-01-01T00:00:00")
    return agendamento


def test_cron_unauthorized(cliente, admin, monkeypatch):
    os.environ["CRON_SECRET"] = "segredo-teste"
    resposta = cliente.post("/api/cron/relatorios", headers={"Authorization": "Bearer errado"})
    assert resposta.status_code == 401


def test_cron_processa_pendentes(cliente, admin, monkeypatch):
    os.environ["CRON_SECRET"] = "segredo-teste"
    projeto = _criar_projeto(cliente)
    dashboard = _criar_dashboard(cliente, projeto["id"])
    pub = _publicar(cliente, dashboard["id"])
    agendamento = _criar_agendamento_pendente(cliente, pub["id"], "diaria")

    import pdf_generator
    import r2_client
    monkeypatch.setattr(r2_client, "upload_pdf", lambda key, content: key)
    monkeypatch.setattr(pdf_generator, "gerar_pdf_dashboard", lambda d, w: b"%PDF")

    resposta = cliente.post("/api/cron/relatorios", headers={"Authorization": "Bearer segredo-teste"})
    assert resposta.status_code == 200
    assert resposta.json()["processados"] == 1

    relatorios = relatorios_store.listar()
    assert len(relatorios) == 1
    assert relatorios[0]["status"] == "gerado"
    assert relatorios[0]["tamanho_bytes"] == 4

    # proxima_execucao atualizada (deixou de ser o valor forçado no passado)
    atualizado = agendamentos_store.obter(agendamento["id"])
    assert atualizado["proxima_execucao"] != "2000-01-01T00:00:00"


def test_cron_registra_falha(cliente, admin, monkeypatch):
    os.environ["CRON_SECRET"] = "segredo-teste"
    projeto = _criar_projeto(cliente)
    dashboard = _criar_dashboard(cliente, projeto["id"])
    pub = _publicar(cliente, dashboard["id"])
    _criar_agendamento_pendente(cliente, pub["id"], "diaria")

    import pdf_generator
    monkeypatch.setattr(pdf_generator, "gerar_pdf_dashboard", lambda d, w: (_ for _ in ()).throw(RuntimeError("boom")))

    resposta = cliente.post("/api/cron/relatorios", headers={"Authorization": "Bearer segredo-teste"})
    assert resposta.status_code == 200
    relatorios = relatorios_store.listar()
    assert len(relatorios) == 1
    assert relatorios[0]["status"] == "falha"


def test_cron_nao_gera_pdf_nem_avanca_agendamento_com_dataset_foreign(cliente, admin, monkeypatch):
    os.environ["CRON_SECRET"] = "segredo-teste"
    projeto_a = _criar_projeto(cliente, "Projeto Cron A")
    projeto_b = _criar_projeto(cliente, "Projeto Cron B")
    cliente.post(
        f"/api/projetos/{projeto_b['id']}/locais",
        json={"nome": "SEGREDO-CRON-B", "valor_mensal": 6789},
    )
    physical_dataset = cliente.post(
        f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Cron dataset moved"}
    ).json()
    dashboard = _criar_dashboard(cliente, projeto_a["id"])
    pub = _publicar(cliente, dashboard["id"])
    agendamento = _criar_agendamento_pendente(cliente, pub["id"], "diaria")
    dashboard_moved = _criar_dashboard(cliente, projeto_a["id"], "Dashboard com dataset movido")
    pub_moved = _publicar(cliente, dashboard_moved["id"])
    agendamento_moved = _criar_agendamento_pendente(cliente, pub_moved["id"], "diaria")

    conn = history._conexao()
    try:
        conn.execute(
            "insert into slicers (dashboard_id, dataset_id, field, values_json, tipo) values (?, ?, 'nome', '[]', 'lista')",
            (dashboard["id"], f"locais-{projeto_b['id']}"),
        )
        conn.execute(
            "update widgets set dataset_id = ? where dashboard_id = ? and ordem = 0",
            (str(physical_dataset["id"]), dashboard_moved["id"]),
        )
        conn.execute(
            """insert into widgets (dashboard_id, type, dataset_id, config_json, position_json, ordem)
               values (?, 'table', ?, '{"colunas": ["nome"]}', '{}', 0)""",
            (dashboard_moved["id"], str(physical_dataset["id"])),
        )
        conn.execute("update datasets set projeto_id = ? where id = ?", (projeto_b["id"], physical_dataset["id"]))
        conn.commit()
    finally:
        conn.close()

    import r2_client

    uploads = []
    monkeypatch.setattr(r2_client, "upload_pdf", lambda key, content: uploads.append((key, content)))
    resposta = cliente.post("/api/cron/relatorios", headers={"Authorization": "Bearer segredo-teste"})
    assert resposta.status_code == 200
    assert resposta.json()["processados"] == 0
    assert uploads == []
    relatorios = relatorios_store.listar()
    assert len(relatorios) == 2
    assert all(relatorio["status"] == "falha" for relatorio in relatorios)
    assert agendamentos_store.obter(agendamento["id"])["proxima_execucao"] == "2000-01-01T00:00:00"
    assert agendamentos_store.obter(agendamento_moved["id"])["proxima_execucao"] == "2000-01-01T00:00:00"


def test_cron_dataset_proprio_gera_pdf_real(cliente, admin, monkeypatch):
    os.environ["CRON_SECRET"] = "segredo-teste"
    projeto = _criar_projeto(cliente, "Projeto Cron válido")
    cliente.post(
        f"/api/projetos/{projeto['id']}/locais",
        json={"nome": "Local permitido", "valor_mensal": 5432},
    )
    dashboard = _criar_dashboard(cliente, projeto["id"])
    publicacao = _publicar(cliente, dashboard["id"])
    _criar_agendamento_pendente(cliente, publicacao["id"], "diaria")

    import r2_client

    uploads = []
    monkeypatch.setattr(r2_client, "upload_pdf", lambda key, content: uploads.append((key, content)))
    response = cliente.post("/api/cron/relatorios", headers={"Authorization": "Bearer segredo-teste"})
    assert response.status_code == 200
    assert response.json()["processados"] == 1
    assert len(uploads) == 1
    assert uploads[0][1].startswith(b"%PDF")
    reports = relatorios_store.listar()
    assert len(reports) == 1
    assert reports[0]["status"] == "gerado"

