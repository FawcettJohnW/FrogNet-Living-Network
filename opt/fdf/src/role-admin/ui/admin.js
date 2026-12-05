// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// admin.js -- [ROLE_ADMIN_BASE_V1] the page of the Admin app of any Role. The base's panels are here; a Role's own are
// its layer's (role.js): RA.panel(title, why, draw, wide, tab) -- tab: 'Config', 'Tuple Config' or 'Metrics' (a Role's own
// panels: Metrics unless it says) -- draw(state) returns the panel's html, drawn again whenever the
// state changes; RA.send(op) sends the core a line; RA.state is {cfg, current, machines, applied, served, stats, cells}.
// RA.follow(variable): a family of the Role's own service, read as the stats are: RA.state.cells[variable] = {instance: bag}.
'use strict'
const $ = s => document.querySelector(s)
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
const RA = { panels: [], state: { cfg: {}, current: {}, machines: [], applied: [], served: {}, stats: {}, cells: {}, sent: 0 }, follows: [],
  follow(v) { if (!RA.follows.includes(v)) RA.follows.push(v) },
  tabs: ['Config', 'Tuple Config', 'Metrics'], tab: 'Config',
  panel(title, why, draw, wide, tab) { RA.panels.push({ title, why, draw, wide, tab: tab || 'Metrics' }) },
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
    for (const v of RA.follows) RA.send({ op: 'follow', variable: v })
    $('#title').textContent = (S.cfg.name || m.role) + ' -- Admin'; $('#who').textContent = `${m.user} · through ${m.door} · ${m.build}`
  }
  else if (m.ev === 'state') { $('#error').textContent = ''; S.current = m.current || {}; S.machines = m.machines || []; S.applied = m.applied || []; S.served = m.served || {}; S.sent = m.sent || 0; draw() }
  else if (m.ev === 'cells') { S.cells[m.variable] = m.at ? (m.cells || {}) : {}; draw() }
  else if (m.ev === 'stats') { if (m.at) { rates(m.ram, m.cells || {}, m.at); S.stats[m.ram] = { at: m.at, cells: m.cells || {} } } else delete S.stats[m.ram]; draw() }
}
window.rtInit = rtInit; window.rtDeliver = rtDeliver

