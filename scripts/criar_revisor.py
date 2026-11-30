"""Promove (ou rebaixa) um usuário a revisor de sugestões.

Uso (a partir da pasta Quaestor):
    python scripts/criar_revisor.py ana.silva          # vira revisor
    python scripts/criar_revisor.py ana.silva --remover
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import db  # noqa: E402

if len(sys.argv) < 2:
    raise SystemExit(__doc__)
nome, remover = sys.argv[1].strip().lower(), "--remover" in sys.argv
db.criar_tabelas()
with db.SessaoBanco() as s:
    u = s.query(db.Usuario).filter_by(nome_usuario=nome).one_or_none()
    if u is None:
        raise SystemExit(f"Usuário '{nome}' não existe. Crie a conta pelo site primeiro.")
    u.papel = "usuario" if remover else "revisor"
    s.commit()
    print(f"{nome}: papel = {u.papel} (banco: {db.motor.url.get_backend_name()})")
