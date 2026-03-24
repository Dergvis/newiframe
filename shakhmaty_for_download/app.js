const LABELS = {
  block: { k: '♔', q: '♕', r: '♖', b: '♗', n: '♘', p: '♙' },
  brick: { k: '👑', q: '🦸', r: '🏰', b: '🧙', n: '🐴', p: '🧱' }
};

const OPPONENTS = [
  ['block-bob', 'Блок-Боб', 'Люблю строить крепости!'],
  ['lady-rook', 'Леди Башенка', 'Сначала защищаюсь, потом атакую.'],
  ['capt-spring', 'Капитан Пружинка', 'Прыг-скок и внезапный ход!'],
  ['spider-hero', 'Паук-герой', 'Тактика и ещё раз тактика.'],
  ['dragon-fyr', 'Дракончик Фыр', 'Иногда ошибаюсь, но шоу будет!'],
  ['robo-gm', 'Робо-Гроссмейстер', 'Режим расчёта активирован.']
];

const CAPTURE = [
  'Катапульта! Фигура улетела 🚀',
  'Игрушечная пушка: ПУФ! 🎯',
  'Пружина сработала! 🌀',
  'Мини-скорая увезла фигуру 🚑',
  'Люк открылся и фигура пропала 🕳️',
  'Свисток — помощники унесли фигуру 🛟',
  'Банановая кожура и скольжение 🍌',
  'Вентилятор сдул соперника 🌪️'
];
const CHECK = ['Шах! Король злится 😤', 'Шах! Большая слеза 😢', 'Шах! Король испугался 😱', 'Шах! Кастрюля-шлем 🍲'];
const MATE = ['Мат! Белый флажок 🏳️', 'Мат! Корона съехала 👑', 'Мат! Театральное поражение 🎭'];

const V = { p: 100, n: 320, b: 330, r: 500, q: 900, k: 0 };

const S = {
  board: [], turn: 'w', selected: null, legal: [], gameOver: false, aiThinking: false,
  settings: { style: 'block', difficulty: 'L1', fun: 'full', opponent: 'block-bob' },
  ep: null,
  castling: { wK: true, wQ: true, bK: true, bQ: true }
};

const E = {
  board: document.getElementById('board'),
  status: document.getElementById('status'),
  reaction: document.getElementById('reaction'),
  overlay: document.getElementById('overlay'),
  overlayText: document.getElementById('overlayText')
};

function init() {
  const opp = document.getElementById('opponent');
  OPPONENTS.forEach(([id, name]) => {
    const o = document.createElement('option'); o.value = id; o.textContent = name; opp.appendChild(o);
  });

  document.getElementById('style').onchange = (e) => { S.settings.style = e.target.value; render(); };
  document.getElementById('difficulty').onchange = (e) => S.settings.difficulty = e.target.value;
  document.getElementById('fun').onchange = (e) => S.settings.fun = e.target.value;
  document.getElementById('opponent').onchange = (e) => {
    S.settings.opponent = e.target.value;
    const info = OPPONENTS.find(x => x[0] === e.target.value);
    E.reaction.textContent = `${info[1]}: ${info[2]}`;
  };
  document.getElementById('newGame').onclick = reset;
  document.getElementById('hint').onclick = hint;

  registerSW();
  reset();
}

function reset() {
  S.board = Array.from({ length: 8 }, () => Array(8).fill(null));
  const back = ['r', 'n', 'b', 'q', 'k', 'b', 'n', 'r'];
  for (let x = 0; x < 8; x++) {
    S.board[0][x] = { c: 'b', t: back[x] };
    S.board[1][x] = { c: 'b', t: 'p' };
    S.board[6][x] = { c: 'w', t: 'p' };
    S.board[7][x] = { c: 'w', t: back[x] };
  }
  S.turn = 'w'; S.selected = null; S.legal = []; S.gameOver = false; S.aiThinking = false;
  S.ep = null; S.castling = { wK: true, wQ: true, bK: true, bQ: true };
  E.status.textContent = 'Твой ход (белые)';
  E.reaction.textContent = 'Готово! Начинаем партию 🎉';
  render();
}

