"""Feedback e tela de chat, com o cliente falso no lugar da OpenAI."""
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from assistente import config as modulo_config
from assistente import feedback, grafo
from assistente import registro as modulo_registro
from assistente.config import RAIZ
from assistente.geracao import RespostaLLM
from assistente.sugestoes import DESAFIOS, RESPONDIDAS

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


# ---------- versão web ----------
class Usuario(dict):
    is_logged_in = True
    to_dict = dict.copy


class RegistroFalso:
    def __init__(self, limite=20):
        self.limite, self.entradas, self.perguntas = limite, [], {}

    def entrar(self, *dados):
        self.entradas.append(dados)

    def total_pessoas(self):
        return 7

    def usadas_hoje(self, usuario_id):
        return len(self.perguntas)

    def reservar(self, usuario_id, pergunta):
        if len(self.perguntas) >= self.limite:
            return None
        self.perguntas[len(self.perguntas) + 1] = {"usuario": usuario_id, "pergunta": pergunta}
        return len(self.perguntas)

    def concluir(self, id_pergunta, resposta, *_):
        self.perguntas[id_pergunta]["resposta"] = resposta

    def resumo(self):
        return dict(perguntas=12, respondidas=9, recusadas=3, positivas=2, negativas=0, medidas=1,
                    tokens_embedding=10, tokens_entrada=1700, tokens_saida=60, ms_medio=2300)

    def avaliar(self, id_pergunta, avaliacao, comentario):
        self.perguntas[id_pergunta]["avaliacao"] = avaliacao


SEGREDOS = {"DATABASE_URL": "postgres://teste", "auth": {"google": {}, "microsoft": {}}}
CONTA = Usuario(iss="google", sub="1", email="ana@exemplo.com", name="Ana")


@pytest.fixture
def abrir_web(monkeypatch, config, cliente, colecao):
    def abrir(registro, usuario=CONTA, segredos=SEGREDOS):
        monkeypatch.setattr(st, "user", usuario)
        monkeypatch.setattr(modulo_registro, "Registro", lambda _: registro)
        tela = AppTest.from_file(str(RAIZ / "simulador.py"), default_timeout=30)
        for nome, valor in segredos.items():
            tela.secrets[nome] = valor
        return tela.run()

    st.cache_resource.clear()
    st.cache_data.clear()
    monkeypatch.setattr(modulo_config, "carregar_config", lambda: config)
    monkeypatch.setattr(modulo_config, "criar_cliente", lambda: cliente)
    yield abrir
    st.cache_resource.clear()
    st.cache_data.clear()


def test_web_sem_login_nao_mostra_o_chat(abrir_web):
    visitante = Usuario()
    visitante.is_logged_in = False
    tela = abrir_web(RegistroFalso(), visitante)
    assert [b.label for b in tela.button] == ["Entrar com Google", "Entrar com Microsoft"]
    assert not tela.chat_input


@pytest.mark.parametrize("falta", ["DATABASE_URL", "auth"])
def test_web_com_configuracao_incompleta_fica_bloqueada(abrir_web, falta):
    tela = abrir_web(RegistroFalso(), segredos={k: v for k, v in SEGREDOS.items() if k != falta})
    assert "incompleta" in tela.error[0].value
    assert not tela.chat_input


def test_web_registra_quem_entrou_pergunta_e_joia(abrir_web):
    registro = RegistroFalso()
    tela = abrir_web(registro)
    assert tela.metric[0].value == "7"
    tela.chat_input[0].set_value(PERGUNTA).run()
    tela.feedback[0].set_value(1).run()
    assert not tela.exception
    assert registro.entradas == [("google|1", "ana@exemplo.com", "Ana")]  # uma vez, apesar das várias execuções
    [linha] = registro.perguntas.values()
    assert (linha["usuario"], linha["pergunta"], linha["avaliacao"]) == ("google|1", PERGUNTA, "positiva")


def sugestoes_na_tela(tela):
    return [b for b in tela.button if b.label.replace("\\$", "$") in RESPONDIDAS | DESAFIOS]


def test_sugestao_vira_pergunta_e_sai_da_tela(abrir_web):
    registro = RegistroFalso()
    tela = abrir_web(registro)
    botao = sugestoes_na_tela(tela)[0]
    esperada = botao.label.replace("\\$", "$")
    botao.click().run()
    assert registro.perguntas[1]["pergunta"] == esperada
    assert not sugestoes_na_tela(tela)


def test_outras_perguntas_troca_todas(abrir_web):
    tela = abrir_web(RegistroFalso())
    antes = {b.label for b in sugestoes_na_tela(tela)}
    next(b for b in tela.button if b.label == "Outras perguntas").click().run()
    depois = {b.label for b in sugestoes_na_tela(tela)}
    assert len(antes) == len(depois) == 4
    assert not antes & depois


def test_bastidores_mostram_todos_os_trechos_e_os_tokens(abrir_web, config):
    tela = abrir_web(RegistroFalso())
    tela.chat_input[0].set_value(PERGUNTA).run()
    tabela = tela.dataframe[0].value
    assert len(tabela) == 15
    assert tabela["Distância"].is_monotonic_increasing
    assert list(tabela["Situação"][: config.top_k]).count("Fora") == 0
    assert set(tabela["Situação"][config.top_k :]) == {"Fora"}
    assert "Usado na resposta" in set(tabela["Situação"])
    assert {m.label: m.value for m in tela.metric if "okens" in m.label} == {
        "Tokens de entrada": "700", "Tokens de saída": "60", "Total de tokens": "770"
    }


def test_painel_de_metricas(abrir_web):
    tela = abrir_web(RegistroFalso())
    next(b for b in tela.button if b.label == "Métricas de uso").click().run()
    assert not tela.exception
    assert {"Perguntas", "Tempo médio"} <= {m.label for m in tela.metric}


def test_web_no_limite_nao_chama_o_llm(abrir_web, cliente):
    tela = abrir_web(RegistroFalso(limite=0))
    tela.chat_input[0].set_value(PERGUNTA).run()
    assert "limite" in tela.warning[0].value
    assert cliente.pedidos == []
