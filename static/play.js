// Python Battle 2 — экран игрока
const socket = io({ transports: ['websocket', 'polling'] });
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } },
  set(k,v){ try { localStorage.setItem(k,v); } catch(e){} },
  clear(){ try { ['pb2_token','pb2_pin','pb2_name'].forEach(k=>localStorage.removeItem(k)); } catch(e){} }
};

let me = { id: null, name: null }, board = [], st = { charges: 0, shield: 0, immune: 0, score: 0, streak: 0 };
let timerRAF = null, qEnd = 0, qTotal = 20, locked = false, showTimeout = null, gameDone = false;
const hitBy = [];

function show(id){
  ['sJoin','sLobby','sGame','sFinal'].forEach(s => $(s).classList.toggle('hidden', s !== id));
  $('actions').classList.toggle('hidden', id !== 'sGame' || gameDone);
}

// ---------- вход ----------
const urlPin = new URLSearchParams(location.search).get('pin');
if (urlPin) $('pin').value = urlPin;
if (store.get('pb2_name')) $('name').value = store.get('pb2_name');

$('joinForm').addEventListener('submit', e => {
  e.preventDefault();
  $('joinErr').textContent = '';
  const pin = $('pin').value.trim();
  const token = store.get('pb2_pin') === pin ? store.get('pb2_token') : null;
  socket.emit('join', { name: $('name').value.trim(), pin, token });
});

function autoRejoin(){
  const token = store.get('pb2_token'), pin = store.get('pb2_pin');
  if (token && pin && (!urlPin || urlPin === pin)) socket.emit('join', { token, pin, name: store.get('pb2_name') || '' });
}
socket.on('connect', autoRejoin);

socket.on('join_error', d => {
  $('joinErr').textContent = d.text;
  if (!$('sJoin').classList.contains('hidden')) return;
  store.clear(); show('sJoin');
});

socket.on('joined', d => {
  me = { id: d.id, name: d.name };
  store.set('pb2_token', d.token); store.set('pb2_pin', d.pin); store.set('pb2_name', d.name);
  const r = d.rules;
  $('rulesBox').innerHTML = `
    <div>✅ Ответил — сразу следующий вопрос. Чем быстрее, тем больше очков.</div>
    <div>🔥 Серия из 3+ правильных подряд даёт бонус.</div>
    <div>⚡ Каждые <b>${r.charge_every}</b> заработанных очков — 1 заряд (максимум ${r.max}).</div>
    <div>⚔ Удар за 1 ⚡ отнимает у соперника до <b>${r.damage}</b> очков. После удара его нельзя бить ${r.immune} с.</div>
    <div>🛡 Щит за 1 ⚡ отбивает следующий удар (действует ${r.shield} с).</div>`;
  if (d.status === 'lobby') show('sLobby');
  else if (d.status === 'playing') show('sGame');
});

// ---------- лобби и рейтинг ----------
socket.on('board', d => {
  board = d.players;
  $('lobbyCount').textContent = board.length;
  $('lobbyList').innerHTML = board.map(p => `<span class="chip">${p.id === me.id ? '⭐ ' : ''}${esc(p.name)}</span>`).join('');
  const mine = board.find(p => p.id === me.id);
  if (mine) $('place').textContent = `#${mine.place} из ${board.length}`;
  $('board').innerHTML = board.slice(0, 15).map(rowHtml).join('');
  if (!$('sheet').classList.contains('hidden')) renderTargets();
});
function rowHtml(p){
  const ic = (p.shield ? ' 🛡' : '') + (p.done ? ' 🏁' : '') + (p.streak >= 3 ? ` 🔥${p.streak}` : '');
  return `<div class="row ${p.id === me.id ? 'me' : ''} ${p.online ? '' : 'off'}"><span class="pl">${p.place}</span><span class="nm">${esc(p.name)}${ic}</span><span class="muted small">${p.progress}/${p.total}</span><span class="sc">${p.score}</span></div>`;
}

socket.on('start', () => { gameDone = false; show('sGame'); });

// ---------- мои показатели ----------
socket.on('me', d => { st = d; renderMe(); });
function renderMe(){
  $('score').textContent = st.score;
  [...$('charges').children].forEach((el, i) => el.classList.toggle('on', i < st.charges));
  $('btnAtk').disabled = st.charges < 1;
  $('btnDef').disabled = st.charges < 1 || st.shield > 0;
  let s = '';
  if (st.shield > 0) s += `<span class="badge sh">🛡 щит ${st.shield} с</span>`;
  if (st.immune > 0) s += `<span class="badge im">⏳ защита после удара ${st.immune} с</span>`;
  if (st.streak >= 2) s += `<span class="badge st">🔥 серия ${st.streak}</span>`;
  $('status').innerHTML = s;
}
setInterval(() => {               // локальный отсчёт щита/иммунитета
  let ch = false;
  if (st.shield > 0) { st.shield--; ch = true; }
  if (st.immune > 0) { st.immune--; ch = true; }
  if (ch) renderMe();
}, 1000);

