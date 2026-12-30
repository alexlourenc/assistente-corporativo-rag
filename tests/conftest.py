"""Testes sem internet e sem custo: um cliente falso ocupa o lugar da OpenAI."""
from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from types import SimpleNamespace

import pytest

from assistente.config import Config
from assistente.geracao import RespostaLLM
from assistente.indexacao import indexar
from assistente.recuperacao import abrir_colecao

IGNORADAS = {"a", "o", "de", "da", "do", "e", "em", "para", "que", "os", "as", "com", "se", "um", "uma", "por", "ou"}


def vetor(texto: str, tamanho: int = 512) -> list[float]:
    """Embedding de brinquedo: textos com palavras em comum ficam próximos."""
    v = [0.0] * tamanho
    v[0] = 0.01  # evita vetor nulo
    for palavra in set(re.findall(r"\w+", texto.lower())) - IGNORADAS:
        v[1 + int(hashlib.md5(palavra[:6].encode()).hexdigest(), 16) % (tamanho - 1)] += 1
    return v


class ClienteFalso:
    def __init__(self) -> None:
        self.saida = RespostaLLM(encontrou=True, resposta="ok", chunks_usados=["006"])
        self.pedidos: list[dict] = []
        self.embeddings = SimpleNamespace(create=self._embeddings)
        self.responses = SimpleNamespace(parse=self._parse)

    def _embeddings(self, model, input):
        return SimpleNamespace(data=[SimpleNamespace(embedding=vetor(t)) for t in input], usage=SimpleNamespace(total_tokens=10))

    def _parse(self, **pedido):
        self.pedidos.append(pedido)
        return SimpleNamespace(
            output_parsed=self.saida, usage=SimpleNamespace(input_tokens=700, output_tokens=60)
        )


@pytest.fixture
def cliente() -> ClienteFalso:
    return ClienteFalso()


@pytest.fixture
def config(tmp_path) -> Config:
    return replace(Config(), pasta_indice=tmp_path / "chroma", similaridade_minima=0.05)


@pytest.fixture
def colecao(config, cliente):
    indexar(config, cliente)
    return abrir_colecao(config)
