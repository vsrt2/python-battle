const socket = io({ transports: ['websocket','polling'] });
let me = {}, R = null, key = '', amount = 50, bd = [], raf = 0, lastTick = 0;
const art = new Art($('art'));
muteButton($('mute'));
const show = id => ['sJoin','sLobby','sGame','sVote','sFinal'].forEach(s => hide(s, s !== id));

// ---------- вход ----------
const urlPin = $('pin').value;
$('name').value = store.get('kk_name') || '';
$('joinForm').onsubmit = e => {
  e.preventDefault(); $('joinErr').textContent = '';
  const pin = $('pin').value.trim();
  socket.emit('join', { name: $('name').value, pin, token: store.get('kk_pin') === pin ? store.get('kk_token') : null });
};
socket.on('connect', () => {
  const token = store.get('kk_token'), pin = store.get('kk_pin');
  if (token && pin && (!urlPin || urlPin === pin)) socket.emit('join', { token, pin, name: store.get('kk_name') });
});
socket.on('join_error', d => { store.del('kk_token','kk_pin'); show('sJoin'); $('joinErr').textContent = d.text; });
socket.on('joined', d => { me = d; store.set('kk_token', d.token); store.set('kk_pin', d.pin); store.set('kk_name', d.name); if (d.status === 'lobby') show('sLobby'); });
$('nameForm').onsubmit = e => { e.preventDefault(); socket.emit('team_name', { name: $('tname').value }); $('tname').value = ''; $('tname').blur(); };
socket.on('lobby', () => { R = null; key = ''; show('sLobby'); });

// ---------- рейтинг ----------
const row = p => `<div class="row ${p.id === me.id ? 'me' : ''} ${p.online ? '' : 'off'}"><span class="pl">${p.place}</span><span class="nm">${p.team != null ? TEAM[p.team] + ' ' : ''}${esc(p.name)}${p.ex ? ' 🎤' : ''}${p.ok ? ' ✅' : ''}</span><span class="sc">${p.score}</span></div>`;
socket.on('board', d => {
  bd = d.players; const mine = bd.find(p => p.id === me.id);
  $('cnt').textContent = bd.length;
  $('names').innerHTML = bd.map(p => `<span class="chip">${p.team != null ? TEAM[p.team] + ' ' : ''}${esc(p.name)}${p.cap ? ' 👑' : ''}</span>`).join('');
  hide('teamCard', !d.teams.length);
  $('teamPick').innerHTML = d.teams.map(t => `<button class="${mine && mine.team === t.i ? 'on' : ''}" data-i="${t.i}">${t.icon} ${esc(t.name)}<br><span class="muted small">${t.count} чел.</span></button>`).join('');
  $('teamPick').querySelectorAll('button').forEach(b => b.onclick = () => socket.emit('team', { i: +b.dataset.i }));
  if (mine && d.teams.length) {
    const cap = bd.find(p => p.cap && p.team === mine.team);
    hide('nameForm', !mine.cap);
    $('capMsg').textContent = mine.cap ? '👑 Ты капитан. Посоветуйся с командой и придумай название' : cap ? `Название придумывает капитан: 👑 ${cap.name}` : '';
  }
  $('teamsNow').innerHTML = teamsHtml(d.teams, null, mine && mine.team);
  if (mine) { $('score').textContent = mine.score; $('place').textContent = `#${mine.place} из ${bd.length}`; }
  $('board').innerHTML = bd.slice(0, 15).map(row).join('');
});

// ---------- таймер ----------
function timer(id, left, dur, tick){
  cancelAnimationFrame(raf); const end = performance.now() + left * 1000; lastTick = 0;
  (function f(){
    const s = Math.max(0, end - performance.now()) / 1000;
    $(id).style.transform = `scaleX(${Math.min(1, s / dur)})`; $(id).classList.toggle('warn', s < 10);
    const c = Math.ceil(s); if (tick && s > 0 && c <= 5 && c !== lastTick) { lastTick = c; snd.tick(); }
    if (s > 0) raf = requestAnimationFrame(f);
  })();
}

