# ParfhunterBot (Caçador de Ofertas v3)

> **Status do projeto:** Arquivado / Descontinuado  
> Este projeto foi desenvolvido com auxílio do **Claude** para monitorar preços de tênis e perfumes no Mercado Livre e enviar alertas via Telegram. O desenvolvimento foi encerrado devido às restrições e bloqueios da plataforma.

---

## Sobre o Projeto

O **ParfhunterBot** foi estruturado para realizar varreduras periódicas, manter um histórico de preços em SQLite (`cacador.db`) e aplicar regras estatísticas para sinalizar oportunidades antes de recorrer a comentários opcionais via Ollama local.

### Principais recursos implementados
- Autenticação OAuth2 (`client_credentials`) com renovação automática de token na API do Mercado Livre.
- Histórico local em SQLite com retenção de 90 dias e janela de comparação de 30 dias.
- Regras de avaliação baseadas em mediana histórica, desconto anunciado (`original_price`) e comparação entre pares (incluindo cálculo por **R$/ml** para perfumes).
- Filtros por termo (`preco_min`, `preco_max`, palavras obrigatórias) e `BLACKLIST` para descartar termos como `decant`, `amostra`, `contratipo`, `usado` e `kit`.
- Controle de repetição por cooldown, limite de alertas por ciclo e aviso de saúde quando nenhum produto válido é encontrado.
- Flag `--diagnostico` para testar token, busca no catálogo, envio ao Telegram e integração opcional com Ollama.

---

## Motivo da Interrupção (Bloqueios e Limitações)

Os testes registrados nos scripts `debug_*.py` e `testa_*.py` apontaram três barreiras no acesso aos dados do Mercado Livre:

1. **Bloqueio de scraping HTML (`debug_ml.py`):** Requisições diretas às páginas de busca retornaram desafios anti-bot (`captcha`, `verification`, `robot`).
2. **Bloqueio na busca pública da API (`testa_endpoints.py`):** O endpoint `/sites/MLB/search` recusou o acesso para aplicações padrão.
3. **Limitações na API de catálogo (`debug_catalogo2.py` e `testa_itens.py`):** A consulta via `/products/search` e `/products/{id}` nem sempre expõe `buy_box_winner` no item pai quando há variações (numeração ou volumetria), ficando os dados em `children_ids` ou sujeitos a permissões restritas em `/products/{id}/items` e `/items/{id}`.

---

## Arquivos do Repositório

- `cacador_v3.py`: script principal com coleta, filtros, banco SQLite, regras de oferta, Telegram e diagnóstico.
- `debug_ml.py`: teste de requisição HTML e detecção de bloqueios na página de busca.
- `testa_endpoints.py`: comparação de resposta entre busca pública e catálogo da API.
- `debug_catalogo.py`: inspeção de campos retornados em `/products/{id}` e `/items`.
- `debug_catalogo2.py`: verificação de `buy_box_winner`, produto pai e `children_ids`.
- `testa_itens.py`: teste de consulta direta por ID.
- `.gitignore`: ignora `.env`, `*.db`, `__pycache__/`, `*.pyc`, `cacador.log` e `pagina_ml.html`.

---

## Como Executar (Referência)

1. Instale a dependência:
   ```bash
   pip install requests


# ParfhunterBot (Deal Hunter v3)

> **Project Status:** Archived / Discontinued  
> This project was built with assistance from **Claude** to monitor sneaker and fragrance prices on Mercado Livre and send real-time alerts via Telegram. Development was halted due to anti-bot measures and API access restrictions imposed by the platform.

---

## Overview

**ParfhunterBot** was designed to run on scheduled intervals, store local price history in SQLite (`cacador.db`), and evaluate genuine buying or reselling opportunities using statistical rules—avoiding fake discounts and optionalizing local LLM commentary via Ollama.

### Key Features Implemented
- **OAuth2 Authentication (`client_credentials`):** Automatic token renewal against the Mercado Livre API.
- **Local Price History (SQLite):** Stores historical pricing with a 90-day retention window and a 30-day comparison window.
- **Rule-Based Deal Evaluation (No AI dependency):**
  - Percentage drop against the item's own historical median price.
  - Real discount check against the listing's `original_price`.
  - Peer-group median comparison within the same category (normalized by **BRL/ml** for fragrances).
- **Noise & Spam Filtering:** Configurable `BLACKLIST` (excluding terms such as `decant`, `amostra`, `contratipo`, `usado`, and `kit`), required keywords per search term, and min/max price bounds.
- **Alert Throttling & Health Checks:** 24-hour per-item cooldown, per-cycle alert cap, and an automated Telegram health warning if a scan returns zero valid products.
- **Diagnostic Mode (`--diagnostico`):** Validates API credentials, catalog endpoint responses, Telegram delivery, and optional local Ollama connectivity.

---

## Why It Was Discontinued (Blocks & API Limitations)

Diagnostic scripts in this repository (`debug_*.py` and `testa_*.py`) document three consecutive access barriers encountered on Mercado Livre:

1. **HTML Scraping Blocks (`debug_ml.py`):** Direct HTTP requests to search result pages (`lista.mercadolivre.com.br`) triggered anti-bot verification challenges (`captcha`, `verification`, `robot`).
2. **Public Search API Restriction (`testa_endpoints.py`):** The `/sites/MLB/search` endpoint returned `403` access blocks for standard developer applications without specific commercial approval.
3. **Catalog API Limitations (`debug_catalogo2.py` & `testa_itens.py`):** As a workaround, `cacador_v3.py` queried `/products/search` and fetched `buy_box_winner` from `/products/{id}`. However, for categories with variant grids (shoe sizes and fragrance bottle volumes), parent catalog entries frequently omit `buy_box_winner`, leaving pricing nested under `children_ids` or behind restricted endpoints (`/products/{id}/items` and `/items/{id}`).

---
##English
## Repository Structure

```text
├── cacador_v3.py         # Main script (data collection, filters, SQLite, rules, Telegram, diagnostics)
├── debug_ml.py           # HTML scraping test and anti-bot/captcha detection
├── testa_endpoints.py    # Status comparison between public search and catalog API endpoints
├── debug_catalogo.py     # JSON payload inspection for /products/{id} and /items
├── debug_catalogo2.py    # Parent vs. children_ids pricing analysis in the catalog API
├── testa_itens.py        # Direct lookup tests by product/listing ID
└── .gitignore            # Excludes .env, *.db, __pycache__/, *.pyc, cacador.log, and pagina_ml.html
