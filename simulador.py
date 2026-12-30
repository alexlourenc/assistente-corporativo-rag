"""Simulador: tela de chat para experimentar o assistente e avaliar as respostas.

    streamlit run simulador.py --server.address localhost

Local: sem login, com o feedback em data/feedback.csv.
Web: quando existe o secrets.toml, exige login e grava tudo no PostgreSQL.
A tela não tem regra de negócio: ela chama o mesmo grafo usado na linha de comando.
"""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import streamlit as st

from assistente import feedback
from assistente.config import RAIZ, Config, carregar_config, criar_cliente
from assistente.grafo import criar_grafo
from assistente.indexacao import indexar
from assistente.registro import LIMITE_POR_PESSOA, Registro
from assistente.sugestoes import sortear

ARQUIVO_FEEDBACK = RAIZ / "data" / "feedback.csv"
VOTOS = {1: "positiva", 0: "negativa"}  # valores devolvidos pelo componente de joia
PROVEDORES = {"google": "Entrar com Google", "microsoft": "Entrar com Microsoft"}
PRIVACIDADE = "https://github.com/alexlourenc/assistente-corporativo-rag/blob/main/PRIVACIDADE.md"
CODIGO = "https://github.com/alexlourenc/assistente-corporativo-rag"
PLACA = """
<div class="placa">
  <i></i>
  <div><strong>Assistente de viagens</strong><span>Política de viagens e reembolsos</span></div>
</div>
"""
# Os títulos vêm dos nomes dos arquivos, que não têm acento. A correção vale só para a tela
ACENTOS = {
    "abrangencia": "abrangência", "Solicitacao": "Solicitação", "Aprovacao": "Aprovação", "aereas": "aéreas",
    "Alimentacao": "Alimentação", "nao": "não", "reembolsaveis": "reembolsáveis", "Comprovacao": "Comprovação",
    "prestacao": "prestação", "Analise": "Análise", "Devolucao": "Devolução",
}


def acentuar(titulo: str) -> str:
    return " ".join(ACENTOS.get(palavra, palavra) for palavra in titulo.split())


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


def mostrar_entrada(provedores: list[str]) -> None:
    texto, acesso = st.columns([3, 2], gap="large", vertical_alignment="center")
    with texto:
        st.html(
            '<p class="chamada">Pergunte antes de viajar. Evite surpresa no reembolso.</p>'
            '<p class="apoio">Limites, prazos e aprovações, respondidos só com base na política de viagens '
            "e com o trecho usado à vista. Se a política não diz, o assistente avisa.</p>"
        )
    with acesso, st.container(border=True, key="entrada"):
        st.markdown("**Entre para fazer perguntas**")
        for provedor in provedores:
            st.button(PROVEDORES[provedor], on_click=st.login, args=(provedor,), type="primary", width="stretch")
        st.caption(f"Até {LIMITE_POR_PESSOA} perguntas por dia. Não vemos a sua senha.")
    st.caption(
        "Projeto de estudo com a política de uma empresa fictícia. Ao entrar, ficam registrados nome, e-mail, acessos, "
        "perguntas e avaliações, para controlar o uso e melhorar o assistente. Não informe dados sigilosos. "
        f"[Política de privacidade]({PRIVACIDADE})"
    )


def exigir_login(segredos: dict) -> tuple[Registro, str]:
    """Só devolve o controle para quem entrou. Configuração incompleta bloqueia a tela."""
    provedores = [p for p in PROVEDORES if p in segredos.get("auth", {})]
    if not provedores or not segredos.get("DATABASE_URL"):
        st.error("Configuração incompleta: faltam o login ou o banco nos segredos do aplicativo.")
        st.stop()

    if not st.user.is_logged_in:
        mostrar_entrada(provedores)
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


