"""Configuração: tudo o que pode mudar sem mexer no código vem do arquivo .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")


@dataclass(frozen=True)
class Config:
    modelo_llm: str = "gpt-6-luna"
    esforco_raciocinio: str = "low"
    modelo_embedding: str = "text-embedding-3-small"
    top_k: int = 4
    similaridade_minima: float = 0.25
    pasta_chunks: Path = RAIZ / "chunks"
    pasta_indice: Path = RAIZ / "data" / "chroma"

    def __post_init__(self) -> None:
        if self.top_k < 1:
            raise ValueError("TOP_K deve ser maior que zero")
        if not 0 <= self.similaridade_minima <= 1:
            raise ValueError("SIMILARIDADE_MINIMA deve estar entre 0 e 1")


def carregar_config() -> Config:
    """Lê o ambiente. O que não estiver definido fica com o valor padrão."""
    padrao = Config()
    return Config(
        modelo_llm=os.getenv("MODELO_LLM") or padrao.modelo_llm,
        esforco_raciocinio=os.getenv("ESFORCO_RACIOCINIO") or padrao.esforco_raciocinio,
        modelo_embedding=os.getenv("MODELO_EMBEDDING") or padrao.modelo_embedding,
        top_k=int(os.getenv("TOP_K") or padrao.top_k),
        similaridade_minima=float(os.getenv("SIMILARIDADE_MINIMA") or padrao.similaridade_minima),
    )


def criar_cliente():
    """Cliente da OpenAI. A chave é lida do ambiente e nunca aparece no código."""
    from openai import OpenAI

    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("Falta a OPENAI_API_KEY. Copie .env.example para .env e preencha a chave.")
    return OpenAI()
