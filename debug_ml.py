import re
import requests

url = "https://lista.mercadolivre.com.br/tenis-nike-air-max-masculino"
r = requests.get(url, headers={
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "pt-BR,pt;q=0.9",
}, timeout=20)

t = r.text
open("pagina_ml.html", "w", encoding="utf-8").write(t)

print("status:", r.status_code, "| url final:", r.url)
print("tamanho:", len(t))
m = re.search(r"<title>(.*?)</title>", t, re.S)
print("title:", m.group(1).strip()[:120] if m else None)
for chave in ["ld+json", "poly-card", "ui-search-layout__item",
              "andes-money-amount", "captcha", "verification", "robot"]:
    print(chave, "->", chave in t)