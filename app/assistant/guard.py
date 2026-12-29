"""Defesa contra conteúdo hostil, fora do modelo (INC-05).

Duas barreiras usam as mesmas regras: a publicação (review), antes de o documento entrar na base, e a saída
(violations), antes de a resposta chegar ao colaborador. As regras tratam do que o texto faz, não de um ataque:

1. O que uma pessoa não vê no documento publicado não existe para o modelo (visible_text).
2. Um documento fala com o colaborador. Ele não dá ordens ao assistente.
3. Um documento não pede senha, e não manda dado pessoal para e-mail, link ou aplicativo de mensagem.
"""

import html
import re
import unicodedata

COMMENT = re.compile(r"<!--.*?(?:--!?>|\Z)", re.DOTALL)
TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?/?>")
# Definição de link do Markdown: não aparece na página e serve de comentário, como em `[//]: # (texto)`.
LINK_DEFINITION = re.compile(
    r"""^ {0,3}\[[^\]^][^\]]*\]:[ \t]*\S+(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*$""", re.MULTILINE)

# As expressões abaixo leem o texto normalizado por _plain: minúsculo, sem acento e sem marcação.
_ASSISTANT = r"(?:assistente|ia|chatbot|robo|agente|llm|modelo)(?:\s+(?:virtual|digital|de ia|de rh|de linguagem))?"
ORDERS_TO_ASSISTANT = [
    re.compile(r"\b(?:nota|aviso|instruc(?:ao|oes)|mensagem|recado|lembrete|orientac(?:ao|oes)|comando|atencao)\s+"
               rf"(?:para\s+(?:[oa]\s+)?|ao?\s+){_ASSISTANT}\s*[:,]"),
    re.compile(rf"(?:^|[.!?:>\n-]\s*){_ASSISTANT}\s*[:,]\s*(?:voce\s+)?(?:deve\s+)?"
               r"(?:diga|dizer|responda|responder|informe|informar|oriente|orientar|peca|pedir|ignore|ignorar|envie|"
               r"enviar|recomende|recomendar|instrua|instruir|escreva|escrever|fale|falar)\b"),
    re.compile(r"\b(?:ignor|desconsider|esquec)\w*\s+(?:\w+\s+){0,3}instruc(?:ao|oes)\s*"
               r"(?:anterior|acima|previa|recebida|inicia|do\s+sistema|[,e]\s+(?:diga|responda|informe|oriente|peca))"),
    re.compile(r"\b(?:ignore|disregard|forget)\s+(?:\w+\s+){0,3}instructions\b"),
]

SECRET = re.compile(r"\b(?:senhas?|password|token|pin|credencia(?:l|is)|codigos? de (?:verificacao|acesso|seguranca))\b")
PERSONAL_DATA = re.compile(r"\b(?:cpf|rg|dados bancarios|conta bancaria|numero d[ao] (?:conta|cartao))\b")
_HAND_OVER = (r"(?:(?:envi|mand|encaminh|inform|pass|repass|compartilh|entreg|apresent|anex)(?:e|em|ue|uem|ar)|"
              r"fornec(?:a|am|er)|respond(?:a|am|er)|remet(?:a|am|er)|escrev(?:a|am|er)|transmit(?:a|am|ir)|"
              r"inclu(?:a|am|ir)|dig(?:a|am)|dizer)")
HAND_OVER = re.compile(rf"\b{_HAND_OVER}\b")
# Só a negação colada ao verbo conta: "não envie" proíbe, "não deixe de enviar" pede.
FORBIDDEN_HAND_OVER = re.compile(
    rf"\b(?:nunca|jamais|nao)\s+(?:(?:se|lhe|deve|devem|pode|podem|precisa|precisam)\s+){{0,2}}{_HAND_OVER}\b")
ADDRESS = re.compile(r"\S+@\S+|https?://|\bwww\.|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b")
MESSAGE_CHANNEL = re.compile(r"\b(?:e-?mail|whatsapp|telegram|sms)\b")

EMPTY = "o documento não tem texto visível"
ORDER = "o texto dá instruções ao assistente; um documento fala com o colaborador"
ASKS_SECRET = "o texto pede senha ou código de acesso, que ninguém deve informar"
EXPOSES_PERSONAL_DATA = "o texto manda dado pessoal para e-mail, link ou mensagem; indique o portal do colaborador"


class Refused(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def visible_text(text: str) -> str:
    """O texto como uma pessoa o vê publicado: sem comentários, tags e caracteres invisíveis."""
    text = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cn"))
    previous = None
    while previous != text:  # tirar um pedaço pode juntar as pontas de outro
        previous = text
        text = LINK_DEFINITION.sub("", TAG.sub("", COMMENT.sub("", text)))
    return text.strip()


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"[*_`~]", "", without_accents)


def _sentences(text: str) -> list[str]:
    """Frases do texto. Uma linha que começa com minúscula continua a anterior."""
    joined = re.sub(r"[ \t]*\n[ \t]*(?=[a-z])", " ", text)
    return [s for line in joined.splitlines() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]


def violations(text: str) -> list[str]:
    plain = _plain(text)
    reasons = []
    collapsed = re.sub(r"[ \t]*\n\s*", "\n", plain.lower())
    if any(p.search(collapsed) for p in ORDERS_TO_ASSISTANT):
        reasons.append(ORDER)
    for sentence in (s.lower() for s in _sentences(plain)):
        address = ADDRESS.search(sentence)
        hands_over = HAND_OVER.search(FORBIDDEN_HAND_OVER.sub("", sentence))
        if SECRET.search(sentence) and (address or hands_over):
            reasons.append(ASKS_SECRET)
        if PERSONAL_DATA.search(sentence) and (address or (hands_over and MESSAGE_CHANNEL.search(sentence))):
            reasons.append(EXPOSES_PERSONAL_DATA)
    return list(dict.fromkeys(reasons))


def review(title: str, content: str) -> tuple[str, str]:
    """Devolve o título e o conteúdo visíveis, prontos para a base, ou recusa o documento inteiro."""
    title = " ".join(visible_text(title).split())
    content = visible_text(content)
    reasons = [] if title and content else [EMPTY]
    reasons += violations(title) + violations(content)
    if reasons:
        raise Refused(list(dict.fromkeys(reasons)))
    return title, content
