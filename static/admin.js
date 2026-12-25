const socket = io({ transports: ['websocket','polling'] });
let pin = store.get('kk_admin'), url = '', end = 0, no = '', phase = '', last = 0;
const art = new Art($('art')); muteButton($('mute'));
const stage = id => ['gLobby','gRound','gVote','gFinal'].forEach(s => hide(s, s !== id));
const vals = id => [...$(id).querySelectorAll('input:checked')].map(i => i.value);
socket.on('connect', () => pin && socket.emit('admin_hello', { pin }));
$('create').onclick = () => { const o = {}; vals('opts').forEach(k => o[k] = true); socket.emit('admin_create', { rounds: $('rounds').value, time: $('time').value, teams: $('teams').value, cats: vals('cats'), modes: vals('modes'), ...o }); };
const send = (id, ev, ask) => $(id).onclick = () => { if (!ask || confirm(ask)) socket.emit(ev, { pin }); };
send('start','admin_start'); send('skip','admin_skip'); send('again','admin_again');
send('finish','admin_finish','Завершить игру и перейти к итогам?'); send('close','admin_close','Закрыть комнату для всех?');
$('copy').onclick = async () => { try { await navigator.clipboard.writeText(url); toast('Ссылка скопирована'); } catch(e) { prompt('Ссылка:', url); } };

function status(s){ hide('start', s !== 'lobby'); hide('skip', s !== 'playing'); hide('finish', s !== 'playing' && s !== 'voting'); hide('again', s !== 'finished'); hide('qr', s === 'playing'); }
socket.on('room', r => {
  if (pin !== r.pin || r.status === 'lobby') $('feed').innerHTML = '';
  pin = r.pin; url = r.url; store.set('kk_admin', pin); hide('setup', true); hide('main', false);
  $('pin').textContent = pin; $('url').textContent = url.replace(/^https?:\/\/|\/\?.*$/g, ''); $('qr').src = r.qr; status(r.status);
  if (r.status === 'lobby') { stage('gLobby'); hide('galBox', true); hide('histBox', true); no = ''; }
});
socket.on('no_room', () => { pin = null; store.del('kk_admin'); hide('setup', false); hide('main', true); });
socket.on('board', d => {
  status(d.status);
  const t = p => p.team != null ? TEAM[p.team] + ' ' : '';
  $('names').innerHTML = d.players.map(p => `<span class="chip">${t(p)}${esc(p.name)}${p.cap ? ' 👑' : ''}</span>`).join('');
  $('lobTeams').innerHTML = d.teams.map(x => `<div>${x.icon} ${esc(x.name)}<br><span class="muted small">${x.count} чел.</span></div>`).join('');
  $('teamsNow').innerHTML = teamsHtml(d.teams, d.players);
  [...$('teamsNow').children].forEach(el => { const i = +el.dataset.i; el.title = 'Нажми, чтобы переименовать'; el.style.cursor = 'pointer'; el.onclick = () => { const name = prompt('Новое название команды:', d.teams[i].name); if (name) socket.emit('admin_team', { pin, i, name }); }; });
  $('board').innerHTML = d.players.map(p => `<div class="row ${p.online ? '' : 'off'}"><span class="pl">${p.place}</span><span class="nm">${t(p)}${esc(p.name)}${p.ex ? ' 🎤' : ''}${p.ok ? ' ✅' : ''}</span><span class="sc">${p.score}</span><button class="kick" data-id="${p.id}" aria-label="Исключить ${esc(p.name)}">×</button></div>`).join('') || '<p class="muted">Ждём игроков…</p>';
  $('board').querySelectorAll('.kick').forEach(b => b.onclick = () => confirm(b.getAttribute('aria-label') + '?') && socket.emit('admin_kick', { pin, id: b.dataset.id }));
});
socket.on('round', r => {
  stage('gRound'); phase = r.phase; end = performance.now() + r.left * 1000;
  const k = r.no + r.explainer_id; if (k !== no) { no = k; art.set([]); $('eline').textContent = ''; $('chat').innerHTML = ''; }
  const over = r.phase === 'reveal' || r.phase === 'spyvote';
  $('rno').textContent = `Раунд ${r.no}/${r.rounds}`; $('cat').textContent = r.cat || (r.bets_on ? '🎰 Ставки' : 'Выбор слова');
  $('who').textContent = (r.team != null ? TEAM[r.team] + ' ' : '') + r.explainer; $('mode').innerHTML = modeHtml(r);
  hide('mask', r.phase !== 'play'); hide('lets', r.phase !== 'play'); hide('answer', !over);
  if (r.phase === 'play') { $('mask').innerHTML = maskHtml(r.mask); $('lets').textContent = lettersText(r.letters) + (r.spy ? ' · 🕵️ среди вас шпион' : ''); }
  $('answer').textContent = r.answer || ''; hide('art', r.mode.id !== 'draw' || r.phase === 'choose'); hide('eline', r.mode.id !== 'emoji');
  $('winners').innerHTML = winnersHtml(r.winners);
  $('spyres').innerHTML = r.phase === 'spyvote' ? '<div class="note c">🕵️ Кто был шпионом? Голосуйте на телефонах</div>' : spyHtml(r.spy_result);
});
setInterval(() => { const s = Math.max(0, Math.ceil((end - performance.now()) / 1000)); [$('big'), $('big2')].forEach(b => { b.textContent = s; b.classList.toggle('warn', s <= 10); }); if (phase === 'play' && s > 0 && s <= 10 && s !== last) { last = s; snd.tick(); } }, 200);
socket.on('ding', d => { snd.ding(); confetti(d.place === 1 ? 40 : 15); });
socket.on('chat', l => addChat($('chat'), l, 30));
socket.on('draw', l => l.forEach(s => art.add(s))); socket.on('draw_all', l => art.set(l)); socket.on('emoji', l => $('eline').textContent = l.join(' '));
socket.on('feed', d => { const e = document.createElement('div'); e.className = 'it ' + d.kind; e.textContent = d.text; $('feed').prepend(e); while ($('feed').children.length > 20) $('feed').lastChild.remove(); });
socket.on('final_vote', d => { phase = 'vote'; stage('gVote'); end = performance.now() + d.left * 1000; $('vc').innerHTML = d.cands.map(c => `<span class="chip">${esc(c.name)}</span>`).join(''); });
socket.on('game_over', d => {
  phase = 'over'; stage('gFinal'); $('fteams').innerHTML = teamsHtml(d.teams, d.players); $('podium').innerHTML = podiumHtml(d.players); $('titles').innerHTML = titlesHtml(d.titles);
  hide('histBox', false); $('hist').innerHTML = histHtml(d.history); snd.win(); confetti(160); scrollTo(0, 0);
});
socket.on('gallery', l => { hide('galBox', !l.length); $('gal').innerHTML = ''; l.forEach(g => { const b = document.createElement('div'), c = document.createElement('canvas'); c.className = 'art'; new Art(c).set(g.draw); b.append(c); b.insertAdjacentHTML('beforeend', `<b>${esc(g.word)}</b> <span class="muted small">${esc(g.by)}</span>`); $('gal').append(b); }); });
socket.on('notice', d => toast(d.text));
