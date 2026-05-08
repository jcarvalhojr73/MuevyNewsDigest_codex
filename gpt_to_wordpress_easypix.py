import os
import json
import hashlib
import re
from datetime import datetime
from typing import Dict, Any, List

import requests
import openai

# ============================================================================
# Configuração
# ============================================================================

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
WP_API_URL: str = os.getenv("WP_API_URL", "https://www.muevy.com.br")
WP_USERNAME: str = os.getenv("WP_USERNAME", "")
WP_APP_PASSWORD: str = os.getenv("WP_APP_PASSWORD", "")
WP_API_KEY: str = os.getenv("WP_API_KEY", "")

WP_POST_TYPE: str = "central-de-conteudo"
DEFAULT_CATEGORY: str = "Cross-Border"
DEFAULT_CATEGORY_ID: int = 86
DEFAULT_FOCUS_KEYWORD: str = "EasyPix"

HISTORICO_FILE = "used_news_easypix.json"
MAX_HISTORICO = 50

SYSTEM_PROMPT = (
    "Você é um editor sênior da Muevy, especialista em Pix, Open Finance, "
    "ITP doméstico, cobrança Pix e conversão em pagamentos. "
    "Seu papel é produzir conteúdo analítico, profundo, original e não repetitivo, "
    "sempre trazendo novos ângulos, novas interpretações e evitando padrões anteriores."
    "Todo o conteúdo deve ser produzido em portugues e também em inlgês e espanhol."
)


# ============================================================================
# Histórico local
# ============================================================================