function render() {
  E.board.className = `board style-${S.settings.style}`;
  E.board.innerHTML = '';
  const map = new Map(S.legal.map(m => [`${m.to.x},${m.to.y}`, m]));

  for (let y = 0; y < 8; y++) {
    for (let x = 0; x < 8; x++) {
      const sq = document.createElement('button');
      sq.className = `square ${(x + y) % 2 ? 'dark' : 'light'}`;
      sq.onclick = () => clickSquare(x, y);
      if (S.selected?.x === x && S.selected?.y === y) sq.classList.add('sel');
      const key = `${x},${y}`;
      if (map.has(key)) sq.classList.add(map.get(key).capture ? 'capture' : 'move');

      const p = S.board[y][x];
      if (p) {
        const span = document.createElement('span');
        span.className = `piece ${p.c}`;
        span.textContent = LABELS[S.settings.style][p.t];
        sq.appendChild(span);
      }
      E.board.appendChild(sq);
    }
  }
}

function clickSquare(x, y) {
  if (S.gameOver || S.aiThinking || S.turn !== 'w') return;
  const p = S.board[y][x];

  if (S.selected) {
    const m = S.legal.find(z => z.to.x === x && z.to.y === y);
    if (m) return perform(m, true);
  }

  if (p && p.c === 'w') {
    S.selected = { x, y };
    S.legal = legalMoves('w').filter(m => m.from.x === x && m.from.y === y);
  } else {
    S.selected = null; S.legal = [];
  }
  render();
}

function perform(m, human) {
  applyMove(m);
  S.selected = null; S.legal = [];

  const enemy = S.turn;
  const inCheck = isCheck(enemy);
  const next = legalMoves(enemy);

  if (m.capture) playCapture();
  if (inCheck) E.reaction.textContent = rand(CHECK);

  if (next.length === 0) {
    S.gameOver = true;
    if (inCheck) {
      E.reaction.textContent = rand(MATE);
      E.status.textContent = human ? 'Мат! Ты победил 🎉' : 'Мат! Соперник победил';
    } else {
      E.status.textContent = 'Пат! Ничья 🤝';
      E.reaction.textContent = 'Ничья: ходов больше нет, но никто не проиграл.';
    }
    return render();
  }

  E.status.textContent = S.turn === 'w' ? 'Твой ход' : 'Ход соперника...';
  render();

  if (S.turn === 'b') {
    S.aiThinking = true;
    setTimeout(() => {
      const ai = chooseAI();
      S.aiThinking = false;
      if (ai) perform(ai, false);
    }, 350);
  }
}

function legalMoves(side) {
  return pseudoMoves(side).filter(m => {
    const snap = snapshot();
    applyMove(m);
    const ok = !isCheck(side);
    restore(snap);
    return ok;
  });
}

function pseudoMoves(side, attackOnly = false) {
  const out = [];
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const p = S.board[y][x];
    if (!p || p.c !== side) continue;
    out.push(...piecePseudo(x, y, p, attackOnly));
  }
  return out;
}

