import cacador_v3 as c

token = c.TOKEN_ML.obter()
h = {"Authorization": f"Bearer {token}"}

testes = [
    ("busca publica", "https://api.mercadolibre.com/sites/MLB/search",
     {"q": "tenis nike air max", "limit": 5}),
    ("catalogo", "https://api.mercadolibre.com/products/search",
     {"status": "active", "site_id": "MLB", "q": "tenis nike air max", "limit": 5}),
]

for nome, url, params in testes:
    r = c.SESSAO.get(url, headers=h, params=params, timeout=20)
    print(f"\n{nome}: status {r.status_code}")
    if r.status_code == 200:
        for x in r.json().get("results", [])[:3]:
            print("  -", x.get("id"), "|", str(x.get("name") or x.get("title"))[:60])
    else:
        print("  ", r.text[:150])