// ---------- раунд ----------
socket.on('round', r => {
  const k = r.no + r.phase + r.explainer_id, isNew = k !== key, newRound = !R || R.no !== r.no || R.explainer_id !== r.explainer_id;
  key = k; R = r; show('sGame');
  const ex = r.you === 'explainer', spy = r.you === 'spy', play = r.phase === 'play', over = r.phase === 'reveal' || r.phase === 'spyvote';
  $('score').textContent = r.score; $('rno').textContent = `Раунд ${r.no}/${r.rounds}`;
  timer('timer', r.left, r.dur, play);
  if (newRound) { art.set([]); $('eline').textContent = ''; $('chat').innerHTML = ''; }
  if (isNew) { $('gmsg').textContent = ''; $('gmsg').className = 'gmsg'; $('guess').value = ''; $('betMsg').textContent = ''; scrollTo(0, 0); if (play) snd.start(); }
  $('mode').innerHTML = (ex ? '<div class="muted small">ТЫ ВЕДЁШЬ РАУНД</div>' : `<div class="muted small">ВЕДЁТ ${esc(r.explainer).toUpperCase()}</div>`) + modeHtml(r);

  hide('bChoose', !(r.phase === 'choose' && ex));
  if (r.options) {
    $('chTitle').textContent = r.pick == null ? 'ВЫБЕРИ, ЧТО БУДЕШЬ ПОКАЗЫВАТЬ' : 'ГОТОВЬСЯ, СЕЙЧАС НАЧНЁМ';
    $('opts').innerHTML = r.options.map((o, i) => `<button class="opt ${r.pick === i ? 'on' : ''}" ${r.pick != null ? 'disabled' : ''}>${esc(o.t)}<small>${o.cat}</small></button>`).join('');
    [...$('opts').children].forEach((b, i) => b.onclick = () => socket.emit('choose', { i }));
  }
  hide('bBet', !(r.phase === 'choose' && !ex && r.bets_on));
  if (r.phase === 'choose' && !ex) renderBet(r.bet);

  hide('bWord', !(play && r.word)); $('bWord').classList.toggle('spy', spy);
  if (r.word) { $('word').textContent = r.word; $('wTitle').textContent = spy ? '🕵️ ТЫ ШПИОН! СБИВАЙ ВСЕХ ЛОЖНЫМИ ВЕРСИЯМИ' : 'ПОКАЖИ ГРУППЕ · ' + r.cat.toUpperCase(); }
  hide('bMask', !(play && !r.word));
  if (play) { $('mTitle').textContent = r.cat.toUpperCase() + (r.spy ? ' · 🕵️ СРЕДИ ВАС ШПИОН' : ''); $('mask').innerHTML = maskHtml(r.mask); $('lets').textContent = lettersText(r.letters); }
  hide('bArt', r.mode.id !== 'draw' || r.phase === 'choose'); hide('tools', !(ex && play));
  hide('bEmoji', r.mode.id !== 'emoji' || r.phase === 'choose'); hide('ekeys', !(ex && play));
  hide('bGuess', !play || ex); hide('guessForm', r.guessed);
  $('guess').placeholder = spy ? 'Ложная версия…' : 'Название…';
  if (r.guessed && !$('gmsg').textContent) { $('gmsg').className = 'gmsg ok'; $('gmsg').textContent = 'Ты угадал! Ждём остальных'; }

  hide('bAnswer', !over);
  if (over) { $('answer').textContent = r.answer; $('winners').innerHTML = winnersHtml(r.winners) || '<span class="chip">Никто не угадал</span>'; $('notes').innerHTML = spyHtml(r.spy_result) + r.notes.map(n => `<div class="note">${esc(n)}</div>`).join(''); }
  hide('bSpy', r.phase !== 'spyvote');
  if (r.phase === 'spyvote') {
    $('spyT').textContent = spy ? '🕵️ Группа ищет тебя. Делай невинное лицо' : '🕵️ Кто был шпионом?';
    people('cands', spy ? [] : r.cands, r.voted, 'spy_vote');
  }
  hide('bChat', r.phase === 'choose');
});
function people(id, list, voted, ev){
  $(id).innerHTML = list.map(c => `<button class="pick ${voted === c.id ? 'on' : ''}" data-id="${c.id}">${esc(c.name)}</button>`).join('');
  $(id).querySelectorAll('button').forEach(b => b.onclick = () => socket.emit(ev, { id: b.dataset.id }));
}
socket.on('voted', d => document.querySelectorAll('#cands .pick,#fcands .pick').forEach(b => b.classList.toggle('on', b.dataset.id === d.id)));

// ---------- ставки ----------
function renderBet(bet){
  if (bet) amount = bet.amount;
  if (amount > R.score) amount = 50;
  $('amounts').innerHTML = [50,100,200].map(a => `<button class="pick ${a === amount ? 'on' : ''}" data-a="${a}" ${a > R.score ? 'disabled' : ''}>${a}</button>`).join('');
  $('amounts').querySelectorAll('button').forEach(b => b.onclick = () => { amount = +b.dataset.a; if (R.bet) socket.emit('bet', { yes: R.bet.yes, amount }); else renderBet(); });
  document.querySelectorAll('[data-yes]').forEach(b => { b.disabled = R.score < 50; b.classList.toggle('on', !!bet && bet.yes === (b.dataset.yes === '1')); b.onclick = () => socket.emit('bet', { yes: b.dataset.yes === '1', amount }); });
  $('betMsg').textContent = bet ? `Ставка принята: ${bet.amount}` : R.score < 50 ? 'Не хватает очков' : '';
}
socket.on('bet_ok', b => { if (R) { R.bet = b; renderBet(b); } });

