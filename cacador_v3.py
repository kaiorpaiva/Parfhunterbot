#!/usr/bin/env python3
"""
Caçador de Ofertas v3 — tênis e perfumes (Mercado Livre, via catálogo da API)

Como rodar:
    pip install requests
    crie o arquivo .env na mesma pasta (Telegram + app do Mercado Livre)
    python cacador_v3.py --diagnostico   # testa cada peça e mostra o que funciona
    python cacador_v3.py                 # loop infinito (1 varredura por hora)
    python cacador_v3.py --uma-vez       # uma varredura só

Como funciona:
  * A busca pública do ML (/sites/MLB/search) está bloqueada para apps comuns.
    Por isso o robô busca no CATÁLOGO (/products/search) e pega o preço da oferta
    vencedora de cada produto (buy_box_winner em /products/{id}).
  * SQLite com histórico por ID do produto
  * Filtros anti-lixo: decant, amostra, réplica, kit, usado, faixa de preço por termo
  * Oferta calculada por regra (mediana histórica, desconto do anúncio, comparação com os pares)
  * Cooldown anti-repetição + limite de alertas por ciclo
  * Telegram em HTML com escape, e erros visíveis no log
  * Aviso no Telegram quando o robô para de enxergar produtos
  * Ollama opcional (desligado por padrão) — só comenta, nunca decide
"""

import argparse
import html
import logging
import os
import random
import re
import sqlite3
import statistics
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Evita erro de emoji no terminal do Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# ======================================================================
# CONFIGURAÇÃO  (tudo pode ser sobrescrito pelo arquivo .env)
# ======================================================================
def carregar_env(nome=".env"):
    """Lê o .env da pasta do script (e da pasta atual, se for diferente)."""
    pastas = [os.path.dirname(os.path.abspath(__file__)), os.getcwd()]
    for pasta in dict.fromkeys(pastas):
        caminho = os.path.join(pasta, nome)
        if not os.path.exists(caminho):
            continue
        with open(caminho, encoding="utf-8-sig") as f:
            for linha in f:
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


carregar_env()


def _env_num(nome, padrao, tipo=float):
    try:
        return tipo(os.getenv(nome, padrao))
    except ValueError:
        return tipo(padrao)


