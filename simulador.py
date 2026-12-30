"""Simulador: tela de chat para experimentar o assistente e avaliar as respostas.

    streamlit run simulador.py

A tela não tem regra de negócio: ela chama o mesmo grafo usado na linha de comando.
"""
from __future__ import annotations

from uuid import uuid4

import streamlit as st

from assistente import feedback
from assistente.config import RAIZ, carregar_config, criar_cliente
from assistente.grafo import criar_grafo

ARQUIVO_FEEDBACK = RAIZ / "data" / "feedback.csv"
VOTOS = {1: "positiva", 0: "negativa"}  # valores devolvidos pelo componente de joia
EXEMPLOS = [
    "Qual é o limite de reembolso para despesas com alimentação?",
    "Posso viajar de classe executiva?",
    "Posso levar um acompanhante na viagem?",
]


@st.cache_resource(show_spinner="Abrindo o assistente...")
def abrir_assistente():
    """Fica em memória: o Streamlit roda este arquivo de novo a cada clique."""
    config = carregar_config()
    return config, criar_grafo(config, criar_cliente())


def salvar_voto(mensagem: dict, modelo: str) -> None:
    id_resposta = mensagem["id"]
    voto = VOTOS.get(st.session_state.get(f"voto_{id_resposta}"))
    # O comentário só existe no voto negativo
    comentario = st.session_state.get(f"comentario_{id_resposta}", "") if voto == "negativa" else ""
    try:
        feedback.registrar(
            ARQUIVO_FEEDBACK,
            id_resposta,
            voto,
            comentario=comentario.strip(),
            pergunta=mensagem["pergunta"],
            resposta=mensagem["resposta"],
            encontrou="sim" if mensagem["encontrou"] else "não",
            fontes=", ".join(mensagem["fontes"]),
            modelo=modelo,
        )
        mensagem["erro_voto"] = ""
    except PermissionError:
        mensagem["erro_voto"] = "O voto não foi salvo. Feche o feedback.csv no Excel e vote de novo."


def mostrar_resposta(mensagem: dict, modelo: str) -> None:
    # Sem o escape, dois "R$" na mesma frase viram fórmula matemática
    st.markdown(mensagem["resposta"].replace("$", "\\$"))
    if mensagem["fontes"]:
        with st.expander(f"Fontes ({len(mensagem['fontes'])})"):
            for chunk in mensagem["chunks"]:
                if chunk["id"] in mensagem["fontes"]:
                    st.markdown(f"**{chunk['id']} · {chunk['titulo']}** (similaridade {chunk['similaridade']:.2f})")
                    st.text(chunk["texto"])

    id_resposta = mensagem["id"]
    voto = st.feedback("thumbs", key=f"voto_{id_resposta}", on_change=salvar_voto, args=(mensagem, modelo))
    if voto == 0:
        st.text_input(
            "O que estava errado? (opcional, Enter para salvar)",
            key=f"comentario_{id_resposta}",
            on_change=salvar_voto,
            args=(mensagem, modelo),
        )
    if mensagem.get("erro_voto"):
        st.error(mensagem["erro_voto"])
    elif voto is not None:
        st.caption("Avaliação registrada.")


def main() -> None:
    st.set_page_config(page_title="Assistente de viagens", page_icon="✈️")
    st.title("Assistente de viagens corporativas")
    st.caption("Responde só com base na política de viagens. Cada pergunta é independente.")

    try:
        config, grafo = abrir_assistente()
    except SystemExit as erro:  # falta a chave ou o índice: a mensagem já explica o que fazer
        st.error(str(erro))
        st.stop()

    mensagens = st.session_state.setdefault("mensagens", [])

    with st.sidebar:
        st.subheader("Perguntas de exemplo")
        exemplo = next((e for e in EXEMPLOS if st.button(e, width="stretch")), None)
        st.subheader("Avaliações registradas")
        votos = [linha["avaliacao"] for linha in feedback.ler(ARQUIVO_FEEDBACK)]
        st.write(f"👍 {votos.count('positiva')}  👎 {votos.count('negativa')}")
        st.caption("Gravadas em data/feedback.csv")
        if st.button("Limpar conversa"):
            mensagens.clear()

    for mensagem in mensagens:
        st.chat_message("user").write(mensagem["pergunta"])
        with st.chat_message("assistant"):
            mostrar_resposta(mensagem, config.modelo_llm)

    digitada = (st.chat_input("Pergunte sobre a política de viagens") or "").strip()
    if pergunta := digitada or exemplo:
        st.chat_message("user").write(pergunta)
        with st.chat_message("assistant"), st.spinner("Consultando a política..."):
            try:
                estado = grafo.invoke({"pergunta": pergunta})
            except Exception as erro:  # rede, chave inválida ou limite de uso
                st.error(f"Não consegui responder agora ({type(erro).__name__}). Tente de novo em instantes.")
                st.stop()
        mensagens.append({**estado, "id": uuid4().hex[:8]})
        st.rerun()


main()
