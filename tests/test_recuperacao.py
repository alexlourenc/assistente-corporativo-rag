from dataclasses import replace

import pytest

from assistente.documentos import ler_chunks
from assistente.indexacao import indexar
from assistente.recuperacao import abrir_colecao, buscar


def test_texto_original_volta_da_busca(config, cliente, colecao):
    originais = {c.id: c.texto for c in ler_chunks(config.pasta_chunks)}
    achados = buscar(config, cliente, colecao, "alimentação", top_k=15)
    assert {c["id"]: c["texto"] for c in achados} == originais


def test_indexar_duas_vezes_nao_duplica(config, cliente, colecao):
    assert indexar(config, cliente) == 15


@pytest.mark.parametrize("k", [1, 3, 5])
def test_top_k_configuravel(config, cliente, colecao, k):
    assert len(buscar(replace(config, top_k=k), cliente, colecao, "hospedagem")) == k


def test_resultados_em_ordem_de_similaridade(config, cliente, colecao):
    notas = [c["similaridade"] for c in buscar(config, cliente, colecao, "limite de hospedagem por diária")]
    assert notas == sorted(notas, reverse=True)


def test_indice_ausente_orienta_o_usuario(config):
    with pytest.raises(SystemExit, match="indexar"):
        abrir_colecao(config)


def test_indice_de_outro_modelo_e_recusado(config, colecao):
    with pytest.raises(SystemExit, match="Indexe de novo"):
        abrir_colecao(replace(config, modelo_embedding="outro"))
