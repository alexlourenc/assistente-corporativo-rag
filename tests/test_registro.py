"""Roda só com um PostgreSQL de teste: TESTE_DATABASE_URL=postgresql://..."""
import os
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from assistente import registro as modulo
from assistente.registro import Registro

URL = os.getenv("TESTE_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sem PostgreSQL de teste")


@pytest.fixture
def registro():
    with psycopg.connect(URL) as banco:
        banco.execute("DROP TABLE IF EXISTS perguntas, usuarios")
    registro = Registro(URL)
    registro.entrar("a", "ana@exemplo.com", "Ana")
    return registro


MEDIDAS = {"tokens_embedding": 10, "tokens_entrada": 700, "tokens_saida": 60, "ms_busca": 300, "ms_geracao": 1700}


def consultar(sql):
    with psycopg.connect(URL) as banco:
        return banco.execute(sql).fetchall()


def test_mesma_pessoa_conta_uma_vez(registro):
    registro.entrar("a", "ana.nova@exemplo.com", "Ana")
    registro.entrar("b", "bia@exemplo.com", "Bia")
    assert registro.total_pessoas() == 2
    assert consultar("SELECT email, acessos FROM usuarios WHERE id = 'a'") == [("ana.nova@exemplo.com", 2)]


def test_guarda_resposta_e_troca_de_voto(registro):
    numero = registro.reservar("a", "Qual o limite?")
    registro.concluir(numero, "R$ 120,00", True, ["006"], "modelo", MEDIDAS)
    registro.avaliar(numero, "negativa", "faltou a exceção")
    registro.avaliar(numero, "positiva", "")
    assert consultar("SELECT resposta, fontes, avaliacao, comentario FROM perguntas") == [
        ("R$ 120,00", ["006"], "positiva", None)
    ]


def test_resumo_convive_com_perguntas_sem_medicao(registro):
    registro.reservar("a", "pergunta antiga")
    numero = registro.reservar("a", "Qual o limite?")
    registro.concluir(numero, "R$ 120,00", True, ["006"], "modelo", MEDIDAS)
    registro.avaliar(numero, "positiva", "")
    resumo = Registro(URL).resumo()  # abrir de novo não pode falhar com as colunas já criadas
    assert (resumo["perguntas"], resumo["respondidas"], resumo["medidas"], resumo["positivas"]) == (2, 1, 1, 1)
    assert (resumo["tokens_entrada"], resumo["ms_medio"]) == (700, 2000)


def test_limite_vale_por_pessoa_mesmo_com_pedidos_simultaneos(registro, monkeypatch):
    monkeypatch.setattr(modulo, "LIMITE_POR_PESSOA", 3)
    registro.entrar("b", "bia@exemplo.com", "Bia")
    with ThreadPoolExecutor(8) as grupo:
        aceitas = [n for n in grupo.map(lambda _: registro.reservar("a", "?"), range(8)) if n]
    assert len(aceitas) == 3
    assert (registro.usadas_hoje("a"), registro.usadas_hoje("b")) == (3, 0)
    assert registro.reservar("b", "?")


def test_limite_total_e_virada_do_dia(registro, monkeypatch):
    monkeypatch.setattr(modulo, "LIMITE_TOTAL", 1)
    assert registro.reservar("a", "?")
    assert registro.reservar("a", "?") is None
    consultar("UPDATE perguntas SET data_hora = now() - interval '1 day' RETURNING id")
    assert registro.reservar("a", "?")
