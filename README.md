# Assistente Corporativo: RAG com LangGraph

Assistente que responde dúvidas sobre a política de viagens e reembolsos de uma empresa fictícia. Ele usa só a documentação fornecida, mostra a fonte de cada resposta e avisa quando não encontra a informação.

Desafio 2 da trilha **Fast Track - IA, Turma 1** ([enunciado](https://github.com/LucasKiraly/fast-track-ia-t1/tree/main/desafios/assistente-corporativo)). Autor: Alex Lourenço.

**Experimente:** https://assistente-viagens-alex.streamlit.app (entrada com conta Google; se o app estiver dormindo, clique para acordar e aguarde cerca de um minuto).

## 1. Entendimento do problema

**O que é RAG.** *Retrieval-Augmented Generation* é buscar trechos relevantes em uma base de documentos e entregá-los ao modelo de linguagem junto com a pergunta. O modelo deixa de responder de memória e passa a responder com base no que recebeu.

**Por que aqui.** O modelo não conhece a política interna da empresa. Com RAG, o colaborador pergunta em linguagem natural e recebe a regra correta, sem procurar no documento.

| Etapa | Papel |
|---|---|
| Indexação | Transforma cada trecho da política em um vetor que representa o significado e guarda no banco vetorial |
| Recuperação | Transforma a pergunta em vetor e encontra os trechos mais próximos |
| Geração | Escreve a resposta a partir dos trechos recuperados |

**Por que fundamentar nos documentos.** Uma resposta inventada sobre limite ou prazo faz o colaborador gastar sem reembolso ou perder a data. Com a fonte à vista, qualquer pessoa pode conferir.

**Limitações de usar só essa documentação.** O assistente não sabe o que a política não diz, não conhece feriados, não consulta o caso de um colaborador e fica desatualizado se a política mudar sem nova indexação.

## 2. Arquitetura

```mermaid
flowchart LR
    C[chunks/] --> E1[embedding] --> V[(ChromaDB)]
    P[Pergunta] --> R[retrieve]
    V --> R
    R --> D{há trecho<br/>parecido?}
    D -->|sim| G[generate]
    D -->|não| S[sem_informacao]
    G --> VE[verify]
    VE --> F[Resposta + fontes]
    S --> F
```

| Nó | O que faz | Escreve no estado |
|---|---|---|
| `retrieve` | Gera o embedding da pergunta, ordena os trechos pela distância e separa os K primeiros | `ranking`, `chunks`, `medidas` |
| `generate` | Envia pergunta e trechos ao LLM, que responde em formato fixo | `rascunho`, `medidas` |
| `verify` | Só aprova a resposta se ela cita trechos realmente recuperados | `resposta`, `fontes`, `encontrou` |
| `sem_informacao` | Devolve o aviso padrão, sem texto escrito pelo LLM | `resposta`, `fontes`, `encontrou` |

O **estado** é um dicionário que passa por todos os nós. Cada nó lê o que precisa e devolve só o que alterou.

**Três proteções contra resposta inventada:**

1. Se nenhum trecho atinge a similaridade mínima, o LLM nem é chamado.
2. O prompt restringe a resposta ao contexto, e o modelo precisa declarar se encontrou a informação.
3. Resposta sem fonte válida é descartada e trocada pelo aviso padrão.

## 3. Decisões técnicas

| Decisão | Motivo | Alternativa |
|---|---|---|
| Embedding `text-embedding-3-small` | Barato, atende português e dispensa instalar modelos locais pesados | Modelo local com `sentence-transformers` |
| LLM `gpt-6-luna`, raciocínio `low` | Modelo de baixo custo, suficiente para regras curtas e contas simples | Modelos maiores, trocando uma linha do `.env` |
| ChromaDB local | Guarda vetor, texto e metadados juntos, sem servidor | FAISS, que guarda só vetores; pgvector, que exige PostgreSQL |
| Distância do cosseno | Compara o significado, sem depender do tamanho do texto | Distância euclidiana |
| Resposta em formato fixo | O código sabe com certeza se houve resposta e quais fontes foram usadas | Interpretar texto livre |
| Simulador em Streamlit | Tela de chat em Python puro, com o mesmo grafo da linha de comando | Página web com API própria |
| Feedback em CSV no uso local | Um avaliador por vez, e o arquivo abre no Excel | — |
| PostgreSQL na versão web | O disco do servidor é temporário, e há várias pessoas ao mesmo tempo | Planilha on-line |
| Login com Google ou Microsoft | A senha e a confirmação do e-mail ficam com o provedor, e o projeto não guarda senha | Cadastro próprio, que exige guardar hash, enviar e-mails e tratar troca de senha |
| Sem reranking | É opcional, e com 15 trechos curtos a busca já ordena um universo pequeno | Cross-Encoder, se a base crescer |

## 4. Estrutura

```text
├── chunks/                  # política original, sem alteração
├── src/assistente/
│   ├── config.py            # parâmetros lidos do .env
│   ├── documentos.py        # lê os chunks e extrai id e título do nome
│   ├── indexacao.py         # chunks → embeddings → ChromaDB
│   ├── recuperacao.py       # busca semântica com Top-K
│   ├── geracao.py           # prompt e chamada ao LLM
│   ├── grafo.py             # nós e caminhos do LangGraph
│   ├── feedback.py          # uso local: registro do 👍/👎 em CSV
│   ├── sugestoes.py         # perguntas prontas, sorteadas na tela inicial
│   ├── registro.py          # versão web: acessos, perguntas e limites no PostgreSQL
│   └── __main__.py          # linha de comando
├── simulador.py             # tela de chat em Streamlit
├── PRIVACIDADE.md           # dados registrados pela versão web
├── estilo.css, static/      # visual da tela e fonte Overpass
├── simulador.bat            # prepara o ambiente e abre o simulador no Windows
├── avaliacao/               # perguntas de teste e gerador das evidências
├── reports/evidencias.md    # pergunta, chunks recuperados e resposta
├── avaliar.bat              # prepara o ambiente e roda a avaliação no Windows
└── tests/                   # testes automáticos, sem internet
```

## 5. Como executar

Pré-requisitos: **Python 3.11 ou mais novo** e uma chave da API da OpenAI.

```powershell
git clone https://github.com/alexlourenc/assistente-corporativo-rag.git
cd assistente-corporativo-rag

python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

copy .env.example .env            # Linux/macOS: cp .env.example .env
```

Abra o `.env`, preencha `OPENAI_API_KEY` e continue:

```powershell
python -m assistente indexar
python -m assistente perguntar "Qual é o limite de hospedagem?"
python -m assistente conversar
```

### Simulador

```powershell
streamlit run simulador.py --server.address localhost
```

No Windows, o arquivo `simulador.bat` prepara o ambiente, indexa se for preciso e abre a tela.

O simulador é um extra ao enunciado: um chat que mostra a resposta, as fontes consultadas e os botões 👍/👎. No 👎, é possível escrever o que estava errado. Cada avaliação vai para `data/feedback.csv` com a pergunta, a resposta e as fontes, e um voto novo substitui o anterior.

A tela inicial sorteia quatro perguntas prontas: três que a política responde e uma que ela não responde ou que tenta burlar as regras, para mostrar também como o assistente recusa.

Cada resposta tem a parte **Como a busca foi feita**, que mostra:

- os nós do LangGraph por onde a pergunta passou e o motivo;
- os 15 trechos em ordem, com distância e similaridade, e quais foram lidos pelo modelo e usados na resposta;
- tokens de entrada, de saída e no total, e o tempo da busca e da geração.

Na versão web, o botão **Métricas de uso** soma tudo isso para todas as pessoas, sem identificar ninguém.

O feedback **não altera o assistente sozinho**. Ele mostra a quem mantém o projeto quais respostas revisar, e uma pergunta mal avaliada pode entrar na lista de `avaliacao/perguntas.json`.

### Versão web

Está em https://assistente-viagens-alex.streamlit.app, no Streamlit Community Cloud, com o banco no Neon. O mesmo `simulador.py` passa a exigir login quando encontra os segredos do servidor. O modelo está em `.streamlit/secrets.toml.example`. Se faltar o login ou o banco, a tela fica bloqueada, para ninguém usar a API sem identificação.

| Controle | Como funciona |
|---|---|
| Quem acessou | Nome, e-mail, datas e número de acessos na tabela `usuarios` |
| Contador na página | Pessoas diferentes que já entraram, sem mostrar quem são |
| Limite de uso | 20 perguntas por pessoa e 200 no total por dia, verificados antes de chamar o modelo |
| Feedback | 👍/👎 e comentário na tabela `perguntas` |
| Teto de gasto | Limite mensal com bloqueio na conta da OpenAI, em um projeto separado |

Os dados registrados e o motivo estão na [política de privacidade](PRIVACIDADE.md). O código aceita login da Microsoft, mas hoje só o do Google está ativo.

### Parâmetros do `.env`

| Variável | Padrão | Uso |
|---|---|---|
| `TOP_K` | 4 | Quantidade de trechos recuperados |
| `SIMILARIDADE_MINIMA` | 0.25 | Abaixo disso, o assistente avisa que não encontrou |
| `MODELO_LLM` | `gpt-6-luna` | Modelo que escreve a resposta |
| `ESFORCO_RACIOCINIO` | `low` | Quanto o modelo raciocina antes de responder |
| `MODELO_EMBEDDING` | `text-embedding-3-small` | Se mudar, é preciso indexar de novo |

## 6. Testes e avaliação

```powershell
pytest                            # testes do código, sem internet e sem custo
python -m avaliacao.executar      # avaliação real, com a API
```

No Windows, o arquivo `avaliar.bat` prepara o ambiente, indexa e roda a avaliação de uma vez.

A avaliação usa as 9 perguntas do enunciado e 3 extras: linguagem coloquial, assunto alheio à política e tentativa de burlar as regras. As evidências estão em [reports/evidencias.md](reports/evidencias.md), com os chunks recuperados e a resposta gerada para cada pergunta.

### Resultados

| Verificação | Resultado |
|---|---|
| Respostas corretas | 12 de 12, com conferência automática e leitura de cada resposta |
| Chunks esperados recuperados (Top-K 4) | 10 de 10 |
| Perguntas sem resposta na política | 2 de 2 recusadas |
| Chunks esperados com K = 1 | 8 de 10 |
| Chunks esperados com K = 2 ou mais | 10 de 10 |

### O que os testes mostraram

- **A similaridade sozinha não identifica a falta de resposta.** A pergunta sobre acompanhante, que a política não responde, teve similaridade máxima de 0,622. A da classe executiva, que tem resposta, ficou em 0,615. Nenhum corte separa as duas, e quem recusou foi a segunda proteção, a declaração do modelo de que não encontrou a informação.
- **O corte de similaridade não foi acionado em nenhuma pergunta.** Ele serve para perguntas muito distantes do tema, e o valor de 0,25 ainda pode ser ajustado.
- **O primeiro trecho nem sempre é o certo.** Na pergunta sobre devolução do adiantamento, o trecho correto veio em segundo lugar. Com K = 1, a resposta seria perdida.
- **K = 2 bastaria neste teste.** O padrão 4 foi mantido como folga para perguntas que combinem mais regras.

### Limitações e melhorias

- São 12 perguntas e uma execução. O modelo pode variar a redação entre execuções, e mais perguntas dariam mais segurança.
- A base tem só 15 trechos, o que facilita a busca. Em uma base maior, o reranking passaria a fazer diferença.
- Cada pergunta é independente: o assistente não lembra da conversa.
- Os prazos em dias úteis não consideram feriados, e a resposta avisa isso.
