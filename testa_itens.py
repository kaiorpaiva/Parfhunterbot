import re
import sys
import cacador_v3 as c

h = {"Authorization": f"Bearer {c.TOKEN_ML.obter()}"}


def get(url, **params):
    return c.SESSAO.get(url, headers=h, params=params or None, timeout=20)


# 1) o produto "pai" do catálogo tem preço?
for pid in ["MLB18226020", "MLB12397714"]:
    d = get(f"https://api.mercadolibre.com/products/{pid}")
    bb = d.json().get("buy_box_winner") if d.status_code == 200 else None
    print("pai", pid, "| status", d.status_code, "| preço:", bb.get("price") if bb else None)

# 2) consulta por ID de anúncio (links passados como argumento)
for link in sys.argv[1:]:
    print("\nlink:", link[:80])
    for n in dict.fromkeys(re.findall(r"MLB-?(\d{6,})", link)):
        iid = "MLB" + n
        r = get(f"https://api.mercadolibre.com/items/{iid}")
        if r.status_code == 200:
            j = r.json()
            print(f"  {iid}: OK | {str(j.get('title'))[:50]} | preço={j.get('price')} "
                  f"| original={j.get('original_price')} | condição={j.get('condition')}")
        else:
            print(f"  {iid}: status {r.status_code} | {r.text[:100]}")