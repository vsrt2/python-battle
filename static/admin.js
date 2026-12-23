// Python Battle 2 — панель организатора
const socket = io({ transports: ['websocket', 'polling'] });
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let pin = null, url = '';
try { pin = localStorage.getItem('pb2_admin_pin'); } catch (e) {}
const STATUS = { lobby: 'ОЖИДАНИЕ', playing: 'ИДЁТ ИГРА', finished: 'ЗАВЕРШЕНА' };

socket.on('connect', () => { if (pin) socket.emit('admin_hello', { pin }); });

$('create').onclick = () => socket.emit('admin_create', { count: +$('count').value, time: +$('qtime').value });
$('start').onclick = () => socket.emit('admin_start', { pin });
$('finish').onclick = () => { if (confirm('Завершить игру для всех и показать итоги?')) socket.emit('admin_finish', { pin }); };
$('close').onclick = () => { if (confirm('Закрыть комнату? Все игроки будут отключены.')) socket.emit('admin_close', { pin }); };
$('copy').onclick = async () => { try { await navigator.clipboard.writeText(url); toast('Ссылка скопирована'); } catch (e) { prompt('Ссылка:', url); } };

socket.on('room', r => {
  pin = r.pin; url = r.url;
  try { localStorage.setItem('pb2_admin_pin', pin); } catch (e) {}
  $('createBox').classList.add('hidden'); $('roomBox').classList.remove('hidden');
  $('pin').textContent = r.pin; $('url').textContent = r.url.replace(/^https?:\/\//, '').replace(/\/\?pin=.*/, '');
  $('qr').src = r.qr;
  $('settings').textContent = `${r.count} вопросов · ${r.time} с на вопрос`;
  setStatus(r.status);
});
function setStatus(s){
  $('kStatus').textContent = STATUS[s] || '—';
  $('start').disabled = s !== 'lobby';
  $('finish').disabled = s !== 'playing';
  $('csv').classList.toggle('hidden', s === 'lobby');
  $('csv').href = '/export/' + pin;
}

socket.on('no_room', () => {
  pin = null; try { localStorage.removeItem('pb2_admin_pin'); } catch (e) {}
  $('createBox').classList.remove('hidden'); $('roomBox').classList.add('hidden');
  $('board').innerHTML = '<p class="muted">Игроки появятся здесь.</p>'; $('feed').innerHTML = '';
  $('resBox').classList.add('hidden'); setStatus(null);
  ['kPlayers','kOnline','kDone'].forEach(k => $(k).textContent = 0);
});

socket.on('board', d => {
  const ps = d.players;
  setStatus(d.status);
  $('kPlayers').textContent = ps.length;
  $('kOnline').textContent = ps.filter(p => p.online).length;
  $('kDone').textContent = ps.filter(p => p.done).length;
  $('board').innerHTML = ps.length ? ps.map(p => `
    <div class="row ${p.online ? '' : 'off'}">
      <span class="pl">${p.place <= 3 ? ['🥇','🥈','🥉'][p.place - 1] : p.place}</span>
      <span class="nm">${esc(p.name)} ${p.shield ? '🛡' : ''}${p.immune ? '💥' : ''}${p.streak >= 3 ? ' 🔥' + p.streak : ''}</span>
      <span><div class="prog"><i class="${p.done ? 'fin' : ''}" style="width:${p.total ? p.progress / p.total * 100 : 0}%"></i></div><span class="muted small">${p.done ? 'финиш 🏁' : p.progress + '/' + p.total}</span></span>
      <span class="sc">${p.score}</span>
      <button class="kick" data-id="${p.id}" data-n="${esc(p.name)}" title="Исключить">×</button>
    </div>`).join('') : '<p class="muted">Ждём игроков…</p>';
  document.querySelectorAll('.kick').forEach(b => b.onclick = () => {
    if (confirm('Исключить ' + b.dataset.n + '?')) socket.emit('admin_kick', { pin, id: b.dataset.id });
  });
});

socket.on('feed', d => {
  if ($('feed').querySelector('p.muted')) $('feed').innerHTML = '';
  const el = document.createElement('div');
  el.className = 'it ' + d.kind; el.textContent = d.text;
  $('feed').prepend(el);
  while ($('feed').children.length > 25) $('feed').lastChild.remove();
});

socket.on('game_over', d => {
  setStatus('finished');
  $('resBox').classList.remove('hidden');
  $('res').innerHTML = `<tr><th>#</th><th>ИМЯ</th><th>ОЧКИ</th><th>ВЕРНО</th><th>ТОЧНОСТЬ</th><th>СЕРИЯ</th><th>УДАРИЛ</th><th>ПОЛУЧИЛ</th><th>ОТБИЛ</th></tr>` +
    d.results.map(r => `<tr><td>${r.place}</td><td><b>${esc(r.name)}</b></td><td><b>${r.score}</b></td><td>${r.correct}/${r.correct + r.wrong}</td><td>${r.accuracy}%</td><td>${r.best_streak}</td><td>${r.hits_given}</td><td>${r.hits_taken}</td><td>${r.blocked}</td></tr>`).join('');
});

socket.on('toast', d => toast(d.text));
function toast(text){
  const t = document.createElement('div'); t.className = 'toast'; t.textContent = text;
  document.body.appendChild(t); setTimeout(() => t.remove(), 2400);
}
