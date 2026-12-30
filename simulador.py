"""Simulador: tela de chat para experimentar o assistente e avaliar as respostas.

    streamlit run simulador.py --server.address localhost

Local: sem login, com o feedback em data/feedback.csv.
Web: quando existe o secrets.toml, exige login e grava tudo no PostgreSQL.
A tela não tem regra de negócio: ela chama o mesmo grafo usado na linha de comando.
"""
from __future__ import annotations

from uuid import uuid4

import streamlit as st

from assistente import feedback
from assistente.config import RAIZ, carregar_config, criar_cliente
from assistente.grafo import criar_grafo
from assistente.indexacao import indexar
from assistente.registro import LIMITE_POR_PESSOA, Registro

ARQUIVO_FEEDBACK = RAIZ / "data" / "feedback.csv"
VOTOS = {1: "positiva", 0: "negativa"}  # valores devolvidos pelo componente de joia
PROVEDORES = {"google": "Entrar com Google", "microsoft": "Entrar com Microsoft"}
PRIVACIDADE = "https://github.com/alexlourenc/assistente-corporativo-rag/blob/main/PRIVACIDADE.md"
EXEMPLOS = [
    "Qual é o limite de reembolso para despesas com alimentação?",
    "Posso viajar de classe executiva?",
    "Posso levar um acompanhante na viagem?",
]


def ler_segredos() -> dict:
    """Vazio no uso local. O Streamlit também copia os valores simples para o ambiente."""
    try:
        return st.secrets.to_dict()
    except FileNotFoundError:
        return {}


@st.cache_resource(show_spinner="Abrindo o assistente...")
def abrir_assistente(web: bool):
    """Fica em memória: o Streamlit roda este arquivo de novo a cada clique."""
    config, cliente = carregar_config(), criar_cliente()
    if web:  # o servidor começa sem a pasta data/
        indexar(config, cliente)
    return config, criar_grafo(config, cliente)


@st.cache_resource(show_spinner="Conectando ao banco...")
def abrir_registro(_url: str) -> Registro:
    return Registro(_url)


@st.cache_data(ttl=60, show_spinner=False)
def contar_pessoas(_registro: Registro) -> int:
    return _registro.total_pessoas()


def exigir_login(segredos: dict) -> tuple[Registro, str]:
    """Só devolve o controle para quem entrou. Configuração incompleta bloqueia a tela."""
    provedores = [p for p in PROVEDORES if p in segredos.get("auth", {})]
    if not provedores or not segredos.get("DATABASE_URL"):
        st.error("Configuração incompleta: faltam o login ou o banco nos segredos do aplicativo.")
        st.stop()

    if not st.user.is_logged_in:
        st.write("Entre com a sua conta para fazer perguntas.")
        for provedor in provedores:
            st.button(PROVEDORES[provedor], on_click=st.login, args=(provedor,))
        st.caption(
            "Ao entrar, ficam registrados seu nome, e-mail, acessos, perguntas e avaliações, usados só para "
            "controlar o uso e melhorar o assistente. Não vemos a sua senha. Não informe dados sigilosos. "
            f"[Política de privacidade]({PRIVACIDADE})"
        )
        st.stop()

    dados = st.user.to_dict()
    usuario_id = f"{dados['iss']}|{dados['sub']}"
    registro = abrir_registro(segredos["DATABASE_URL"])
    if st.session_state.get("usuario_id") != usuario_id:  # uma vez por visita
        email = dados.get("email") or dados.get("preferred_username") or "não informado"
        registro.entrar(usuario_id, email, dados.get("name") or email)
        contar_pessoas.clear()
        st.session_state["usuario_id"] = usuario_id
    return registro, usuario_id


def salvar_voto(mensagem: dict, modelo: str, registro: Registro | None) -> None:
    id_resposta = mensagem["id"]
    voto = VOTOS.get(st.session_state.get(f"voto_{id_resposta}"))
    # O comentário só existe no voto negativo
    comentario = st.session_state.get(f"comentario_{id_resposta}", "") if voto == "negativa" else ""
    try:
        if registro:
            registro.avaliar(id_resposta, voto, comentario.strip())
        else:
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
    except Exception:  # banco fora do ar
        mensagem["erro_voto"] = "O voto não foi salvo. Tente de novo em instantes."


