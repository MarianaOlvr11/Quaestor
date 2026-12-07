"""Montagem do texto da resposta a partir dos blocos citados (sem chamar a API)."""
import types

import llm


class _Resp:
    def __init__(self, blocos):
        self.content = blocos
        self.stop_reason = "end_turn"
        self.model = "teste"
        self.usage = types.SimpleNamespace(input_tokens=1, output_tokens=1)


def _bloco(texto, citado=None):
    cits = [types.SimpleNamespace(source="tesouro-selic#liquidez-e-resgate", cited_text=citado)] if citado else []
    return types.SimpleNamespace(type="text", text=texto, citations=cits)


FONTE = "O Tesouro Selic possui liquidez diária por meio da recompra dos títulos pelo Tesouro Nacional."


def _responder(monkeypatch, blocos):
    monkeypatch.setattr(llm, "_chamar", lambda fn, **kw: _Resp(blocos))
    monkeypatch.setattr(llm, "_registrar", lambda *a, **k: {})
    return llm.responder([{"role": "user", "content": "oi"}], {}, [], "s")


def test_literal_repetido_sai_do_texto_mas_fonte_fica(monkeypatch):
    texto, citados, _ = _responder(monkeypatch, [
        _bloco("O Tesouro Selic tem liquidez diária pela recompra dos títulos feita pelo Tesouro Nacional. "),
        _bloco(FONTE, FONTE)])
    assert texto == "O Tesouro Selic tem liquidez diária pela recompra dos títulos feita pelo Tesouro Nacional."
    assert citados == ["tesouro-selic#liquidez-e-resgate"]


def test_literal_com_informacao_nova_fica(monkeypatch):
    lci = "Os rendimentos da LCI são isentos de Imposto de Renda para pessoas físicas."
    texto, _, _ = _responder(monkeypatch, [_bloco("A principal diferença está no imposto. "), _bloco(lci, lci)])
    assert texto == f"A principal diferença está no imposto. {lci}"


def test_literal_que_completa_a_frase_fica(monkeypatch):
    texto, _, _ = _responder(monkeypatch, [_bloco("No Tesouro Selic, "), _bloco(FONTE[0].lower() + FONTE[1:], FONTE)])
    assert texto.startswith("No Tesouro Selic, o Tesouro Selic possui liquidez")


def test_nao_pontua_depois_de_artigo(monkeypatch):
    texto, _, _ = _responder(monkeypatch, [_bloco("Entre as alternativas estão o "),
                                          _bloco("Tesouro Selic e CDBs com liquidez diária.", "fonte qualquer")])
    assert texto == "Entre as alternativas estão o Tesouro Selic e CDBs com liquidez diária."


def test_tira_negrito_e_pontua_emenda(monkeypatch):
    texto, _, _ = _responder(monkeypatch, [_bloco("Seu perfil é **moderado** com taxa de 0,20% ao ano"),
                                          _bloco("A B3 cobra a taxa.", "outro texto da fonte")])
    assert texto == "Seu perfil é moderado com taxa de 0,20% ao ano. A B3 cobra a taxa."
