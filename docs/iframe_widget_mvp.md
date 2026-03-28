# iframe widget MVP

## Цель
iframe-виджет использует тот же backend `/api/v1/*`, что и Telegram-клиент.

## Прод мэппинг
- iframe: `https://widget.everybank.ru/widget.html`
- API: `https://api.everybank.ru`

## Flow parity
1. Bootstrap сессии (`embed/bootstrap`) для iframe без backend-интеграции на стороне партнёра
2. Intake (`intake/id` или `intake/file`)
3. Pipeline (`pipeline/start` + `pipeline/task` + `status`)
4. Optional law (`law`)
5. Offers (`offers`, `offers/select`)
6. Documents / manager (`documents/upload`, `manager/request`)

## Безопасность
- CSP `frame-ancestors` на API ответах.
- Проверка `allowed_origins` партнёра на bootstrap и на создании iframe session.
- Scope `iframe:create_session` обязателен.
- `embed_key` публичный, а `partner_secret` используется только server-to-server.