PASTA = os.path.dirname(os.path.abspath(__file__))

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Credenciais do app no Mercado Livre (https://developers.mercadolivre.com.br)
ML_CLIENT_ID = os.getenv("ML_CLIENT_ID", "")
ML_CLIENT_SECRET = os.getenv("ML_CLIENT_SECRET", "")

# Ollama é opcional: só gera um comentário curto. A decisão é por regra.
USAR_OLLAMA = os.getenv("USAR_OLLAMA", "0") == "1"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
MODELO_OLLAMA = os.getenv("MODELO_OLLAMA", "qwen2.5:1.5b")

ARQUIVO_DB = os.getenv("ARQUIVO_DB", os.path.join(PASTA, "cacador.db"))
ARQUIVO_LOG = os.getenv("ARQUIVO_LOG", os.path.join(PASTA, "cacador.log"))

INTERVALO_SEGUNDOS = _env_num("INTERVALO_SEGUNDOS", 3600, int)
DESCONTO_MIN_PCT = _env_num("DESCONTO_MIN_PCT", 15)            # queda vs mediana histórica
DESCONTO_ORIGINAL_MIN_PCT = _env_num("DESCONTO_ORIGINAL_MIN_PCT", 25)  # "de R$ X por R$ Y" do anúncio
DESCONTO_PARES_MIN_PCT = _env_num("DESCONTO_PARES_MIN_PCT", 30)        # vs mediana dos outros produtos
MIN_HISTORICO = _env_num("MIN_HISTORICO", 4, int)              # registros p/ valer a mediana
MIN_PARES = 6                                                  # produtos válidos p/ valer a comparação
COOLDOWN_HORAS = _env_num("COOLDOWN_HORAS", 24, int)
MAX_ALERTAS_POR_CICLO = _env_num("MAX_ALERTAS_POR_CICLO", 8, int)
LIMITE_PRODUTOS_POR_TERMO = _env_num("LIMITE_PRODUTOS_POR_TERMO", 20, int)
DIAS_HISTORICO = 30
DIAS_RETENCAO = 90
HORAS_ENTRE_AVISOS_SAUDE = 6

# ----------------------------------------------------------------------
# TERMOS DE BUSCA
#   obrigatorias : frases que TÊM que aparecer no nome (filtra acessório/outro modelo)
#   preco_min    : abaixo disso é decant, golpe ou réplica -> descartado
#   preco_max    : acima disso não é oferta -> descartado
# Ajuste as faixas conforme o que você vê no mercado.
# ----------------------------------------------------------------------
TERMOS_DE_BUSCA = [
    {"termo": "tenis nike air max masculino", "categoria": "tenis",
     "obrigatorias": ["nike", "air max"], "preco_min": 250, "preco_max": 1800},
    {"termo": "tenis adidas ultraboost", "categoria": "tenis",
     "obrigatorias": ["adidas", "ultraboost"], "preco_min": 300, "preco_max": 2000},
    {"termo": "tenis asics novablast", "categoria": "tenis",
     "obrigatorias": ["asics", "novablast"], "preco_min": 300, "preco_max": 1800},
    {"termo": "tenis olympikus corre", "categoria": "tenis",
     "obrigatorias": ["olympikus", "corre"], "preco_min": 150, "preco_max": 800},
    {"termo": "tenis puma nitro masculino", "categoria": "tenis",
     "obrigatorias": ["puma", "nitro"], "preco_min": 250, "preco_max": 1500},
    {"termo": "perfume bleu de chanel edp", "categoria": "perfume",
     "obrigatorias": ["chanel", "bleu"], "preco_min": 400, "preco_max": 1500},
    {"termo": "perfume dior sauvage eau de parfum", "categoria": "perfume",
     "obrigatorias": ["dior", "sauvage"], "preco_min": 350, "preco_max": 1400},
    {"termo": "perfume acqua di gio giorgio armani", "categoria": "perfume",
     "obrigatorias": ["armani", "gio"], "preco_min": 250, "preco_max": 1100},
    {"termo": "perfume 212 vip men carolina herrera", "categoria": "perfume",
     "obrigatorias": ["212", "vip"], "preco_min": 250, "preco_max": 1000},
    {"termo": "perfume armani code masculino", "categoria": "perfume",
     "obrigatorias": ["armani", "code"], "preco_min": 250, "preco_max": 1000},
]

# Palavras que indicam lixo (comparadas sobre o nome normalizado, sem acento)
BLACKLIST = [
    "decant", "amostra", "miniatura", "mini", "inspirado", "inspired", "contratipo",
    "similar", "replica", "imitacao", "reproducao", "usado", "seminovo", "kit",
    "cadarco", "palmilha", "meia", "meias", "caixa vazia", "frasco vazio", "vazio",
    "infantil", "feminino", "feminina", "fragrancia inspirada", "ref", "tipo",
]


# ======================================================================
# LOG
# ======================================================================
log = logging.getLogger("cacador")
log.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%d/%m %H:%M:%S")
_h_console = logging.StreamHandler(sys.stdout)
_h_console.setFormatter(_fmt)
_h_arquivo = RotatingFileHandler(ARQUIVO_LOG, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
_h_arquivo.setFormatter(_fmt)
log.addHandler(_h_console)
log.addHandler(_h_arquivo)


# ======================================================================
# HTTP
# ======================================================================
def criar_sessao():
    s = requests.Session()
    retry = Retry(
        total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"], raise_on_status=False,
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers.update({
        "User-Agent": "CacadorOfertas/3.0 (uso pessoal)",
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
    })
    return s


SESSAO = criar_sessao()


class ErroAcessoAPI(Exception):
    """API do ML recusou (401/403) ou falta token."""


# ======================================================================
# UTILITÁRIOS
# ======================================================================
def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def brl(valor):
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def agora():
    return datetime.now()


def ts(dt=None):
    return (dt or agora()).strftime("%Y-%m-%d %H:%M:%S")


def extrair_ml(titulo):
    m = re.search(r"(\d{2,3})\s?ml", (titulo or "").lower())
    return int(m.group(1)) if m else None


def contem_frase(titulo_norm, frase_norm):
    return f" {frase_norm} " in f" {titulo_norm} "


# ======================================================================
# MERCADO LIVRE: TOKEN + BUSCA NO CATÁLOGO
# ======================================================================
class GerenciadorToken:
    URL = "https://api.mercadolibre.com/oauth/token"

    def __init__(self):
        self.token = None
        self.expira_em = 0

    def obter(self):
        if not (ML_CLIENT_ID and ML_CLIENT_SECRET):
            return None
        if self.token and time.time() < self.expira_em - 120:
            return self.token
        try:
            r = SESSAO.post(
                self.URL,
                data={"grant_type": "client_credentials",
                      "client_id": ML_CLIENT_ID, "client_secret": ML_CLIENT_SECRET},
                headers={"accept": "application/json",
                         "content-type": "application/x-www-form-urlencoded"},
                timeout=15,
            )
            if r.status_code == 200:
                j = r.json()
                self.token = j["access_token"]
                self.expira_em = time.time() + int(j.get("expires_in", 21600))
                log.info("Token do Mercado Livre renovado.")
                return self.token
            log.warning("Falha ao obter token ML (status %s): %s", r.status_code, r.text[:200])
        except Exception as e:
            log.warning("Erro ao obter token ML: %s", e)
        return None


TOKEN_ML = GerenciadorToken()


def nome_valido(nome, cfg):
    t = normalizar(nome)
    if any(contem_frase(t, normalizar(p)) for p in BLACKLIST):
        return False
    return all(contem_frase(t, normalizar(o)) for o in cfg["obrigatorias"])


def buscar_api(cfg):
    """Busca no CATÁLOGO do ML (a busca pública /sites/MLB/search está bloqueada)."""
    token = TOKEN_ML.obter()
    if not token:
        raise ErroAcessoAPI("sem token (confira ML_CLIENT_ID e ML_CLIENT_SECRET no .env)")
    headers = {"Authorization": f"Bearer {token}"}

    r = SESSAO.get("https://api.mercadolibre.com/products/search",
                   params={"status": "active", "site_id": "MLB",
                           "q": cfg["termo"], "limit": LIMITE_PRODUTOS_POR_TERMO},
                   headers=headers, timeout=15)
    if r.status_code in (401, 403):
        raise ErroAcessoAPI(f"API recusou (status {r.status_code})")
    if r.status_code != 200:
        log.warning("Catálogo status %s para '%s'", r.status_code, cfg["termo"])
        return []

    itens = []
    for res in r.json().get("results", []):
        pid = res.get("id")
        nome = res.get("name") or ""
        if not pid or not nome_valido(nome, cfg):
            continue
        try:
            d = SESSAO.get(f"https://api.mercadolibre.com/products/{pid}",
                           headers=headers, timeout=15)
        except Exception as e:
            log.warning("Erro ao consultar produto %s: %s", pid, e)
            continue
        if d.status_code != 200:
            log.warning("Produto %s: status %s", pid, d.status_code)
            continue
        bb = d.json().get("buy_box_winner") or {}
        try:
            preco = float(bb.get("price") or 0)
        except (TypeError, ValueError):
            preco = 0
        if preco <= 0:
            continue
        original = bb.get("original_price")
        try:
            original = float(original) if original else None
        except (TypeError, ValueError):
            original = None
        itens.append({
            "item_id": pid,
            "produto": nome,
            "preco": preco,
            "preco_original": original,
            "loja": "Mercado Livre",
            "link": f"https://www.mercadolivre.com.br/p/{pid}",
        })
        time.sleep(0.3)
    return itens


# ======================================================================
# FILTROS
# ======================================================================
def item_valido(item, cfg):
    if not (cfg["preco_min"] <= item["preco"] <= cfg["preco_max"]):
        return False
    return nome_valido(item["produto"], cfg)


def valor_comparavel(item, categoria):
    """Perfume é comparado por R$/ml; tênis pelo preço."""
    if categoria == "perfume":
        ml = extrair_ml(item["produto"])
        return item["preco"] / ml if ml else None
    return item["preco"]


# ======================================================================
# BANCO DE DADOS (SQLite)
# ======================================================================
def conectar_db():
    conn = sqlite3.connect(ARQUIVO_DB)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS precos(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT NOT NULL, produto TEXT, categoria TEXT, loja TEXT,
            preco REAL NOT NULL, preco_original REAL, link TEXT, ts TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_precos_item ON precos(item_id, ts);
        CREATE TABLE IF NOT EXISTS alertas(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT NOT NULL, preco REAL NOT NULL, ts TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_alertas_item ON alertas(item_id, ts);
        CREATE TABLE IF NOT EXISTS meta(chave TEXT PRIMARY KEY, valor TEXT);
    """)
    limite = ts(agora() - timedelta(days=DIAS_RETENCAO))
    conn.execute("DELETE FROM precos WHERE ts < ?", (limite,))
    conn.execute("DELETE FROM alertas WHERE ts < ?", (limite,))
    conn.commit()
    return conn


def precos_anteriores(conn, item_id):
    desde = ts(agora() - timedelta(days=DIAS_HISTORICO))
    rows = conn.execute(
        "SELECT preco FROM precos WHERE item_id=? AND ts>=?", (item_id, desde)).fetchall()
    return [r[0] for r in rows]


def registrar_preco(conn, item, categoria):
    conn.execute(
        "INSERT INTO precos(item_id,produto,categoria,loja,preco,preco_original,link,ts) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (item["item_id"], item["produto"], categoria, item["loja"], item["preco"],
         item["preco_original"], item["link"], ts()))


def ja_alertado(conn, item_id, preco):
    """True se já alertamos esse produto no cooldown e o preço não caiu >=5% desde então."""
    desde = ts(agora() - timedelta(hours=COOLDOWN_HORAS))
    row = conn.execute(
        "SELECT MIN(preco) FROM alertas WHERE item_id=? AND ts>=?", (item_id, desde)).fetchone()
    if row and row[0] is not None:
        return preco >= row[0] * 0.95
    return False


def registrar_alerta(conn, item_id, preco):
    conn.execute("INSERT INTO alertas(item_id,preco,ts) VALUES(?,?,?)", (item_id, preco, ts()))


def meta_get(conn, chave):
    r = conn.execute("SELECT valor FROM meta WHERE chave=?", (chave,)).fetchone()
    return r[0] if r else None


def meta_set(conn, chave, valor):
    conn.execute("INSERT OR REPLACE INTO meta(chave,valor) VALUES(?,?)", (chave, str(valor)))
    conn.commit()


# ======================================================================
# AVALIAÇÃO (regras)
# ======================================================================
def avaliar(item, categoria, anteriores, mediana_pares):
    """Devolve dict do alerta ou None se não for oferta."""
    preco = item["preco"]
    sinais = []  # (desconto_pct, texto)

    if len(anteriores) >= MIN_HISTORICO:
        ref = statistics.median(anteriores)
        d = (ref - preco) / ref * 100
        if d >= DESCONTO_MIN_PCT:
            sinais.append((d, f"{d:.0f}% abaixo da mediana do histórico "
                              f"({brl(ref)}, {len(anteriores)} registros)"))

    po = item.get("preco_original")
    if po and po > preco:
        d = (po - preco) / po * 100
        if d >= DESCONTO_ORIGINAL_MIN_PCT:
            sinais.append((d, f"anúncio com {d:.0f}% OFF (de {brl(po)})"))

    if mediana_pares:
        v = valor_comparavel(item, categoria)
        if v:
            d = (mediana_pares - v) / mediana_pares * 100
            if d >= DESCONTO_PARES_MIN_PCT:
                sinais.append((d, f"{d:.0f}% mais barato que a mediana dos outros produtos"))

    if not sinais:
        return None

    melhor = max(s[0] for s in sinais)
    if len(sinais) >= 2 or melhor >= 35:
        veredito = "🔥 COMPRAR JÁ"
    else:
        veredito = "✅ Boa oferta"

    aviso = None
    if melhor >= 45:
        aviso = "⚠️ Desconto muito alto: confira reputação do vendedor e se é original (risco de golpe/réplica)."

    return {"veredito": veredito, "desconto": melhor,
            "sinais": [s[1] for s in sinais], "aviso": aviso}


def comentario_ia(item, alerta):
    """Opcional. Nunca decide nada; se falhar, ignora."""
    if not USAR_OLLAMA:
        return None
    prompt = (f"Em uma frase curta em português, comente esta oferta para revenda: "
              f"{item['produto']} por {brl(item['preco'])}. Sinais: {'; '.join(alerta['sinais'])}.")
    try:
        r = SESSAO.post(OLLAMA_URL, json={"model": MODELO_OLLAMA, "prompt": prompt, "stream": False},
                        timeout=25)
        txt = (r.json().get("response") or "").strip().replace("\n", " ")
        return txt[:220] or None
    except Exception as e:
        log.warning("Ollama indisponível: %s", e)
        return None


# ======================================================================
# TELEGRAM
# ======================================================================
_avisou_sem_telegram = False


def enviar_telegram(texto):
    global _avisou_sem_telegram
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        if not _avisou_sem_telegram:
            log.warning("Telegram não configurado (.env). Alertas só aparecerão no terminal.")
            _avisou_sem_telegram = True
        return False
    try:
        r = SESSAO.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": texto[:4000], "parse_mode": "HTML",
                  "disable_web_page_preview": False},
            timeout=15)
        if r.status_code != 200:
            log.error("Telegram recusou (status %s): %s", r.status_code, r.text[:300])
            return False
        return True
    except Exception as e:
        log.error("Erro ao enviar Telegram: %s", str(e).replace(TELEGRAM_TOKEN, "***"))
        return False


def montar_mensagem(item, alerta, comentario):
    linhas = [
        f"<b>{alerta['veredito']}</b>",
        f"<b>{html.escape(item['produto'])}</b>",
        f"💰 {brl(item['preco'])}",
        *[f"📉 {html.escape(s)}" for s in alerta["sinais"]],
        f"🏬 {html.escape(item['loja'])}",
    ]
    if alerta["aviso"]:
        linhas.append(html.escape(alerta["aviso"]))
    if comentario:
        linhas.append("🤖 " + html.escape(comentario))
    linhas.append(f'🔗 <a href="{html.escape(item["link"], quote=True)}">Ver produto</a>')
    return "\n".join(linhas)


# ======================================================================
# CICLO DE VARREDURA
# ======================================================================
def coletar_termo(cfg):
    try:
        return buscar_api(cfg)
    except ErroAcessoAPI as e:
        log.warning("%s", e)
    except Exception as e:
        log.warning("Erro na API para '%s': %s", cfg["termo"], e)
    return []


def ciclo(conn):
    candidatos = []          # (desconto, item, alerta)
    total_validos = 0
    vistos = set()

    for cfg in TERMOS_DE_BUSCA:
        bruto = coletar_termo(cfg)
        validos = [i for i in bruto if item_valido(i, cfg)]
        total_validos += len(validos)
        log.info("'%s': %d com preço -> %d válido(s)", cfg["termo"], len(bruto), len(validos))

        comparaveis = [v for v in (valor_comparavel(i, cfg["categoria"]) for i in validos) if v]
        mediana_pares = statistics.median(comparaveis) if len(comparaveis) >= MIN_PARES else None

        for item in validos:
            if item["item_id"] in vistos:
                continue
            vistos.add(item["item_id"])
            anteriores = precos_anteriores(conn, item["item_id"])   # ANTES de gravar o atual
            registrar_preco(conn, item, cfg["categoria"])
            alerta = avaliar(item, cfg["categoria"], anteriores, mediana_pares)
            if alerta and not ja_alertado(conn, item["item_id"], item["preco"]):
                candidatos.append((alerta["desconto"], item, alerta))

        conn.commit()
        time.sleep(random.uniform(2, 4))

    # --- alertas ---
    candidatos.sort(key=lambda c: c[0], reverse=True)
    enviados = 0
    for _, item, alerta in candidatos[:MAX_ALERTAS_POR_CICLO]:
        msg = montar_mensagem(item, alerta, comentario_ia(item, alerta))
        log.info("OFERTA: %s | %s | %s", item["produto"], brl(item["preco"]), "; ".join(alerta["sinais"]))
        ok = enviar_telegram(msg)
        if ok or not TELEGRAM_TOKEN:
            registrar_alerta(conn, item["item_id"], item["preco"])
            enviados += 1
        time.sleep(1)
    conn.commit()

    log.info("Varredura concluída: %d produto(s) válido(s), %d oferta(s) encontrada(s), %d enviada(s).",
             total_validos, len(candidatos), enviados)

    # --- saúde: avisa se o robô ficou cego ---
    if total_validos == 0:
        ultimo = meta_get(conn, "ultimo_aviso_saude")
        pode_avisar = (not ultimo or
                       agora() - datetime.strptime(ultimo, "%Y-%m-%d %H:%M:%S")
                       > timedelta(hours=HORAS_ENTRE_AVISOS_SAUDE))
        if pode_avisar:
            enviar_telegram("⚠️ <b>Caçador sem enxergar produtos</b>\n"
                            "A varredura retornou 0 produtos válidos. Provável token ausente/expirado, "
                            "API bloqueada ou filtros/faixas de preço restritos demais. "
                            "Rode <code>python cacador_v3.py --diagnostico</code>.")
            meta_set(conn, "ultimo_aviso_saude", ts())
    return total_validos


# ======================================================================
# DIAGNÓSTICO
# ======================================================================
def diagnostico():
    cfg = TERMOS_DE_BUSCA[0]
    print("=== DIAGNÓSTICO ===\n")

    print("1) Token da API do Mercado Livre")
    if not (ML_CLIENT_ID and ML_CLIENT_SECRET):
        print("   ❌ ML_CLIENT_ID/ML_CLIENT_SECRET não definidos no .env")
    else:
        print("   ✅ token obtido" if TOKEN_ML.obter() else "   ❌ não consegui obter token (veja o log)")

    print("\n2) Busca no catálogo")
    try:
        itens = buscar_api(cfg)
        validos = [i for i in itens if item_valido(i, cfg)]
        print(f"   ✅ API respondeu: {len(itens)} com preço, {len(validos)} válido(s)")
        for i in itens[:5]:
            marca = "✔" if i in validos else "✘ (fora da faixa de preço)"
            print(f"      - {i['produto'][:55]} | {brl(i['preco'])} {marca}")
    except ErroAcessoAPI as e:
        print(f"   ❌ {e}")
    except Exception as e:
        print(f"   ❌ erro: {e}")

    print("\n3) Telegram")
    ok = enviar_telegram("✅ Teste do Caçador v3: Telegram funcionando!")
    print("   ✅ mensagem enviada" if ok else "   ❌ falhou (token/chat_id errados ou não configurados)")

    if USAR_OLLAMA:
        print("\n4) Ollama")
        try:
            r = SESSAO.post(OLLAMA_URL, json={"model": MODELO_OLLAMA, "prompt": "diga ok", "stream": False},
                            timeout=30)
            print("   ✅ respondeu" if r.status_code == 200 else f"   ❌ status {r.status_code}")
        except Exception as e:
            print(f"   ❌ {e}")
    print("\nFim do diagnóstico.")


# ======================================================================
# MAIN
# ======================================================================
def main():
    ap = argparse.ArgumentParser(description="Caçador de ofertas v3")
    ap.add_argument("--diagnostico", action="store_true", help="testa token, catálogo, Telegram e Ollama")
    ap.add_argument("--uma-vez", action="store_true", help="faz uma varredura e sai")
    args = ap.parse_args()

    if args.diagnostico:
        diagnostico()
        return

    conn = conectar_db()
    log.info("🚀 Caçador v3 iniciado. Intervalo: %d s", INTERVALO_SEGUNDOS)
    enviar_telegram("🚀 <b>Caçador v3 iniciado</b>\nMonitorando tênis e perfumes.")

    try:
        while True:
            try:
                ciclo(conn)
            except Exception:
                log.exception("Erro inesperado no ciclo (o robô continua).")
            if args.uma_vez:
                break
            proxima = agora() + timedelta(seconds=INTERVALO_SEGUNDOS)
            log.info("💤 Próxima varredura às %s", proxima.strftime("%H:%M"))
            time.sleep(INTERVALO_SEGUNDOS)
    except KeyboardInterrupt:
        log.info("Encerrado pelo usuário.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()