const PIECE_LABELS = {
  block: { k: '♔', q: '♕', r: '♖', b: '♗', n: '♘', p: '♙' },
  brick: { k: '👑', q: '🦸', r: '🏰', b: '🧙', n: '🐴', p: '🧱' }
};

const OPPONENTS = [
  { id: 'block-bob', name: 'Блок-Боб', line: 'Люблю строить крепости!' },
  { id: 'lady-rook', name: 'Леди Башенка', line: 'Я защищаюсь до последнего.' },
  { id: 'capt-spring', name: 'Капитан Пружинка', line: 'Прыг-скок и в атаку!' },
  { id: 'spider-hero', name: 'Паук-герой', line: 'У меня тактическая паутина.' },
  { id: 'dragon-fyr', name: 'Дракончик Фыр', line: 'Ой, снова зевнул фигуру 😅' },
  { id: 'robo-gm', name: 'Робо-Гроссмейстер', line: 'Режим расчёта активирован.' }
];

const CAPTURE_SCENES = [
  'Катапульта! Фигура улетела за край доски 🚀',
  'Пушка «ПУФ!» — и соперник исчез 🎯',
  'Пружина сработала! Прыжок до облаков ☁️',
  'Мини-скорая аккуратно увезла фигуру 🚑',
  'Люк открылся — оп! и фигуры нет 🕳️',
  'Свисток! Помощники унесли фигуру 🛟',
  'Банановая кожура: вжух и скольжение 🍌',
  'Вентилятор на максимум — сдуло! 🌪️'
];

const CHECK_REACTIONS = [
  'Шах! Король сердится и машет кулаком 😤',
  'Шах! У короля огромная слеза 😢',
  'Шах! Король подпрыгнул от испуга 😱',
  'Шах! Король надел кастрюлю-шлем 🍲'
];

const MATE_REACTIONS = [
  'Мат! Король поднял белый флажок 🏳️',
  'Мат! Корона съехала на глаза 👑',
  'Мат! Театральное поражение на троне 🎭'
];

const pieceValue = { p: 100, n: 320, b: 330, r: 500, q: 900, k: 0 };

const state = {
  board: [],
  turn: 'w',
  selected: null,
  legalMoves: [],
  gameOver: false,
  settings: { style: 'block', difficulty: 'L1', fun: 'full', opponent: OPPONENTS[0].id },
  aiThinking: false,
  enPassant: null,
  halfMove: 0
};

const boardEl = document.getElementById('board');
const statusEl = document.getElementById('status');
const reactionEl = document.getElementById('reaction');
const overlayEl = document.getElementById('overlay');
const overlayTextEl = document.getElementById('overlayText');

function init() {
  fillOpponentSelect();
  bindControls();
  resetGame();
  registerServiceWorker();
}

function fillOpponentSelect() {
  const sel = document.getElementById('opponent');
  OPPONENTS.forEach(o => {
    const op = document.createElement('option');
    op.value = o.id;
    op.textContent = o.name;
    sel.appendChild(op);
  });
}

function bindControls() {
  document.getElementById('style').addEventListener('change', (e) => {
    state.settings.style = e.target.value;
    render();
  });
  document.getElementById('difficulty').addEventListener('change', (e) => state.settings.difficulty = e.target.value);
  document.getElementById('fun').addEventListener('change', (e) => state.settings.fun = e.target.value);
  document.getElementById('opponent').addEventListener('change', (e) => {
    state.settings.opponent = e.target.value;
    const opp = OPPONENTS.find(x => x.id === e.target.value);
    reactionEl.textContent = `${opp.name}: ${opp.line}`;
  });
  document.getElementById('newGame').addEventListener('click', resetGame);
  document.getElementById('hint').addEventListener('click', showHint);
}

function emptyBoard() {
  return Array.from({ length: 8 }, () => Array.from({ length: 8 }, () => null));
}

function resetGame() {
  state.board = emptyBoard();
  state.turn = 'w';
  state.selected = null;
  state.legalMoves = [];
  state.gameOver = false;
  state.aiThinking = false;
  state.enPassant = null;
  setupPieces();
  statusEl.textContent = 'Ход ребёнка (белые). Выбери фигуру!';
  reactionEl.textContent = 'Готово! Игра начинается 🎉';
  render();
}

function setupPieces() {
  const back = ['r', 'n', 'b', 'q', 'k', 'b', 'n', 'r'];
  for (let x = 0; x < 8; x++) {
    state.board[0][x] = { c: 'b', t: back[x] };
    state.board[1][x] = { c: 'b', t: 'p' };
    state.board[6][x] = { c: 'w', t: 'p' };
    state.board[7][x] = { c: 'w', t: back[x] };
  }
}

