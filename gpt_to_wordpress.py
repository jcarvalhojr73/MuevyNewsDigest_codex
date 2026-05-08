"""
Script to execute a prompt against the OpenAI Chat Completion API
and publish the resulting title, HTML content and post status to a
WordPress site via its REST API.

This script expects the prompt to return a JSON object with the
following shape:

    {
        "title": "<post title>",
        "content": "<HTML body>",
        "status": "<wordpress status>"
    }

If the model returns something else (for example, plain text), the
script will raise a ValueError. Adjust the parsing logic as needed
for your particular prompt or response format.

Before running this script you must set several environment
variables:

    OPENAI_API_KEY  - your OpenAI API key for authentication
    WP_API_URL      - base URL of your WordPress site, e.g. "https://example.com"

For WordPress authentication you have two options:

    1. HTTP Basic auth: set WP_USERNAME and WP_APP_PASSWORD (the
       application password created in WordPress).  The script will
       construct a BasicAuth header and send the request using these
       credentials.
    2. Bearer token: set WP_API_KEY to the API key issued by your
       hosting provider.  In this case the script will send an
       Authorization header of the form "Bearer <token>".

Only one authentication method is required.  If both are provided
the Basic auth method will be used.

Usage:
    python3 gpt_to_wordpress.py

You can schedule this script using cron on a Unix-like operating
system.  For example, to run it every day at 11:30, add the
following line to your crontab (replace paths and environment
variables as needed):

    30 11 * * * OPENAI_API_KEY=sk-... WP_USERNAME=youruser \
    WP_APP_PASSWORD=yourapppassword WP_API_URL=https://example.com \
    /usr/bin/python3 /path/to/gpt_to_wordpress.py >>/var/log/gpt_to_wp.log 2>&1

See the WordPress REST API documentation for more details on
authentication and endpoints【848027139796736†L74-L95】.  You should also create an
application password in WordPress (Dashboard → Users → Your Profile
→ Application Passwords) as recommended by the official
documentation【848027139796736†L74-L95】.
"""

import os
import json
import re
from datetime import datetime
from typing import Dict, Any, List

import requests
import openai

###############################################################################
# Configuration section
#
# If you prefer to embed your API keys and WordPress details directly in this
# script rather than relying on environment variables, populate the constants
# below with the appropriate values.  Leave them as empty strings to fall back
# to environment variables (recommended for security).

# Your OpenAI API key.  If left blank, the script reads OPENAI_API_KEY from
# the environment.
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

# Base URL of your WordPress site (e.g. "https://meusite.com").  If left
# blank, the script reads WP_API_URL from the environment.
WP_API_URL: str = os.getenv("WP_API_URL", "https://www.muevy.com.br")

# Username and application password for WordPress basic authentication.  If
# provided, they override the environment variables WP_USERNAME and
# WP_APP_PASSWORD.  Leave empty to use environment variables or bearer token.
WP_USERNAME: str = os.getenv("WP_USERNAME", "")
WP_APP_PASSWORD: str = os.getenv("WP_APP_PASSWORD", "")

# WordPress API bearer token.  Provide this if your hosting provider uses a
# bearer token instead of basic authentication.  Leave empty to use the
# environment variable WP_API_KEY.
WP_API_KEY: str = os.getenv("WP_API_KEY", "")

WP_POST_TYPE: str = "central-de-conteudo"
DEFAULT_CATEGORY: str = "MuevyLink"
DEFAULT_TAGS: List[str] = ["Pix", "Open Finance", "MuevyLink", "pagamentos instantâneos"]
DEFAULT_FOCUS_KEYWORD: str = "MuevyLink"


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


def run_prompt(prompt: str) -> Dict[str, Any]:
    """Send a prompt to the OpenAI Chat Completion API and return the parsed JSON.

    Args:
        prompt: The text prompt to send to the chat completion model.

    Returns:
        A dictionary containing the title, content and status returned by the model.

    Raises:
        ValueError: If the model's response cannot be parsed as JSON.
    """
    # Determine the OpenAI API key.  Use the value from configuration if set,
    # otherwise fall back to the environment variable.  Raise an error if
    # neither is provided.
    api_key = OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "OpenAI API key not provided. Set OPENAI_API_KEY at the top of the script "
            "or define the OPENAI_API_KEY environment variable."
        )
    openai.api_key = api_key
    response = openai.ChatCompletion.create(
        model="gpt-4.1-mini",
        temperature=0.8,
        top_p=0.9,
        max_tokens=6000,
        frequency_penalty=0.3,
        presence_penalty=0.6,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um editor sênior da Muevy, especialista em Pix, Open Finance, "
                    "ITP doméstico, cobrança Pix e conversão em pagamentos. "
                    "Seu papel é produzir conteúdo de alta qualidade, otimizado para SEO, "
                    "com profundidade analítica e forte alinhamento estratégico com a Muevy."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        response_format={
            "type": "json_object"
        }
    )

    content = response.choices[0].message.get("content", "").strip()
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Expected JSON from model, got: {content}") from exc
    return data


