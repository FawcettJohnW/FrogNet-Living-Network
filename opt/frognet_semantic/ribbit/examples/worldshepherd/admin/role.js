// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
// role.js -- WorldShepherd's own layer in its Admin app ([ROLE_ADMIN_BASE_V1], role-admin/ui/admin.js): the names of
// its own numbers in the stats its RAM host keeps, and its tickets as they stand.
'use strict'
RA.statLabel('tickets_issued', 'Tickets issued')
RA.statLabel('tickets_brought_from_an_earlier_memory', 'Brought from an earlier memory by their holders')
RA.statLabel('tickets_dropped_no_claimant', 'Not created: no claimant available')
RA.statLabel('tickets_consumed', 'Tickets consumed (authorized once)')
RA.statLabel('claims_not_granted_outcome_unknown', 'Claims not granted: outcome unknown')
RA.statLabel('registration_calls', 'Registration calls (attempts)')
RA.statLabel('claim_calls', 'Claim calls')
RA.statLabel('executions_authorized', 'Executions authorized (in this memory)')
RA.statLabel('consumptions_restored', 'Consumptions restored (from an earlier memory)')
RA.statLabel('claims_refused_already_consumed', 'Claims refused: already consumed')
RA.statLabel('claims_refused_expired', 'Claims refused: expired')
RA.statLabel('claims_refused_other_digest', 'Claims refused: another digest')
RA.statLabel('claims_refused_not_registered', 'Claims refused: not registered')
RA.statLabel('rss_mb', 'RAM host memory, MB')
RA.statLabel('cpu_s', 'RAM host CPU, s')
// [A_TEST_SAYS_WHAT_IT_IS_DOING_V1] what each SARA says of itself in its own cell, (worldshepherd, sara, <who>): held as the
// stats are. A test's controller and claimants say what they are doing there ("doing"), and a claimant its numbers.
RA.follow('sara')
RA.panel('Participants', 'What each SARA on this memory says of itself, in its own cell: what it is doing now, the tickets it holds, how long a claim took it. Nothing is asked of any of them.', S => {
  const said = S.cells.sara || {}, who = Object.keys(said).filter(k => said[k] && Object.keys(said[k]).length).sort((a, b) => (said[b].at || 0) - (said[a].at || 0))
  if (!who.length) return '<div class="mu">No SARA is on this memory now.</div>'
  return `<table id="participants"><tr><th>SARA</th><th>Doing</th><th>Holds</th><th>Claims</th><th>Won</th><th>Claim p50 / p99</th><th>Said at</th></tr>${who.map(k => { const b = said[k]
    return `<tr><td style="white-space:nowrap"><b>${esc(k.replace(/-[0-9a-f]{12}$/, ''))}</b></td><td>${esc(b.doing || '')}</td><td>${esc(b.own == null ? '' : b.own)}</td><td>${esc(b.claims == null ? '' : b.claims)}</td><td>${esc(b.won == null ? '' : b.won)}</td>
      <td>${b.claim_p50_ms == null ? '' : esc(b.claim_p50_ms) + ' / ' + esc(b.claim_p99_ms) + ' ms'}</td><td class="mu">${b.at ? esc(new Date(b.at * 1000).toLocaleTimeString()) : ''}</td></tr>` }).join('')}</table>`
}, true)
RA.panel('Tickets', 'One execution authorization for each ticket. A ticket brought into a new memory is not granted to a new claim.', S => {
  const b = Object.values((S.stats.general || {}).cells || {})[0]
  if (!b) return '<div class="mu">WorldShepherd\'s memory is served nowhere yet.</div>'
  const open = (b.tickets_issued || 0) - (b.tickets_consumed || 0)
  return `<table id="tickets"><tr><td class="mu">Issued in this memory</td><td><b>${b.tickets_issued || 0}</b></td></tr>
    <tr><td class="mu">Of those, brought from an earlier memory by the claimants that hold them</td><td><b>${b.tickets_brought_from_an_earlier_memory || 0}</b></td></tr>
    <tr><td class="mu">Authorized (consumed), once each</td><td><b>${b.tickets_consumed || 0}</b></td></tr>
    <tr><td class="mu">Not created: no claimant was available (the ticket family is set to drop)</td><td><b>${b.tickets_dropped_no_claimant || 0}</b></td></tr>
    <tr><td class="mu">Not yet authorized</td><td><b>${open}</b></td></tr>
    <tr><td class="mu">Claims answered "outcome unknown"</td><td><b>${b.claims_not_granted_outcome_unknown || 0}</b></td></tr></table>`
})