// What the admin has typed or chosen and not yet sent is the admin's: a redraw (the state or a stat changed) keeps it.
const DIRTY = {}
const keyOf = el => el.id || (el.dataset.own ? 'own:' + el.dataset.own : '')
document.addEventListener('input', e => { const k = keyOf(e.target); if (k) DIRTY[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value })
document.addEventListener('change', e => { const k = keyOf(e.target); if (k) DIRTY[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value })
// [A_PANEL_IS_REDRAWN_ONLY_WHEN_IT_CHANGED_V1] (John, 3 Dec 2026: "While the test is running, I don't seem to be able to change the
// RAM host in the GUI. I select the host I want in the dropdown, but it never selects." Every event redrew the whole
// page, and during a race there are several a second: the open dropdown was replaced under his finger.) A panel is
// drawn again only when what it shows changed, and never while the admin is in one of its controls: then it is drawn
// when they leave it. The RAM host panel does not change when a statistic does, so its dropdown stays as it is.
const DRAWN = []; let LATER = false, TABS = ''
function draw() {
  const main = $('#main')
  // [THREE_TABS_V1] (John, 2 Dec 2026: "For the GUI, separate into tabs. One for config, one for Tuple Config, and one for
  // Metrics.") Every panel is there; the ones of the other tabs are hidden, so what the admin typed there is kept.
  const tabs = RA.tabs.map(t => `<button data-tab="${esc(t)}"${t === RA.tab ? ' class="on"' : ''}>${esc(t)}</button>`).join('')
  if (tabs !== TABS) { TABS = tabs; $('#tabs').innerHTML = tabs }
  if (main.children.length !== RA.panels.length) {
    DRAWN.length = 0
    main.innerHTML = RA.panels.map((p, i) => `<section id="p${i}" data-in="${esc(p.tab)}"${p.wide ? ' class="wide"' : ''}><h2>${esc(p.title)}</h2><p class="why">${esc(p.why)}</p><div class="body"></div></section>`).join('')
  }
  const at = document.activeElement
  RA.panels.forEach((p, i) => {
    const sec = $('#p' + i); sec.hidden = p.tab !== RA.tab
    const html = p.draw(RA.state)
    if (html === DRAWN[i]) return
    if (at && sec.contains(at) && /^(SELECT|INPUT|TEXTAREA|BUTTON)$/.test(at.tagName)) { LATER = true; return }
    DRAWN[i] = html; sec.querySelector('.body').innerHTML = html
    sec.querySelectorAll('input, select').forEach(el => { const k = keyOf(el); if (!(k in DIRTY)) return
      if (el.type === 'checkbox') el.checked = DIRTY[k]; else el.value = DIRTY[k] })
  })
}
// the admin left a control: a panel that was waiting for that is drawn (after the click that took them out of it)
document.addEventListener('focusout', () => setTimeout(() => { const a = document.activeElement
  if (LATER && !(a && /^(SELECT|INPUT|TEXTAREA|BUTTON)$/.test(a.tagName))) { LATER = false; draw() } }, 150))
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
}, false, 'Config')
// ---- Machines
RA.panel('Machines', 'Every machine that has the Role, and its answer to the current configuration.', S => {
  const serving = new Set(Object.values(S.served).map(at => String(at).split(':')[0]))
  return `<table id="machines"><tr><th>Machine</th><th>Address</th><th>Configuration</th></tr>${S.machines.map(m => {
    const a = S.applied.filter(x => x.guid === m.guid).sort((x, y) => y.seq - x.seq)[0]
    const said = !a ? '<span class="mu">as installed</span>' : a.ok ? `<span class="ok">adopted ${esc(a.seq)}</span>` : `<span class="bad">${esc(a.why)}</span>`
    return `<tr><td><b>${esc(m.member)}</b>${serving.has(m.addr) ? '<span class="pill">serving</span>' : ''}</td><td class="mu">${esc(m.addr)}</td><td>${said}</td></tr>` }).join('')}</table>`
}, false, 'Config')
// ---- RAM host
RA.panel('RAM host', 'Where the Role\'s memory is served now. The machine is chosen by the calculation unless its admin names one.', S => {
  const c = S.current, placed = c.placed || {}
  return `<table id="ramhost"><tr><th>RAM</th><th>Served at</th><th>Chosen by</th><th></th></tr>${(c.rams || []).map(r => `<tr>
    <td><b>${esc(r)}</b></td><td>${S.served[r] ? esc(nodeAt(S.served[r])) + ' <span class="mu">' + esc(S.served[r]) + '</span>' : '<span class="wait">nowhere yet</span>'}</td>
    <td>${placed[r] ? 'the admin: ' + esc(memberOf(placed[r])) : 'the calculation'}</td>
    <td><select id="host-${esc(r)}"><option value="">the calculation</option>${S.machines.map(m => `<option value="${esc(m.guid)}"${placed[r] === m.guid ? ' selected' : ''}>${esc(m.member)}</option>`).join('')}</select>
        <button data-act="host" data-ram="${esc(r)}">Change RAM host</button></td></tr>`).join('')}</table>`
}, true, 'Config')
// ---- Channel: [THE_ADMIN_APP_SETS_THE_CHANNEL_V1] (John, 4 Dec 2026: "The UIs need to have the ability to change protocols and
// ciphers, and to switch keys, added to them.") The Role's protocol, its sealing and cipher, and a new key: each is a
// change to the Role's one configuration. The machine serving the Role's memory makes the change and says so.
const PROTOCOLS = ['tcp', 'chorus', 'openqasm'], CIPHERS = ['aes-256-gcm', 'chacha20-poly1305']
RA.panel('Channel', 'The protocol this Role\'s traffic is sent in, whether it is sealed and with which cipher, and its key. A protocol and an encryption are changed one at a time. A connection to this Role\'s own RAM is always sealed, with the key each machine makes from the secret it holds for the Role; Sealed here is for the Role\'s traffic that is carried on the network\'s shared wire. The cipher and a new key apply to both.', S => {
  const ch = (S.current.channel || {}), protocol = ch.protocol || 'tcp', sealed = !!ch.sealed, cipher = ch.cipher || 'aes-256-gcm'
  const a = S.applied.filter(x => x.channel).sort((x, y) => (y.channel.at || 0) - (x.channel.at || 0))[0]
  const said = !a ? '<span class="mu">as installed: nothing has been changed from this app</span>'
    : `<span class="${a.channel.ok ? 'ok' : 'bad'}">${esc(a.channel.why)}</span> <span class="mu">${esc(a.member || '')}, configuration ${esc(a.seq)}${a.seq < (S.current.seq || 0) ? ' (an earlier one)' : ''}</span>`
  return `<table id="channel">
    <tr><td class="mu">Protocol</td><td><select id="channel-protocol">${PROTOCOLS.map(p => `<option value="${p}"${p === protocol ? ' selected' : ''}>${p}</option>`).join('')}</select>
        <button data-act="channel-protocol">Change protocol</button></td></tr>
    <tr><td class="mu">Sealed</td><td><input type="checkbox" id="channel-sealed"${sealed ? ' checked' : ''}> with
        <select id="channel-cipher">${CIPHERS.map(c => `<option value="${c}"${c === cipher ? ' selected' : ''}>${c}</option>`).join('')}</select>
        <button data-act="channel-seal">Apply</button></td></tr>
    <tr><td class="mu">Key</td><td><button data-act="channel-key"${sealed ? '' : ' disabled'}>New key now</button> <span class="mu">${sealed ? 'every machine that has the Role computes the next key from the secret it holds; no key is sent' : 'the Role is not sealed'}</span></td></tr>
    <tr><td class="mu">The serving machine says</td><td>${said}</td></tr>
  </table><div class="mu">Sealing needs the Role's secret on every machine that carries its traffic. It is placed there by hand and is never sent by this app or by the network.</div>`
}, true, 'Config')
// ---- Tuple families: [WHEN_NO_READER_V1] (John, 2 Dec 2026: "It kind of makes sense for the Role to, as part of its definition,
// identify the tuple families it sets, and those can be designated by the admin as 'Hold for first available', 'Drop
// if none available', and 'Error if none available'.") The families are the ones the Role's RAM host says it was given
// (its stats cell: families); the admin's choice is the Role's own setting `families`, adopted by every machine.
const WHEN = { none: 'No action', hold: 'Hold for first available', drop: 'Drop if none available', error: 'Error if none available' }
RA.families = S => { const f = {}
  for (const r of Object.keys(S.stats)) for (const b of Object.values(S.stats[r].cells)) Object.assign(f, b.families || {})
  return f }
