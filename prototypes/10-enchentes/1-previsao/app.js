/* Version 01. Reads the hourly rain forecast for the example point from Open-Meteo and draws it.
   The point is rounded to two decimals before it leaves the browser.

   Open-Meteo semantics (open-meteo.com/en/docs): `precipitation` at time T is the total (rain, showers, snow) of
   the hour that ENDS at T. So with t[i0] = the start of the current hour, the hour in progress is p[i0 + 1], the
   next 48 hours are p[i0 + 1 .. i0 + 48] and the 72 hours before are p[i0 - 71 .. i0]. Times in the response are
   wall-clock strings in the requested zone; they are read as strings, never through the viewer's own time zone. */
(function () {
  'use strict';
  var E = EN.E, $ = function (id) { return document.getElementById(id); };
  var lat = Math.round(E.center.lat * 100) / 100, lon = Math.round(E.center.lon * 100) / 100, TZ = 'America/Sao_Paulo';
  var url = 'https://api.open-meteo.com/v1/forecast?latitude=' + lat + '&longitude=' + lon +
    '&hourly=precipitation&past_days=3&forecast_days=3&timezone=' + encodeURIComponent(TZ);
  var REFS = [[20, 'aviso amarelo do INMET, a partir de 20 mm/h'], [30, 'laranja, 30 mm/h'], [60, 'vermelho, 60 mm/h']];
  var DAYS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];
  var N = 48, PAST = 72;

  $('where').textContent = 'Exemplo: ' + E.place.name + ', ' + E.place.city + ' · ' + EN.comma(lat, 2) + ', ' + EN.comma(lon, 2);
  $('callUrl').textContent = url; $('callUrl').href = url;

  function ok(v) { return typeof v === 'number' && isFinite(v); }
  function mm(v) { return EN.comma(v, v < 9.95 ? 1 : 0) + ' mm'; }
  function sum(a) { return a.reduce(function (s, v) { return s + v; }, 0); }
  // 'YYYY-MM-DDTHH:00' -> weekday and hour of that wall-clock time, independent of the viewer's zone.
  function wall(s) {
    return { dow: new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10))).getUTCDay(), h: +s.slice(11, 13) };
  }
  function km(la1, lo1, la2, lo2) {
    var r = Math.PI / 180, a = Math.pow(Math.sin((la2 - la1) * r / 2), 2) +
      Math.cos(la1 * r) * Math.cos(la2 * r) * Math.pow(Math.sin((lo2 - lo1) * r / 2), 2);
    return 12742 * Math.asin(Math.sqrt(a));
  }

  function draw(d) {
    var t = d.hourly.time, p = d.hourly.precipitation;
    // The current wall-clock time in the response's zone, from the offset the API itself returns.
    var local = new Date(Date.now() + d.utc_offset_seconds * 1000).toISOString();
    var i0 = t.indexOf(local.slice(0, 13) + ':00'); if (i0 < 0) throw new Error('current hour not in the response');
    var next = p.slice(i0 + 1, i0 + 1 + N), past = i0 + 1 >= PAST ? p.slice(i0 + 1 - PAST, i0 + 1) : [];
    var valid = next.filter(ok), day = next.slice(0, 24);

    if (valid.length) {
      var peak = Math.max.apply(null, valid), pi = next.indexOf(peak), a = wall(t[i0 + pi]), b = wall(t[i0 + pi + 1]);
      $('fPeak').textContent = mm(peak);
      $('fPeakWhen').textContent = peak > 0 ? DAYS[a.dow] + ', das ' + a.h + ' às ' + b.h + ' h' : 'nenhuma hora com chuva prevista';
    } else { peak = 0; $('fPeak').textContent = 'sem dado'; }
    $('fDay').textContent = day.length === 24 && day.every(ok) ? mm(sum(day)) : 'sem dado';
    $('fPast').textContent = past.length === PAST && past.every(ok) ? mm(sum(past)) : 'sem dado';

    var top = Math.max(25, Math.ceil(peak * 1.2 / 5) * 5), plot = $('plot'), axis = $('axis');
    plot.textContent = ''; axis.textContent = '';
    next.forEach(function (v, k) {
      var s = wall(t[i0 + k]), e = wall(t[i0 + k + 1]), bar = document.createElement('div');   // the bar's hour: s.h to e.h
      bar.className = 'b' + (s.h === 0 ? ' day' : ''); bar.style.height = (ok(v) ? v / top * 100 : 0) + '%';
      bar.title = DAYS[s.dow] + ', das ' + s.h + ' às ' + e.h + ' h: ' + (ok(v) ? mm(v) : 'sem dado');
      plot.appendChild(bar);
      var lab = document.createElement('span');
      if (s.h % 6 === 0) lab.textContent = s.h === 0 ? DAYS[s.dow] + ' 0h' : s.h + 'h';
      axis.appendChild(lab);
    });
    REFS.forEach(function (r) {
      if (r[0] > top) return;
      var l = document.createElement('div'); l.className = 'ref'; l.style.bottom = (r[0] / top * 100) + '%';
      l.innerHTML = '<span>' + r[1] + '</span>'; plot.appendChild(l);
    });

    var first = wall(t[i0]), last = wall(t[i0 + next.length]);
    $('state').textContent = 'Open-Meteo, lido às ' + local.slice(11, 16) + ', horário de Brasília. De ' + DAYS[first.dow] + ' ' + first.h +
      ' h a ' + DAYS[last.dow] + ' ' + last.h + ' h. ' +
      (valid.length < N ? 'A resposta traz ' + valid.length + ' das ' + N + ' horas. ' : '') + 'Escala até ' + top + ' mm por hora.';
    if (ok(d.latitude) && ok(d.longitude)) {
      $('cell').textContent = 'A API respondeu pela célula do modelo com centro em ' + EN.comma(d.latitude, 2) + ', ' + EN.comma(d.longitude, 2) +
        ', a ' + EN.comma(km(lat, lon, d.latitude, d.longitude), 1) + ' km do ponto enviado.';
    }
  }
  fetch(url).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(draw).catch(function () {
    $('state').textContent = 'A API não respondeu. Abra a chamada abaixo para ver a resposta.';
    ['fPeak', 'fDay', 'fPast'].forEach(function (id) { $(id).textContent = 'sem dado'; });
    $('fPeakWhen').textContent = '';
  });
})();
