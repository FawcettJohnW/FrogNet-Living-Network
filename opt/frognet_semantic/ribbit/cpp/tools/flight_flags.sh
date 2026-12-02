################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# tools/flight_flags.sh -- [EVERYTHING_IS_RECORDED_V1] the one place the flight record's build flags are. Sourced by
# every script that builds a FrogNet binary or library, so that no program is built without the record:
#     . "$PL/tools/flight_flags.sh"            # PL = .../frognet_semantic/ribbit/cpp
#     $CXX $FLIGHT_CXX -c x.cpp -o x.o         # every compile: each function says when it is entered and left ("calls")
#     flight_obj "$CXX" "$OBJDIR"              # once per object directory: builds $OBJDIR/flight.o, prints its path
#     $CXX -o prog x.o $(flight_obj "$CXX" "$OBJDIR") $FLIGHT_LD ...
# For a shared library loaded into another program (Python's): flight_obj "$CXX -fPIC -DFLIGHT_IN_A_LIBRARY" ...
# tools/flight_check.sh says whether a built file carries the record; the deliverables are refused if one does not.
FLIGHT_SRC="${FLIGHT_SRC:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
FLIGHT_WRAPPED="socket connect accept accept4 bind listen close shutdown send recv sendto recvfrom sendmsg recvmsg read write readv writev poll epoll_wait select setsockopt pthread_create fork _exit _Exit vfprintf fprintf printf vprintf __vfprintf_chk __fprintf_chk __printf_chk __vprintf_chk fputs puts fwrite perror"
FLIGHT_CXX="-finstrument-functions -finstrument-functions-exclude-file-list=/usr/,/include/c++/,arm-deps,comms-deps,/lz4/,/openssl/"
FLIGHT_LD="$(for f in $FLIGHT_WRAPPED; do printf -- '-Wl,--wrap=%s ' "$f"; done)"
flight_obj() {   # flight_obj "<compiler and its flags>" <object directory>  ->  the path of flight.o, built if stale
  local o="$2/flight.o"
  mkdir -p "$2"
  if [ ! -f "$o" ] || [ "$FLIGHT_SRC/src/flight.cpp" -nt "$o" ] || [ "$FLIGHT_SRC/include/flight.h" -nt "$o" ]; then
    $1 -std=c++20 -I"$FLIGHT_SRC/include" -c "$FLIGHT_SRC/src/flight.cpp" -o "$o" || return 1
  fi
  printf '%s' "$o"
}
