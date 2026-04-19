"""
CPF Checker Bot — FastAPI + Slack Bolt

Recebe um slash command /cpf <CPF> do Slack, valida o CPF localmente
(formato + dígitos verificadores) e responde com:
  - dados mocados (nome, endereço, idade, nacionalidade) se o CPF estiver
    cadastrado no dicionário em memória, ou
  - mensagem de CPF válido sem cadastro, ou
  - mensagem de CPF inválido.
"""

import os
import re

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from slack_bolt import App
from slack_bolt.adapter.fastapi import SlackRequestHandler

# Carrega variáveis do .env (em dev; em produção vêm do ambiente do container)
load_dotenv()

# ---------------------------------------------------------------------------
# Base mocada — chave = CPF sanitizado (somente dígitos)
# Todos os CPFs abaixo são matematicamente válidos e são exemplos fictícios.
# ---------------------------------------------------------------------------
CADASTRO_MOCK: dict[str, dict] = {
    "12345678909": {
        "nome": "João da Silva",
        "endereco": "Rua das Flores, 123 - São Paulo/SP",
        "idade": 34,
        "nacionalidade": "Brasileira",
    },
    "98765432100": {
        "nome": "Maria Oliveira",
        "endereco": "Av. Brasil, 456 - Rio de Janeiro/RJ",
        "idade": 28,
        "nacionalidade": "Brasileira",
    },
    "11144477735": {
        "nome": "Carlos Pereira",
        "endereco": "Rua XV de Novembro, 789 - Curitiba/PR",
        "idade": 45,
        "nacionalidade": "Brasileira",
    },
    "52998224725": {
        "nome": "Ana Beatriz Costa",
        "endereco": "Rua da Praia, 321 - Florianópolis/SC",
        "idade": 22,
        "nacionalidade": "Portuguesa",
    },
    "10114642923": {
        "nome": "Ian Marcos",
        "endereco": "Rua Gregório Diegoli, 60 - Brusque/SC",
        "idade": 21,
        "nacionalidade": "Brasileira",
    },
}


# ---------------------------------------------------------------------------
# Funções de domínio
# ---------------------------------------------------------------------------
def _sanitizar(cpf: str) -> str:
    """Remove tudo que não for dígito."""
    return re.sub(r"[^0-9]", "", cpf or "")


def validar_cpf(cpf: str) -> tuple[bool, str]:
    """
    Valida um CPF usando o algoritmo oficial dos dígitos verificadores.

    Retorna (True, "válido") ou (False, "<motivo>").
    """
    numeros = _sanitizar(cpf)

    # 1) Tamanho
    if len(numeros) != 11:
        return False, "formato inválido (precisa ter 11 dígitos)"

    # 2) Sequências repetidas passam na fórmula mas não são CPFs reais
    if numeros == numeros[0] * 11:
        return False, "CPF com todos os dígitos iguais"

    digitos = [int(c) for c in numeros]

    # 3) Primeiro dígito verificador
    soma1 = sum(digitos[i] * (10 - i) for i in range(9))
    d1 = (soma1 * 10) % 11
    if d1 == 10:
        d1 = 0

    # 4) Segundo dígito verificador
    soma2 = sum(digitos[i] * (11 - i) for i in range(10))
    d2 = (soma2 * 10) % 11
    if d2 == 10:
        d2 = 0

    # 5) Comparação com os dois últimos dígitos
    if digitos[9] != d1 or digitos[10] != d2:
        return False, "número não passa nos dígitos verificadores"

    return True, "válido"


def formatar_cpf(cpf_numerico: str) -> str:
    """Formata '12345678909' como '123.456.789-09'."""
    return f"{cpf_numerico[0:3]}.{cpf_numerico[3:6]}.{cpf_numerico[6:9]}-{cpf_numerico[9:11]}"


def buscar_dados_mock(cpf_numerico: str) -> dict | None:
    """Retorna o cadastro mocado para o CPF, ou None se não existir."""
    return CADASTRO_MOCK.get(cpf_numerico)


def montar_mensagem_slack(cpf_input: str) -> str:
    """
    Orquestra: valida o CPF recebido e monta a mensagem final
    formatada em Markdown do Slack.
    """
    if not cpf_input or not cpf_input.strip():
        return "❌ Informe um CPF. Exemplo: `/cpf 123.456.789-09`"

    valido, motivo = validar_cpf(cpf_input)
    numeros = _sanitizar(cpf_input)

    # Caso 1: CPF inválido
    if not valido:
        return f"❌ *CPF inválido:* {motivo}"

    cpf_fmt = formatar_cpf(numeros)
    dados = buscar_dados_mock(numeros)

    # Caso 2: válido mas sem cadastro mocado
    if dados is None:
        return (
            f"✅ *CPF válido:* {cpf_fmt}\n"
            f"_Porém não foi encontrado na base de dados mock._"
        )

    # Caso 3: válido + dados do mock
    return (
        f"✅ *CPF válido:* {cpf_fmt}\n\n"
        f"*Nome:* {dados['nome']}\n"
        f"*Endereço:* {dados['endereco']}\n"
        f"*Idade:* {dados['idade']} anos\n"
        f"*Nacionalidade:* {dados['nacionalidade']}"
    )


# ---------------------------------------------------------------------------
# Slack Bolt + FastAPI
# ---------------------------------------------------------------------------
# App do Slack Bolt — lê token e signing secret do ambiente
slack_app = App(
    token=os.environ.get("SLACK_BOT_TOKEN"),
    signing_secret=os.environ.get("SLACK_SIGNING_SECRET"),
)


@slack_app.command("/cpf")
def handle_cpf_command(ack, respond, command):
    """Handler do slash command /cpf. O Slack exige ack() em até 3 segundos."""
    ack()
    texto = command.get("text", "")
    mensagem = montar_mensagem_slack(texto)
    respond(mensagem)


# Adapter que conecta o Slack Bolt à FastAPI
handler = SlackRequestHandler(slack_app)

# App FastAPI
app = FastAPI(title="CPF Checker Bot", version="1.0.0")


@app.get("/health")
async def health():
    """Health check para Docker/monitoramento."""
    return {"status": "ok"}


@app.post("/slack/events")
async def slack_events(req: Request):
    """Endpoint único que recebe slash commands e eventos do Slack."""
    return await handler.handle(req)


# Execução direta em dev local: `python main.py`
if __name__ == "__main__":
    import uvicorn

    porta = int(os.environ.get("APP_PORT", "8004"))
    uvicorn.run(app, host="0.0.0.0", port=porta)
