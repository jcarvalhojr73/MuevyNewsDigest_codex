import requests
import os
from requests.auth import HTTPBasicAuth

SITE = os.getenv("WP_API_URL", "https://www.muevy.com.br")
USER = os.getenv("WP_USERNAME", "")
APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")
CATEGORY_ID = 51
EXCERPT = "Resumo de teste enviado pela API REST do WordPress."

auth = HTTPBasicAuth(USER, APP_PASSWORD)

def test_get_index():
    url = f"{SITE}/wp-json/"
    r = requests.get(url, auth=auth, timeout=30)
    print("\n[GET API INDEX]")
    print("status:", r.status_code)
    print(r.text[:500])

def test_get_taxonomies():
    url = f"{SITE}/wp-json/wp/v2/taxonomies"
    r = requests.get(url, auth=auth, timeout=30)
    print("\n[GET /taxonomies]")
    print("status:", r.status_code)
    print(r.text[:2000])

def test_get_category():
    url = f"{SITE}/wp-json/wp/v2/categories/{CATEGORY_ID}"
    r = requests.get(url, auth=auth, timeout=30)
    print(f"\n[GET /categories/{CATEGORY_ID}]")
    print("status:", r.status_code)
    print(r.text[:1000])

def test_get_cpt_schema():
    url = f"{SITE}/wp-json/wp/v2/central-de-conteudo"
    r = requests.options(url, auth=auth, timeout=30)
    print("\n[OPTIONS /central-de-conteudo]")
    print("status:", r.status_code)
    data = r.json()
    schema = data.get("schema", {})
    properties = schema.get("properties", {})
    print("accepted fields:", sorted(properties.keys()))
    print("taxonomy-like fields:", [k for k in sorted(properties.keys()) if "categor" in k.lower() or "tag" in k.lower() or "tax" in k.lower()])

def test_create_default_post():
    url = f"{SITE}/wp-json/wp/v2/posts"
    payload = {
        "title": "Teste API Post Padrão",
        "content": "Teste de criação via REST API.",
        "status": "draft",
        "categoria": [CATEGORY_ID],
        "excerpt": EXCERPT,
    }
    r = requests.post(url, json=payload, auth=auth, timeout=30)
    print("\n[POST /posts]")
    print("status:", r.status_code)
    print(r.text[:1000])

def test_create_custom_post():
    url = f"{SITE}/wp-json/wp/v2/central-de-conteudo"
    payload = {
        "title": "Teste API CPT",
        "content": "Teste de criação via REST API no CPT.",
        "status": "draft",
        "categoria": [CATEGORY_ID],
        "excerpt": EXCERPT,
    }
    r = requests.post(url, json=payload, auth=auth, timeout=30)
    print("\n[POST /central-de-conteudo]")
    print("status:", r.status_code)
    print(r.text[:1000])

if __name__ == "__main__":
    test_get_index()
    test_get_taxonomies()
    test_get_category()
    test_get_cpt_schema()
    test_create_default_post()
    test_create_custom_post()
