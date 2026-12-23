// Кино-Крокодил — экран игрока
const socket = io('/croc', { transports: ['websocket', 'polling'] });
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } },
  set(k,v){ try { localStorage.setItem(k,v); } catch(e){} },
  clear(){ try { ['croc_token','croc_pin'].forEach(k=>localStorage.removeItem(k)); } catch(e){} }
};
let me = {}, board = [], roundNo = 0, timerRAF = null, endAt = 0, total = 60, lastRound = null;

function show(id){ ['sJoin','sLobby','sGame','sFinal'].forEach(s => $(s).classList.toggle('hidden', s !== id)); }
function box(id){ ['explainBox','guessBox','revealBox'].forEach(b => $(b).classList.toggle('hidden', b !== id)); }

const urlPin = new URLSearchParams(location.search).get('pin');
if (store.get('croc_name')) $('name').value = store.get('croc_name');
$('joinForm').addEventListener('submit', e => {
  e.preventDefault(); $('joinErr').textContent = '';
  const pin = $('pin').value.trim();
  socket.emit('join', { name: $('name').value.trim(), pin, token: store.get('croc_pin') === pin ? store.get('croc_token') : null });
});
socket.on('connect', () => {
  const t = store.get('croc_token'), p = store.get('croc_pin');
  if (t && p && (!urlPin || urlPin === p)) socket.emit('join', { token: t, pin: p });
});
socket.on('join_error', d => {
  $('joinErr').textContent = d.text;
  if ($('sJoin').classList.contains('hidden')) { store.clear(); show('sJoin'); }
});
socket.on('joined', d => {
  me = d; store.set('croc_token', d.token); store.set('croc_pin', d.pin); store.set('croc_name', d.name);
  show(d.status === 'lobby' ? 'sLobby' : 'sGame');
});
socket.on('start', () => show('sGame'));

socket.on('board', d => {
  board = d.players;
  $('lobbyCount').textContent = board.length;
  $('lobbyList').innerHTML = board.map(p => `<span class="chip">${p.id === me.id ? '⭐ ' : ''}${esc(p.name)}</span>`).join('');
  const mine = board.find(p => p.id === me.id);
  if (mine) { $('score').textContent = mine.score; $('place').textContent = `#${mine.place} из ${board.length}`; }
  $('board').innerHTML = board.slice(0, 15).map(p =>
    `<div class="row ${p.id === me.id ? 'me' : ''} ${p.online ? '' : 'off'}"><span class="pl">${p.place}</span><span class="nm">${esc(p.name)}${p.explainer ? ' 🎤' : ''}${p.guessed ? ' ✅' : ''}</span><span class="sc">${p.score}</span></div>`).join('');
});

function startTimer(left, t){
  total = t; endAt = performance.now() + left * 1000;
  cancelAnimationFrame(timerRAF);
  const tick = () => {
    const rem = Math.max(0, endAt - performance.now()) / 1000;
    $('timer').style.transform = `scaleX(${rem / total})`;
    $('timer').classList.toggle('warn', rem < 10);
    if (rem > 0) timerRAF = requestAnimationFrame(tick);
  };
  tick();
}

socket.on('round', r => {
  show('sGame');
  $('roundNo').textContent = `Раунд ${r.no}/${r.rounds}`;
  const isNew = !lastRound || lastRound.no !== r.no;
  lastRound = r;
  if (r.phase === 'reveal') {
    cancelAnimationFrame(timerRAF); $('timer').style.transform = 'scaleX(0)';
    box('revealBox');
    $('answer').textContent = r.answer;
    $('winners').innerHTML = r.winners.length ? r.winners.map((w, i) => `<span class="chip ok">${['🥇','🥈','🥉'][i]} ${esc(w)}</span>`).join('') : '<span class="chip">Никто не угадал</span>';
    return;
  }
  startTimer(r.left, r.time);
  if (r.word) {                                   // я объясняю
    box('explainBox');
    $('exWord').textContent = r.word; $('exCat').textContent = r.cat.toUpperCase();
    $('skips').textContent = r.skips; $('skipBtn').disabled = r.skips <= 0 || r.winners.length > 0;
    if (isNew) { $('pings').innerHTML = '<p class="muted small">Здесь появятся их версии — подсказывай, тепло или холодно.</p>'; if (navigator.vibrate) navigator.vibrate([100, 50, 100]); }
  } else {
    box('guessBox');
    $('who').textContent = r.explainer_id === me.id ? 'Ты' : r.explainer;
    $('cat').textContent = { 'Фильм': '🎥 Фильм', 'Сериал': '📺 Сериал', 'Мультфильм': '🧸 Мультфильм' }[r.cat] || r.cat;
    $('mask').textContent = r.hint ? '💡 ' + r.hint : ''; $('mask').classList.toggle('hidden', !r.hint);
    if (isNew) { $('myTries').innerHTML = ''; $('guessMsg').textContent = ''; $('guessMsg').className = 'gmsg'; $('guess').value = ''; }
    const done = r.you_guessed;
    $('guessForm').classList.toggle('hidden', done);
    if (done && !$('guessMsg').classList.contains('ok')) { $('guessMsg').className = 'gmsg ok big'; $('guessMsg').textContent = '✅ Ты угадал! Ждём остальных'; }
    if (isNew && !done) setTimeout(() => $('guess').focus(), 100);
  }
});

