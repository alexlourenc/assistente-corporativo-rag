"""Indexação: chunks → embeddings → banco vetorial."""
from __future__ import annotations

from collections import Counter

import chromadb
from chromadb.config import Settings

from .config import Config
from .documentos import ler_chunks

COLECAO = "politica_viagens"


def gerar_embeddings(cliente, modelo: str, textos: list[str], uso: Counter | None = None) -> list[list[float]]:
    """Transforma cada texto em um vetor. Usada na indexação e também na pergunta."""
    resposta = cliente.embeddings.create(model=modelo, input=textos)
    if uso is not None:
        uso["tokens_embedding"] += resposta.usage.total_tokens
    return [item.embedding for item in resposta.data]


def abrir_banco(config: Config):
    config.pasta_indice.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(config.pasta_indice), settings=Settings(anonymized_telemetry=False)
    )


def indexar(config: Config, cliente) -> int:
    """Recria o índice do zero. São poucos chunks, e assim não sobra vetor antigo."""
    chunks = ler_chunks(config.pasta_chunks)
    # O título entra no texto do embedding porque resume o assunto do trecho
    vetores = gerar_embeddings(cliente, config.modelo_embedding, [f"{c.titulo}\n{c.texto}" for c in chunks])

    banco = abrir_banco(config)
    if COLECAO in [c.name for c in banco.list_collections()]:
        banco.delete_collection(COLECAO)
    colecao = banco.create_collection(
        COLECAO,
        embedding_function=None,  # os vetores já chegam prontos
        configuration={"hnsw": {"space": "cosine"}},
        metadata={"modelo_embedding": config.modelo_embedding},
    )
    colecao.add(
        ids=[c.id for c in chunks],
        embeddings=vetores,
        documents=[c.texto for c in chunks],  # texto original, sem alteração
        metadatas=[{"titulo": c.titulo, "arquivo": c.arquivo} for c in chunks],
    )
    return colecao.count()
