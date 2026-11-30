import json
import cacador_v3 as c

cfg = c.TERMOS_DE_BUSCA[0]
token = c.TOKEN_ML.obter()
h = {"Authorization": f"Bearer {token}"}

r = c.SESSAO.get("https://api.mercadolibre.com/products/search",
                 params={"status": "active", "site_id": "MLB",
                         "q": cfg["termo"], "limit": 20},
                 headers=h, timeout=20)
print("busca:", r.status_code)
res = r.json().get("results", [])
print("resultados:", len(res))

for x in res[:5]:
    pid = x.get("id")
    nome = x.get("name")
    print("\n-", pid, "|", nome, "| nome_valido:", c.nome_valido(nome or "", cfg))

    d = c.SESSAO.get(f"https://api.mercadolibre.com/products/{pid}", headers=h, timeout=20)
    print("  detalhe status:", d.status_code)
    if d.status_code == 200:
        j = d.json()
        print("  campos:", sorted(j.keys()))
        print("  buy_box_winner:", json.dumps(j.get("buy_box_winner"), ensure_ascii=False)[:300])
    else:
        print("  ", d.text[:200])

    i = c.SESSAO.get(f"https://api.mercadolibre.com/products/{pid}/items",
                     headers=h, timeout=20)
    print("  /items status:", i.status_code)
    if i.status_code == 200:
        print("  /items resposta:", i.text[:300])
    else:
        print("  ", i.text[:150])