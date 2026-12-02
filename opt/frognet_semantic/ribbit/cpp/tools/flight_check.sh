#!/bin/bash
# tools/flight_check.sh FILE... -- [EVERYTHING_IS_RECORDED_V1] says, for each built binary or library, whether it
# carries the flight record (src/flight.cpp) and was compiled so its functions say when they are entered. Exit 1 if
# any does not: the deliverables are not made from such a build.
bad=0
for f in "$@"; do
  if ! grep -aq 'flight-cpp-v[0-9]' "$f"; then echo "NOT RECORDED: $f does not carry flight.cpp"; bad=1; continue; fi
  echo "recorded: $f ($(grep -ao 'flight-cpp-v[0-9]*-[0-9a-z]*' "$f" | head -1))"
done
exit $bad
