// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// admin.js -- [ROLE_ADMIN_BASE_V1] the page of the Admin app of any Role. The base's panels are here; a Role's own are
// its layer's (role.js): RA.panel(title, why, draw) -- draw(state) returns the panel's html, drawn again whenever the
// state changes; RA.send(op) sends the core a line; RA.state is {cfg, current, machines, applied, served, stats}.
'use strict'
const $ = s => document.querySelector(s)
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
const RA = { panels: [], state: { cfg: {}, current: {}, machines: [], applied: [], served: {}, stats: {}, sent: 0 },
  panel(title, why, draw, wide) { RA.panels.push({ title, why, draw, wide }) },
  send(m) { window.rtNative.send(JSON.stringify(m)) } }
window.RA = RA

function rtInit(cfg) {
  RA.state.cfg = cfg || {}
  const sp = cfg.splash || {}, name = cfg.name || cfg.role || 'Role'
  document.title = name + ' -- Admin'
  $('#splash').style.background = sp.background || '#fff'
  $('#splashIn').innerHTML = sp.picture ? `<img src="${esc(sp.picture)}" alt="${esc(name)}">`
    : `<div class="name">${esc(sp.name || name)}</div>` + (sp.line ? `<div class="line">${esc(sp.line)}</div>` : '')
  const f = $('#connect'); f.door.value = cfg.door || ''; f.role.value = cfg.role || ''; f.user.value = cfg.user || ''
  $('#ctitle').textContent = name + ' -- Admin'; $('#csub').textContent = cfg.build || ''
  if (cfg.lockRole) $('#roleRow').hidden = true              // an Admin app packed for one Role opens on that Role
  f.hidden = false
  // the splash stays until the page is ready to be used: here, the connect form drawn
  requestAnimationFrame(() => { $('#splash').classList.add('gone'); (f.door.value ? (f.user.value ? f.password : f.user) : f.door).focus() })
}
$('#connect').addEventListener('submit', e => {
  e.preventDefault(); const f = e.target
  $('#cstatus').textContent = 'connecting…'
  RA.send({ op: 'connect', door: f.door.value.trim(), role: f.role.value.trim(), user: f.user.value.trim(), password: f.password.value })
  f.password.value = ''
})

function rtDeliver(line) {
  const m = typeof line === 'string' ? JSON.parse(line) : line, S = RA.state
  if (m.ev === 'status') { $('#status').textContent = m.text; if (!$('#connect').hidden) $('#cstatus').textContent = m.text }
  else if (m.ev === 'error') { ($('#connect').hidden ? $('#error') : $('#cstatus')).textContent = m.text }
  else if (m.ev === 'connected') {
    $('#connect').hidden = true; $('#app').hidden = false; $('#error').textContent = ''
    $('#title').textContent = (S.cfg.name || m.role) + ' -- Admin'; $('#who').textContent = `${m.user} · through ${m.door} · ${m.build}`
  }
  else if (m.ev === 'state') { $('#error').textContent = ''; S.current = m.current || {}; S.machines = m.machines || []; S.applied = m.applied || []; S.served = m.served || {}; S.sent = m.sent || 0; draw() }
  else if (m.ev === 'stats') { if (m.at) S.stats[m.ram] = { at: m.at, cells: m.cells || {} }; else delete S.stats[m.ram]; draw() }
}
window.rtInit = rtInit; window.rtDeliver = rtDeliver

