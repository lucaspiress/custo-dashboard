import publicacoes_store
import history


def _login(cliente, username, senha):
    response = cliente.post("/api/auth/login", json={"username": username, "senha": senha})
    assert response.status_code == 200, response.text
    return response.json()


def _logout(cliente):
    response = cliente.post("/api/auth/logout")
    assert response.status_code == 200


def _create_user(cliente, username, papel):
    response = cliente.post(
        "/api/users",
        json={"nome": username, "username": username, "senha": f"senha-{username}-123", "papel": papel},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _create_project(cliente, nome, owner_id=None):
    response = cliente.post(
        "/api/projetos",
        json={"nome": nome, "cliente_usuario_id": owner_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _create_dashboard(cliente, project_id, name):
    response = cliente.post(
        f"/api/projetos/{project_id}/dashboards",
        json={"nome": name},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _create_publication(cliente, dashboard_id):
    response = cliente.post(f"/api/dashboards/{dashboard_id}/publicar", json={})
    assert response.status_code == 200, response.text
    result = response.json()
    publication = publicacoes_store.obter_por_token(result["token"])
    assert publication is not None
    return {**publication, **result}


def _setup_clients_and_dashboards(cliente, admin):
    owner_a = _create_user(cliente, "publication-client-a", "cliente")
    owner_b = _create_user(cliente, "publication-client-b", "cliente")
    project_a = _create_project(cliente, "Projeto cliente A", owner_a["id"])
    project_b = _create_project(cliente, "Projeto cliente B", owner_b["id"])
    dashboard_a = _create_dashboard(cliente, project_a["id"], "Dashboard cliente A")
    dashboard_b = _create_dashboard(cliente, project_b["id"], "Dashboard cliente B")
    return owner_a, owner_b, dashboard_a, dashboard_b


def test_cliente_nao_pode_publicar_ler_ou_revogar_publicacao_de_outro_projeto(cliente, admin):
    owner_a, _owner_b, _dashboard_a, dashboard_b = _setup_clients_and_dashboards(cliente, admin)
    publication_b = _create_publication(cliente, dashboard_b["id"])
    initial_publications = publicacoes_store.listar_por_dashboard(dashboard_b["id"])
    initial_audit_events = cliente.get("/api/audit-log").json()

    _logout(cliente)
    _login(cliente, "publication-client-a", "senha-publication-client-a-123")

    create_foreign = cliente.post(f"/api/dashboards/{dashboard_b['id']}/publicar", json={})
    read_foreign = cliente.get(f"/api/publicacoes/{publication_b['id']}")
    read_missing = cliente.get(f"/api/publicacoes/{publication_b['id'] + 10000}")
    delete_foreign = cliente.delete(f"/api/publicacoes/{publication_b['id']}")
    delete_missing = cliente.delete(f"/api/publicacoes/{publication_b['id'] + 10000}")

    assert create_foreign.status_code == 404
    assert "token" not in create_foreign.json()
    assert read_foreign.status_code == read_missing.status_code == 404
    assert read_foreign.json() == read_missing.json()
    assert delete_foreign.status_code == delete_missing.status_code == 404
    assert delete_foreign.json() == delete_missing.json()
    assert str(dashboard_b["id"]) not in read_foreign.text
    assert str(publication_b["id"]) not in read_foreign.text

    _logout(cliente)
    _login(cliente, "admin", "admin123456")
    assert publicacoes_store.listar_por_dashboard(dashboard_b["id"]) == initial_publications
    assert cliente.get("/api/audit-log").json() == initial_audit_events
    still_public = publicacoes_store.obter_por_token(publication_b["token"])
    assert still_public is not None
    assert still_public["revogado_em"] is None


def test_cliente_pode_gerenciar_publicacao_do_proprio_projeto_e_token_publico_permanece_compativel(cliente, admin):
    owner_a, _owner_b, dashboard_a, _dashboard_b = _setup_clients_and_dashboards(cliente, admin)
    _logout(cliente)
    _login(cliente, "publication-client-a", "senha-publication-client-a-123")

    created = _create_publication(cliente, dashboard_a["id"])
    assert created["token"]
    assert created["url_publica"] == f"/p/{created['token']}"
    publication = publicacoes_store.obter_por_token(created["token"])
    assert publication is not None

    read_response = cliente.get(f"/api/publicacoes/{publication['id']}")
    assert read_response.status_code == 200
    assert read_response.json()["dashboard_id"] == dashboard_a["id"]
    assert "token" not in read_response.json()

    _logout(cliente)
    public_response = cliente.get(created["url_publica"])
    assert public_response.status_code == 200
    assert public_response.json()["dashboard"]["nome"] == "Dashboard cliente A"

    _login(cliente, "publication-client-a", "senha-publication-client-a-123")
    assert cliente.delete(f"/api/publicacoes/{publication['id']}").status_code == 204
    repeated_delete = cliente.delete(f"/api/publicacoes/{publication['id']}")
    assert repeated_delete.status_code == 404

    _logout(cliente)
    assert cliente.get(created["url_publica"]).status_code == 404


def test_publicacao_criada_por_admin_segue_escopo_do_projeto_apos_reassociacao(cliente, admin):
    _owner_a, owner_b, dashboard_a, _dashboard_b = _setup_clients_and_dashboards(cliente, admin)
    revogada_por_a = _create_publication(cliente, dashboard_a["id"])
    reassociada = _create_publication(cliente, dashboard_a["id"])
    assert revogada_por_a["criado_por"] == admin["id"]
    assert reassociada["criado_por"] == admin["id"]

    _logout(cliente)
    _login(cliente, "publication-client-a", "senha-publication-client-a-123")
    own_read = cliente.get(f"/api/publicacoes/{revogada_por_a['id']}")
    assert own_read.status_code == 200
    assert own_read.json()["criado_por"] == admin["id"]
    assert cliente.delete(f"/api/publicacoes/{revogada_por_a['id']}").status_code == 204
    assert publicacoes_store.obter(revogada_por_a["id"])["revogado_em"] is not None

    before_reassignment = cliente.get(f"/api/publicacoes/{reassociada['id']}")
    assert before_reassignment.status_code == 200
    _logout(cliente)
    _login(cliente, "admin", "admin123456")
    reassignment = cliente.patch(
        f"/api/projetos/{dashboard_a['projeto_id']}",
        json={"cliente_usuario_id": owner_b["id"]},
    )
    assert reassignment.status_code == 200, reassignment.text

    _logout(cliente)
    _login(cliente, "publication-client-a", "senha-publication-client-a-123")
    state_before_denied_access = publicacoes_store.obter(reassociada["id"])
    denied_read = cliente.get(f"/api/publicacoes/{reassociada['id']}")
    denied_delete = cliente.delete(f"/api/publicacoes/{reassociada['id']}")
    assert denied_read.status_code == 404
    assert denied_delete.status_code == 404
    state_after_denied_access = publicacoes_store.obter(reassociada["id"])
    assert state_after_denied_access == state_before_denied_access
    assert state_after_denied_access["revogado_em"] is None
    assert state_after_denied_access["criado_por"] == admin["id"]
    public_link = cliente.get(f"/p/{reassociada['token']}")
    assert public_link.status_code == 200


def test_admin_e_consultor_mantem_acesso_global_de_publicacoes(cliente, admin):
    _owner_a, _owner_b, _dashboard_a, dashboard_b = _setup_clients_and_dashboards(cliente, admin)
    publication_b = _create_publication(cliente, dashboard_b["id"])
    consultor = _create_user(cliente, "publication-consultant", "usuario")

    assert cliente.get(f"/api/publicacoes/{publication_b['id']}").status_code == 200
    assert cliente.delete(f"/api/publicacoes/{publication_b['id']}").status_code == 204

    _login(cliente, "publication-consultant", "senha-publication-consultant-123")
    publication_b = _create_publication(cliente, dashboard_b["id"])
    assert cliente.get(f"/api/publicacoes/{publication_b['id']}").status_code == 200
    assert cliente.delete(f"/api/publicacoes/{publication_b['id']}").status_code == 204


def test_rotas_de_publicacao_exigem_login(cliente, admin):
    _owner_a, _owner_b, _dashboard_a, dashboard_b = _setup_clients_and_dashboards(cliente, admin)
    publication_b = _create_publication(cliente, dashboard_b["id"])
    _logout(cliente)

    assert cliente.post(f"/api/dashboards/{dashboard_b['id']}/publicar", json={}).status_code == 401
    assert cliente.get(f"/api/publicacoes/{publication_b['id']}").status_code == 401
    assert cliente.delete(f"/api/publicacoes/{publication_b['id']}").status_code == 401


def test_publicacao_orfa_retorna_404_sem_expor_ou_revogar_registro(cliente, admin):
    connection = history._conexao()
    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        cursor = connection.execute(
            "insert into publicacoes (dashboard_id, token, criado_em, criado_por) values (?, ?, ?, ?)",
            (999999, "orphan-publication-token", "2026-10-13T00:00:00", admin["id"]),
        )
        connection.commit()
        publication_id = cursor.lastrowid
    finally:
        connection.close()
    assert publication_id is not None

    response = cliente.get(f"/api/publicacoes/{publication_id}")
    missing_response = cliente.get(f"/api/publicacoes/{publication_id + 10000}")
    assert response.status_code == missing_response.status_code == 404
    assert response.json() == missing_response.json()
    assert "orphan-publication-token" not in response.text

    delete_response = cliente.delete(f"/api/publicacoes/{publication_id}")
    assert delete_response.status_code == 404
    orphan = publicacoes_store.obter(publication_id)
    assert orphan is not None
    assert orphan["revogado_em"] is None