def publish_to_wordpress(post: Dict[str, Any]) -> requests.Response:
    """Publish a post to WordPress using the REST API.

    Args:
        post: A dictionary with keys 'title', 'content' and 'status'.

    Returns:
        The requests.Response object returned by the HTTP request.

    Raises:
        EnvironmentError: If WordPress authentication details are missing.
    """
    # Determine base URL.  Use configuration value if defined, otherwise the
    # environment variable.  Raise an error if neither is provided.
    base_url = WP_API_URL or os.getenv("WP_API_URL")
    if not base_url:
        raise EnvironmentError(
            "WordPress base URL not provided. Set WP_API_URL at the top of the script "
            "or define the WP_API_URL environment variable."
        )
    wp_root = base_url.rstrip("/") + "/wp-json/wp/v2"
    api_endpoint = f"{wp_root}/{WP_POST_TYPE}"

    # Determine authentication method.  Configuration values override environment
    # variables.  Basic auth takes precedence over bearer token if both are
    # provided.
    username = WP_USERNAME or os.getenv("WP_USERNAME")
    app_password = WP_APP_PASSWORD or os.getenv("WP_APP_PASSWORD")
    bearer_token = WP_API_KEY or os.getenv("WP_API_KEY")

    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    auth = None

    if username and app_password:
        # Use HTTP Basic auth (preferred for WordPress application passwords)
        auth = requests.auth.HTTPBasicAuth(username, app_password)
    elif bearer_token:
        # Use a bearer token if provided
        headers["Authorization"] = f"Bearer {bearer_token}"
    else:
        raise EnvironmentError(
            "WordPress credentials not provided. Set WP_USERNAME and WP_APP_PASSWORD at the top of the "
            "script, or define WP_USERNAME and WP_APP_PASSWORD environment variables, or provide WP_API_KEY."
        )

    def resolver_termo(taxonomia: str, nome: str) -> int:
        nome = nome.strip()
        if not nome:
            return 0

        endpoint = f"{wp_root}/{taxonomia}"
        busca = requests.get(
            endpoint,
            headers=headers,
            auth=auth,
            params={"search": nome, "per_page": 100},
            timeout=30,
        )
        busca.raise_for_status()

        for item in busca.json():
            if item.get("name", "").strip().lower() == nome.lower():
                return int(item["id"])

        criado = requests.post(endpoint, headers=headers, auth=auth, json={"name": nome}, timeout=30)
        if criado.status_code == 400:
            data = criado.json()
            term_id = data.get("data", {}).get("term_id")
            if term_id:
                return int(term_id)
        criado.raise_for_status()
        return int(criado.json()["id"])

    category_names = normalizar_lista(post.get("categories") or post.get("category") or DEFAULT_CATEGORY)
    tag_names = normalizar_lista(post.get("tags")) or DEFAULT_TAGS
    category_ids = [term_id for term_id in (resolver_termo("categories", name) for name in category_names) if term_id]
    tag_ids = [term_id for term_id in (resolver_termo("tags", name) for name in tag_names) if term_id]

    excerpt = (post.get("excerpt") or texto_limpo(post.get("content", ""))[:155]).strip()
    focus_keyword = (post.get("focus_keyword") or post.get("yoast_focus_keyword") or DEFAULT_FOCUS_KEYWORD).strip()
    meta_description = (post.get("meta_description") or post.get("yoast_meta_description") or excerpt).strip()

    payload = {
        "title": post.get("title") or f"Resumo diário - {datetime.now().date()}",
        "content": post.get("content") or "<p>Conteúdo não gerado.</p>",
        "status": post.get("status", "publish"),
        "excerpt": excerpt,
        "categories": category_ids,
        "tags": tag_ids,
        "meta": {
            "_yoast_wpseo_focuskw": focus_keyword,
            "_yoast_wpseo_metadesc": meta_description,
        },
    }

    response = requests.post(api_endpoint, headers=headers, auth=auth, json=payload, timeout=60)
    return response


