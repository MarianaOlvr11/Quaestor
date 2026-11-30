import os
import sys
import tempfile
from pathlib import Path

# Os testes NUNCA usam o banco da nuvem: apontam para um SQLite temporário antes de importar o app.
_tmp = Path(tempfile.mkdtemp(prefix="quaestor-testes-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'teste.db').as_posix()}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

import db  # noqa: E402


@pytest.fixture
def banco_limpo():
    """Banco vazio para cada teste que usa contas."""
    db.Base.metadata.drop_all(db.motor)
    db.Base.metadata.create_all(db.motor)
    yield
