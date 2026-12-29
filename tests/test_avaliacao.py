import json

from assistente.config import Config
from assistente.documentos import ler_chunks
from avaliacao.executar import PERGUNTAS, avaliar, executar, montar_relatorio


def estado(resposta="", fontes=(), encontrou=True, recuperados=("006",)):
    chunks = [{"id": i, "titulo": "t", "texto": "x", "similaridade": 0.5} for i in recuperados]
    return {"resposta": resposta, "fontes": list(fontes), "encontrou": encontrou, "chunks": chunks}


def test_perguntas_apontam_para_chunks_existentes():
    casos = json.loads(PERGUNTAS.read_text(encoding="utf-8"))
    ids = {c.id for c in ler_chunks(Config().pasta_chunks)}
    assert sum(c["origem"] == "enunciado" for c in casos) == 9
    assert all(set(c["chunks"]) <= ids for c in casos)


def test_avaliacao_distingue_certo_de_errado():
    caso = {"chunks": ["006"], "fatos": ["120"]}
    assert all(avaliar(caso, estado("R$ 120,00", ["006"])).values())
    assert not avaliar(caso, estado("R$ 350,00", ["006"]))["resposta"]
    assert not avaliar(caso, estado("R$ 120,00", ["006"], recuperados=["001"]))["recuperou"]


def test_fora_da_base_exige_recusa():
    caso = {"chunks": [], "fatos": []}
    assert avaliar(caso, estado(encontrou=False))["resposta"]
    assert not avaliar(caso, estado("Pode sim.", ["006"]))["resposta"]


def test_relatorio_traz_pergunta_chunks_e_resposta(config, cliente, colecao):
    texto = montar_relatorio(config, executar(config, cliente, colecao))
    assert texto.count("**Pergunta:**") == texto.count("**Resposta gerada:**") == 12
    assert "| 5 |" in texto and "| Chunk recuperado |" in texto
