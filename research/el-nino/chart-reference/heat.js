// Act 2, "Why": one bar per dengue season (January to June reported cases), El Niño summers in the
// focus colour, every other season grey. The point is visible without reading an axis: the tall
// bars are orange. Everything else (temperature, rain, the index value) is in the hover card.
//
// mount(el) returns { destroy }. Bars are HTML so their tops can be rounded and their labels sit
// on them; the only numbers printed outside the card go through storyFact().
import './heat.css';
import './tip.css';
import { heat, SF } from '@shared/story-facts.js';
import { fmtInt } from '@shared/format.js';

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const k = (n) => `${Math.round(n / 1000)}k`;
const phaseOf = (oni) => (oni >= 0.5 ? 'nino' : oni <= -0.5 ? 'nina' : 'neutral');
const PHASE = { nino: 'El Niño summer', nina: 'La Niña summer', neutral: 'Neutral summer' };
const TICKS = [100000, 200000, 300000];

export function mount(el) {
  const rows = heat.seasons.rows.map(([season, rain, temp, cases, oni]) => ({ season, rain, temp, cases, oni, phase: phaseOf(oni) }));
  const max = 350000;
  const wettest = rows.reduce((m, r) => (r.rain > m.rain ? r : m));
  const labelled = new Set([...rows].sort((a, b) => b.cases - a.cases).slice(0, 4).map((r) => r.season));
  const short = (s) => `’${s.slice(-2)}`;
  const n = rows.length;

  el.innerHTML = `
  <figure class="en" role="group" aria-label="Dengue cases in Belo Horizonte by season, January to June, ${n} seasons. El Niño seasons are highlighted.">
    <div class="en-head">
      <p class="en-title">Dengue cases each season, January to June</p>
      <ul class="en-key" aria-hidden="true">
        <li><i class="is-nino"></i>El Niño summer</li>
        <li><i></i>Other summers</li>
      </ul>
    </div>
    <div class="en-chart">
      <div class="en-y" aria-hidden="true">${TICKS.map((t) => `<span style="bottom:${(t / max) * 100}%">${k(t)}</span>`).join('')}</div>
      <div class="en-plot" data-plot>
        ${TICKS.map((t) => `<i class="en-grid" style="bottom:${(t / max) * 100}%"></i>`).join('')}
        ${rows.map((r, i) => {
          const h = (r.cases / max) * 100;
          const lbl = labelled.has(r.season) ? `<span class="en-val">${k(r.cases)}</span>` : '';
          const note = r === wettest ? `<span class="en-note">wettest<br>summer</span>` : '';
          return `<button type="button" class="en-col${r.phase === 'nino' ? ' is-nino' : ''}" data-i="${i}" style="--h:${h.toFixed(2)}%"
            aria-label="${esc(r.season)}: ${fmtInt(r.cases)} cases, ${PHASE[r.phase]}">
            <span class="en-bar">${lbl}${note}</span>
          </button>`;
        }).join('')}
        <div class="st-tip" data-tip hidden></div>
      </div>
      <div class="en-x" aria-hidden="true">${rows.map((r, i) => `<span class="${i % 2 ? 'en-odd' : ''}">${short(r.season)}</span>`).join('')}</div>
    </div>
    <figcaption class="en-cap">Each bar is one season. El Niño: NOAA's Pacific index at +0.5 °C or more in November to January.</figcaption>
    <p class="source-note en-src">Source: InfoDengue reported cases, Belo Horizonte; <a href="https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt" target="_blank" rel="noopener">NOAA ONI</a>; Open-Meteo ERA5 (one cell over the city).</p>
  </figure>`;

  const plot = el.querySelector('[data-plot]');
  const tip = el.querySelector('[data-tip]');
  const cols = [...el.querySelectorAll('.en-col')];
  let cur = -1;

  function show(i) {
    const r = rows[i];
    cur = i;
    cols.forEach((c, j) => c.classList.toggle('is-on', j === i));
    tip.innerHTML = `
      <p class="st-tip__h"><span class="st-tip__k" style="background:${r.phase === 'nino' ? 'var(--focus)' : 'var(--g300)'}"></span>${esc(r.season)} · ${PHASE[r.phase]}</p>
      <p><span class="num">${fmtInt(r.cases)}</span> cases, Jan–Jun</p>
      <p class="muted">Summer <span class="num">${SF[`story.season.${r.season}.temp`]}</span> °C vs normal · <span class="num">${SF[`story.season.${r.season}.rain`]}</span> mm rain</p>`;
    tip.hidden = false;
    const c = cols[i].getBoundingClientRect(), p = plot.getBoundingClientRect();
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    const barTop = c.bottom - (r.cases / max) * p.height;
    let x = c.left - p.left + c.width / 2 - tw / 2;
    x = Math.max(0, Math.min(p.width - tw, x));
    let y = barTop - p.top - th - 10;
    if (y < 0) y = Math.min(p.height - th, barTop - p.top + 10);
    tip.style.left = `${x}px`; tip.style.top = `${y}px`;
  }
  function hide() { cur = -1; tip.hidden = true; cols.forEach((c) => c.classList.remove('is-on')); }

  const onOver = (e) => { const c = e.target.closest('.en-col'); if (c) show(Number(c.dataset.i)); };
  const onLeave = () => { if (!plot.contains(document.activeElement)) hide(); };
  const onFocus = (e) => { const c = e.target.closest('.en-col'); if (c) show(Number(c.dataset.i)); };
  const onKey = (e) => {
    if (e.key === 'Escape') { hide(); return; }
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    e.preventDefault();
    const j = Math.max(0, Math.min(n - 1, (cur < 0 ? 0 : cur) + (e.key === 'ArrowRight' ? 1 : -1)));
    cols[j].focus();
  };
  const onDoc = (e) => { if (cur >= 0 && !plot.contains(e.target)) hide(); };
  plot.addEventListener('pointerover', onOver);
  plot.addEventListener('pointerleave', onLeave);
  plot.addEventListener('focusin', onFocus);
  plot.addEventListener('focusout', (e) => { if (!plot.contains(e.relatedTarget)) hide(); });
  plot.addEventListener('keydown', onKey);
  document.addEventListener('pointerdown', onDoc);

  return { destroy() { document.removeEventListener('pointerdown', onDoc); el.innerHTML = ''; } };
}