function render() {
  boardEl.className = `board style-${state.settings.style}`;
  boardEl.innerHTML = '';
  const movesBySquare = new Map(state.legalMoves.map(m => [m.to.y * 8 + m.to.x, m]));

  for (let y = 0; y < 8; y++) {
    for (let x = 0; x < 8; x++) {
      const sq = document.createElement('button');
      sq.className = `square ${(x + y) % 2 === 0 ? 'light' : 'dark'}`;
      sq.addEventListener('click', () => onSquareClick(x, y));
      const idx = y * 8 + x;
      if (state.selected && state.selected.x === x && state.selected.y === y) sq.classList.add('sel');
      if (movesBySquare.has(idx)) {
        const m = movesBySquare.get(idx);
        sq.classList.add(m.capture ? 'capture' : 'move');
      }
      const p = state.board[y][x];
      if (p) {
        const span = document.createElement('span');
        span.className = `piece ${p.c}`;
        span.textContent = PIECE_LABELS[state.settings.style][p.t] || '?';
        sq.appendChild(span);
      }
      boardEl.appendChild(sq);
    }
  }
}

function onSquareClick(x, y) {
  if (state.gameOver || state.aiThinking || state.turn !== 'w') return;
  const picked = state.board[y][x];

  if (state.selected) {
    const move = state.legalMoves.find(m => m.to.x === x && m.to.y === y);
    if (move) {
      doMove(move, true);
      return;
    }
  }

  if (picked && picked.c === 'w') {
    state.selected = { x, y };
    state.legalMoves = legalMovesFrom(x, y, 'w');
  } else {
    state.selected = null;
    state.legalMoves = [];
  }
  render();
}

function doMove(move, human) {
  applyMove(move);
  state.selected = null;
  state.legalMoves = [];
  const enemy = state.turn;
  const check = isCheck(enemy);
  const nextMoves = allLegalMoves(enemy);

  if (move.capture) showCaptureScene();
  if (check) showReaction(rand(CHECK_REACTIONS));

  if (nextMoves.length === 0) {
    state.gameOver = true;
    if (check) {
      showReaction(rand(MATE_REACTIONS));
      statusEl.textContent = human ? 'Мат! Ты победил 🎉' : 'Мат! Бот победил. Попробуем ещё!';
    } else {
      statusEl.textContent = 'Пат! Ничья 🤝';
      showReaction('Ничья — больше нет ходов, но это тоже отличный результат!');
    }
    render();
    return;
  }

  statusEl.textContent = state.turn === 'w' ? 'Твой ход' : 'Ход соперника...';
  render();

  if (state.turn === 'b' && !state.gameOver) {
    state.aiThinking = true;
    setTimeout(() => {
      const aiMove = chooseAiMove();
      state.aiThinking = false;
      if (aiMove) doMove(aiMove, false);
    }, 350);
  }
}

function applyMove(move) {
  const p = state.board[move.from.y][move.from.x];
  state.board[move.from.y][move.from.x] = null;
  if (move.enPassantCapture) state.board[move.from.y][move.to.x] = null;
  if (move.promotion) p.t = 'q';
  state.board[move.to.y][move.to.x] = p;

  if (p.t === 'p' && Math.abs(move.to.y - move.from.y) === 2) {
    state.enPassant = { x: move.from.x, y: (move.from.y + move.to.y) / 2, side: p.c };
  } else {
    state.enPassant = null;
  }
  state.turn = state.turn === 'w' ? 'b' : 'w';
}

function legalMovesFrom(x, y, side) {
  const all = allLegalMoves(side);
  return all.filter(m => m.from.x === x && m.from.y === y);
}

function allLegalMoves(side) {
  const pseudo = allPseudoMoves(side);
  return pseudo.filter(m => {
    const snapshot = cloneState();
    applyMove(m);
    const safe = !isCheck(side);
    restoreState(snapshot);
    return safe;
  });
}

function allPseudoMoves(side) {
  const moves = [];
  for (let y = 0; y < 8; y++) {
    for (let x = 0; x < 8; x++) {
      const p = state.board[y][x];
      if (!p || p.c !== side) continue;
      moves.push(...pseudoFrom(x, y, p));
    }
  }
  return moves;
}

function pseudoFrom(x, y, p) {
  const out = [];
  const forward = p.c === 'w' ? -1 : 1;
  const enemy = p.c === 'w' ? 'b' : 'w';
  const push = (tx, ty, capture = false, extra = {}) => out.push({ from: { x, y }, to: { x: tx, y: ty }, capture, ...extra });

  if (p.t === 'p') {
    const oneY = y + forward;
    if (inBoard(x, oneY) && !state.board[oneY][x]) {
      push(x, oneY, false, { promotion: oneY === 0 || oneY === 7 });
      const twoY = y + forward * 2;
      const start = p.c === 'w' ? 6 : 1;
      if (y === start && !state.board[twoY][x]) push(x, twoY);
    }
    for (const dx of [-1, 1]) {
      const tx = x + dx;
      const ty = y + forward;
      if (!inBoard(tx, ty)) continue;
      const target = state.board[ty][tx];
      if (target && target.c === enemy) push(tx, ty, true, { promotion: ty === 0 || ty === 7 });
      if (!target && state.enPassant && state.enPassant.x === tx && state.enPassant.y === ty && state.enPassant.side !== p.c) {
        push(tx, ty, true, { enPassantCapture: true });
      }
    }
    return out;
  }

  if (p.t === 'n') {
    const jumps = [[1,2],[2,1],[-1,2],[-2,1],[1,-2],[2,-1],[-1,-2],[-2,-1]];
    for (const [dx,dy] of jumps) step(x + dx, y + dy, p.c, push);
    return out;
  }

  if (p.t === 'k') {
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      if (!dx && !dy) continue;
      step(x + dx, y + dy, p.c, push);
    }
    return out;
  }

  const lines = [];
  if (p.t === 'b' || p.t === 'q') lines.push([1,1],[-1,1],[1,-1],[-1,-1]);
  if (p.t === 'r' || p.t === 'q') lines.push([1,0],[-1,0],[0,1],[0,-1]);
  for (const [dx,dy] of lines) {
    let tx = x + dx, ty = y + dy;
    while (inBoard(tx, ty)) {
      const t = state.board[ty][tx];
      if (!t) {
        push(tx, ty);
      } else {
        if (t.c !== p.c) push(tx, ty, true);
        break;
      }
      tx += dx; ty += dy;
    }
  }
  return out;
}

