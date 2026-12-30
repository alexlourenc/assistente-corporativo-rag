"""Registro do 👍/👎 em um CSV que abre direto no Excel."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

CAMPOS = ["id", "data_hora", "avaliacao", "comentario", "pergunta", "resposta", "encontrou", "fontes", "modelo"]


def ler(arquivo: Path) -> list[dict]:
    if not arquivo.exists():
        return []
    with arquivo.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def registrar(arquivo: Path, id_resposta: str, avaliacao: str | None, **dados) -> None:
    """Guarda um voto por resposta: o novo substitui o anterior, e None retira o voto."""
    linhas = [linha for linha in ler(arquivo) if linha["id"] != id_resposta]
    if avaliacao:
        agora = datetime.now().isoformat(sep=" ", timespec="seconds")
        linhas.append({"id": id_resposta, "data_hora": agora, "avaliacao": avaliacao, **dados})

    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: acentos certos no Excel
        tabela = csv.DictWriter(f, CAMPOS, delimiter=";", restval="")
        tabela.writeheader()
        tabela.writerows(linhas)
