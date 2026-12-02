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
