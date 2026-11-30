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