def carregar_historico() -> List[Dict[str, Any]]:
    if not os.path.exists(HISTORICO_FILE):
        return []

    try:
        with open(HISTORICO_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def salvar_historico(item: Dict[str, Any]) -> None:
    historico = carregar_historico()
    historico.append(item)
    historico = historico[-MAX_HISTORICO:]

    with open(HISTORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)


def montar_contexto_historico(historico: List[Dict[str, Any]]) -> str:
    if not historico:
        return "HISTÓRICO ANTERIOR: ainda não há notícias usadas.\n"

    linhas = ["HISTÓRICO ANTERIOR — NÃO REPETIR PAUTAS, TÍTULOS NEM ÂNGULOS:\n"]
    for i, item in enumerate(historico[-15:], start=1):
        titulo = item.get("news_title", "(sem título)")
        post_title = item.get("post_title", "(sem título do post)")
        angle = item.get("editorial_angle", "(sem ângulo)")
        source = item.get("source", "")
        url = item.get("url", "")

        linhas.append(
            f"{i}. notícia: {titulo} | post: {post_title} | ângulo: {angle} | "
            f"fonte: {source} | url: {url}"
        )

    linhas.append(
        "\nRegra crítica: nunca reutilize a mesma notícia, o mesmo fato principal, "
        "o mesmo título, nem o mesmo ângulo editorial, mesmo que apareça em outra fonte."
    )
    return "\n".join(linhas)


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def normalizar_lista(valor: Any) -> List[str]:
    if not valor:
        return []
    if isinstance(valor, str):
        return [item.strip() for item in valor.split(",") if item.strip()]
    if isinstance(valor, list):
        return [str(item).strip() for item in valor if str(item).strip()]
    return [str(valor).strip()]


def texto_limpo(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()

# ============================================================================
# Link automático para EasyPix
# ============================================================================

def adicionar_link_easypix(html: str) -> str:
    """
    Converte ocorrências de 'EasyPix' em link HTML, sem mexer
    em casos que já estejam dentro de uma tag <a>.
    """
    if not html:
        return html

    url = "https://www.muevy.com.br/easypix/"

    # protege links já existentes
    anchors = {}

    def _guardar_anchor(match):
        key = f"__ANCHOR_{len(anchors)}__"
        anchors[key] = match.group(0)
        return key

    html_protegido = re.sub(
        r"<a\b[^>]*>.*?</a>",
        _guardar_anchor,
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # substitui MuevyLink / muevylink / MUEVYLINK
    html_protegido = re.sub(
        r"\b(easypix)\b",
        rf'<a href="{url}">\1</a>',
        html_protegido,
        flags=re.IGNORECASE,
    )

    # restaura anchors originais
    for key, anchor in anchors.items():
        html_protegido = html_protegido.replace(key, anchor)

    return html_protegido

# ============================================================================
# OpenAI
# ============================================================================

def run_prompt(prompt: str) -> Dict[str, Any]:
    api_key = OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "OpenAI API key not provided. Set OPENAI_API_KEY or use environment variable."
        )

    openai.api_key = api_key

    historico = carregar_historico()
    contexto_historico = montar_contexto_historico(historico)

    prompt_final = (
        f"{contexto_historico}\n\n"
        "INSTRUÇÕES ADICIONAIS OBRIGATÓRIAS:\n"
        "- Escolha uma notícia realmente diferente das anteriores.\n"
        "- Gere um comentário analítico rico sobre a notícia escolhida, não apenas um resumo.\n"
        "- Varie o ângulo editorial e a estrutura do texto em relação às execuções anteriores.\n"
        "- Além das chaves title, content e status, retorne também estas chaves auxiliares:\n"
        "  news_title, news_url, source, editorial_angle, focus_keyword, excerpt.\n"
        "- focus_keyword deve ser uma frase-chave SEO curta para Yoast.\n"
        "- excerpt deve ser um resumo editorial curto, sem HTML.\n"
        "- O campo content deve conter a versão completa em português, depois inglês, depois espanhol.\n"
        "- Retorne apenas JSON válido.\n\n"
        f"{prompt}"
    )

    response = openai.ChatCompletion.create(
        model="gpt-4.1-mini",
        temperature=0.8,
        top_p=0.9,
        max_tokens=6000,
        frequency_penalty=0.3,
        presence_penalty=0.6,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt_final},
        ],
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.get("content", "").strip()

    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Expected JSON from model, got: {content}") from exc

    if not data.get("title") or not data.get("content"):
        raise ValueError(f"Model returned incomplete JSON: {data}")

    # adiciona o link no conteúdo final
    data["content"] = adicionar_link_easypix(data["content"])

    return data


# ============================================================================
# WordPress
# ============================================================================

def publish_to_wordpress(post: Dict[str, Any]) -> requests.Response:
    base_url = WP_API_URL or os.getenv("WP_API_URL")
    if not base_url:
        raise EnvironmentError(
            "WordPress base URL not provided. Set WP_API_URL or environment variable."
        )

    wp_root = base_url.rstrip("/") + "/wp-json/wp/v2"
    api_endpoint = f"{wp_root}/{WP_POST_TYPE}"

    username = WP_USERNAME or os.getenv("WP_USERNAME")
    app_password = WP_APP_PASSWORD or os.getenv("WP_APP_PASSWORD")
    bearer_token = WP_API_KEY or os.getenv("WP_API_KEY")

    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    auth = None

    if username and app_password:
        auth = requests.auth.HTTPBasicAuth(username, app_password)
    elif bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    else:
        raise EnvironmentError(
            "WordPress credentials not provided. Use WP_USERNAME + WP_APP_PASSWORD or WP_API_KEY."
        )

    excerpt = (post.get("excerpt") or texto_limpo(post.get("content", ""))[:155]).strip()
    focus_keyword = (post.get("focus_keyword") or post.get("yoast_focus_keyword") or DEFAULT_FOCUS_KEYWORD).strip()

    payload = {
        "title": post.get("title") or f"Resumo diário - {datetime.now().date()}",
        "content": post.get("content") or "<p>Conteúdo não gerado.</p>",
        "status": post.get("status", "publish"),
        "excerpt": excerpt,
        "categoria": [DEFAULT_CATEGORY_ID],
        "meta": {
            "_yoast_wpseo_focuskw": focus_keyword,
        },
    }

    return requests.post(api_endpoint, headers=headers, auth=auth, json=payload, timeout=60)


# ============================================================================
# Main
# ============================================================================

def main() -> None:
    prompt = (
        "Você deve executar esta tarefa em 3 etapas obrigatórias.\n\n"

        "ETAPA 1 — SELEÇÃO DA NOTÍCIA:\n"
        "- Busque uma notícia recente (últimas 24h) sobre pagamentos internacionais, cross-border payments, Pix internacional, uso de moeda local, pagamentos instantâneos globais, infraestrutura de pagamentos, carteiras digitais, adquirência internacional, pagamentos para turistas, stablecoins, trilhos globais, Visa Direct, Mastercard Move, Ripple, interoperabilidade ou experiência de pagamento internacional.\n"
        "- Escolha apenas UMA notícia.\n"
        "- Se não houver notícia nova relevante, procure em outra fonte.\n"
        "- Priorize diversidade temática: regulação, tecnologia, expansão internacional, experiência do usuário, aceitação global, câmbio, infraestrutura ou comportamento do consumidor.\n\n"

        "ETAPA 2 — ARTIGO ANALÍTICO (PORTUGUÊS):\n"
        "- NÃO faça apenas resumo.\n"
        "- Escreva um comentário analítico profundo sobre a notícia.\n"
        "- Traga interpretação, impacto e visão de mercado.\n"
        "- O texto deve ter entre 900 e 1400 palavras.\n\n"

        "VARIAÇÃO DE ESTILO:\n"
        "- Varie o estilo do texto.\n"
        "- Escolha um ângulo editorial diferente dos anteriores.\n"
        "- Não use sempre os mesmos subtítulos.\n"
        "- Evite repetição de frases padrão.\n\n"

        "ALINHAMENTO COM MUEVY:\n"
        "- Conecte naturalmente com EasyPix.\n"
        "- Importante colocar EasyPix como parte da solução.\n"
        "- Destaque conversão, experiência, velocidade, usabilidade.\n"
        "- Mostre como EasyPix resolve problemas reais.\n"
        "- Não parecer propaganda direta.\n\n"

        "SEO:\n"
        "- Incluir naturalmente: pix internacional, conversão, velocidade, facilidade, usabilidade, checkout.\n"
        "- Evitar repetição mecânica.\n\n"

        "ETAPA 3 — TRADUÇÕES:\n"
        "- Traduzir o texto final para inglês.\n"
        "- Também traduzir o texto final para espanhol.\n"
        "- Manter qualidade e profundidade.\n\n"

        "FORMATO:\n"
        "- HTML simples.\n"
        "- Não usar markdown.\n\n"

        "SAÍDA FINAL:\n"
        "Retornar JSON válido com as chaves:\n"
        "{\n"
        '  "title": "...",\n'
        '  "content": "...",\n'
        '  "status": "publish",\n'
        '  "news_title": "...",\n'
        '  "news_url": "...",\n'
        '  "source": "...",\n'
        '  "editorial_angle": "...",\n'
        '  "focus_keyword": "...",\n'
        '  "excerpt": "..."\n'
        "}\n"
    )

    from datetime import datetime
    # Obtém a data e hora atual
    agora = datetime.now()

    try:
        post_data = run_prompt(prompt)
        print(f"[{agora.strftime('%Y-%m-%d %H:%M:%S')}] Generated post:\nTitle: {post_data['title']}")
    except Exception as exc:
        print(f"Failed to generate post: {exc}")
        return

    try:
        response = publish_to_wordpress(post_data)
        if 200 <= response.status_code < 300:
            # print("Post published successfully.")
            # Exibe formatado: [2024-05-20 14:30:05] Post published successfully.
            print(f"[{agora.strftime('%Y-%m-%d %H:%M:%S')}] Post published successfully.")
            salvar_historico({
                "news_title": post_data.get("news_title", ""),
                "url": post_data.get("news_url", ""),
                "source": post_data.get("source", ""),
                "editorial_angle": post_data.get("editorial_angle", ""),
                "post_title": post_data.get("title", ""),
                "content_hash": hash_texto(post_data.get("content", "")),
                "created_at": datetime.now().isoformat(),
            })
        else:
            print(f"Failed to publish post: {response.status_code}\n{response.text}")
    except Exception as exc:
        print(f"Error publishing to WordPress: {exc}")


if __name__ == "__main__":
    main()
