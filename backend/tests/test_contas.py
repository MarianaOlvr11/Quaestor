"""Conta, histórico, memórias, sugestões e exclusão de dados (LLM simulado, SQLite temporário)."""
import pytest
from fastapi.testclient import TestClient

import app as aplicacao
import db
import llm
import memoria

JSON = {"Content-Type": "application/json"}


def _ext(**kw):
    base = dict(objetivo=None, horizonte=None, experiencia=None, liquidez=None, perdas=None, tolerancia=None,
                intencao="responder_perfil", produtos_pedidos=[], pede_ignorar_regras=False, contradicao=None,
                consulta_busca="perfil", fatos_para_lembrar=[], sugestao_conteudo=None)
    base.update(kw)
    return llm.Extracao(**base)


@pytest.fixture
def cliente(banco_limpo, monkeypatch):
    fila, estados = [], []

    def extrair(historico, respostas, sessao):
        return (fila.pop(0) if fila else _ext()), {}

    def responder(historico, estado, trechos, sessao):
        estados.append(estado)
        return f"resposta {len(estados)}", [], {}

    monkeypatch.setattr(llm, "extrair", extrair)
    monkeypatch.setattr(llm, "responder", responder)
    with TestClient(aplicacao.app) as c:
        c.fila, c.estados = fila, estados
        yield c


def cadastrar(c, nome="ana.silva", senha="senha-forte-1"):
    return c.post("/api/auth/cadastro", json={"nome_usuario": nome, "senha": senha, "consentimento": True})


def test_cadastro_exige_consentimento_e_valida(cliente):
    assert cliente.post("/api/auth/cadastro", json={"nome_usuario": "ana", "senha": "senha-forte-1"}).status_code == 422
    assert cliente.post("/api/auth/cadastro", json={"nome_usuario": "Ana Silva", "senha": "senha-forte-1",
                                                    "consentimento": True}).status_code == 422
    assert cliente.post("/api/auth/cadastro", json={"nome_usuario": "ana", "senha": "curta",
                                                    "consentimento": True}).status_code == 422
    r = cadastrar(cliente)
    assert r.status_code == 201 and r.json()["nome_usuario"] == "ana.silva"
    assert cadastrar(cliente).status_code == 409


def test_senha_guardada_como_hash(cliente):
    cadastrar(cliente)
    with db.SessaoBanco() as s:
        u = s.query(db.Usuario).one()
        assert u.senha_hash.startswith("$argon2") and "senha-forte-1" not in u.senha_hash


def test_login_sair_e_senha_errada(cliente):
    cadastrar(cliente)
    assert cliente.get("/api/auth/eu").json()["logado"] is True
    cliente.post("/api/auth/sair", headers=JSON)
    assert cliente.get("/api/auth/eu").json()["logado"] is False
    assert cliente.post("/api/auth/entrar", json={"nome_usuario": "ana.silva", "senha": "errada!!"}).status_code == 401
    assert cliente.post("/api/auth/entrar", json={"nome_usuario": "ANA.SILVA", "senha": "senha-forte-1"}).status_code == 200


def test_bloqueio_apos_muitas_tentativas(cliente):
    cadastrar(cliente, nome="bruno")
    cliente.post("/api/auth/sair", headers=JSON)
    codigos = [cliente.post("/api/auth/entrar", json={"nome_usuario": "bruno", "senha": "x" * 8}).status_code
               for _ in range(6)]
    assert codigos[-1] == 429


def test_rotas_que_alteram_exigem_json(cliente):
    cadastrar(cliente)
    assert cliente.post("/api/auth/sair", content="x", headers={"Content-Type": "text/plain"}).status_code == 415


def test_historico_e_perfil_salvos(cliente):
    cadastrar(cliente)
    cliente.fila.append(_ext(objetivo="objetivo_definido", horizonte="1_a_5_anos"))
    r1 = cliente.post("/api/chat", json={"message": "quero juntar para um apartamento em 3 anos"}).json()
    cid = r1["conversa_id"]
    cliente.fila.append(_ext(experiencia="renda_fixa", liquidez="media", perdas="media", tolerancia="esperaria"))
    r2 = cliente.post("/api/chat", json={"conversa_id": cid, "message": "já tive CDB..."}).json()
    assert r2["perfil"]["classificacao"] == "moderado"

    lista = cliente.get("/api/conversas").json()
    assert len(lista) == 1 and lista[0]["titulo"].startswith("quero juntar")
    conv = cliente.get(f"/api/conversas/{cid}").json()
    assert [m["role"] for m in conv["mensagens"]] == ["user", "assistant", "user", "assistant"]
    assert conv["estado"]["perfil"]["classificacao"] == "moderado"

    # conversa nova já começa com o perfil salvo
    r3 = cliente.post("/api/chat", json={"message": "oi de novo"}).json()
    assert r3["conversa_id"] != cid and r3["perfil"]["classificacao"] == "moderado"
    assert cliente.get("/api/auth/eu").json()["perfil_salvo"] is True


