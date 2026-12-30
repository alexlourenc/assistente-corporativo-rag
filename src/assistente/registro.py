"""Registro da versão web em PostgreSQL: quem entrou, o que perguntou e como avaliou."""
from __future__ import annotations

import psycopg

LIMITE_POR_PESSOA = 20   # perguntas por dia
LIMITE_TOTAL = 200       # perguntas por dia, somando todos

TABELAS = """
CREATE TABLE IF NOT EXISTS usuarios (
    id              text PRIMARY KEY,          -- emissor + identificador da conta; o e-mail pode mudar
    email           text NOT NULL,
    nome            text NOT NULL,
    primeiro_acesso timestamptz NOT NULL DEFAULT now(),
    ultimo_acesso   timestamptz NOT NULL DEFAULT now(),
    acessos         integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS perguntas (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id text NOT NULL REFERENCES usuarios (id),
    data_hora  timestamptz NOT NULL DEFAULT now(),
    pergunta   text NOT NULL,
    resposta   text,
    encontrou  boolean,
    fontes     text[],
    modelo     text,
    avaliacao  text CHECK (avaliacao IN ('positiva', 'negativa')),
    comentario text
);
"""

# O dia vira à meia-noite de Brasília, e não à do servidor
CONTAR_HOJE = """
SELECT count(*) FILTER (WHERE usuario_id = %s), count(*) FROM perguntas
WHERE data_hora >= date_trunc('day', now() AT TIME ZONE 'America/Sao_Paulo') AT TIME ZONE 'America/Sao_Paulo'
"""


class Registro:
    def __init__(self, url: str) -> None:
        self.url = url
        with self._conectar() as banco:
            banco.execute(TABELAS)

    def _conectar(self):
        return psycopg.connect(self.url, connect_timeout=15)

    def entrar(self, usuario_id: str, email: str, nome: str) -> None:
        with self._conectar() as banco:
            banco.execute(
                """INSERT INTO usuarios (id, email, nome) VALUES (%s, %s, %s)
                   ON CONFLICT (id) DO UPDATE SET email = excluded.email, nome = excluded.nome,
                       ultimo_acesso = now(), acessos = usuarios.acessos + 1""",
                (usuario_id, email, nome),
            )

    def total_pessoas(self) -> int:
        with self._conectar() as banco:
            return banco.execute("SELECT count(*) FROM usuarios").fetchone()[0]

    def usadas_hoje(self, usuario_id: str) -> int:
        with self._conectar() as banco:
            return banco.execute(CONTAR_HOJE, (usuario_id,)).fetchone()[0]

    def reservar(self, usuario_id: str, pergunta: str) -> int | None:
        """Grava a pergunta antes de chamar o LLM. None = limite do dia atingido."""
        with self._conectar() as banco:
            # Uma reserva por vez: duas abas abertas não furam o limite
            banco.execute("SELECT pg_advisory_xact_lock(1)")
            da_pessoa, de_todos = banco.execute(CONTAR_HOJE, (usuario_id,)).fetchone()
            if da_pessoa >= LIMITE_POR_PESSOA or de_todos >= LIMITE_TOTAL:
                return None
            return banco.execute(
                "INSERT INTO perguntas (usuario_id, pergunta) VALUES (%s, %s) RETURNING id", (usuario_id, pergunta)
            ).fetchone()[0]

    def concluir(self, id_pergunta: int, resposta: str, encontrou: bool, fontes: list[str], modelo: str) -> None:
        with self._conectar() as banco:
            banco.execute(
                "UPDATE perguntas SET resposta = %s, encontrou = %s, fontes = %s, modelo = %s WHERE id = %s",
                (resposta, encontrou, fontes, modelo, id_pergunta),
            )

    def avaliar(self, id_pergunta: int, avaliacao: str | None, comentario: str) -> None:
        with self._conectar() as banco:
            banco.execute(
                "UPDATE perguntas SET avaliacao = %s, comentario = %s WHERE id = %s",
                (avaliacao, comentario or None, id_pergunta),
            )
