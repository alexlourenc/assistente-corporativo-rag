"""Uso pela linha de comando.

    python -m assistente indexar
    python -m assistente perguntar "Qual é o limite de hospedagem?"
    python -m assistente conversar
"""
from __future__ import annotations

import argparse
import sys

from .config import carregar_config, criar_cliente
from .grafo import criar_grafo
from .indexacao import indexar


def mostrar(estado: dict) -> None:
    print(f"\n{estado['resposta']}\n")
    titulos = {c["id"]: c["titulo"] for c in estado["chunks"]}
    if estado["fontes"]:
        print("Fontes:", "; ".join(f"{i} {titulos[i]}" for i in estado["fontes"]))
    print("Recuperados:", ", ".join(f"{c['id']} ({c['similaridade']:.2f})" for c in estado["chunks"]))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # acentos no terminal do Windows
    comandos = argparse.ArgumentParser(prog="assistente")
    opcoes = comandos.add_subparsers(dest="comando", required=True)
    opcoes.add_parser("indexar", help="gera os embeddings e grava no banco vetorial")
    opcoes.add_parser("perguntar", help="responde uma pergunta").add_argument("pergunta")
    opcoes.add_parser("conversar", help="responde várias perguntas em sequência")
    args = comandos.parse_args()

    config, cliente = carregar_config(), criar_cliente()
    if args.comando == "indexar":
        print(f"{indexar(config, cliente)} chunks indexados em {config.pasta_indice}")
        return

    grafo = criar_grafo(config, cliente)
    if args.comando == "perguntar":
        mostrar(grafo.invoke({"pergunta": args.pergunta}))
        return
    print("Cada pergunta é independente. Enter vazio para sair.")
    while pergunta := input("\nPergunta: ").strip():
        mostrar(grafo.invoke({"pergunta": pergunta}))


if __name__ == "__main__":
    main()
