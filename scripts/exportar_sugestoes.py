"""Exporta as sugestões aprovadas para o grupo transformar em conteúdo revisado.

Uma sugestão aprovada ainda NÃO é fonte: alguém do grupo precisa conferir em uma fonte
oficial e atualizar (ou criar) o .md em dados/conteudo, com url, acesso e revisado_por.

Uso (a partir da pasta Quaestor):
    python scripts/exportar_sugestoes.py               # escreve sugestoes_aprovadas.md
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
import db  # noqa: E402

db.criar_tabelas()
with db.SessaoBanco() as s:
    aprovadas = s.query(db.Sugestao).filter_by(status="aprovada").order_by(db.Sugestao.id).all()

linhas = ["# Sugestões aprovadas para incorporar à base", "",
          "Para cada item: confirmar em fonte oficial, editar o .md correspondente em `dados/conteudo/`,",
          "preencher `url`, `acesso` e `revisado_por`, e rodar os testes.", ""]
for x in aprovadas:
    linhas += [f"## Sugestão {x.id}", "", f"> {x.texto}", "",
               f"- Revisada por: {x.revisor} em {x.revisada_em:%d/%m/%Y}" if x.revisada_em else "- Revisada por: —",
               f"- Nota: {x.nota or '—'}", "- [ ] Fonte conferida  - [ ] .md atualizado  - [ ] Testes rodados", ""]
saida = RAIZ / "sugestoes_aprovadas.md"
saida.write_text("\n".join(linhas), encoding="utf-8")
print(f"{len(aprovadas)} sugestão(ões) em {saida.name}")