// ---------- ответы ----------
$('guessForm').onsubmit = e => { e.preventDefault(); const text = $('guess').value.trim(); if (text) socket.emit('guess', { text }); $('guess').value = ''; $('guess').focus(); };
socket.on('guess_result', d => {
  $('gmsg').className = 'gmsg' + (d.ok ? ' ok' : '');
  $('gmsg').textContent = d.ok ? `Верно! Ты ${d.place}-й: +${d.points}` : d.why;
  if (d.ok) { hide('guessForm', true); confetti(30); if (navigator.vibrate) navigator.vibrate(60); }
});
socket.on('ding', d => { snd.ding(); if (R && R.you === 'explainer') toast(`✅ ${d.name} понял тебя!`); });
socket.on('chat', l => addChat($('chat'), l, 24));

// ---------- рисование ----------
let color = 0, width = 2, cur = null, buf = [];
$('tools').innerHTML = COLORS.map((c, i) => i < 7 ? `<button data-c="${i}" style="background:${c}" aria-label="Цвет ${i + 1}"></button>` : '').join('') + '<button data-c="7" aria-label="Ластик">🧽</button><button id="wBtn" aria-label="Толщина">✏️</button><button id="clr" aria-label="Очистить">🗑</button>';
const pickC = c => { color = c; $('tools').querySelectorAll('[data-c]').forEach(b => b.classList.toggle('on', +b.dataset.c === c)); };
$('tools').querySelectorAll('[data-c]').forEach(b => b.onclick = () => pickC(+b.dataset.c)); pickC(0);
$('wBtn').onclick = () => { width = width % 3 + 1; $('wBtn').textContent = ['','✏️','🖊','🖌'][width]; }; $('wBtn').textContent = '🖊';
$('clr').onclick = () => { buf = []; socket.emit('draw_clear'); };
const pt = e => { const b = $('art').getBoundingClientRect(); return [Math.round((e.clientX - b.left) / b.width * 1000), Math.round((e.clientY - b.top) / b.height * 1000)]; };
const canDraw = () => R && R.you === 'explainer' && R.phase === 'play' && R.mode.id === 'draw';
$('art').onpointerdown = e => { if (!canDraw()) return; $('art').setPointerCapture(e.pointerId); cur = pt(e); buf = [...cur]; art.add({ c: color, w: width, p: cur }); };
$('art').onpointermove = e => { if (!cur) return; const p = pt(e); if (Math.hypot(p[0]-cur[0], p[1]-cur[1]) < 4) return; art.add({ c: color, w: width, p: [...cur, ...p] }); buf.push(...p); cur = p; if (buf.length > 200) sendBuf(); };
$('art').onpointerup = $('art').onpointercancel = () => { if (cur) { sendBuf(); cur = null; buf = []; } };
function sendBuf(){ if (!buf.length || (cur && buf.length === 2 && buf.sent)) return; socket.emit('draw', { c: color, w: width, p: buf }); buf = cur ? [...cur] : []; buf.sent = true; }
setInterval(() => { if (cur && buf.length > 2) sendBuf(); }, 250);
socket.on('draw', l => { if (!(R && R.you === 'explainer')) l.forEach(s => art.add(s)); });
socket.on('draw_all', l => art.set(l));

// ---------- эмодзи ----------
$('ekeys').innerHTML = '<button data-i="-1" aria-label="Стереть">⌫</button>' + EMOJI.map((e, i) => `<button data-i="${i}">${e}</button>`).join('');
$('ekeys').onclick = e => { const b = e.target.closest('button'); if (b) socket.emit('emoji', { i: +b.dataset.i }); };
socket.on('emoji', l => $('eline').textContent = l.join(' '));

// ---------- финал ----------
socket.on('final_vote', d => { show('sVote'); timer('timer2', d.left, d.dur); people('fcands', d.cands, d.voted, 'final_vote'); });
socket.on('game_over', d => {
  cancelAnimationFrame(raf); show('sFinal'); scrollTo(0, 0);
  const mine = d.players.find(p => p.id === me.id);
  $('fteams').innerHTML = teamsHtml(d.teams, d.players, mine && mine.team); $('podium').innerHTML = podiumHtml(d.players);
  $('myPlace').textContent = mine ? '#' + mine.place : '';
  $('titles').innerHTML = titlesHtml(d.titles); $('fboard').innerHTML = d.players.map(row).join(''); $('hist').innerHTML = histHtml(d.history);
  snd.win(); if (mine && (mine.place <= 3 || (d.teams[0] && mine.team === d.teams[0].i))) confetti();
});
socket.on('notice', d => toast(d.text));
const bye = t => { store.del('kk_token','kk_pin'); R = null; show('sJoin'); $('joinErr').textContent = t; };
socket.on('kicked', () => bye('Организатор исключил тебя из игры.'));
socket.on('closed', () => bye('Комната закрыта.'));
socket.on('disconnect', () => toast('Связь пропала, подключаемся…'));
