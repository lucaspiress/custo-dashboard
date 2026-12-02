import json

import history


def _criar_usuario_cliente(cliente, username):
    response = cliente.post(
        "/api/users",
        json={"nome": username, "username": username, "senha": "senha-cliente-123", "papel": "cliente"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _criar_projeto(cliente, nome, cliente_uid):
    response = cliente.post(
        "/api/projetos",
        json={"nome": nome, "cliente_usuario_id": cliente_uid},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _criar_dashboard(cliente, projeto_id, nome="Dashboard escopado"):
    response = cliente.post(f"/api/projetos/{projeto_id}/dashboards", json={"nome": nome})
    assert response.status_code == 200, response.text
    return response.json()


def _inserir_widget_legado(dashboard_id, dataset_id, config=None):
    conn = history._conexao()
    try:
        cursor = conn.execute(
            """insert into widgets (dashboard_id, type, dataset_id, config_json, position_json, ordem)
               values (?, 'table', ?, ?, '{}', 99)""",
            (dashboard_id, str(dataset_id), json.dumps(config or {"colunas": ["nome", "valor_mensal"]})),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def _inserir_slicer_legado(dashboard_id, dataset_id):
    conn = history._conexao()
    try:
        cursor = conn.execute(
            "insert into slicers (dashboard_id, dataset_id, field, values_json, tipo) values (?, ?, 'nome', '[]', 'lista')",
            (dashboard_id, str(dataset_id)),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def _contagens_dashboard(dashboard_id):
    conn = history._conexao()
    try:
        return {
            "widgets": conn.execute("select count(*) from widgets where dashboard_id = ?", (dashboard_id,)).fetchone()[0],
            "slicers": conn.execute("select count(*) from slicers where dashboard_id = ?", (dashboard_id,)).fetchone()[0],
        }
    finally:
        conn.close()


def test_dashboard_dataset_ids_are_project_scoped_for_admin_and_client(cliente, admin):
    owner_a = _criar_usuario_cliente(cliente, "scope-a")
    owner_b = _criar_usuario_cliente(cliente, "scope-b")
    projeto_a = _criar_projeto(cliente, "Projeto A", owner_a["id"])
    projeto_b = _criar_projeto(cliente, "Projeto B", owner_b["id"])
    dashboard_a = _criar_dashboard(cliente, projeto_a["id"])
    dataset_a = cliente.post(f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Dataset A"}).json()
    dataset_b = cliente.post(f"/api/projetos/{projeto_b['id']}/datasets", json={"nome": "Dataset B"}).json()
    before = _contagens_dashboard(dashboard_a["id"])

    for dataset_id in (str(dataset_b["id"]), f"locais-{projeto_b['id']}", f"itens-{projeto_b['id']}"):
        widget = cliente.post(
            f"/api/dashboards/{dashboard_a['id']}/widgets",
            json={"type": "table", "dataset_id": dataset_id, "config_json": {"colunas": ["nome"]}},
        )
        slicer = cliente.post(
            f"/api/dashboards/{dashboard_a['id']}/slicers",
            json={"dataset_id": dataset_id, "field": "nome", "tipo": "lista"},
        )
        assert widget.status_code == 404
        assert widget.json()["detail"] == "Dataset não encontrado."
        assert slicer.status_code == 404
        assert slicer.json()["detail"] == "Dataset não encontrado."
    assert _contagens_dashboard(dashboard_a["id"]) == before

    for dataset_id in ("", "abc", True, 1.5, [], {}, "9223372036854775808", f"locais-{2**63}"):
        response = cliente.post(
            f"/api/dashboards/{dashboard_a['id']}/widgets",
            json={"type": "table", "dataset_id": dataset_id},
        )
        assert response.status_code == 404, (dataset_id, response.text)
        assert response.json()["detail"] == "Dataset não encontrado."
    missing = cliente.post(
        f"/api/dashboards/{dashboard_a['id']}/widgets",
        json={"type": "table", "dataset_id": "9223372036854775807"},
    )
    assert missing.status_code == 404
    assert _contagens_dashboard(dashboard_a["id"]) == before

    # Admins are also restricted to the dashboard's project.
    admin_foreign = cliente.post(
        f"/api/dashboards/{dashboard_a['id']}/widgets",
        json={"type": "table", "dataset_id": str(dataset_b["id"])},
    )
    assert admin_foreign.status_code == 404

    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "scope-a", "senha": "senha-cliente-123"}).status_code == 200
    assert cliente.get(f"/api/projetos/{projeto_b['id']}").status_code == 404
    before_client_attempts = _contagens_dashboard(dashboard_a["id"])
    for dataset_id in (str(dataset_b["id"]), f"locais-{projeto_b['id']}", f"itens-{projeto_b['id']}"):
        client_widget = cliente.post(
            f"/api/dashboards/{dashboard_a['id']}/widgets",
            json={"type": "table", "dataset_id": dataset_id},
        )
        client_slicer = cliente.post(
            f"/api/dashboards/{dashboard_a['id']}/slicers",
            json={"dataset_id": dataset_id, "field": "nome", "tipo": "lista"},
        )
        assert client_widget.status_code == 404
        assert client_widget.json()["detail"] == "Dataset não encontrado."
        assert client_slicer.status_code == 404
        assert client_slicer.json()["detail"] == "Dataset não encontrado."
    assert _contagens_dashboard(dashboard_a["id"]) == before_client_attempts

    own_virtual = cliente.post(
        f"/api/dashboards/{dashboard_a['id']}/widgets",
        json={"type": "table", "dataset_id": f" locais-00{projeto_a['id']} ", "config_json": {"colunas": ["nome"]}},
    )
    assert own_virtual.status_code == 200, own_virtual.text
    assert own_virtual.json()["dataset_id"] == f"locais-{projeto_a['id']}"
    client_patch = cliente.patch(
        f"/api/dashboards/{dashboard_a['id']}/widgets/{own_virtual.json()['id']}",
        json={"dataset_id": str(dataset_b["id"])},
    )
    assert client_patch.status_code == 404
    assert client_patch.json()["detail"] == "Dataset não encontrado."
    config_patch = cliente.patch(
        f"/api/dashboards/{dashboard_a['id']}/widgets/{own_virtual.json()['id']}",
        json={"config_json": {"colunas": ["nome"]}},
    )
    assert config_patch.status_code == 200, config_patch.text
    assert config_patch.json()["dataset_id"] == f"locais-{projeto_a['id']}"
    own_physical = cliente.post(
        f"/api/dashboards/{dashboard_a['id']}/widgets",
        json={"type": "table", "dataset_id": f" {dataset_a['id']} ", "config_json": {"colunas": ["nome"]}},
    )
    assert own_physical.status_code == 200, own_physical.text
    assert own_physical.json()["dataset_id"] == str(dataset_a["id"])
    client_own_slicer = cliente.post(
        f"/api/dashboards/{dashboard_a['id']}/slicers",
        json={"dataset_id": f"itens-{projeto_a['id']}", "field": "material", "tipo": "lista"},
    )
    assert client_own_slicer.status_code == 200, client_own_slicer.text


def test_patch_validates_effective_dataset_and_allows_corrupt_widget_repair(cliente, admin):
    owner_a = _criar_usuario_cliente(cliente, "patch-a")
    owner_b = _criar_usuario_cliente(cliente, "patch-b")
    projeto_a = _criar_projeto(cliente, "Projeto A", owner_a["id"])
    projeto_b = _criar_projeto(cliente, "Projeto B", owner_b["id"])
    dashboard = _criar_dashboard(cliente, projeto_a["id"])
    foreign_dataset = cliente.post(f"/api/projetos/{projeto_b['id']}/datasets", json={"nome": "Foreign"}).json()
    own_dataset = cliente.post(f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Own"}).json()
    widget_id = _inserir_widget_legado(dashboard["id"], foreign_dataset["id"])

    partial = cliente.patch(
        f"/api/dashboards/{dashboard['id']}/widgets/{widget_id}",
        json={"config_json": {"colunas": ["nome"]}},
    )
    assert partial.status_code == 404
    assert partial.json()["detail"] == "Dataset não encontrado."

    repaired = cliente.patch(
        f"/api/dashboards/{dashboard['id']}/widgets/{widget_id}",
        json={"dataset_id": f" {own_dataset['id']} ", "config_json": {"colunas": ["nome"]}},
    )
    assert repaired.status_code == 200, repaired.text
    assert repaired.json()["dataset_id"] == str(own_dataset["id"])

    rejected_replacement = cliente.patch(
        f"/api/dashboards/{dashboard['id']}/widgets/{widget_id}",
        json={"dataset_id": f"locais-{projeto_b['id']}"},
    )
    assert rejected_replacement.status_code == 404
    unchanged = cliente.get(f"/api/projetos/{projeto_a['id']}/dashboards/{dashboard['id']}").json()
    stored = next(widget for widget in unchanged["widgets"] if widget["id"] == widget_id)
    assert stored["dataset_id"] == str(own_dataset["id"])

    corrupt_id = _inserir_widget_legado(dashboard["id"], "nao-e-dataset")
    deletion = cliente.delete(f"/api/dashboards/{dashboard['id']}/widgets/{corrupt_id}")
    assert deletion.status_code == 204


def test_query_checks_every_persisted_ref_before_widget_filter_or_slicer_options(cliente, admin):
    owner_a = _criar_usuario_cliente(cliente, "query-a")
    owner_b = _criar_usuario_cliente(cliente, "query-b")
    projeto_a = _criar_projeto(cliente, "Projeto A", owner_a["id"])
    projeto_b = _criar_projeto(cliente, "Projeto B", owner_b["id"])
    cliente.post(
        f"/api/projetos/{projeto_b['id']}/locais",
        json={"nome": "DADO-SEGREDO-B", "valor_mensal": 444},
    )
    dashboard = _criar_dashboard(cliente, projeto_a["id"])
    existing_widget = dashboard["widgets"][0]

    bad_widget_id = _inserir_widget_legado(dashboard["id"], f"locais-{projeto_b['id']}")
    restricted = cliente.post(
        f"/api/dashboards/{dashboard['id']}/query",
        json={"widget_ids": [existing_widget["id"]]},
    )
    assert restricted.status_code == 404
    assert restricted.json()["detail"] == "Dataset não encontrado."
    cliente.delete(f"/api/dashboards/{dashboard['id']}/widgets/{bad_widget_id}")

    bad_slicer_id = _inserir_slicer_legado(dashboard["id"], f"itens-{projeto_b['id']}")
    no_selection = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={})
    assert no_selection.status_code == 404
    assert no_selection.json()["detail"] == "Dataset não encontrado."
    cliente.delete(f"/api/dashboards/{dashboard['id']}/slicers/{bad_slicer_id}")

    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "query-a", "senha": "senha-cliente-123"}).status_code == 200
    client_bad_widget_id = _inserir_widget_legado(dashboard["id"], f"locais-{projeto_b['id']}")
    client_filtered_query = cliente.post(
        f"/api/dashboards/{dashboard['id']}/query",
        json={"widget_ids": [existing_widget["id"]]},
    )
    assert client_filtered_query.status_code == 404
    assert client_filtered_query.json()["detail"] == "Dataset não encontrado."
    assert "DADO-SEGREDO-B" not in client_filtered_query.text
    assert cliente.delete(f"/api/dashboards/{dashboard['id']}/widgets/{client_bad_widget_id}").status_code == 204

    client_bad_slicer_id = _inserir_slicer_legado(dashboard["id"], f"itens-{projeto_b['id']}")
    client_slicer_query = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={})
    assert client_slicer_query.status_code == 404
    assert client_slicer_query.json()["detail"] == "Dataset não encontrado."
    assert "DADO-SEGREDO-B" not in client_slicer_query.text
    assert cliente.delete(f"/api/dashboards/{dashboard['id']}/slicers/{client_bad_slicer_id}").status_code == 204
    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "admin", "senha": "admin123456"}).status_code == 200

    moved_dataset = cliente.post(f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Moved out"}).json()
    moved_widget_id = _inserir_widget_legado(dashboard["id"], moved_dataset["id"])
    conn = history._conexao()
    try:
        conn.execute("update datasets set projeto_id = ? where id = ?", (projeto_b["id"], moved_dataset["id"]))
        conn.commit()
    finally:
        conn.close()
    moved_query = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={})
    assert moved_query.status_code == 404
    assert moved_query.json()["detail"] == "Dataset não encontrado."
    cliente.delete(f"/api/dashboards/{dashboard['id']}/widgets/{moved_widget_id}")

    deleted_dataset = cliente.post(f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Deleted"}).json()
    deleted_widget_id = _inserir_widget_legado(dashboard["id"], str(deleted_dataset["id"]))
    conn = history._conexao()
    try:
        conn.execute("delete from datasets where id = ?", (deleted_dataset["id"],))
        conn.commit()
    finally:
        conn.close()
    deleted_query = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={})
    assert deleted_query.status_code == 404
    assert deleted_query.json()["detail"] == "Dataset não encontrado."
    cliente.delete(f"/api/dashboards/{dashboard['id']}/widgets/{deleted_widget_id}")


