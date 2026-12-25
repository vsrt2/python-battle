// Новогодняя тема: гирлянда, ёлки, снег, крокодил и мелодия победы
(() => {
  const add = (html, first) => document.body.insertAdjacentHTML(first ? 'afterbegin' : 'beforeend', html);
  const C = ['#ff5a5f','#ffd257','#4fdc9c','#5ab8ff'];
  let bulbs = '', wire = 'M0 4';
  for (let x = 0, i = 0; x < 2400; x += 120) {
    wire += ` q60 28 120 0`;
    [[30,17],[60,20],[90,17]].forEach(([dx, y]) => { bulbs += `<g><rect x="${x+dx-3}" y="${y-3}" width="6" height="5" fill="#33536b"/><circle cx="${x+dx}" cy="${y+7}" r="6" fill="${C[i++ % 4]}"/></g>`; });
  }
  add(`<svg id="nyLights" aria-hidden="true"><path d="${wire}" fill="none" stroke="#33536b" stroke-width="2"/>${bulbs}</svg>`, true);

  const tree = (x, h, c) => { const y = 150, w = h * .36; let s = ''; for (let k = 0; k < 3; k++) { const t = y - h + k * h * .24, b = t + h * .46, r = w * (.55 + k * .23); s += `<path d="M${x} ${t}L${x+r} ${b}H${x-r}Z" fill="${c}"/><path d="M${x} ${t}l${r*.34} ${h*.155}q${-r*.17} ${h*.05} ${-r*.34} 0t${-r*.34} 0Z" fill="#dcecf7"/>`; } return s; };
  let t = ''; for (let i = 0; i < 26; i++) t += tree(i * 78 + 20, 66 + (i * 37 % 60), i % 2 ? '#0f3d3c' : '#0b3136');
  add(`<svg id="nyTrees" viewBox="0 0 2000 150" preserveAspectRatio="xMinYMax slice" aria-hidden="true">${t}<path d="M0 138q250-16 500 0t500 0 500 0 500 0V150H0Z" fill="#dcecf7"/></svg><canvas id="nySnow" aria-hidden="true"></canvas>`);

  const m = document.getElementById('mascot');
  if (m) m.innerHTML = `<svg viewBox="0 0 260 190" role="img" aria-label="Крокодил в новогоднем колпаке">
    <path d="M28 190q-6-58 34-76h64q34 16 30 76Z" fill="#2f9e5b"/><path d="M58 190q-4-44 18-62h32q22 18 18 62Z" fill="#a9dd8c"/>
    <path d="M44 96q-6-46 40-50 34-2 48 20l92 10q24 4 22 24-2 20-26 22l-120 4q-50 2-56-30Z" fill="#37b169"/>
    <path d="M100 108q70 10 140-6-4 18-26 20l-104 4q-14-2-10-18Z" fill="#268a4d"/>
    <path d="M122 110l7 11 7-10 7 11 7-11 7 10 7-11 7 10 7-12 7 10 7-12 7 9 6-11" fill="#fff"/>
    <circle cx="224" cy="84" r="4" fill="#1b6638"/><circle cx="100" cy="66" r="17" fill="#fff"/><circle cx="105" cy="67" r="8" fill="#132"/><circle cx="108" cy="64" r="2.6" fill="#fff"/>
    <circle cx="86" cy="94" r="8" fill="#ff8d8d" opacity=".6"/>
    <path d="M36 122q46 22 98 2l4 17q-54 22-106 0Z" fill="#d8303f"/><path d="M58 142l-6 40h22l4-36Z" fill="#b92234"/><path d="M53 172h22l-1 10H52Z" fill="#fff"/>
    <path d="M42 54Q44 8 88 8q-34-10-62 12-14 14-12 34Z" fill="#d8303f" transform="translate(6 0)"/><path d="M44 52Q50 12 92 10q18 12 26 32Z" fill="#d8303f"/>
    <path d="M36 58q40-24 88-18" fill="none" stroke="#fff" stroke-width="15" stroke-linecap="round"/><circle cx="20" cy="56" r="12" fill="#fff"/></svg>`;

  // снег за карточками: немного хлопьев, 30 кадров в секунду
  const cv = document.getElementById('nySnow'), g = cv.getContext('2d'), F = [];
  const size = () => { cv.width = innerWidth; cv.height = innerHeight; }; size(); addEventListener('resize', size);
  for (let i = 0; i < Math.min(90, innerWidth / 9); i++) F.push({ x: Math.random(), y: Math.random(), r: 1 + Math.random() * 2.6, p: Math.random() * 6 });
  const paint = s => { g.clearRect(0, 0, cv.width, cv.height); g.fillStyle = '#ffffffb8'; F.forEach(f => { g.beginPath(); g.arc(f.x * cv.width + Math.sin(s / 1400 + f.p) * 14, f.y * cv.height, f.r, 0, 7); g.fill(); }); };
  paint(0);
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) { let last = 0; (function step(s = 0) { requestAnimationFrame(step); if (s - last < 33) return; last = s; F.forEach(f => { f.y += f.r / 1700; if (f.y > 1.02) { f.y = -.02; f.x = Math.random(); } }); paint(s); })(); }

  // «Jingle Bells» (1857, общественное достояние)
  window.NY = { jingle() { let at = 0; [[659,1],[659,1],[659,2],[659,1],[659,1],[659,2],[659,1],[784,1],[523,1.5],[587,.5],[659,3]].forEach(([f, d]) => { tone(f, at, .3 * d, .17); at += .2 * d; }); } };
})();