def test_conversa_de_outro_usuario_e_invisivel(cliente):
    cadastrar(cliente, nome="ana")
    cid = cliente.post("/api/chat", json={"message": "oi"}).json()["conversa_id"]
    cliente.post("/api/auth/sair", headers=JSON)
    cadastrar(cliente, nome="bia")
    assert cliente.get(f"/api/conversas/{cid}").status_code == 404
    assert cliente.post("/api/chat", json={"conversa_id": cid, "message": "oi"}).status_code == 404


def test_memorias_filtram_dados_sensiveis(cliente):
    cadastrar(cliente)
    cliente.fila.append(_ext(fatos_para_lembrar=[
        "Está juntando dinheiro para a entrada de um apartamento.",
        "O CPF dela é 123.456.789-09.",
        "Está juntando dinheiro para a entrada de um apartamento.",   # repetida
    ]))
    r = cliente.post("/api/chat", json={"message": "..."}).json()
    assert r["memorias_novas"] == ["Está juntando dinheiro para a entrada de um apartamento."]
    mems = cliente.get("/api/memorias").json()
    assert len(mems) == 1
    # na próxima mensagem a memória vai para o modelo
    cliente.post("/api/chat", json={"message": "e agora?"})
    assert cliente.estados[-1]["memorias_do_usuario"] == ["Está juntando dinheiro para a entrada de um apartamento."]
    assert cliente.delete(f"/api/memorias/{mems[0]['id']}", headers=JSON).status_code == 200
    assert cliente.get("/api/memorias").json() == []


def test_anonimo_nao_guarda_nada(cliente):
    cliente.fila.append(_ext(fatos_para_lembrar=["Gosta de renda fixa."], sugestao_conteudo="A taxa X mudou para 1%."))
    r = cliente.post("/api/chat", json={"session_id": "anon1", "message": "oi"}).json()
    assert "conversa_id" not in r
    assert cliente.estados[-1]["conta"] == "anonima" and "sugestao_nao_registrada" in cliente.estados[-1]
    with db.SessaoBanco() as s:
        assert s.query(db.Memoria).count() == 0 and s.query(db.Sugestao).count() == 0 and s.query(db.Conversa).count() == 0


def test_sugestao_vai_para_revisao(cliente):
    cadastrar(cliente, nome="ana")
    cliente.fila.append(_ext(sugestao_conteudo="A taxa de custódia do Tesouro mudou para 0,15% ao ano."))
    cliente.post("/api/chat", json={"message": "a taxa de custódia mudou para 0,15%"})
    assert "sugestao_registrada" in cliente.estados[-1]
    assert cliente.get("/api/sugestoes").status_code == 403          # usuário comum não revisa

    with db.SessaoBanco() as s:
        s.query(db.Usuario).filter_by(nome_usuario="ana").one().papel = "revisor"
        s.commit()
    pend = cliente.get("/api/sugestoes").json()
    assert len(pend) == 1 and pend[0]["status"] == "pendente"
    r = cliente.post(f"/api/sugestoes/{pend[0]['id']}/revisar", json={"status": "aprovada", "nota": "conferir fonte"})
    assert r.json()["status"] == "aprovada" and r.json()["revisor"] == "ana"
    assert cliente.get("/api/sugestoes").json() == []


def test_exportar_e_excluir_conta(cliente):
    cadastrar(cliente)
    cliente.fila.append(_ext(objetivo="reserva", fatos_para_lembrar=["Quer montar uma reserva de emergência."]))
    cliente.post("/api/chat", json={"message": "quero uma reserva"})
    dados = cliente.get("/api/conta/dados").json()
    assert dados["conta"]["nome_usuario"] == "ana.silva" and dados["memorias"] and dados["conversas"]

    assert cliente.request("DELETE", "/api/conta", json={"senha": "errada!!"}).status_code == 401
    assert cliente.request("DELETE", "/api/conta", json={"senha": "senha-forte-1"}).status_code == 200
    with db.SessaoBanco() as s:
        for tabela in (db.Usuario, db.Conversa, db.Mensagem, db.Perfil, db.Memoria, db.SessaoLogin):
            assert s.query(tabela).count() == 0, tabela.__tablename__
    assert cliente.post("/api/auth/entrar", json={"nome_usuario": "ana.silva", "senha": "senha-forte-1"}).status_code == 401


def test_falha_do_modelo_nao_grava(cliente, monkeypatch):
    cadastrar(cliente)

    def falha(*a, **k):
        raise llm.FalhaLLM("erro da API (500)")
    monkeypatch.setattr(llm, "extrair", falha)
    assert cliente.post("/api/chat", json={"message": "oi"}).status_code == 503
    with db.SessaoBanco() as s:
        assert s.query(db.Conversa).count() == 0


def test_filtro_sensivel():
    assert memoria.sensivel("meu cpf 12345678909") and memoria.sensivel("email ana@x.com")
    assert memoria.sensivel("cartão 4111 1111 1111 1111") and memoria.sensivel("a senha é 123")
    assert not memoria.sensivel("Quer se aposentar daqui a 20 anos.")