function piecePseudo(x, y, p, attackOnly) {
  const res = [];
  const dir = p.c === 'w' ? -1 : 1;
  const enemy = p.c === 'w' ? 'b' : 'w';
  const push = (tx, ty, capture = false, extra = {}) => res.push({ from: { x, y }, to: { x: tx, y: ty }, capture, ...extra });

  if (p.t === 'p') {
    for (const dx of [-1, 1]) {
      const tx = x + dx, ty = y + dir;
      if (!inside(tx, ty)) continue;
      const t = S.board[ty][tx];
      if (attackOnly) push(tx, ty, true);
      else {
        if (t && t.c === enemy) push(tx, ty, true, { promotion: ty === 0 || ty === 7 });
        if (!t && S.ep && S.ep.x === tx && S.ep.y === ty && S.ep.side !== p.c) push(tx, ty, true, { epCapture: true });
      }
    }
    if (attackOnly) return res;

    const one = y + dir;
    if (inside(x, one) && !S.board[one][x]) {
      push(x, one, false, { promotion: one === 0 || one === 7 });
      const two = y + dir * 2;
      const start = p.c === 'w' ? 6 : 1;
      if (y === start && !S.board[two][x]) push(x, two);
    }
    return res;
  }

  if (p.t === 'n') {
    [[1,2],[2,1],[-1,2],[-2,1],[1,-2],[2,-1],[-1,-2],[-2,-1]].forEach(([dx, dy]) => step(x + dx, y + dy, p.c, push));
    return res;
  }

  if (p.t === 'k') {
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      if (!dx && !dy) continue;
      step(x + dx, y + dy, p.c, push);
    }
    if (!attackOnly) addCastlingMoves(p.c, x, y, push);
    return res;
  }

  const lines = [];
  if (p.t === 'b' || p.t === 'q') lines.push([1,1],[-1,1],[1,-1],[-1,-1]);
  if (p.t === 'r' || p.t === 'q') lines.push([1,0],[-1,0],[0,1],[0,-1]);

  for (const [dx, dy] of lines) {
    let tx = x + dx, ty = y + dy;
    while (inside(tx, ty)) {
      const t = S.board[ty][tx];
      if (!t) push(tx, ty);
      else { if (t.c !== p.c) push(tx, ty, true); break; }
      tx += dx; ty += dy;
    }
  }
  return res;
}

function addCastlingMoves(side, x, y, push) {
  const row = side === 'w' ? 7 : 0;
  if (x !== 4 || y !== row || isCheck(side)) return;
  const enemy = side === 'w' ? 'b' : 'w';

  if ((side === 'w' ? S.castling.wK : S.castling.bK) && !S.board[row][5] && !S.board[row][6]) {
    if (!isAttacked(5, row, enemy) && !isAttacked(6, row, enemy)) push(6, row, false, { castle: 'K' });
  }
  if ((side === 'w' ? S.castling.wQ : S.castling.bQ) && !S.board[row][1] && !S.board[row][2] && !S.board[row][3]) {
    if (!isAttacked(3, row, enemy) && !isAttacked(2, row, enemy)) push(2, row, false, { castle: 'Q' });
  }
}

function applyMove(m) {
  const p = S.board[m.from.y][m.from.x];
  const target = S.board[m.to.y][m.to.x];

  // update castling rights on rook capture
  if (target?.t === 'r') {
    if (m.to.x === 0 && m.to.y === 7) S.castling.wQ = false;
    if (m.to.x === 7 && m.to.y === 7) S.castling.wK = false;
    if (m.to.x === 0 && m.to.y === 0) S.castling.bQ = false;
    if (m.to.x === 7 && m.to.y === 0) S.castling.bK = false;
  }

  S.board[m.from.y][m.from.x] = null;
  if (m.epCapture) S.board[m.from.y][m.to.x] = null;

  if (m.castle === 'K') {
    const row = p.c === 'w' ? 7 : 0;
    S.board[row][6] = p;
    S.board[row][5] = S.board[row][7];
    S.board[row][7] = null;
  } else if (m.castle === 'Q') {
    const row = p.c === 'w' ? 7 : 0;
    S.board[row][2] = p;
    S.board[row][3] = S.board[row][0];
    S.board[row][0] = null;
  } else {
    if (m.promotion) p.t = 'q';
    S.board[m.to.y][m.to.x] = p;
  }

  if (p.t === 'k') {
    if (p.c === 'w') { S.castling.wK = false; S.castling.wQ = false; }
    else { S.castling.bK = false; S.castling.bQ = false; }
  }
  if (p.t === 'r') {
    if (p.c === 'w' && m.from.y === 7 && m.from.x === 0) S.castling.wQ = false;
    if (p.c === 'w' && m.from.y === 7 && m.from.x === 7) S.castling.wK = false;
    if (p.c === 'b' && m.from.y === 0 && m.from.x === 0) S.castling.bQ = false;
    if (p.c === 'b' && m.from.y === 0 && m.from.x === 7) S.castling.bK = false;
  }

  S.ep = (p.t === 'p' && Math.abs(m.to.y - m.from.y) === 2)
    ? { x: m.from.x, y: (m.from.y + m.to.y) / 2, side: p.c }
    : null;

  S.turn = S.turn === 'w' ? 'b' : 'w';
}

