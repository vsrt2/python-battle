// Общее для игрока и организатора: рисунок, звуки, салют, маска слова
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } },
  set(k,v){ try { localStorage.setItem(k,v); } catch(e){} },
  del(...ks){ try { ks.forEach(k => localStorage.removeItem(k)); } catch(e){} }
};
const hide = (id, h) => $(id).classList.toggle('hidden', !!h);
const COLORS = ['#141414','#e23b4e','#2f6fe0','#1ea672','#ffb300','#8b4513','#f48fb1','#ffffff'];
const TEAM = ['🔴','🔵','🟢','🟡'];

class Art {
  constructor(cv){ this.cv = cv; this.list = []; cv.width = 800; cv.height = 600; this.g = cv.getContext('2d'); }
  add(s){ this.list.push(s); this.paint(s); }
  paint(s){
    const g = this.g, p = s.p, k = .8;
    g.strokeStyle = g.fillStyle = COLORS[s.c]; g.lineWidth = s.c === 7 ? 44 : [0,6,12,22][s.w]; g.lineCap = g.lineJoin = 'round';
    g.beginPath(); g.moveTo(p[0]*k, p[1]*.6);
    if (p.length === 2) g.lineTo(p[0]*k + .1, p[1]*.6);
    for (let i = 2; i < p.length; i += 2) g.lineTo(p[i]*k, p[i+1]*.6);
    g.stroke();
  }
  set(list){ this.g.clearRect(0,0,800,600); this.list = []; list.forEach(s => this.add(s)); }
}

// Звуки синтезируются, файлов нет. Браузер разрешает их после первого касания.
let AC = null, muted = store.get('kk_mute') === '1';
addEventListener('pointerdown', () => { try { AC = AC || new (window.AudioContext || webkitAudioContext)(); AC.resume(); } catch(e){} });
function tone(f, at, len, vol = .15, type = 'triangle'){
  if (!AC || muted || AC.state !== 'running') return;
  const o = AC.createOscillator(), g = AC.createGain(), t = AC.currentTime + at;
  o.type = type; o.frequency.value = f; g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.001, t + len);
  o.connect(g).connect(AC.destination); o.start(t); o.stop(t + len);
}
const snd = {
  ding(){ tone(880,0,.2); tone(1320,.1,.35); }, tick(){ tone(700,0,.05,.05,'square'); },
  start(){ tone(440,0,.12); tone(660,.12,.2); }, win(){ if (window.NY) return NY.jingle(); [523,659,784,1047,784,1047].forEach((f,i) => tone(f,i*.14,.35,.18)); }
};
function muteButton(b){
  const draw = () => { b.textContent = muted ? '🔇' : '🔊'; b.setAttribute('aria-label', muted ? 'Включить звук' : 'Выключить звук'); };
  b.onclick = () => { muted = !muted; store.set('kk_mute', muted ? '1' : '0'); draw(); }; draw();
}
function confetti(n = 90){
  for (let i = 0; i < n; i++){
    const d = document.createElement('div'); d.className = 'conf'; if (window.NY && i % 3 === 0) { d.classList.add('flake'); d.textContent = '❄'; }
    d.style.cssText = `left:${Math.random()*100}vw;background:${['#ffcb3d','#ff4d6d','#3d8bff','#22d39a','#ff7a59'][i%5]};animation-duration:${2+Math.random()*2.5}s;animation-delay:${Math.random()*1.2}s`;
    document.body.appendChild(d); setTimeout(() => d.remove(), 6500);
  }
}
function maskHtml(m){ return m.map(w => `<span class="w">${w.map(c => /^[^\p{L}\p{N}]$/u.test(c) ? `<i class="p">${esc(c)}</i>` : `<i>${esc(c)}</i>`).join('')}</span>`).join(''); }
function lettersText(a){
  const n = a.reduce((x,y) => x+y, 0), t = n%10, h = n%100;
  const w = t === 1 && h !== 11 ? 'буква' : t > 1 && t < 5 && (h < 12 || h > 14) ? 'буквы' : 'букв';
  return a.length > 1 ? `${a.join(' + ')} = ${n} ${w}` : `${n} ${w}`;
}
function modeHtml(r){
  return `<div class="modebar"><span class="ic">${r.mode.icon}</span><div><b>${r.mode.name}${r.double ? '<span class="x2">×2</span>' : ''}</b><span class="muted">${r.mode.rule}</span></div></div>` +
    (r.role ? `<div class="role">Образ: ${esc(r.role)}</div>` : '');
}
function spyHtml(s){ return s ? `<div class="note">🕵️ Шпион: ${esc(s.name)}. ${s.caught ? 'Попался!' : 'Не раскрыт!'}</div>` : ''; }
function winnersHtml(ws){ return ws.map((w,i) => `<span class="chip">${['🥇','🥈','🥉'][i]} ${esc(w)}</span>`).join(''); }
function titlesHtml(ts){ return ts.map(t => `<div><span class="ic">${t.icon}</span><small>${t.title}</small><b>${esc(t.name)}</b><small>${esc(t.text)}</small></div>`).join(''); }
// Счёт команд: лидер сверху, у остальных отставание; players добавляет состав, mine отмечает свою
function teamsHtml(ts, players, mine){
  const a = [...ts].sort((x, y) => y.score - x.score); if (!a.length) return '';
  const top = a[0].score, tie = a.filter(t => t.score === top).length > 1;
  return a.map(t => {
    const lead = t.score === top, note = lead ? (tie ? 'Ничья' : '🏆 Впереди') : `−${top - t.score} до лидера`;
    const who = players ? `<small class="who2">${players.filter(p => p.team === t.i).map(p => esc(p.name) + (p.ex ? ' 🎤' : '')).join(', ')}</small>` : '';
    return `<div data-i="${t.i}" class="${lead && !tie ? 'lead' : ''}">${t.icon} ${esc(t.name)}${t.i === mine ? ' <span class="x2">твоя</span>' : ''}<b>${t.score}</b><small>${note}</small>${who}</div>`;
  }).join('');
}
function podiumHtml(r){ return [1,0,2].map(i => r[i] ? `<div class="pod p${i+1}"><div class="m">${['🥇','🥈','🥉'][i]}</div><b>${esc(r[i].name)}</b><strong>${r[i].score}</strong></div>` : '<div></div>').join(''); }
function histHtml(h){ return h.map(x => `<div class="note">${x.icon} ${esc(x.word)} <span class="muted small">вёл ${esc(x.explainer)} · ${x.winners.length ? 'угадали: ' + x.winners.map(esc).join(', ') : 'никто не угадал'}</span></div>`).join(''); }
function addChat(el, list, max){
  list.forEach(c => { const s = document.createElement('span'); s.innerHTML = `${esc(c.text)} <small>${esc(c.name)}</small>`; el.prepend(s); });
  while (el.children.length > max) el.lastChild.remove();
}
function toast(text){
  document.querySelectorAll('.toast').forEach(t => t.remove());
  const t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role','status'); t.textContent = text;
  document.body.appendChild(t); setTimeout(() => t.remove(), 2600);
}