// What the admin has typed or chosen and not yet sent is the admin's: a redraw (the state or a stat changed) keeps it.
const DIRTY = {}
const keyOf = el => el.id || (el.dataset.own ? 'own:' + el.dataset.own : '')
document.addEventListener('input', e => { const k = keyOf(e.target); if (k) DIRTY[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value })
document.addEventListener('change', e => { const k = keyOf(e.target); if (k) DIRTY[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value })
function draw() {
  const main = $('#main'), keep = document.activeElement && keyOf(document.activeElement)
  main.innerHTML = RA.panels.map((p, i) => `<section id="p${i}"${p.wide ? ' class="wide"' : ''}><h2>${esc(p.title)}</h2><p class="why">${esc(p.why)}</p>${p.draw(RA.state)}</section>`).join('')
  main.querySelectorAll('input, select').forEach(el => { const k = keyOf(el); if (!(k in DIRTY)) return
    if (el.type === 'checkbox') el.checked = DIRTY[k]; else el.value = DIRTY[k]
    if (k === keep) el.focus() })
}
const memberOf = g => (RA.state.machines.find(x => x.guid === g) || {}).member || g
const nodeAt = at => { const ip = String(at || '').split(':')[0]; return (RA.state.machines.find(x => x.addr === ip) || {}).member || ip }

// ---- Role: the master configuration
RA.panel('Role', 'Its one configuration, signed by its admin. Every machine that has the Role adopts a change.', S => {
  const c = S.current, own = c.role || {}
  return `<table>
    <tr><td class="mu">Role</td><td><b>${esc(S.cfg.name || '')}</b> <span class="mu">${esc(S.cfg.role || '')}</span></td></tr>
    <tr><td class="mu">Configuration</td><td>${esc(c.seq || '')}${S.sent && S.sent > (c.seq || 0) ? ' <span class="wait">sent ' + esc(S.sent) + '</span>' : ''}</td></tr>
    <tr><td class="mu">Administrator</td><td>${esc((c.admin || {}).user || '')}</td></tr>
    <tr><td class="mu">When the serving machine is unreachable</td><td><select id="partition"><option value="relocate"${c.partition !== 'fail' ? ' selected' : ''}>serve it from another machine</option><option value="fail"${c.partition === 'fail' ? ' selected' : ''}>fail</option></select></td></tr>
    <tr><td class="mu">Login required</td><td><input type="checkbox" id="login"${c.login ? ' checked' : ''}></td></tr>
    ${(c.rams || []).map(r => `<tr><td class="mu">Port of ${esc(r)}</td><td><input id="port-${esc(r)}" size="7" value="${esc((c.ports || {})[r])}"> <span class="mu">${esc((c.hosts || {})[r] || 'fdf-ram')}</span></td></tr>`).join('')}
    ${Object.keys(own).filter(k => k !== 'families').sort().map(k => `<tr><td class="mu">${esc(k)}</td><td><input data-own="${esc(k)}" value="${esc(typeof own[k] === 'string' ? own[k] : JSON.stringify(own[k]))}"></td></tr>`).join('')}
  </table><div class="row"><button class="go" data-act="set">Apply</button></div>`
})
// ---- Machines
RA.panel('Machines', 'Every machine that has the Role, and its answer to the current configuration.', S => {
  const serving = new Set(Object.values(S.served).map(at => String(at).split(':')[0]))
  return `<table id="machines"><tr><th>Machine</th><th>Address</th><th>Configuration</th></tr>${S.machines.map(m => {
    const a = S.applied.filter(x => x.guid === m.guid).sort((x, y) => y.seq - x.seq)[0]
    const said = !a ? '<span class="mu">as installed</span>' : a.ok ? `<span class="ok">adopted ${esc(a.seq)}</span>` : `<span class="bad">${esc(a.why)}</span>`
    return `<tr><td><b>${esc(m.member)}</b>${serving.has(m.addr) ? '<span class="pill">serving</span>' : ''}</td><td class="mu">${esc(m.addr)}</td><td>${said}</td></tr>` }).join('')}</table>`
})
// ---- RAM host
RA.panel('RAM host', 'Where the Role\'s memory is served now. The machine is chosen by the calculation unless its admin names one.', S => {
  const c = S.current, placed = c.placed || {}
  return `<table id="ramhost"><tr><th>RAM</th><th>Served at</th><th>Chosen by</th><th></th></tr>${(c.rams || []).map(r => `<tr>
    <td><b>${esc(r)}</b></td><td>${S.served[r] ? esc(nodeAt(S.served[r])) + ' <span class="mu">' + esc(S.served[r]) + '</span>' : '<span class="wait">nowhere yet</span>'}</td>
    <td>${placed[r] ? 'the admin: ' + esc(memberOf(placed[r])) : 'the calculation'}</td>
    <td><select id="host-${esc(r)}"><option value="">the calculation</option>${S.machines.map(m => `<option value="${esc(m.guid)}"${placed[r] === m.guid ? ' selected' : ''}>${esc(m.member)}</option>`).join('')}</select>
        <button data-act="host" data-ram="${esc(r)}">Change RAM host</button></td></tr>`).join('')}</table>`
}, true)
// ---- Tuple families: [WHEN_NO_READER_V1] (John, 2 Dec 2026: "It kind of makes sense for the Role to, as part of its definition,
// identify the tuple families it sets, and those can be designated by the admin as 'Hold for first available', 'Drop
// if none available', and 'Error if none available'.") The families are the ones the Role's RAM host says it was given
// (its stats cell: families); the admin's choice is the Role's own setting `families`, adopted by every machine.
const WHEN = { hold: 'Hold for first available', drop: 'Drop if none available', error: 'Error if none available' }
RA.families = S => { const f = {}
  for (const r of Object.keys(S.stats)) for (const b of Object.values(S.stats[r].cells)) Object.assign(f, b.families || {})
  return f }
RA.panel('Tuple families', 'The tuple families this Role sets, and what a write into each does when no machine holds a read on it at that moment.', S => {
  const fams = RA.families(S), ks = Object.keys(fams).sort(), chosen = (S.current.role || {}).families || {}
  if (!ks.length) return '<div class="mu">' + (Object.keys(S.stats).length ? 'This Role\'s definition names no tuple families: every write is held for its first reader.' : 'No RAM host has said anything yet.') + '</div>'
  return `<table id="families"><tr><th>Family</th><th>What it is</th><th>When no reader is available</th><th>In force at the RAM host</th></tr>${ks.map(k => {
    const now = fams[k].when_no_reader, want = WHEN[chosen[k]] ? chosen[k] : now
    return `<tr><td style="white-space:nowrap"><b>${esc(k)}</b></td><td class="mu">${esc(fams[k].sets || '')}</td>
      <td><select id="family-${esc(k)}" data-family="${esc(k)}">${Object.keys(WHEN).map(w => `<option value="${w}"${w === want ? ' selected' : ''}>${WHEN[w]}</option>`).join('')}</select></td>
      <td>${want === now ? esc(WHEN[now] || now) : '<span class="wait">' + esc(WHEN[now] || now) + '</span>'}</td></tr>` }).join('')}</table>
    <div class="row"><button class="go" data-act="families">Apply</button></div>`
}, true)
// ---- Stats
const LABEL = { sessions: 'Sessions now', sessions_ever: 'Sessions ever', operations: 'Operations', writes: 'Writes', writes_refused: 'Writes refused' }
RA.statLabel = (k, text) => { LABEL[k] = text }
RA.panel('Stats', 'What each RAM host says of itself, in its own memory. This page holds a read on it; nothing asks the host.', S => {
  const rams = Object.keys(S.stats).sort()
  if (!rams.length) return '<div class="mu">No RAM host has said anything yet.</div>'
  return rams.map(r => Object.values(S.stats[r].cells).map(b => {
    const base = ['build', 'platform', 'at', 'started', 'families'], ks = Object.keys(b).filter(k => !base.includes(k))
    return `<div class="mu" style="margin:6px 0">${esc(r)} on ${esc(nodeAt(b.at))} · ${esc(String(b.build || '').split(' [')[0])} · ${esc(b.platform || '')} · since ${esc(new Date((b.started || 0) * 1000).toLocaleString())}</div>
      <div class="tiles">${ks.map(k => `<div class="tile"><div class="k">${esc(LABEL[k] || k.replace(/_/g, ' '))}</div><div class="num" data-stat="${esc(k)}">${esc(b[k])}</div></div>`).join('')}</div>` }).join('')).join('')
}, true)

document.addEventListener('click', e => {
  const b = e.target.closest('[data-act]'); if (!b) return
  const sent = () => { for (const k of Object.keys(DIRTY)) if (b.dataset.act === 'families' ? k.startsWith('family-') : b.dataset.act === 'set' ? !k.startsWith('host-') && !k.startsWith('family-') : k === 'host-' + b.dataset.ram) delete DIRTY[k] }
  const c = RA.state.current
  if (b.dataset.act === 'host') { RA.send({ op: 'changeRamHost', ram: b.dataset.ram, guid: document.getElementById('host-' + b.dataset.ram).value }); sent() }
  if (b.dataset.act === 'families') {                    // every family's policy, as chosen: the Role's own setting `families`
    const families = {}
    document.querySelectorAll('[data-family]').forEach(i => { families[i.dataset.family] = i.value })
    RA.send({ op: 'set', settings: { families } }); sent()
  }
  if (b.dataset.act === 'set') {
    const ports = {}, settings = {}
    for (const r of c.rams || []) { const v = parseInt(document.getElementById('port-' + r).value, 10); if (v !== (c.ports || {})[r]) ports[r] = v }
    document.querySelectorAll('[data-own]').forEach(i => { const was = (c.role || {})[i.dataset.own]; let v = i.value
      if (typeof was !== 'string') { try { v = JSON.parse(i.value) } catch (x) { } }
      if (JSON.stringify(v) !== JSON.stringify(was)) settings[i.dataset.own] = v })
    const m = { op: 'set', partition: $('#partition').value, login: $('#login').checked }
    if (Object.keys(ports).length) m.ports = ports
    if (Object.keys(settings).length) m.settings = settings
    RA.send(m); sent()
  }
})
