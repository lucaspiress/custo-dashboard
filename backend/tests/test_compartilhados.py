def _login(cliente, username="admin", senha="admin123456"):
    resposta = cliente.post("/api/auth/login", json={"username": username, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _criar_projeto(cliente, nome="Projeto Comp"):
    resposta = cliente.post("/api/projetos", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_listar_compartilhados(cliente, admin):
    projeto = _criar_projeto(cliente)
    cliente.post(f"/api/projetos/{projeto['id']}/dashboards", json={"nome": "Interno", "eh_interno": True})
    cliente.post(f"/api/projetos/{projeto['id']}/dashboards", json={"nome": "Privado"})
    lista = cliente.get("/api/dashboards/compartilhados").json()
    assert len(lista) == 1
    assert lista[0]["nome"] == "Interno"
    assert lista[0]["eh_interno"] is True
    assert "widgets_count" in lista[0]


def test_compartilhados_sem_login_401(cliente):
    assert cliente.get("/api/dashboards/compartilhados").status_code == 401


def test_compartilhados_multitenancy_e_anti_idor(cliente, admin):
    # 1. Criar usuários: Cliente A, Cliente B, Consultor
    resp_ca = cliente.post("/api/users", json={"nome": "Cliente A", "username": "cliente_a", "senha": "senha12345", "papel": "cliente"})
    user_ca = resp_ca.json()
    resp_cb = cliente.post("/api/users", json={"nome": "Cliente B", "username": "cliente_b", "senha": "senha12345", "papel": "cliente"})
    user_cb = resp_cb.json()
    resp_cons = cliente.post("/api/users", json={"nome": "Consultor", "username": "consultor_c", "senha": "senha12345", "papel": "usuario"})
    user_cons = resp_cons.json()

    # 2. Criar projetos vinculados
    resp_pa = cliente.post("/api/projetos", json={"nome": "Projeto Alfa", "cliente_usuario_id": user_ca["id"]})
    proj_a = resp_pa.json()
    resp_pb = cliente.post("/api/projetos", json={"nome": "Projeto Beta", "cliente_usuario_id": user_cb["id"]})
    proj_b = resp_pb.json()

    # 3. Criar dashboards:
    # Proj A: 1 interno ("Dash Interno Alfa"), 1 privado ("Dash Privado Alfa")
    resp_da1 = cliente.post(f"/api/projetos/{proj_a['id']}/dashboards", json={"nome": "Dash Interno Alfa", "eh_interno": True})
    dash_a_interno = resp_da1.json()
    cliente.post(f"/api/projetos/{proj_a['id']}/dashboards", json={"nome": "Dash Privado Alfa", "eh_interno": False})

    # Proj B: 1 interno ("Dash Interno Beta"), 1 privado ("Dash Privado Beta")
    resp_db1 = cliente.post(f"/api/projetos/{proj_b['id']}/dashboards", json={"nome": "Dash Interno Beta", "eh_interno": True})
    dash_b_interno = resp_db1.json()
    cliente.post(f"/api/projetos/{proj_b['id']}/dashboards", json={"nome": "Dash Privado Beta", "eh_interno": False})

    # 4. ADMIN vê ambos os dashboards internos
    _login(cliente, "admin", "admin123456")
    lista_admin = cliente.get("/api/dashboards/compartilhados").json()
    nomes_admin = [d["nome"] for d in lista_admin]
    assert "Dash Interno Alfa" in nomes_admin
    assert "Dash Interno Beta" in nomes_admin
    assert "Dash Privado Alfa" not in nomes_admin
    assert "Dash Privado Beta" not in nomes_admin

    # 5. USUARIO (Consultor) vê ambos os dashboards internos
    _login(cliente, "consultor_c", "senha12345")
    lista_cons = cliente.get("/api/dashboards/compartilhados").json()
    nomes_cons = [d["nome"] for d in lista_cons]
    assert "Dash Interno Alfa" in nomes_cons
    assert "Dash Interno Beta" in nomes_cons

    # 6. CLIENTE A só vê o dashboard interno do Projeto A
    _login(cliente, "cliente_a", "senha12345")
    lista_ca = cliente.get("/api/dashboards/compartilhados").json()
    nomes_ca = [d["nome"] for d in lista_ca]
    assert "Dash Interno Alfa" in nomes_ca
    assert "Dash Interno Beta" not in nomes_ca
    assert "Dash Privado Alfa" not in nomes_ca
    assert "Dash Privado Beta" not in nomes_ca
    # Anti-IDOR: nenhum metadado do Projeto B aparece no payload do Cliente A
    assert not any(d.get("projeto_id") == proj_b["id"] for d in lista_ca)
    assert not any(d.get("id") == dash_b_interno["id"] for d in lista_ca)
    assert "Beta" not in str(lista_ca)

    # 7. CLIENTE B só vê o dashboard interno do Projeto B
    _login(cliente, "cliente_b", "senha12345")
    lista_cb = cliente.get("/api/dashboards/compartilhados").json()
    nomes_cb = [d["nome"] for d in lista_cb]
    assert "Dash Interno Beta" in nomes_cb
    assert "Dash Interno Alfa" not in nomes_cb
    assert "Dash Privado Alfa" not in nomes_cb
    assert "Dash Privado Beta" not in nomes_cb
    # Anti-IDOR: nenhum metadado do Projeto A aparece no payload do Cliente B
    assert not any(d.get("projeto_id") == proj_a["id"] for d in lista_cb)
    assert not any(d.get("id") == dash_a_interno["id"] for d in lista_cb)
    assert "Alfa" not in str(lista_cb)

    # 8. Anti-IDOR em rotas diretas: Cliente A não consegue acessar dashboard do Projeto B
    _login(cliente, "cliente_a", "senha12345")
    resp_idor = cliente.get(f"/api/projetos/{proj_b['id']}/dashboards/{dash_b_interno['id']}")
    assert resp_idor.status_code == 404

    resp_idor_widget = cliente.post(f"/api/dashboards/{dash_b_interno['id']}/widgets", json={"type": "kpi", "dataset_id": "1"})
    assert resp_idor_widget.status_code == 404
