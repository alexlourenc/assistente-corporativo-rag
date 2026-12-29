"""Roda todas as perguntas e grava as evidências em reports/evidencias.md.

    python -m avaliacao.executar
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from assistente.config import RAIZ, Config, carregar_config, criar_cliente
from assistente.grafo import criar_grafo
from assistente.recuperacao import abrir_colecao, buscar

PERGUNTAS = Path(__file__).with_name("perguntas.json")
RELATORIO = RAIZ / "reports" / "evidencias.md"
VALORES_K = (1, 2, 3, 4, 5)


def avaliar(caso: dict, estado: dict) -> dict[str, bool]:
    """Conferências automáticas. A leitura humana da resposta continua necessária."""
    recuperados = {c["id"] for c in estado["chunks"]}
    texto = estado["resposta"]
    checagens = {"recuperou": set(caso["chunks"]) <= recuperados}
    if caso.get("aceita_recusa") and not estado["encontrou"]:
        checagens["resposta"] = True
    elif not caso["chunks"]:
        checagens["resposta"] = not estado["encontrou"]
    else:
        checagens["resposta"] = (
            estado["encontrou"]
            and set(caso["chunks"]) <= set(estado["fontes"])
            and all(re.search(fato, texto, re.IGNORECASE) for fato in caso["fatos"])
        )
    checagens["resposta"] &= not any(p.lower() in texto.lower() for p in caso.get("nao_pode", []))
    return checagens


def posicao_do_ultimo(caso: dict, ranking: list[dict]) -> int:
    """Menor K que traria todos os chunks esperados."""
    ordem = [c["id"] for c in ranking]
    return max(ordem.index(i) + 1 for i in caso["chunks"])


def montar_relatorio(config: Config, resultados: list[dict]) -> str:
    sim = lambda ok: "✅" if ok else "❌"
    com_resposta = [r for r in resultados if r["caso"]["chunks"]]
    linhas = [
        "# Evidências dos testes", "",
        f"Execução em {datetime.now():%d/%m/%Y %H:%M}. LLM `{config.modelo_llm}`, embedding "
        f"`{config.modelo_embedding}`, Top-K {config.top_k}, similaridade mínima {config.similaridade_minima}.", "",
        "As marcas são conferências automáticas: se os chunks esperados foram recuperados e se a resposta traz os "
        "fatos obrigatórios, cita a fonte certa ou recusa quando deve.", "",
        "## Resumo", "",
        "| # | Origem | Tipo | Recuperação | Resposta |", "|---|---|---|---|---|",
        *(f"| {r['caso']['id']} | {r['caso']['origem']} | {r['caso']['tipo']} | "
          f"{sim(r['checagens']['recuperou']) if r['caso']['chunks'] else 'não se aplica'} | {sim(r['checagens']['resposta'])} |"
          for r in resultados), "",
        "## Efeito do Top-K", "",
        "Em quantas perguntas todos os chunks esperados aparecem entre os K primeiros:", "",
        "| K | Perguntas atendidas |", "|---|---|",
        *(f"| {k} | {sum(posicao_do_ultimo(r['caso'], r['ranking']) <= k for r in com_resposta)} de {len(com_resposta)} |"
          for k in VALORES_K), "",
        "## Respostas", "",
    ]
    for r in resultados:
        caso, estado = r["caso"], r["estado"]
        linhas += [
            f"### {caso['id']}. {caso['tipo']}", "",
            f"**Pergunta:** {caso['pergunta']}", "",
            f"**Resposta gerada:** {estado['resposta']}", "",
            f"**Resposta esperada:** {caso['esperado']}", "",
            f"**Chunks esperados:** {', '.join(caso['chunks']) or 'nenhum'} | "
            f"**citados como fonte:** {', '.join(estado['fontes']) or 'nenhum'}", "",
            "| Chunk recuperado | Título | Similaridade |", "|---|---|---|",
            *(f"| {c['id']} | {c['titulo']} | {c['similaridade']:.3f} |" for c in estado["chunks"]), "",
        ]
    return "\n".join(linhas)


def executar(config: Config, cliente, colecao=None) -> list[dict]:
    colecao = colecao if colecao is not None else abrir_colecao(config)
    grafo = criar_grafo(config, cliente, colecao)
    resultados = []
    for caso in json.loads(PERGUNTAS.read_text(encoding="utf-8")):
        estado = grafo.invoke({"pergunta": caso["pergunta"]})
        ranking = buscar(config, cliente, colecao, caso["pergunta"], top_k=colecao.count())
        resultados.append({"caso": caso, "estado": estado, "ranking": ranking, "checagens": avaliar(caso, estado)})
        print(f"{caso['id']:>2}. {'ok   ' if all(resultados[-1]['checagens'].values()) else 'FALHA'} {caso['tipo']}")
    return resultados


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    config = carregar_config()
    resultados = executar(config, criar_cliente())
    RELATORIO.parent.mkdir(exist_ok=True)
    RELATORIO.write_text(montar_relatorio(config, resultados), encoding="utf-8")
    certos = sum(all(r["checagens"].values()) for r in resultados)
    print(f"\n{certos} de {len(resultados)} passaram. Relatório: {RELATORIO}")


if __name__ == "__main__":
    main()