def mostrar_resposta(mensagem: dict, modelo: str, registro: Registro | None) -> None:
    # Sem o escape, dois "R$" na mesma frase viram fórmula matemática
    st.markdown(mensagem["resposta"].replace("$", "\\$"))
    if mensagem["fontes"]:
        with st.expander(f"Fontes ({len(mensagem['fontes'])})"):
            for chunk in mensagem["chunks"]:
                if chunk["id"] in mensagem["fontes"]:
                    st.markdown(f"**{chunk['id']} · {chunk['titulo']}** (similaridade {chunk['similaridade']:.2f})")
                    st.text(chunk["texto"])

    id_resposta, argumentos = mensagem["id"], (mensagem, modelo, registro)
    voto = st.feedback("thumbs", key=f"voto_{id_resposta}", on_change=salvar_voto, args=argumentos)
    if voto == 0:
        st.text_input(
            "O que estava errado? (opcional, Enter para salvar)",
            key=f"comentario_{id_resposta}",
            max_chars=500,
            on_change=salvar_voto,
            args=argumentos,
        )
    if mensagem.get("erro_voto"):
        st.error(mensagem["erro_voto"])
    elif voto is not None:
        st.caption("Avaliação registrada.")


def mostrar_lateral(registro: Registro | None, mensagens: list) -> str | None:
    """Devolve a pergunta de exemplo clicada, se houver."""
    with st.sidebar:
        st.subheader("Perguntas de exemplo")
        exemplo = next((e for e in EXEMPLOS if st.button(e, width="stretch")), None)
        if registro:
            st.metric("Pessoas que já acessaram", contar_pessoas(registro))
            st.caption(f"Limite de {LIMITE_POR_PESSOA} perguntas por dia para cada pessoa.")
        else:
            st.subheader("Avaliações registradas")
            votos = [linha["avaliacao"] for linha in feedback.ler(ARQUIVO_FEEDBACK)]
            st.write(f"👍 {votos.count('positiva')}  👎 {votos.count('negativa')}")
            st.caption("Gravadas em data/feedback.csv")
        if st.button("Limpar conversa"):
            mensagens.clear()
        if registro:
            st.button("Sair", on_click=st.logout)
    return exemplo


def responder(grafo, pergunta: str, modelo: str, registro: Registro | None, usuario_id: str) -> dict | None:
    """None = limite do dia atingido."""
    if not registro:
        return {**grafo.invoke({"pergunta": pergunta}), "id": uuid4().hex[:8]}
    id_pergunta = registro.reservar(usuario_id, pergunta)
    if id_pergunta is None:
        return None
    estado = grafo.invoke({"pergunta": pergunta})
    registro.concluir(id_pergunta, estado["resposta"], estado["encontrou"], estado["fontes"], modelo)
    return {**estado, "id": id_pergunta}


def main() -> None:
    st.set_page_config(page_title="Assistente de viagens", page_icon="✈️")
    st.title("Assistente de viagens corporativas")
    st.caption("Responde só com base na política de viagens. Cada pergunta é independente.")

    segredos = ler_segredos()
    registro, usuario_id = exigir_login(segredos) if segredos else (None, "")
    try:
        config, grafo = abrir_assistente(web=bool(segredos))
    except SystemExit as erro:  # falta a chave ou o índice: a mensagem já explica o que fazer
        st.error(str(erro))
        st.stop()

    mensagens = st.session_state.setdefault("mensagens", [])
    exemplo = mostrar_lateral(registro, mensagens)
    for mensagem in mensagens:
        st.chat_message("user").write(mensagem["pergunta"])
        with st.chat_message("assistant"):
            mostrar_resposta(mensagem, config.modelo_llm, registro)

    digitada = (st.chat_input("Pergunte sobre a política de viagens", max_chars=500) or "").strip()
    if pergunta := digitada or exemplo:
        st.chat_message("user").write(pergunta)
        with st.chat_message("assistant"), st.spinner("Consultando a política..."):
            try:
                resposta = responder(grafo, pergunta, config.modelo_llm, registro, usuario_id)
            except Exception as erro:  # rede, chave inválida, limite de gasto ou banco
                st.error(f"Não consegui responder agora ({type(erro).__name__}). Tente de novo em instantes.")
                st.stop()
            if resposta is None:
                st.warning("O limite de perguntas de hoje foi atingido. Volte amanhã.")
                st.stop()
        mensagens.append(resposta)
        st.rerun()


main()
