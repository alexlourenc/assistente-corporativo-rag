"""Feedback e tela de chat, com o cliente falso no lugar da OpenAI."""
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from assistente import config as modulo_config
from assistente import feedback, grafo
from assistente.config import RAIZ
from assistente.geracao import RespostaLLM

PERGUNTA = "Qual é o limite de reembolso para despesas com alimentação?"


def test_voto_novo_substitui_o_anterior(tmp_path):
    arquivo = tmp_path / "data" / "feedback.csv"
    feedback.registrar(arquivo, "a", "positiva", pergunta="Limite; diário?", resposta="Até R$ 120,00\npor dia")
    feedback.registrar(arquivo, "b", "positiva")
    feedback.registrar(arquivo, "a", "negativa", comentario="faltou a exceção")
    votos = {linha["id"]: linha for linha in feedback.ler(arquivo)}
    assert len(votos) == 2
    assert (votos["a"]["avaliacao"], votos["a"]["comentario"]) == ("negativa", "faltou a exceção")


def test_texto_com_separador_e_quebra_de_linha_volta_igual(tmp_path):
    arquivo = tmp_path / "feedback.csv"
    feedback.registrar(arquivo, "a", "positiva", pergunta="Limite; diário?", resposta="R$ 120,00\npor dia")
    linha = feedback.ler(arquivo)[0]
    assert (linha["pergunta"], linha["resposta"]) == ("Limite; diário?", "R$ 120,00\npor dia")


def test_voto_retirado_sai_do_arquivo(tmp_path):
    arquivo = tmp_path / "feedback.csv"
    feedback.registrar(arquivo, "a", "positiva")
    feedback.registrar(arquivo, "a", None)
    assert feedback.ler(arquivo) == []


@pytest.fixture
def tela(monkeypatch, tmp_path, config, cliente, colecao):
    """Abre a tela real, trocando só a OpenAI, o índice e a pasta do feedback."""
    st.cache_resource.clear()
    cliente.saida = RespostaLLM(encontrou=True, resposta="Até R$ 120,00 por dia.", chunks_usados=["006"])
    monkeypatch.setattr(modulo_config, "RAIZ", tmp_path)
    monkeypatch.setattr(modulo_config, "carregar_config", lambda: config)
    monkeypatch.setattr(modulo_config, "criar_cliente", lambda: cliente)
    monkeypatch.setattr(grafo, "abrir_colecao", lambda _: colecao)
    yield AppTest.from_file(str(RAIZ / "simulador.py"), default_timeout=30).run()
    st.cache_resource.clear()


def test_pergunta_resposta_e_joia(tela, tmp_path):
    tela.chat_input[0].set_value(PERGUNTA).run()
    assert not tela.exception
    assert "120,00" in tela.chat_message[1].markdown[0].value
    assert "006" in tela.expander[0].markdown[0].value

    tela.feedback[0].set_value(0).run()
    tela.text_input[0].set_value("faltou a exceção").run()
    [linha] = feedback.ler(tmp_path / "data" / "feedback.csv")
    assert (linha["pergunta"], linha["avaliacao"], linha["comentario"]) == (PERGUNTA, "negativa", "faltou a exceção")

    tela.feedback[0].set_value(1).run()
    [linha] = feedback.ler(tmp_path / "data" / "feedback.csv")
    assert (linha["avaliacao"], linha["comentario"]) == ("positiva", "")


def test_falha_da_api_vira_aviso(tela, cliente, monkeypatch):
    def falhar(**_):
        raise ConnectionError("sem internet")

    monkeypatch.setattr(cliente.responses, "parse", falhar)
    tela.chat_input[0].set_value(PERGUNTA).run()
    assert not tela.exception
    assert "ConnectionError" in tela.error[0].value


def test_sem_chave_mostra_o_que_fazer(monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "")
    tela = AppTest.from_file(str(RAIZ / "simulador.py"), default_timeout=30).run()
    assert "OPENAI_API_KEY" in tela.error[0].value
