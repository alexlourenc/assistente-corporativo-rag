"""Recuperação: encontra os chunks mais parecidos com a pergunta."""
from __future__ import annotations

from collections import Counter
from typing import TypedDict

from .config import Config
from .indexacao import COLECAO, abrir_banco, gerar_embeddings


class ChunkRecuperado(TypedDict):
    id: str
    titulo: str
    texto: str
    similaridade: float


def abrir_colecao(config: Config):
    banco = abrir_banco(config)
    if COLECAO not in [c.name for c in banco.list_collections()]:
        raise SystemExit("Índice não encontrado. Rode antes: python -m assistente indexar")
    colecao = banco.get_collection(COLECAO, embedding_function=None)
    usado = (colecao.metadata or {}).get("modelo_embedding")
    if usado != config.modelo_embedding:
        # Vetores de modelos diferentes não são comparáveis entre si
        raise SystemExit(f"O índice usa {usado}, mas a configuração pede {config.modelo_embedding}. Indexe de novo.")
    return colecao


def buscar(
    config: Config, cliente, colecao, pergunta: str, top_k: int | None = None, uso: Counter | None = None
) -> list[ChunkRecuperado]:
    """Busca semântica. Similaridade = 1 - distância do cosseno: quanto maior, mais parecido."""
    vetor = gerar_embeddings(cliente, config.modelo_embedding, [pergunta], uso)
    achados = colecao.query(
        query_embeddings=vetor,
        n_results=min(top_k or config.top_k, colecao.count()),
        include=["documents", "metadatas", "distances"],
    )
    return [
        {"id": i, "titulo": m["titulo"], "texto": t, "similaridade": round(1 - d, 4)}
        for i, t, m, d in zip(
            achados["ids"][0], achados["documents"][0], achados["metadatas"][0], achados["distances"][0]
        )
    ]