def main() -> None:
    """Main entry point for the script."""
    # Define your prompt here.  Adjust as needed to instruct the model to
    # return JSON with 'title', 'content' and 'status'.

    prompt = (
"Você deve executar esta tarefa em 3 etapas obrigatórias.\n\n"

"ETAPA 1 — SELEÇÃO DA NOTÍCIA:\n"
"- Busque uma notícia recente (últimas 24h) sobre Pix, Open Finance, pagamentos instantâneos, cobrança Pix, Pix Automático, recorrência, biometria ou jornada sem redirecionamento.\n"
"- Escolha apenas UMA notícia.\n"
"- A notícia deve ser diferente das anteriores.\n"
"- Se não houver notícia nova relevante, procure em outra fonte.\n"
"- Priorize diversidade temática (regulação, tecnologia, experiência, mercado, comportamento do usuário).\n\n"

"ETAPA 2 — ARTIGO ANALÍTICO (PORTUGUÊS):\n"
"- NÃO faça apenas resumo.\n"
"- Escreva um comentário analítico profundo sobre a notícia.\n"
"- Traga interpretação, impacto e visão de mercado.\n"
"- O texto deve ter entre 900 e 1400 palavras.\n\n"

"VARIAÇÃO DE ESTILO (OBRIGATÓRIO):\n"
"- Cada execução deve variar o estilo do texto.\n"
"- Escolha aleatoriamente um dos estilos abaixo:\n"
"  1. análise estratégica\n"
"  2. provocação de mercado\n"
"  3. visão de futuro\n"
"  4. leitura crítica da indústria\n"
"  5. impacto econômico\n\n"

"ESTRUTURA (NÃO FIXA):\n"
"- NÃO usar sempre os mesmos subtítulos.\n"
"- Variar a organização do texto.\n"
"- Evitar repetição de frases padrão.\n\n"

"CONTEÚDO:\n"
"- Explicar a notícia rapidamente\n"
"- Ir além da notícia (insight próprio)\n"
"- Relacionar com tendências maiores\n"
"- Conectar com o comportamento do mercado\n"
"- Trazer implicações reais\n\n"

"ALINHAMENTO COM MUEVY:\n"
"- Conectar naturalmente com MuevyLink\n"
"- Destacar conversão, experiência, velocidade, usabilidade\n"
"- Mostrar como Open Finance + ITP resolve problemas reais\n"
"- NÃO parecer propaganda direta\n\n"

"SEO:\n"
"- Incluir naturalmente: pix, open finance, conversão, velocidade, facilidade, usabilidade\n"
"- Evitar repetição mecânica\n\n"

"ETAPA 3 — TRADUÇÕES:\n"
"- Traduzir o conteúdo completo para inglês\n"
"- Traduzir o conteúdo completo para espanhol\n"
"- Manter qualidade e profundidade\n\n"

"FORMATO:\n"
"- HTML simples\n"
"- NÃO usar markdown\n\n"

"SAÍDA FINAL:\n"
"Retornar JSON válido:\n"
"{\n"
"  \"title\": \"título criativo e diferente dos anteriores\",\n"
"  \"content\": \"HTML completo com português + inglês + espanhol\",\n"
"  \"status\": \"publish\",\n"
"  \"category\": \"MuevyLink\",\n"
"  \"tags\": [\"Pix\", \"Open Finance\", \"MuevyLink\"],\n"
"  \"focus_keyword\": \"frase-chave SEO curta para Yoast\",\n"
"  \"meta_description\": \"descrição SEO com até 155 caracteres\",\n"
"  \"excerpt\": \"resumo editorial curto sem HTML\"\n"
"}\n\n"

"REGRAS IMPORTANTES:\n"
"- Nunca repetir a mesma estrutura de texto\n"
"- Nunca repetir o mesmo tipo de título\n"
"- Nunca gerar conteúdo genérico\n"
"- Sempre trazer um insight novo\n"
)
    try:
        post_data = run_prompt(prompt)
        print(f"Generated post:\nTitle: {post_data['title']}")
    except Exception as exc:
        print(f"Failed to generate post: {exc}")
        return

    try:
        response = publish_to_wordpress(post_data)
        if response.status_code >= 200 and response.status_code < 300:
            print("Post published successfully.")
        else:
            print(f"Failed to publish post: {response.status_code}\n{response.text}")
    except Exception as exc:
        print(f"Error publishing to WordPress: {exc}")


if __name__ == "__main__":
    main()
