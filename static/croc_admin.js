// Кино-Крокодил — панель организатора
const socket = io('/croc', { transports: ['websocket', 'polling'] });
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let pin = null, url = '', endAt = 0, curRound = 0;
try { pin = localStorage.getItem('croc_admin_pin'); } catch (e) {}

socket.on('connect', () => { if (pin) socket.emit('admin_hello', { pin }); });
$('create').onclick = () => socket.emit('admin_create', {
  rounds: +$('rounds').value, time: +$('rtime').value,
  cats: [...document.querySelectorAll('.catrow input:checked')].map(i => i.value) });
$('start').onclick = () => socket.emit('admin_start', { pin });
$('skip').onclick = () => socket.emit('admin_skip', { pin });
$('reveal').onclick = () => socket.emit('admin_reveal', { pin });
$('finish').onclick = () => { if (confirm('Завершить игру и показать итоги?')) socket.emit('admin_finish', { pin }); };
$('close').onclick = () => { if (confirm('Закрыть комнату?')) socket.emit('admin_close', { pin }); };
$('copy').onclick = async () => { try { await navigator.clipboard.writeText(url); toast('Ссылка скопирована'); } catch (e) { prompt('Ссылка:', url); } };

socket.on('room', r => {
  pin = r.pin; url = r.url; try { localStorage.setItem('croc_admin_pin', pin); } catch (e) {}
  $('createBox').classList.add('hidden'); $('roomBox').classList.remove('hidden');
  $('pin').textContent = r.pin; $('url').textContent = r.url.replace(/^https?:\/\//, '').replace(/\?pin=.*/, '');
  $('qr').src = r.qr; $('settings').textContent = `${r.rounds} раундов · ${r.time} с · ${r.cats.join(', ')}`;
  $('start').disabled = r.status !== 'lobby'; $('finish').disabled = r.status !== 'playing';
});
socket.on('no_room', () => {
  pin = null; try { localStorage.removeItem('croc_admin_pin'); } catch (e) {}
  $('createBox').classList.remove('hidden'); $('roomBox').classList.add('hidden');
});

socket.on('board', d => {
  $('kPlayers').textContent = d.players.length;
  $('start').disabled = d.status !== 'lobby'; $('finish').disabled = d.status !== 'playing';
  $('board').innerHTML = d.players.length ? d.players.map(p => `
    <div class="row ${p.online ? '' : 'off'}" style="grid-template-columns:34px 1fr 70px 28px">
      <span class="pl">${p.place <= 3 ? ['🥇','🥈','🥉'][p.place - 1] : p.place}</span>
      <span class="nm">${esc(p.name)}${p.explainer ? ' 🎤' : ''}${p.guessed ? ' ✅' : ''}</span>
      <span class="sc">${p.score}</span>
      <button class="kick" data-id="${p.id}" data-n="${esc(p.name)}">×</button></div>`).join('') : '<p class="muted">Ждём игроков…</p>';
  document.querySelectorAll('.kick').forEach(b => b.onclick = () => { if (confirm('Исключить ' + b.dataset.n + '?')) socket.emit('admin_kick', { pin, id: b.dataset.id }); });
});

socket.on('round', r => {
  if (r.no !== curRound) { curRound = r.no; $('wrongs').innerHTML = ''; $('secret').textContent = ''; }
  $('kRound').textContent = `${r.no}/${r.rounds}`;
  $('kCat').textContent = r.cat; $('kGuessed').textContent = r.winners.length;
  $('explainer').textContent = r.explainer;
  $('mask').textContent = r.hint && r.phase === 'play' ? '💡 ' + r.hint : '';
  $('winners').innerHTML = r.winners.map((w, i) => `<span class="chip ok">${['🥇','🥈','🥉'][i]} ${esc(w)}</span>`).join('');
  if (r.phase === 'reveal') { $('secret').textContent = '«' + r.answer + '»'; endAt = 0; }
  else endAt = performance.now() + r.left * 1000;
});
socket.on('secret', d => { $('secret').textContent = d.word; setTimeout(() => { if ($('secret').textContent === d.word) $('secret').textContent = ''; }, 4000); });
socket.on('wrong', d => {
  $('wrongs').insertAdjacentHTML('afterbegin', `<span title="${esc(d.name)}">${esc(d.text)}</span>`);
  while ($('wrongs').children.length > 30) $('wrongs').lastChild.remove();
});
setInterval(() => {
  if (!endAt) { $('bigtimer').textContent = '--'; $('bigtimer').classList.remove('warn'); return; }
  const s = Math.max(0, Math.ceil((endAt - performance.now()) / 1000));
  $('bigtimer').textContent = s; $('bigtimer').classList.toggle('warn', s <= 10);
}, 200);

socket.on('feed', d => {
  const el = document.createElement('div'); el.className = 'it ' + (d.kind || ''); el.textContent = d.text;
  $('feed').prepend(el); while ($('feed').children.length > 25) $('feed').lastChild.remove();
});
socket.on('game_over', d => {
  endAt = 0; $('explainer').textContent = 'Игра окончена 🏁';
  $('histBox').classList.remove('hidden');
  $('hist').innerHTML = d.history.map(h => `<div class="feed"><div class="it ${h.winners.length ? 'done' : 'hit'}"><b>${h.no}. ${esc(h.word)}</b> <span class="muted small">· ${esc(h.cat)} · ${esc(h.explainer)} · ${h.winners.length ? h.winners.map(esc).join(', ') : 'никто'}</span></div></div>`).join('');
  $('finish').disabled = true;
});
socket.on('notice', d => toast(d.text));
socket.on('toast', d => toast(d.text));
function toast(text){ const t = document.createElement('div'); t.className = 'toast'; t.textContent = text; document.body.appendChild(t); setTimeout(() => t.remove(), 2500); }