$('guessForm').addEventListener('submit', e => {
  e.preventDefault();
  const t = $('guess').value.trim();
  if (!t) return;
  socket.emit('guess', { text: t });
  $('guess').value = '';
  $('guess').focus();
});
socket.on('guess_result', d => {
  if (d.ok) {
    $('guessMsg').className = 'gmsg ok big';
    $('guessMsg').textContent = `✅ Верно! «${d.answer}» · ${d.place}-й · +${d.points}`;
    $('guessForm').classList.add('hidden');
    const f = $('flash'); f.className = 'flash blue'; void f.offsetWidth; f.classList.add('go');
    if (navigator.vibrate) navigator.vibrate(60);
  } else {
    $('guessMsg').className = 'gmsg bad'; $('guessMsg').textContent = '✗ Не то';
    $('myTries').insertAdjacentHTML('afterbegin', `<span class="chip">${esc(d.text)}</span>`);
  }
});

$('skipBtn').onclick = () => socket.emit('skip_word');
socket.on('explainer_ping', d => {
  if ($('pings').querySelector('p')) $('pings').innerHTML = '';
  $('pings').insertAdjacentHTML('afterbegin', d.ok
    ? `<div class="it ok"><span>✅ ${esc(d.name)} угадал!</span></div>`
    : `<div class="it"><span>${esc(d.text)}</span><span class="muted small">${esc(d.name)}</span></div>`);
  while ($('pings').children.length > 12) $('pings').lastChild.remove();
});

socket.on('feed', d => {
  const el = document.createElement('div'); el.className = 'it ' + (d.kind || ''); el.textContent = d.text;
  $('feed').prepend(el); while ($('feed').children.length > 5) $('feed').lastChild.remove();
});
socket.on('notice', d => toast(d.text));
socket.on('toast', d => toast(d.text));
function toast(text){
  document.querySelectorAll('.toast').forEach(t => t.remove());
  const t = document.createElement('div'); t.className = 'toast'; t.textContent = text;
  document.body.appendChild(t); setTimeout(() => t.remove(), 2500);
}

socket.on('game_over', d => {
  cancelAnimationFrame(timerRAF);
  const r = d.results, top = [r[1], r[0], r[2]];
  $('podium').innerHTML = top.map((p, k) => p ? `<div class="pod p${[2,1,3][k]}"><div class="m">${['🥈','🥇','🥉'][k]}</div><b>${esc(p.name)}</b><strong>${p.score}</strong></div>` : '<div></div>').join('');
  const mine = r.find(p => p.id === me.id);
  $('myPlace').textContent = mine ? '#' + mine.place : '—';
  $('finalBoard').innerHTML = r.map(p => `<div class="row ${p.id === me.id ? 'me' : ''}"><span class="pl">${p.place}</span><span class="nm">${esc(p.name)}</span><span class="sc">${p.score}</span></div>`).join('');
  $('hist').innerHTML = d.history.map(h => `<div class="feed"><div class="it ${h.winners.length ? 'done' : 'hit'}"><b>${esc(h.word)}</b> <span class="muted small">· ${esc(h.cat)} · объяснял ${esc(h.explainer)} · ${h.winners.length ? 'угадали: ' + h.winners.map(esc).join(', ') : 'никто'}</span></div></div>`).join('');
  show('sFinal');
});
socket.on('kicked', () => { store.clear(); alert('Тебя исключили из игры.'); location.href = '/k'; });
socket.on('room_closed', () => { store.clear(); alert('Комната закрыта.'); location.href = '/k'; });
function leave(){ store.clear(); location.href = '/k'; }
