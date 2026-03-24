# Шахматы для Гоши (PWA) — полный документ для кодинга MVP

## 1) Цель документа

Этот документ переводит продуктовую идею в рабочее техническое ТЗ для реализации MVP.

**Результат MVP:** ребёнок 5–10 лет запускает приложение и за 1–2 минуты начинает первую понятную партию в классические шахматы, с безопасной игровой анимацией и адаптивной помощью.

---

## 2) Product Scope MVP

### Входит в MVP
- Классическая шахматная логика (правила без упрощений).
- Игра против ИИ (3 уровня сложности).
- 2 стилистики фигур:
  - `block-inspired`
  - `brick/toy-inspired`
- Библиотека 8 коротких анимаций взятия (безопасный мультяшный формат).
- Реакции на события: шах, мат, победа, поражение, ошибка.
- 6 оригинальных соперников-архетипов с эмоциями.
- Детский UI/UX (крупные элементы, подсветка ходов, понятные статусы).
- PWA-оболочка (installable, responsive, кэш основных ресурсов).

### Не входит в MVP
- Онлайн-мультиплеер.
- Лицензированные IP (Marvel/Minecraft/Lego и т.п.).
- Полная кампания с десятками миров.
- Глубокий анализ партий как в взрослых шахматных сервисах.

---

## 3) User Flow (экранный сценарий)

## 3.1 Первый запуск (Onboarding, 60–120 сек)
1. Splash + прелоад ассетов.
2. Экран приветствия:
   - имя,
   - аватар,
   - вопрос «Ты уже играл в шахматы?» (`never` / `a_little` / `can_play`).
3. Выбор стиля фигур (`block` / `brick`).
4. Мини-демо захвата (1 короткая комедийная анимация).
5. CTA: «Сыграть первую партию».

## 3.2 Основной ежедневный сценарий
1. Главная (`Play`, `Learn`, `Puzzles`, `Heroes`, `Rewards`, `For Parents`).
2. `Play` → экран настройки матча:
   - соперник,
   - сложность,
   - стиль фигур,
   - интенсивность анимаций (`full/short/minimal`),
   - подсказки (`on/smart/off`).
3. Матч.
4. Экран результата:
   - outcome,
   - 1 сильная сторона,
   - 1 совет,
   - кнопки: «Ещё раз», «Другой соперник», «Разобрать 1 момент».

## 3.3 Fallback-потоки
- Если интернет плохой: offline-режим (бот + локальные ассеты).
- Если устройство слабое: авто-переключение анимаций на `short/minimal`.
- После серии поражений: мягкое предложение упростить уровень/включить подсказки.

---

## 4) IA и экраны

### E01 Home
- Верх: профиль ребёнка, уровень, прогресс-сегмент.
- Центр: 6 крупных карточек.
- Низ: «Продолжить последнюю игру».

### E02 Match Setup
- Левый блок: стиль фигур.
- Центральный блок: карусель соперников.
- Правый блок: сложность, подсказки, анимации.
- Primary CTA: `Играть`.

### E03 Game Board
- Доска 8x8 (центр).
- Верх: соперник + эмоция.
- Низ: зона игрока.
- Control bar: `Hint`, `Undo` (если обучение), `Pause`, `Settings`.
- Индикаторы: чей ход, шах, последний ход.

### E04 Game Result
- Крупная эмоция и outcome.
- Блок из 1–3 карточек обратной связи.
- CTA: `Rematch`, `New Opponent`, `Review`.

### E05 Learn (MVP-lite)
- Один тезис → мини-демо → 1 интерактивная задача.

### E06 Parent Area
- Время игры, освоенные фигуры, сложные темы.
- Настройки безопасности и интенсивности контента.

---

## 5) UX-правила для детей

1. Одна ключевая цель на экран.
2. Минимум текста, максимум иконок + озвучка.
3. Кнопки не меньше `44x44 px` (лучше `48x48`).
4. Подтверждение каждого важного действия визуалом/звуком.
5. Ошибки только в дружелюбной форме (без «провал», «плохо»).
6. Все анимации и эффекты можно ослабить или отключить.

---

## 6) Игровая логика (без изменения шахматных правил)

- Легальные ходы всех фигур.
- Рокировка, взятие на проходе, превращение пешки.
- Статусы: check, checkmate, stalemate.
- История ходов + возможность сериализации партии.

### Принцип архитектуры
**Chess state первичен, анимации вторичны.**

