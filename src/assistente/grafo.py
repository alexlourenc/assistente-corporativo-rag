"""Fluxo do assistente em LangGraph.

    retrieve ──► há trecho parecido? ──sim──► generate ──► verify ──► fim
                        └────────não────► sem_informacao ──────────► fim

Cada nó recebe o estado, faz uma única tarefa e devolve só os campos que alterou.
"""
from __future__ import annotations

from collections import Counter
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .config import Config
from .geracao import RespostaLLM, gerar
from .recuperacao import ChunkRecuperado, abrir_colecao, buscar

SEM_INFORMACAO = (
    "Não encontrei essa informação na política de viagens disponibilizada. "
    "Recomendo confirmar com o seu gestor ou com o setor financeiro."
)


class Estado(TypedDict, total=False):
    pergunta: str
    ranking: list[ChunkRecuperado]  # preenchido por retrieve: todos os chunks, do mais ao menos parecido
    chunks: list[ChunkRecuperado]  # preenchido por retrieve: só os K primeiros, que vão para o LLM
    rascunho: RespostaLLM          # preenchido por generate
    resposta: str                  # preenchido por verify ou sem_informacao
    fontes: list[str]
    encontrou: bool
    medidas: Counter               # tokens e tempos, somados por retrieve e generate


def criar_grafo(config: Config, cliente, colecao=None):
    colecao = colecao if colecao is not None else abrir_colecao(config)

    def retrieve(estado: Estado) -> Estado:
        """Ordena os chunks pela proximidade com a pergunta e separa os K primeiros."""
        inicio, medidas = perf_counter(), Counter()
        ranking = buscar(config, cliente, colecao, estado["pergunta"], top_k=colecao.count(), uso=medidas)
        medidas["ms_busca"] = round((perf_counter() - inicio) * 1000)
        return {"ranking": ranking, "chunks": ranking[: config.top_k], "medidas": medidas}

    def ha_trecho_parecido(estado: Estado) -> str:
        """Se nem o melhor chunk é parecido, nem vale chamar o LLM."""
        melhor = max((c["similaridade"] for c in estado["chunks"]), default=0)
        return "generate" if melhor >= config.similaridade_minima else "sem_informacao"

    def generate(estado: Estado) -> Estado:
        """Pede ao LLM uma resposta baseada só nos chunks recuperados."""
        inicio, medidas = perf_counter(), Counter(estado["medidas"])
        rascunho = gerar(config, cliente, estado["pergunta"], estado["chunks"], uso=medidas)
        medidas["ms_geracao"] = round((perf_counter() - inicio) * 1000)
        return {"rascunho": rascunho, "medidas": medidas}

    def verify(estado: Estado) -> Estado:
        """Só aprova respostas que citam chunks realmente recuperados."""
        rascunho = estado["rascunho"]
        recuperados = {c["id"] for c in estado["chunks"]}
        fontes = sorted(set(rascunho.chunks_usados) & recuperados)
        if not (rascunho.encontrou and rascunho.resposta.strip() and fontes):
            return sem_informacao(estado)
        return {"resposta": rascunho.resposta.strip(), "fontes": fontes, "encontrou": True}

    def sem_informacao(_: Estado) -> Estado:
        """Resposta fixa: o LLM não escreve nada quando a política não responde."""
        return {"resposta": SEM_INFORMACAO, "fontes": [], "encontrou": False}

    grafo = StateGraph(Estado)
    grafo.add_node("retrieve", retrieve)
    grafo.add_node("generate", generate)
    grafo.add_node("verify", verify)
    grafo.add_node("sem_informacao", sem_informacao)
    grafo.add_edge(START, "retrieve")
    grafo.add_conditional_edges("retrieve", ha_trecho_parecido, ["generate", "sem_informacao"])
    grafo.add_edge("generate", "verify")
    grafo.add_edge("verify", END)
    grafo.add_edge("sem_informacao", END)
    return grafo.compile()