RA.panel('Tuple families', 'The tuple families this Role sets, and what a write into each does when no machine holds a read on it at that moment.', S => {
  const fams = RA.families(S), ks = Object.keys(fams).sort(), chosen = (S.current.role || {}).families || {}
  if (!ks.length) return '<div class="mu">' + (Object.keys(S.stats).length ? 'This Role\'s definition names no tuple families: a write into any of them is a write like any other.' : 'No RAM host has said anything yet.') + '</div>'
  return `<table id="families"><tr><th>Family</th><th>What it is</th><th>When no reader is available</th><th>In force at the RAM host</th></tr>${ks.map(k => {
    const now = fams[k].when_no_reader, want = WHEN[chosen[k]] ? chosen[k] : now
    return `<tr><td style="white-space:nowrap"><b>${esc(k)}</b></td><td class="mu">${esc(fams[k].sets || '')}</td>
      <td><select id="family-${esc(k)}" data-family="${esc(k)}">${Object.keys(WHEN).map(w => `<option value="${w}"${w === want ? ' selected' : ''}>${WHEN[w]}</option>`).join('')}</select></td>
      <td>${want === now ? esc(WHEN[now] || now) : '<span class="wait">' + esc(WHEN[now] || now) + '</span>'}${now === 'hold' && fams[k].held ? ' <span class="mu">· ' + esc(fams[k].held) + ' written with no reader</span>' : ''}</td></tr>` }).join('')}</table>
    <div class="row"><button class="go" data-act="families">Apply</button></div>`
}, true, 'Tuple Config')
// ---- Nodes: what each machine says of itself in its capability tuple, which it writes again every minute as it is. A
// machine three of those writes behind the newest one is not up. Nothing here is asked of a machine.
const NODE = [['cores', 'Cores', v => v], ['mem_total_kb', 'Memory', v => (v / 1048576).toFixed(1) + ' GB'], ['mem_available_kb', 'Memory free', v => (v / 1048576).toFixed(1) + ' GB'],
  ['disk_free_gb', 'Disk free', v => v + ' GB'], ['disk_class', 'Disk', v => v], ['loadavg', 'Load', v => v], ['temps_c', 'Temp', v => v + ' C']]
