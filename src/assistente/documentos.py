"""Leitura dos chunks: o texto vem do arquivo, o id e o título vêm do nome."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

NOME_ESPERADO = re.compile(r"(\d{3})_(.+)\.txt")


@dataclass(frozen=True)
class Chunk:
    id: str
    titulo: str
    texto: str
    arquivo: str


def ler_chunks(pasta: Path) -> list[Chunk]:
    """Ex.: 006_alimentacao.txt vira id '006' e título 'Alimentacao'."""
    chunks = []
    for caminho in sorted(pasta.glob("*.txt")):
        partes = NOME_ESPERADO.fullmatch(caminho.name)
        if not partes:
            raise ValueError(f"Nome fora do padrão NNN_titulo.txt: {caminho.name}")
        identificador, titulo = partes.groups()
        texto = caminho.read_text(encoding="utf-8").strip()
        if not texto:
            raise ValueError(f"Chunk vazio: {caminho.name}")
        chunks.append(Chunk(identificador, titulo.replace("_", " ").capitalize(), texto, caminho.name))
    if not chunks:
        raise FileNotFoundError(f"Nenhum chunk encontrado em {pasta}")
    if len({c.id for c in chunks}) != len(chunks):
        raise ValueError("Há chunks com o mesmo id")
    return chunks
