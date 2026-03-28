# Web API quickstart

## 1. Старт API
```bash
uvicorn web_api:app --host 0.0.0.0 --port 8000 --reload
```

## 2. Регистрация партнёра
```bash
curl -sS -X POST http://localhost:8000/api/v1/partners/register \
  -H 'content-type: application/json' \
  -d '{
    "partner_id": "demo_partner",
    "name": "Demo",
    "allowed_origins": ["https://partner.example"],
    "scopes": ["iframe:create_session"]
  }'
```

## 3. Получение token
```bash
curl -sS -X POST http://localhost:8000/api/v1/auth/token \
  -H 'content-type: application/json' \
  -d '{"partner_id":"demo_partner","partner_secret":"<SECRET>","nonce":"nonce-1"}'
```

## 4. Создание session (server-to-server)
```bash
curl -sS -X POST http://localhost:8000/api/v1/sessions \
  -H "authorization: Bearer <TOKEN>" \
  -H "origin: https://partner.example" \
  -H 'content-type: application/json' \
  -d '{"external_user_id":"user-123"}'
```

## 5. Bootstrap для iframe (без backend у партнёра)
```bash
curl -sS -X POST http://localhost:8000/api/v1/embed/bootstrap \
  -H "origin: https://partner.example" \
  -H 'content-type: application/json' \
  -d '{"embed_key":"<EMBED_KEY>","external_user_id":"user-123"}'
```

## 6. Smoke check pipeline
- `POST /api/v1/intake/id`
- `POST /api/v1/pipeline/start`
- `GET /api/v1/pipeline/task?task_id=...`
- `GET /api/v1/status?session_id=...`