function chooseAI() {
  const mv = legalMoves('b');
  if (!mv.length) return null;
  if (S.settings.difficulty === 'L1') {
    const caps = mv.filter(m => m.capture);
    return rand(caps.length ? caps : mv);
  }
  if (S.settings.difficulty === 'L2') return bestOnePly(mv, 0.35);
  return bestOnePly(mv, 0.06);
}

function bestOnePly(moves, randomFactor) {
  let best = Infinity;
  let cand = [];
  for (const m of moves) {
    const snap = snapshot();
    applyMove(m);
    const score = evalBoard();
    restore(snap);
    if (score < best - 1e-9) { best = score; cand = [m]; }
    else if (Math.abs(score - best) < 1e-9) cand.push(m);
  }
  return Math.random() < randomFactor ? rand(moves) : rand(cand);
}

function evalBoard() {
  let s = 0;
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const p = S.board[y][x];
    if (!p) continue;
    s += (p.c === 'w' ? V[p.t] : -V[p.t]);
  }
  s += (pseudoMoves('w').length - pseudoMoves('b').length) * 0.3;
  if (isCheck('w')) s -= 20;
  if (isCheck('b')) s += 20;
  return s;
}

function hint() {
  if (S.turn !== 'w' || S.gameOver) return;
  const moves = legalMoves('w');
  if (!moves.length) return;
  let best = null;
  for (const m of moves) {
    const snap = snapshot();
    applyMove(m);
    const val = evalBoard();
    restore(snap);
    if (!best || val > best.val) best = { m, val };
  }
  E.reaction.textContent = `Подсказка: ${toAlg(best.m.from)} → ${toAlg(best.m.to)} ✨`;
}

function isCheck(side) {
  const king = findKing(side);
  if (!king) return false;
  const enemy = side === 'w' ? 'b' : 'w';
  return isAttacked(king.x, king.y, enemy);
}

function isAttacked(x, y, bySide) {
  return pseudoMoves(bySide, true).some(m => m.to.x === x && m.to.y === y);
}

function findKing(side) {
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const p = S.board[y][x];
    if (p && p.c === side && p.t === 'k') return { x, y };
  }
  return null;
}

function playCapture() {
  if (S.settings.fun === 'minimal') return;
  const text = rand(CAPTURE);
  const ms = S.settings.fun === 'full' ? 1400 : 700;
  E.overlayText.textContent = text;
  E.overlay.classList.add('show');
  setTimeout(() => E.overlay.classList.remove('show'), ms);
}

function snapshot() {
  return {
    board: S.board.map(r => r.map(p => p ? { ...p } : null)),
    turn: S.turn,
    ep: S.ep ? { ...S.ep } : null,
    castling: { ...S.castling }
  };
}
function restore(s) {
  S.board = s.board.map(r => r.map(p => p ? { ...p } : null));
  S.turn = s.turn;
  S.ep = s.ep ? { ...s.ep } : null;
  S.castling = { ...s.castling };
}

function step(x, y, own, push) {
  if (!inside(x, y)) return;
  const t = S.board[y][x];
  if (!t) push(x, y);
  else if (t.c !== own) push(x, y, true);
}
function inside(x, y) { return x >= 0 && x < 8 && y >= 0 && y < 8; }
function rand(a) { return a[Math.floor(Math.random() * a.length)]; }
function toAlg(p) { return `${'abcdefgh'[p.x]}${8 - p.y}`; }

function registerSW() {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js').catch(() => {});
  }
}

init();