Т.е. после валидного хода состояние партии обновляется сразу, а анимация проигрывается как визуальный слой поверх уже принятого состояния.

---

## 7) Уровни сложности (MVP)

## L1 — Beginner
- Слабый бот (ограниченная глубина + высокая вероятность неточного хода).
- Полная подсветка ходов.
- Включённые предупреждения угрозы.

## L2 — Explorer
- Средний бот.
- Подсветка ходов сохранена.
- Предупреждения угрозы по smart-логике.

## L3 — Challenger
- Более сильный бот.
- Минимум авто-помощи.
- Подсказка только по кнопке и с кулдауном.

### Параметризация сложности
```json
{
  "engineDepth": 2,
  "blunderChance": 0.18,
  "tacticalVision": 0.45,
  "hintMode": "full",
  "threatWarnings": true
}
```

---

## 8) Система событий и анимаций

## 8.1 Event Dictionary
- `MOVE_BASIC`
- `MOVE_CAPTURE`
- `MOVE_CASTLING`
- `MOVE_PROMOTION`
- `STATE_CHECK`
- `STATE_CHECKMATE`
- `STATE_STALEMATE`
- `STATE_BLUNDER`
- `STATE_HINT`
- `STATE_WIN`
- `STATE_LOSE`

## 8.2 Схема animation event
```json
{
  "id": "cap_catapult_01",
  "event": "MOVE_CAPTURE",
  "durationMs": 1400,
  "inputLock": true,
  "skippable": true,
  "styleTags": ["block", "brick"],
  "sfx": "sfx_catapult_puff",
  "vfx": "trail_stars",
  "safetyRating": "kid_safe"
}
```

## 8.3 Библиотека безопасных сценариев (MVP = 8)
1. `catapult_launch`
2. `cannon_puff`
3. `spring_jump`
4. `tiny_ambulance_pickup`
5. `trapdoor_drop`
6. `whistle_guards`
7. `banana_slip`
8. `fan_blowaway`

**Контент-гейт:** без крови, без реалистичного насилия, без жестокости.

---

## 9) Реакции персонажей

### Обязательные эмоции
- `neutral`
- `happy`
- `angry`
- `scared`
- `sad`
- `surprised`

### Привязка к событиям
- `STATE_CHECK`: злость / слеза / испуг.
- `STATE_CHECKMATE`: белый флаг / комичное поражение.
- `MOVE_CAPTURE`: win-pose атакующего + lose-exit побеждённого.

---

## 10) Соперники MVP (архетипы)

1. Блок-Боб (простые ходы, добрый).
2. Леди Башенка (больше защиты).
3. Капитан Пружинка (хаотичный стиль).
4. Паук-герой (тактический уклон).
5. Дракончик Фыр (частые ошибки, много эмоций).
6. Робо-Гроссмейстер (самый сильный в MVP).

> Все персонажи — оригинальные архетипы, без копирования лицензированных образов.

---

## 11) Data model (entities/state)

## 11.1 Основные сущности
- `PlayerProfile`
- `GameSettings`
- `GameSession`
- `BoardState`
- `MoveRecord`
- `OpponentConfig`
- `CharacterReactionPack`
- `AnimationPack`
- `HintState`
- `ProgressState`
- `ParentControls`

## 11.2 Пример минимального TypeScript-контракта
```ts
type DifficultyLevel = 'L1' | 'L2' | 'L3';
type FunMode = 'full' | 'short' | 'minimal';
type PieceStyle = 'block' | 'brick';

interface GameSettings {
  difficulty: DifficultyLevel;
  pieceStyle: PieceStyle;
  funMode: FunMode;
  hints: 'on' | 'smart' | 'off';
  sound: { music: number; sfx: number; voice: number };
}

interface OpponentConfig {
  id: string;
  name: string;
  difficulty: DifficultyLevel;
  engineProfile: {
    depth: number;
    blunderChance: number;
    tacticalVision: number;
  };
  reactionPackId: string;
}
```

## 11.3 Состояния UI (high-level)
- `boot`
- `onboarding`
- `home`
- `match_setup`
- `gameplay`
- `result`
- `learn`
- `parent_area`

---

## 12) Техническая архитектура (Frontend/PWA)

## 12.1 Модульная схема
1. **Chess Core** (правила и валидация).
2. **Engine Adapter** (обёртка ИИ/Stockfish-like движка).
3. **Board Renderer** (рендер доски и фигур).
4. **Animation Event Bus** (очередь/приоритет событий).
5. **Character & Content Registry** (JSON-конфиги).
6. **Coaching Layer** (подсказки/простая пост-аналитика).
7. **PWA Shell** (service worker, cache, install prompt).

