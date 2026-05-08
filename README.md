# Muevy News Digest

Scripts Python para gerar posts com OpenAI e publicar no WordPress via REST API.

## Configuração

Crie um arquivo `.env` local ou exporte as variáveis no shell:

```bash
export OPENAI_API_KEY="sua-chave-openai"
export WP_API_URL="https://www.muevy.com.br"
export WP_USERNAME="seu-usuario"
export WP_APP_PASSWORD="sua-application-password"
```

## Execução

```bash
python3 gpt_to_wordpress_muevylink.py
python3 gpt_to_wordpress_easypix.py
```

## Teste WordPress

```bash
python3 teste.py
```
