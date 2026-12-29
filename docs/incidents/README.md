# Como reproduzir

Os comandos dos seis arquivos rodam na aplicação recebida (tag `v1-baseline`), num ambiente limpo:

```bash
git checkout v1-baseline
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Eles usam dois atalhos:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
sql() { docker compose exec -T postgres psql -U vereda -d vereda -c "$1"; }
```

Um incidente deixa respostas nos caches e muda o próximo. Suba o ambiente limpo antes de cada arquivo.