function step(tx, ty, ownColor, push) {
  if (!inBoard(tx, ty)) return;
  const t = state.board[ty][tx];
  if (!t) push(tx, ty);
  else if (t.c !== ownColor) push(tx, ty, true);
}

function isCheck(side) {
  const king = findKing(side);
  if (!king) return false;
  const enemy = side === 'w' ? 'b' : 'w';
  const attacks = allPseudoMoves(enemy);
  return attacks.some(m => m.to.x === king.x && m.to.y === king.y);
}

function findKing(side) {
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const p = state.board[y][x];
    if (p && p.c === side && p.t === 'k') return { x, y };
  }
  return null;
}

function chooseAiMove() {
  const moves = allLegalMoves('b');
  if (!moves.length) return null;

  if (state.settings.difficulty === 'L1') {
    const capture = moves.filter(m => m.capture);
    return rand(capture.length ? capture : moves);
  }

  if (state.settings.difficulty === 'L2') {
    return bestMoveByOnePly(moves, 0.35);
  }

  return bestMoveByOnePly(moves, 0.05);
}

function bestMoveByOnePly(moves, randomFactor) {
  let bestScore = Infinity;
  let candidates = [];
  for (const m of moves) {
    const snap = cloneState();
    applyMove(m);
    const score = evaluateBoard();
    restoreState(snap);

    if (score < bestScore - 1e-9) {
      bestScore = score;
      candidates = [m];
    } else if (Math.abs(score - bestScore) < 1e-9) {
      candidates.push(m);
    }
  }
  if (Math.random() < randomFactor) return rand(moves);
  return rand(candidates);
}

function evaluateBoard() {
  let score = 0;
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const p = state.board[y][x];
    if (!p) continue;
    score += (p.c === 'w' ? pieceValue[p.t] : -pieceValue[p.t]);
  }
  const wMoves = allPseudoMoves('w').length;
  const bMoves = allPseudoMoves('b').length;
  score += (wMoves - bMoves) * 0.3;
  if (isCheck('w')) score -= 20;
  if (isCheck('b')) score += 20;
  return score;
}

function showHint() {
  if (state.gameOver || state.turn !== 'w') return;
  const moves = allLegalMoves('w');
  if (!moves.length) return;
  const best = moves.reduce((acc, m) => {
    const snap = cloneState();
    applyMove(m);
    const val = evaluateBoard();
    restoreState(snap);
    return !acc || val > acc.val ? { move: m, val } : acc;
  }, null).move;
  const from = toAlg(best.from);
  const to = toAlg(best.to);
  showReaction(`Подсказка: попробуй ход ${from} → ${to} ✨`);
}

function showCaptureScene() {
  if (state.settings.fun === 'minimal') return;
  const text = rand(CAPTURE_SCENES);
  const duration = state.settings.fun === 'full' ? 1400 : 700;
  showOverlay(text, duration);
}

function showOverlay(text, duration) {
  overlayTextEl.textContent = text;
  overlayEl.classList.add('show');
  setTimeout(() => overlayEl.classList.remove('show'), duration);
}

function showReaction(text) {
  reactionEl.textContent = text;
}

function cloneState() {
  return {
    board: state.board.map(r => r.map(c => c ? { ...c } : null)),
    turn: state.turn,
    enPassant: state.enPassant ? { ...state.enPassant } : null
  };
}

function restoreState(snap) {
  state.board = snap.board.map(r => r.map(c => c ? { ...c } : null));
  state.turn = snap.turn;
  state.enPassant = snap.enPassant ? { ...snap.enPassant } : null;
}

function toAlg(pos) {
  return `${'abcdefgh'[pos.x]}${8 - pos.y}`;
}

function rand(arr) {
  return arr[Math.floor(Math.random() * arr.length)];
}

function inBoard(x, y) { return x >= 0 && x < 8 && y >= 0 && y < 8; }

function registerServiceWorker() {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./kids_chess_sw.js').catch(() => {});
  }
}

init();
