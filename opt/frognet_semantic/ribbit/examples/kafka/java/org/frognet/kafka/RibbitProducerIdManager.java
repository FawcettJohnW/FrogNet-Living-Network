// Copyright (C) 2016-2026 Fawcett Innovations LLC
// SPDX-License-Identifier: GPL-2.0-only
package org.frognet.kafka;

import org.apache.kafka.coordinator.transaction.ProducerIdManager;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Producer ids from the memory, in place of Kafka's RPCProducerIdManager and the controller's side of
 * AllocateProducerIds.
 *
 * Kafka's way: each broker asks the controller for a block of 1,000 ids, hands them out, asks for the next block when
 * 90% are gone, and tells the client to try again while a block is on its way; the controller keeps the next free id
 * in its replicated metadata log.
 *
 * Here: the broker writes its own cell, (kafka, pid, <broker id>), and the id the memory gives that write is the
 * producer id. A write's id is its place in the variable's own write order, so no two writes of the variable, from
 * any broker, are given the same one, and nothing is claimed ahead of time (tests/test_write_ids_are_unique.sh).
 */
public final class RibbitProducerIdManager implements ProducerIdManager {
    private static final Logger log = LoggerFactory.getLogger(RibbitProducerIdManager.class);
    private final String broker;

    public RibbitProducerIdManager(int brokerId) {
        this.broker = Integer.toString(brokerId);
        log.info("[RIBBIT-PID] broker {} takes producer ids from the memory: its writes of (kafka, pid, {})", broker, broker);
    }

    @Override
    public long generateProducerId() {
        long id = RibbitMemory.shared().write("kafka", "pid", broker, "{}");
        log.info("[RIBBIT-PID] broker {} gave producer id {}", broker, id);
        return id;
    }
}