## 12.2 Рекомендуемый стек
- Frontend: React + TypeScript + Vite (или Next.js в SPA/PWA-режиме).
- State: Zustand/Redux Toolkit.
- Chess rules: `chess.js` (или аналог).
- AI: Web Worker + движок (например, Stockfish wasm, параметризованный).
- Animations: Framer Motion / GSAP / Spine/Lottie (по бюджету).
- PWA: Workbox + manifest.

---

## 13) API контента (конфиг-ориентированный подход)

Все расширяемые элементы должны жить в JSON/конфигах.

### Примеры файлов
- `content/opponents.json`
- `content/pieceStyles.json`
- `content/animations/capturePack.json`
- `content/reactions/checkReactions.json`
- `content/hints/levelHints.json`

Это позволит добавлять героев/анимации без переписывания core-логики.

---

## 14) Адаптивность (mobile/tablet/desktop)

### Mobile (портрет)
- Максимально упрощённый layout.
- Контролы — в нижней панели.
- Меньше вторичной информации.

### Tablet (основной формат)
- Идеальный баланс: доска + эмоции + основные контролы.

### Desktop
- Расширенная боковая панель: история ходов, подсказки, профиль соперника.

---

## 15) Parent Controls (MVP)

- Интенсивность анимаций.
- Вкл/выкл озвучки.
- Лимит сессии (мягкий таймер).
- Режим `focus` (меньше визуального шума).
- Язык UI/voice.

---

## 16) Качество и метрики успеха MVP

### Product KPI
- `TTFP` (time-to-first-play) ≤ 120 сек.
- % завершённых первых партий.
- Частота возврата D1/D7.
- Доля партий, где ребёнок использовал подсказку ≤ заданного порога (признак постепенной самостоятельности).

### Tech KPI
- FPS в gameplay ≥ 30 на средних планшетах.
- LCP стартового экрана в целевом диапазоне.
- Crash-free sessions > 99%.

---

## 17) План реализации (Roadmap)

## Sprint 1 — Core
- Board UI, Chess Core, базовый ход, check/mate/stalemate.
- One-opponent AI baseline.

## Sprint 2 — Fun Layer
- Piece styles (2 шт).
- Event bus + capture animations (8 шт).
- Реакции на шах/мат.

## Sprint 3 — UX & PWA
- Match setup, result screen, hints.
- PWA install/cache/offline (базово).

## Sprint 4 — Content & Parent
- 6 соперников, parent controls, метрики, polish.

---

## 18) Definition of Done (MVP)

MVP считается готовым, если:
1. Игрок может начать партию ≤ 2 минуты после первого открытия.
2. Реализованы все базовые шахматные правила.
3. Работают 3 уровня ИИ.
4. Работают 2 стиля фигур.
5. Работают минимум 8 безопасных анимаций взятия.
6. Есть реакции на `check`, `checkmate`, `win/lose`.
7. Приложение installable как PWA.
8. Интерфейс корректно адаптируется под mobile/tablet/desktop.

---

## 19) Прямая постановка задачи для Codex (вставить в задачу)

**Задача для реализации:**

Разработать MVP детской шахматной PWA/web-игры «Шахматы для Гоши» с классическими правилами шахмат и игровой визуальной оболочкой.

**Обязательные блоки:**
1. Chess core (легальные ходы, check/mate/stalemate, castling, en passant, promotion).
2. Игра против ИИ с 3 уровнями сложности.
3. 2 стиля фигур: `block-inspired` и `brick/toy-inspired`.
4. Animation Event Bus и минимум 8 kid-safe сценок взятия.
5. Реакции персонажей на шах/мат/победу/поражение.
6. Экран выбора соперника/сложности/стиля/интенсивности анимаций.
7. Подсветка ходов и базовые подсказки для новичка.
8. PWA-функциональность (manifest, service worker, базовый offline cache).
9. Конфиг-ориентированная контентная модель (opponents/styles/animations в JSON).
10. Контент без прямого копирования лицензированных IP.

**Критерии приёмки:**
- Child-friendly UX на мобильном, планшете и десктопе.
- Анимации не ломают темп партии (режимы `full/short/minimal`).
- Быстрый первый матч и понятный flow без длинного текста.
- Архитектура расширяема для кампаний, уроков и новых персонажей.

