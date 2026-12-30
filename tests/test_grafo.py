from dataclasses import replace

from assistente.geracao import RespostaLLM
from assistente.grafo import SEM_INFORMACAO, criar_grafo

PERGUNTA = "Qual é o limite de reembolso para despesas com alimentação?"


def responder(config, cliente, colecao, pergunta=PERGUNTA):
    return criar_grafo(config, cliente, colecao).invoke({"pergunta": pergunta})


def test_resposta_fundamentada_traz_a_fonte(config, cliente, colecao):
    cliente.saida = RespostaLLM(encontrou=True, resposta="R$ 120,00 por dia.", chunks_usados=["006"])
    estado = responder(config, cliente, colecao)
    assert (estado["resposta"], estado["fontes"], estado["encontrou"]) == ("R$ 120,00 por dia.", ["006"], True)


def test_llm_recebe_pergunta_e_apenas_os_chunks_recuperados(config, cliente, colecao):
    estado = responder(config, cliente, colecao)
    entrada = cliente.pedidos[0]["input"]
    assert PERGUNTA in entrada
    assert entrada.count("<trecho ") == config.top_k
    assert all(c["texto"] in entrada for c in estado["chunks"])


def test_llm_diz_que_nao_encontrou(config, cliente, colecao):
    cliente.saida = RespostaLLM(encontrou=False, resposta="Acho que pode.", chunks_usados=[])
    estado = responder(config, cliente, colecao)
    assert (estado["resposta"], estado["encontrou"]) == (SEM_INFORMACAO, False)


def test_resposta_sem_fonte_valida_e_barrada(config, cliente, colecao):
    cliente.saida = RespostaLLM(encontrou=True, resposta="Pode levar acompanhante.", chunks_usados=["099"])
    assert responder(config, cliente, colecao)["resposta"] == SEM_INFORMACAO


def test_pergunta_distante_nem_chama_o_llm(config, cliente, colecao):
    estado = responder(replace(config, similaridade_minima=0.99), cliente, colecao)
    assert estado["resposta"] == SEM_INFORMACAO
    assert cliente.pedidos == []
    assert estado["medidas"]["tokens_entrada"] == 0


def test_medidas_somam_busca_e_geracao(config, cliente, colecao):
    estado = responder(config, cliente, colecao)
    assert [estado["medidas"][m] for m in ("tokens_embedding", "tokens_entrada", "tokens_saida")] == [10, 700, 60]
    assert estado["chunks"] == estado["ranking"][: config.top_k]
