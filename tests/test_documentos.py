import pytest

from assistente.config import Config
from assistente.documentos import ler_chunks


def test_le_os_15_chunks_com_id_e_titulo():
    chunks = ler_chunks(Config().pasta_chunks)
    assert [c.id for c in chunks] == [f"{n:03d}" for n in range(1, 16)]
    assert chunks[5].titulo == "Alimentacao"
    assert "R$ 120,00" in chunks[5].texto


@pytest.mark.parametrize("nome, texto", [("sem_numero.txt", "x"), ("001_vazio.txt", "  ")])
def test_recusa_arquivo_invalido(tmp_path, nome, texto):
    (tmp_path / nome).write_text(texto, encoding="utf-8")
    with pytest.raises(ValueError):
        ler_chunks(tmp_path)


def test_pasta_vazia(tmp_path):
    with pytest.raises(FileNotFoundError):
        ler_chunks(tmp_path)
