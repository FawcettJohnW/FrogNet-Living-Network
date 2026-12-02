/*##############################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
##############################################################*/
/* flight.h -- [EVERYTHING_IS_RECORDED_V1] what a native program says for itself on its flight record (src/flight.cpp).
 * Everything a program does with a socket, a thread, a child or a function is recorded without it saying anything;
 * these are for what only the program knows: which request this is, how deep a queue is, what was decided and why.
 *   flight_ev  written at events, io and calls        flight_io  written at io and calls
 * Never a secret and never what a message carries: sizes, ids, counts, names, addresses, reasons. */
#ifndef FROGNET_FLIGHT_H
#define FROGNET_FLIGHT_H
#ifdef __cplusplus
extern "C" {
#endif
int flight_level(void); /* 0 off, 1 events, 2 io, 3 calls */
void flight_ev(const char* event, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
void flight_io(const char* event, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
const char* flight_build(void);
#ifdef __cplusplus
}
#endif
#endif