def test_client_and_admin_query_valid_physical_and_virtual_datasets(cliente, admin):
    owner_a = _criar_usuario_cliente(cliente, "valid-a")
    projeto_a = _criar_projeto(cliente, "Projeto A", owner_a["id"])
    cliente.post(
        f"/api/projetos/{projeto_a['id']}/locais",
        json={"nome": "Local autorizado", "valor_mensal": 321},
    )
    dataset = cliente.post(f"/api/projetos/{projeto_a['id']}/datasets", json={"nome": "Dataset autorizado"}).json()
    cliente.post(
        f"/api/datasets/{dataset['id']}/rows",
        json={"rows": [{"row_index": 0, "data_json": {"nome": "Linha autorizada", "valor": 12}}]},
    )
    dashboard = _criar_dashboard(cliente, projeto_a["id"])
    physical = cliente.post(
        f"/api/dashboards/{dashboard['id']}/widgets",
        json={"type": "table", "dataset_id": str(dataset["id"]), "config_json": {"colunas": ["nome", "valor"]}},
    ).json()
    virtual = cliente.post(
        f"/api/dashboards/{dashboard['id']}/widgets",
        json={"type": "table", "dataset_id": f"locais-{projeto_a['id']}", "config_json": {"colunas": ["nome", "valor_mensal"]}},
    ).json()

    admin_query = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={"widget_ids": [physical["id"], virtual["id"]]})
    assert admin_query.status_code == 200, admin_query.text
    cliente.post("/api/auth/logout")
    assert cliente.post("/api/auth/login", json={"username": "valid-a", "senha": "senha-cliente-123"}).status_code == 200
    client_query = cliente.post(f"/api/dashboards/{dashboard['id']}/query", json={"widget_ids": [physical["id"], virtual["id"]]})
    assert client_query.status_code == 200, client_query.text
    body = client_query.json()
    physical_rows = next(w for w in body["widgets"] if w["widget_id"] == physical["id"])["data"]["linhas"]
    virtual_rows = next(w for w in body["widgets"] if w["widget_id"] == virtual["id"])["data"]["linhas"]
    assert physical_rows == [{"nome": "Linha autorizada", "valor": 12}]
    assert virtual_rows[0] == {"nome": "Local autorizado", "valor_mensal": 321}