// ---------- вопросы ----------
const LETTERS = ['A','B','C','D'];
socket.on('question', q => {
  clearTimeout(showTimeout);
  gameDone = false;
  const render = () => {
    show('sGame');
    $('qBox').classList.remove('hidden'); $('doneBox').classList.add('hidden');
    locked = false; qTotal = q.total;
    $('qNum').textContent = `${q.n}/${q.total}`;
    $('qLevel').textContent = q.level;
    $('qLevel').className = q.level === 'ЛЁГКИЙ' ? 'lv1' : q.level === 'СРЕДНИЙ' ? 'lv2' : 'lv3';
    $('qCat').textContent = q.cat;
    $('qPts').textContent = `+${q.points}`;
    $('progress').style.width = ((q.n - 1) / q.total * 100) + '%';
    $('qText').textContent = q.q;
    $('qCode').textContent = q.code || '';
    $('qCode').classList.toggle('hidden', !q.code);
    const isCode = q.opts.some(o => /[\[\]{}()'=]/.test(o));
    $('answers').className = 'answers';
    $('answers').innerHTML = q.opts.map((o, i) =>
      `<button class="ans c${i} ${isCode ? 'mono' : ''}" data-i="${i}"><b>${LETTERS[i]}</b><span>${esc(o)}</span></button>`).join('');
    [...$('answers').children].forEach(b => b.onclick = () => answer(+b.dataset.i, b));
    startTimer(q.left - (q.delay || 0), q.time);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };
  if (q.delay > 0) showTimeout = setTimeout(render, q.delay * 1000); else render();
});

function startTimer(left, total){
  cancelAnimationFrame(timerRAF);
  qEnd = performance.now() + left * 1000;
  const bar = $('timer');
  const tick = () => {
    const rem = Math.max(0, qEnd - performance.now()) / 1000;
    bar.style.transform = `scaleX(${rem / total})`;
    bar.classList.toggle('warn', rem < 5);
    if (rem > 0 && !locked) timerRAF = requestAnimationFrame(tick);
  };
  tick();
}

function answer(i, btn){
  if (locked) return;
  locked = true;
  $('answers').classList.add('locked');
  [...$('answers').children].forEach(b => { if (b !== btn) b.classList.add('dim'); });
  socket.emit('answer', { i });
}

socket.on('result', d => {
  locked = true;
  cancelAnimationFrame(timerRAF);
  $('answers').classList.add('locked');
  [...$('answers').children].forEach((b, i) => {
    b.classList.toggle('dim', i !== d.right_index);
    if (i === d.right_index) b.classList.add('right');
    if (!d.correct && i === d.picked) b.classList.add('wrongpick');
  });
  st = { score: d.score, charges: d.charges, shield: d.shield, immune: d.immune, streak: d.streak };
  renderMe();
  const v = $('verdict');
  if (d.correct) {
    v.className = 'verdict ok show';
    v.innerHTML = `✓ Верно! +${d.gained}${d.streak >= 3 ? `<small>🔥 серия ${d.streak}</small>` : ''}`;
    if (navigator.vibrate) navigator.vibrate(30);
  } else {
    v.className = 'verdict bad show';
    v.innerHTML = `${d.timeout ? '⏰ Время вышло' : '✗ Неверно'}<small>Ответ: ${esc(d.right)}</small>`;
  }
  setTimeout(() => v.classList.remove('show'), 1100);
});

socket.on('done', d => {
  setTimeout(() => {
    gameDone = true;
    $('qBox').classList.add('hidden'); $('doneBox').classList.remove('hidden');
    $('progress').style.width = '100%';
    show('sGame');
  }, (d.delay || 0) * 1000);
});

// ---------- удары и щит ----------
$('btnAtk').onclick = () => { renderTargets(); $('sheet').classList.remove('hidden'); };
$('btnDef').onclick = () => socket.emit('shield');
function closeSheet(){ $('sheet').classList.add('hidden'); }
$('sheet').addEventListener('click', e => { if (e.target.id === 'sheet') closeSheet(); });

function renderTargets(){
  const list = board.filter(p => p.id !== me.id && !p.done);
  $('targets').innerHTML = list.length ? list.map(p =>
    `<button class="target" data-id="${p.id}" ${p.immune ? 'disabled' : ''}>
       <span class="pl muted">#${p.place}</span><span class="n">${esc(p.name)}</span>
       <span class="ic">${p.shield ? '🛡' : ''}${p.immune ? '⏳' : ''}</span><span class="s">${p.score}</span></button>`).join('')
    : '<p class="muted">Некого бить — все финишировали.</p>';
  [...$('targets').querySelectorAll('.target')].forEach(b => b.onclick = () => {
    socket.emit('attack', { id: b.dataset.id }); closeSheet();
  });
}

socket.on('hit', d => {
  const f = $('flash');
  f.className = 'flash' + (d.blocked ? ' blue' : '');
  void f.offsetWidth; f.classList.add('go');
  $('app').classList.remove('shake'); void $('app').offsetWidth; $('app').classList.add('shake');
  if (navigator.vibrate) navigator.vibrate(d.blocked ? [60] : [120, 60, 120]);
  banner(d.blocked ? `🛡 Щит отбил удар от ${esc(d.by)}!` : `💥 ${esc(d.by)} ударил тебя! −${d.dmg}`, d.blocked);
  hitBy.unshift({ by: d.by, dmg: d.dmg, blocked: d.blocked, t: new Date() });
  renderHitBy();
});
function renderHitBy(){
  $('hitByBox').classList.toggle('hidden', !hitBy.length);
  $('hitBy').innerHTML = hitBy.slice(0, 8).map(h =>
    `<div class="feed"><div class="it ${h.blocked ? 'block' : 'hit'}">${h.blocked ? '🛡 Отбил удар' : '💥'} <b>${esc(h.by)}</b>${h.blocked ? '' : ` −${h.dmg}`} <span class="muted small">${h.t.toLocaleTimeString().slice(0,5)}</span></div></div>`).join('');
}
function banner(html, blue){
  const b = document.createElement('div');
  b.className = 'hitbanner' + (blue ? ' blue' : '');
  b.innerHTML = html;
  document.body.appendChild(b);
  setTimeout(() => b.remove(), 2600);
}

socket.on('feed', d => {
  const el = document.createElement('div');
  el.className = 'it ' + d.kind;
  el.textContent = d.text;
  $('feed').prepend(el);
  while ($('feed').children.length > 6) $('feed').lastChild.remove();
});

let toastT = null;
socket.on('toast', d => {
  document.querySelectorAll('.toast').forEach(t => t.remove());
  const t = document.createElement('div');
  t.className = 'toast ' + (d.kind || '');
  t.textContent = d.text;
  document.body.appendChild(t);
  clearTimeout(toastT); toastT = setTimeout(() => t.remove(), 2400);
});

// ---------- итоги ----------
socket.on('game_over', d => {
  clearTimeout(showTimeout); cancelAnimationFrame(timerRAF); closeSheet();
  gameDone = true;
  const r = d.results;
  const top = [r[1], r[0], r[2]];
  $('podium').innerHTML = top.map((p, k) => p ? `<div class="pod p${[2,1,3][k]}"><div class="m">${['🥈','🥇','🥉'][k]}</div><b>${esc(p.name)}</b><strong>${p.score}</strong></div>` : '<div></div>').join('');
  const mine = r.find(p => p.id === (d.my_id || me.id));
  if (mine) {
    $('myPlace').textContent = '#' + mine.place;
    $('myStats').innerHTML = `
      <div><b>${mine.score}</b><span>ОЧКИ</span></div><div><b>${mine.correct}/${mine.correct + mine.wrong}</b><span>ВЕРНО</span></div><div><b>${mine.accuracy}%</b><span>ТОЧНОСТЬ</span></div>
      <div><b>🔥${mine.best_streak}</b><span>ЛУЧШАЯ СЕРИЯ</span></div><div><b>⚔${mine.hits_given}</b><span>УДАРОВ</span></div><div><b>🛡${mine.blocked}</b><span>ОТБИТО</span></div>`;
  }
  const hb = d.hit_by || [];
  $('finalHits').innerHTML = hb.length
    ? `<h2 style="font-size:16px">💢 Тебя били</h2>` + Object.entries(hb.reduce((a, h) => (a[h.by] = (a[h.by] || 0) + h.dmg, a), {}))
        .map(([n, dmg]) => `<div class="feed"><div class="it hit"><b>${esc(n)}</b> — отнял ${dmg} очков</div></div>`).join('')
    : `<h2 style="font-size:16px">😎 Тебя никто не ударил</h2>`;
  $('finalBoard').innerHTML = r.map(p => `<div class="row ${p.id === mine?.id ? 'me' : ''}"><span class="pl">${p.place}</span><span class="nm">${esc(p.name)}</span><span class="muted small">${p.correct} ✓</span><span class="sc">${p.score}</span></div>`).join('');
  show('sFinal');
});

socket.on('kicked', () => { store.clear(); alert('Организатор исключил тебя из игры.'); location.href = '/'; });
socket.on('room_closed', () => { store.clear(); alert('Комната закрыта.'); location.href = '/'; });
function leave(){ store.clear(); location.href = '/'; }
