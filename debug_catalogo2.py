import sys
import cacador_v3 as c

idx = int(sys.argv[1]) if len(sys.argv) > 1 else 0
cfg = c.TERMOS_DE_BUSCA[idx]
h = {"Authorization": f"Bearer {c.TOKEN_ML.obter()}"}


def get(url, **params):
    return c.SESSAO.get(url, headers=h, params=params or None, timeout=20)


print("termo:", cfg["termo"])
r = get("https://api.mercadolibre.com/products/search",
        status="active", site_id="MLB", q=cfg["termo"], limit=20)
res = r.json().get("results", [])
print("resultados:", len(res), "\n")

com_preco = 0
for x in res:
    pid = x["id"]
    d = get(f"https://api.mercadolibre.com/products/{pid}")
    if d.status_code != 200:
        print(pid, "detalhe status", d.status_code)
        continue
    j = d.json()
    bb = j.get("buy_box_winner")
    filhos = j.get("children_ids") or []
    preco = bb.get("price") if bb else None
    if preco:
        com_preco += 1
    print(f"{pid} | {str(j.get('name'))[:38]} | status={j.get('status')} | "
          f"pdp={j.get('pdp_types')} | pai={j.get('parent_id')} | "
          f"filhos={len(filhos)} | preco={preco}")
    if not bb:
        for fid in filhos[:2]:
            f = get(f"https://api.mercadolibre.com/products/{fid}")
            fb = f.json().get("buy_box_winner") if f.status_code == 200 else None
            print(f"     filho {fid}: status {f.status_code} | preco={fb.get('price') if fb else None}")

print("\nCom preço:", com_preco, "de", len(res))