RA.panel('Nodes', 'What each machine last said of itself. Each writes its capability again every minute; one that has stopped writing is not up. The last column is when it last wrote.', S => {
  const cols = NODE.filter(c => S.machines.some(m => (m.node || {})[c[0]] != null))
  if (!cols.length) return '<div class="mu">No machine has said anything of itself yet.</div>'
  return `<table id="nodes"><tr><th>Machine</th><th>Up</th>${cols.map(c => `<th>${esc(c[1])}</th>`).join('')}<th>As of</th></tr>${S.machines.map(m => { const n = m.node || {}
    return `<tr><td><b>${esc(m.member)}</b></td><td>${n.up == null ? '' : n.up ? 'up' : '<b>NOT UP</b> (' + esc(n.age_s) + ' s behind)'}</td>${cols.map(c => `<td>${n[c[0]] == null ? '' : esc(c[2](n[c[0]]))}</td>`).join('')}<td class="mu">${(n.up != null ? n.written : (n.ts || n.written)) ? esc(new Date((n.up != null ? n.written : (n.ts || n.written)) * 1000).toLocaleTimeString()) : ''}</td></tr>` }).join('')}</table>`
}, true, 'Metrics')
// ---- Stats
// what each number did in a second, from the two last stats cells the page was given (the RAM host writes its cell at
// most once a second): nothing is asked of the host
const RATE = {}, LAST = {}
function rates(ram, cells, at) {
  for (const b of Object.values(cells)) for (const k of Object.keys(b)) { if (typeof b[k] !== 'number' || k === 'started' || /^sessions$|rss|_now$/.test(k)) continue
    const key = ram + '.' + k, was = LAST[key], now = Date.now()
    if (was && was.at === at && now > was.t && b[k] >= was.v) { const r = (b[k] - was.v) * 1000 / (now - was.t); RATE[key] = r >= 100 ? Math.round(r) : Math.round(r * 10) / 10 }
    else delete RATE[key]
    LAST[key] = { v: b[k], t: now, at } }
}
const LABEL = { sessions: 'Sessions now', sessions_ever: 'Sessions ever', operations: 'Operations', writes: 'Writes', writes_refused: 'Writes refused' }
RA.statLabel = (k, text) => { LABEL[k] = text }
RA.panel('Stats', 'What each RAM host says of itself, in its own memory. This page holds a read on it; nothing asks the host.', S => {
  const rams = Object.keys(S.stats).sort()
  if (!rams.length) return '<div class="mu">No RAM host has said anything yet.</div>'
  return rams.map(r => Object.values(S.stats[r].cells).map(b => {
    const base = ['build', 'platform', 'at', 'started', 'families'], ks = Object.keys(b).filter(k => !base.includes(k))
    return `<div class="mu" style="margin:6px 0">${esc(r)} on ${esc(nodeAt(b.at))} · ${esc(String(b.build || '').split(' [')[0])} · ${esc(b.platform || '')} · since ${esc(new Date((b.started || 0) * 1000).toLocaleString())}</div>
      <div class="tiles">${ks.map(k => `<div class="tile"><div class="k">${esc(LABEL[k] || k.replace(/_/g, ' '))}</div><div class="num"><span data-stat="${esc(k)}">${esc(b[k])}</span>${RATE[r + '.' + k] ? '<span class="rate">' + esc(RATE[r + '.' + k]) + ' /s</span>' : ''}</div></div>`).join('')}</div>` }).join('')).join('')
}, true, 'Metrics')
// ---- Export: what identifies this run and every number shown, as one JSON text to copy. No credential is in it.
RA.exported = S => ({ exported_at: new Date().toISOString(), role: S.cfg.role, name: S.cfg.name, admin_app: S.cfg.build, configuration: S.current.seq,
  partition: S.current.partition, families: (S.current.role || {}).families || {}, machines: S.machines.map(m => ({ member: m.member, addr: m.addr, node: m.node || {} })), said: S.cells,
  served: S.served, stats: Object.fromEntries(Object.keys(S.stats).map(r => [r, Object.values(S.stats[r].cells)])), per_second: RATE })
RA.panel('Export', 'The run as one JSON text: the builds, the configuration, the machines, where the RAM is served and every number above. Copy it.', S =>
  `<div class="row"><button data-act="export">Make the export</button></div>${RA.exportText ? '<textarea id="exported" readonly>' + esc(RA.exportText) + '</textarea>' : ''}`, true, 'Metrics')

document.addEventListener('click', e => { const b_ = e.target.closest('button')
  if (b_ && !b_.dataset.tab) setTimeout(() => { b_.blur(); LATER = false; draw() }, 0)   // its click handled: its panel may be drawn again
  const t = e.target.closest('[data-tab]'); if (t) { RA.tab = t.dataset.tab; draw(); return }
  const b = e.target.closest('[data-act]'); if (!b) return
  if (b.dataset.act === 'export') { RA.exportText = JSON.stringify(RA.exported(RA.state), null, 1); draw(); const x = $('#exported'); if (x) x.select(); return }
  const sent = () => { for (const k of Object.keys(DIRTY)) if (b.dataset.act === 'families' ? k.startsWith('family-') : b.dataset.act === 'set' ? !k.startsWith('host-') && !k.startsWith('family-') && !k.startsWith('channel-') : k === 'host-' + b.dataset.ram) delete DIRTY[k] }
  const c = RA.state.current
  if (b.dataset.act === 'channel-protocol') { RA.send({ op: 'channel', protocol: $('#channel-protocol').value }); delete DIRTY['channel-protocol'] }
  if (b.dataset.act === 'channel-seal') { RA.send({ op: 'channel', sealed: $('#channel-sealed').checked, cipher: $('#channel-cipher').value }); delete DIRTY['channel-sealed']; delete DIRTY['channel-cipher'] }
  if (b.dataset.act === 'channel-key') RA.send({ op: 'channel', newKey: true })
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