def milhar(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def segundos(ms: int) -> str:
    return f"{ms / 1000:.1f} s".replace(".", ",")


def descrever_caminho(mensagem: dict, config: Config) -> str:
    """Conta em palavras por quais nós do grafo a pergunta passou."""
    melhor = f"{mensagem['ranking'][0]['similaridade']:.2f}".replace(".", ",")
    minimo = f"{config.similaridade_minima:.2f}".replace(".", ",")
    if "rascunho" not in mensagem:
        return (
            f"`retrieve` → `sem_informacao`. O trecho mais parecido teve similaridade {melhor}, abaixo do mínimo de "
            f"{minimo}, e o modelo nem foi chamado."
        )
    caminho = f"`retrieve` → `generate` → `verify`. O trecho mais parecido teve similaridade {melhor} (mínimo: {minimo})"
    if mensagem["encontrou"]:
        return f"{caminho}, e a resposta passou na conferência das fontes."
    return f"{caminho}, mas os trechos não respondem à pergunta. Por isso saiu o aviso padrão."


def mostrar_bastidores(mensagem: dict, config: Config) -> None:
    medidas = mensagem["medidas"]
    with st.expander("Como a busca foi feita", icon=":material/manage_search:"):
        st.markdown(descrever_caminho(mensagem, config))
        st.dataframe(
            [
                {
                    "#": posicao,
                    "Trecho": f"{c['id']} {acentuar(c['titulo'])}",
                    "Distância": 1 - c["similaridade"],
                    "Similaridade": max(c["similaridade"], 0),
                    "Situação": (
                        "Usado na resposta" if c["id"] in mensagem["fontes"]
                        else "Lido pelo modelo" if posicao <= config.top_k and "rascunho" in mensagem
                        else "Fora"
                    ),
                }
                for posicao, c in enumerate(mensagem["ranking"], start=1)
            ],
            hide_index=True,
            height="content",
            column_config={
                "#": st.column_config.NumberColumn(width=40),
                "Distância": st.column_config.NumberColumn(format="%.3f", width="small"),
                "Similaridade": st.column_config.ProgressColumn(format="%.3f", min_value=0, max_value=1),
            },
        )
        st.caption(
            "A pergunta e os trechos viram vetores, listas de números que representam o significado. A distância do "
            "cosseno compara os dois: quanto menor, mais parecido. Similaridade = 1 − distância. "
            f"Só os {config.top_k} primeiros vão para o modelo, que escolhe quais usar."
        )
        st.markdown("**Tokens e tempo**")
        entrada, saida, total, tempo = st.columns(4)
        entrada.metric("Entrada", milhar(medidas["tokens_entrada"]))
        saida.metric("Saída", milhar(medidas["tokens_saida"]))
        total.metric("Total", milhar(sum(medidas[m] for m in medidas if m.startswith("tokens"))))
        tempo.metric("Tempo", segundos(medidas["ms_busca"] + medidas["ms_geracao"]))
        st.caption(
            f"O total inclui {medidas['tokens_embedding']} tokens para transformar a pergunta em vetor. "
            f"Busca: {segundos(medidas['ms_busca'])}. Geração: {segundos(medidas['ms_geracao'])}. "
            f"Modelos: {config.modelo_llm} e {config.modelo_embedding}."
        )


@st.dialog("Métricas de uso", width="large")
def mostrar_metricas(registro: Registro) -> None:
    resumo = registro.resumo()
    linhas = [
        [
            ("Perguntas", milhar(resumo["perguntas"])),
            ("Respondidas", milhar(resumo["respondidas"])),
            ("Sem resposta na política", milhar(resumo["recusadas"])),
            ("Avaliações positivas", f"{resumo['positivas']} de {resumo['positivas'] + resumo['negativas']}"),
        ],
        [
            ("Tokens de entrada", milhar(resumo["tokens_entrada"])),
            ("Tokens de saída", milhar(resumo["tokens_saida"])),
            ("Tokens de embedding", milhar(resumo["tokens_embedding"])),
            ("Tempo médio", segundos(resumo["ms_medio"])),
        ],
    ]
    for linha in linhas:
        for coluna, (nome, valor) in zip(st.columns(4), linha):
            coluna.metric(nome, valor)
    st.caption(
        f"Soma de todas as pessoas, sem identificar ninguém. Tokens e tempo foram medidos em {resumo['medidas']} de "
        f"{resumo['perguntas']} perguntas: a medição começou depois das primeiras."
        if resumo["medidas"] < resumo["perguntas"]
        else "Soma de todas as pessoas, sem identificar ninguém."
    )


def mostrar_resposta(mensagem: dict, config: Config, registro: Registro | None) -> None:
    # Sem o escape, dois "R$" na mesma frase viram fórmula matemática
    st.markdown(mensagem["resposta"].replace("$", "\\$"))
    usados = [c for c in mensagem["chunks"] if c["id"] in mensagem["fontes"]]
    if usados:
        nomes = ", ".join(acentuar(c["titulo"]) for c in usados)
        with st.expander(f"Fonte: {nomes}", icon=":material/description:"):
            for chunk in usados:
                st.markdown(f"**{acentuar(chunk['titulo'])}** (trecho {chunk['id']})")
                st.text(chunk["texto"])
    mostrar_bastidores(mensagem, config)

    id_resposta, argumentos = mensagem["id"], (mensagem, config.modelo_llm, registro)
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


def mostrar_lateral(registro: Registro | None, usuario_id: str, mensagens: list) -> None:
    with st.sidebar:
        if registro:
            usadas = min(registro.usadas_hoje(usuario_id), LIMITE_POR_PESSOA)
            st.markdown(f"Olá, **{st.user.get('name') or 'visitante'}**")
            st.progress(usadas / LIMITE_POR_PESSOA, text=f"{usadas} de {LIMITE_POR_PESSOA} perguntas hoje")
            st.metric("Pessoas que já acessaram", contar_pessoas(registro), border=True)
        else:
            votos = [linha["avaliacao"] for linha in feedback.ler(ARQUIVO_FEEDBACK)]
            st.markdown("**Avaliações registradas**")
            st.write(f"👍 {votos.count('positiva')}  👎 {votos.count('negativa')}")
            st.caption("Gravadas em data/feedback.csv")
        if st.button("Nova conversa", icon=":material/add:", width="stretch", disabled=not mensagens):
            mensagens.clear()
            trocar_sugestoes()
            st.rerun()
        if registro:
            if st.button("Métricas de uso", icon=":material/monitoring:", width="stretch"):
                mostrar_metricas(registro)
            st.button("Sair", icon=":material/logout:", on_click=st.logout, width="stretch")
        st.caption(f"[Código do projeto]({CODIGO})  \n[Política de privacidade]({PRIVACIDADE})")


def trocar_sugestoes() -> None:
    st.session_state["sugestoes"] = sortear(evitar=tuple(st.session_state.get("sugestoes", ())))


def mostrar_sugestoes() -> str | None:
    """Primeira tela do chat. Devolve a pergunta clicada, se houver."""
    if "sugestoes" not in st.session_state:
        trocar_sugestoes()
    st.html('<p class="chamada">O que você quer saber sobre a viagem?</p>')
    escolhida = None
    with st.container(key="sugestoes"):
        itens = list(st.session_state["sugestoes"].items())
        for linha in (itens[:2], itens[2:]):
            for coluna, (pergunta, icone) in zip(st.columns(2), linha):
                # O escape evita que dois "R$" virem fórmula matemática
                if coluna.button(pergunta.replace("$", "\\$"), icon=icone, width="stretch"):
                    escolhida = pergunta
    st.button("Outras perguntas", icon=":material/shuffle:", on_click=trocar_sugestoes, type="tertiary")
    st.caption("Algumas não têm resposta na política, de propósito: nesses casos, o assistente deve avisar.")
    return escolhida


def responder(grafo, pergunta: str, modelo: str, registro: Registro | None, usuario_id: str) -> dict | None:
    """None = limite do dia atingido."""
    if not registro:
        return {**grafo.invoke({"pergunta": pergunta}), "id": uuid4().hex[:8]}
    id_pergunta = registro.reservar(usuario_id, pergunta)
    if id_pergunta is None:
        return None
    estado = grafo.invoke({"pergunta": pergunta})
    registro.concluir(id_pergunta, estado["resposta"], estado["encontrou"], estado["fontes"], modelo, estado["medidas"])
    return {**estado, "id": id_pergunta}


def main() -> None:
    st.set_page_config(page_title="Assistente de viagens", page_icon="✈️")
    st.html(Path(__file__).with_name("estilo.css"))
    st.html(PLACA)

    segredos = ler_segredos()
    registro, usuario_id = exigir_login(segredos) if segredos else (None, "")
    try:
        config, grafo = abrir_assistente(web=bool(segredos))
    except SystemExit as erro:  # falta a chave ou o índice: a mensagem já explica o que fazer
        st.error(str(erro))
        st.stop()

    mensagens = st.session_state.setdefault("mensagens", [])
    mostrar_lateral(registro, usuario_id, mensagens)
    for mensagem in mensagens:
        st.chat_message("user", avatar=":material/person:").write(mensagem["pergunta"])
        with st.chat_message("assistant", avatar=":material/travel:"):
            mostrar_resposta(mensagem, config, registro)

    # O espaço reservado some assim que a primeira pergunta é feita
    inicio = st.empty()
    sugerida = None
    if not mensagens:
        with inicio.container():
            sugerida = mostrar_sugestoes()

    digitada = (st.chat_input("Pergunte sobre a política de viagens", max_chars=500) or "").strip()
    if pergunta := digitada or sugerida:
        inicio.empty()
        st.chat_message("user", avatar=":material/person:").write(pergunta)
        with st.chat_message("assistant", avatar=":material/travel:"), st.spinner("Consultando a política..."):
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
