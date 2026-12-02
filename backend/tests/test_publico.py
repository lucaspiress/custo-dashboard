import history


def _login(cliente, username="admin", senha="admin123456"):
    resposta = cliente.post("/api/auth/login", json={"username": username, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _criar_projeto(cliente, nome="Projeto Pub"):
    resposta = cliente.post("/api/projetos", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _criar_dashboard(cliente, projeto_id, nome="Dashboard Pub"):
    resposta = cliente.post(f"/api/projetos/{projeto_id}/dashboards", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _publicar(cliente, dbid):
    resposta = cliente.post(f"/api/dashboards/{dbid}/publicar", json={})
    assert resposta.status_code == 200, resposta.text
    import publicacoes_store
    return publicacoes_store.obter_por_token(resposta.json()['token'])


def test_publico_sem_login(cliente, admin):
    projeto = _criar_projeto(cliente)
    dashboard = _criar_dashboard(cliente, projeto["id"])
    pub = _publicar(cliente, dashboard["id"])
    # sem login (cliente fixture não logado)
    resposta = cliente.get(f"/p/{pub['token']}")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["dashboard"]["nome"] == "Dashboard Pub"
    assert len(corpo["widgets"]) == 2


def test_publico_nao_renderiza_dashboard_com_dataset_de_outro_projeto(cliente, admin):
    projeto_a = _criar_projeto(cliente, "Projeto público A")
    projeto_b = _criar_projeto(cliente, "Projeto público B")
    cliente.post(
        f"/api/projetos/{projeto_b['id']}/locais",
        json={"nome": "SEGREDO-PUBLICO-B", "valor_mensal": 12345},
    )
    dashboard = _criar_dashboard(cliente, projeto_a["id"])
    pub = _publicar(cliente, dashboard["id"])

    logout = cliente.post("/api/auth/logout")
    assert logout.status_code == 200
    valid_public_response = cliente.get(f"/p/{pub['token']}")
    assert valid_public_response.status_code == 200

    conn = history._conexao()
    try:
        conn.execute(
            "update widgets set dataset_id = ? where dashboard_id = ? and ordem = 0",
            (f"locais-{projeto_b['id']}", dashboard["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    resposta = cliente.get(f"/p/{pub['token']}")
    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Dataset não encontrado."

    conn = history._conexao()
    try:
        conn.execute(
            "update widgets set dataset_id = ? where dashboard_id = ? and ordem = 0",
            (f"locais-{projeto_a['id']}", dashboard["id"]),
        )
        conn.execute(
            "insert into slicers (dashboard_id, dataset_id, field, values_json, tipo) values (?, ?, 'nome', '[]', 'lista')",
            (dashboard["id"], f"locais-{projeto_b['id']}"),
        )
        conn.commit()
    finally:
        conn.close()

    slicer_response = cliente.get(f"/p/{pub['token']}")
    assert slicer_response.status_code == 404
    assert slicer_response.json()["detail"] == "Dataset não encontrado."


def test_publico_token_invalido_404(cliente):
    assert cliente.get("/p/token-invalido").status_code == 404


def test_publico_token_revogado_404(cliente, admin):
    projeto = _criar_projeto(cliente)
    dashboard = _criar_dashboard(cliente, projeto["id"])
    pub = _publicar(cliente, dashboard["id"])
    cliente.delete(f"/api/publicacoes/{pub['id']}")
    assert cliente.get(f"/p/{pub['token']}").status_code == 404


def test_publico_rate_limit(cliente, admin):
    projeto = _criar_projeto(cliente)
    dashboard = _criar_dashboard(cliente, projeto["id"])
    pub = _publicar(cliente, dashboard["id"])
    # faz várias requisições até estourar o limite de 60/min
    statuses = []
    for _ in range(70):
        statuses.append(cliente.get(f"/p/{pub['token']}").status_code)
    assert 429 in statuses

