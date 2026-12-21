#!/bin/bash
################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# core/test_flight_sh_oracle.sh -- [EVERYTHING_IS_RECORDED_V1] a FrogNet bash script is on the flight record without
# a line of its own (core/flight.sh through BASH_ENV), and it runs exactly as it did: the same output, the same exit
# status, under set -eu, with its own EXIT trap, with $_ and $? as it left them. A script that is not FrogNet's is not
# touched. No value is written: a secret in a variable or on the command line is not in the record.
#     bash core/test_flight_sh_oracle.sh
HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d /tmp/flightsh.XXXXXX); ok=1
unset BASH_ENV FROGNET_FLIGHT_FAMILY FROGNET_FLIGHT
check() { if [ "$1" = 0 ]; then echo "  PASS  $2"; else echo "  FAIL  $2   <-- $3"; ok=0; fi; }
mkdir -p "$T/opt/frognet_semantic/x" "$T/else"
cat > "$T/opt/frognet_semantic/x/job.sh" <<'JOB'
#!/bin/bash
set -eu
SECRET_VALUE="hunter2-not-to-be-written"
f() { local a=$1; echo "in f $a" >/dev/null; grep -q nothing /dev/null || true; return 0; }
f one
x=$(false) || echo "sub failed as expected"
false || echo "or-list ok"
echo last arg check; echo "underscore=$_"
if ! ls /nonexistent-dir 2>/dev/null; then echo "if ok"; fi
bash -c 'echo child of ours; exit 4' || echo "child status $?"
echo "$SECRET_VALUE" >/dev/null
(exit 7) || echo "subshell status $?"
trap 'rc=$?; echo "own exit trap rc=$rc"; exit $rc' EXIT
exit 5
JOB
cp "$T/opt/frognet_semantic/x/job.sh" "$T/else/job.sh"
printf '#!/bin/bash\nset -e\necho before\nfalse\necho never\n' > "$T/opt/frognet_semantic/x/dies.sh"
printf '#!/bin/bash\ng() { local d=$1; trap "echo cleanup-$d" RETURN; h; echo "g body"; }\nh() { echo "h body"; }\ng 1\necho after\n' > "$T/opt/frognet_semantic/x/ret.sh"
plain() { ( cd "$T" && bash "$@"; echo "exit=$?" ) 2>&1; }
rec() { local lv=$1; shift; ( cd "$T" && BASH_ENV=$HERE/flight.sh FROGNET_FLIGHT_ROOTS=$T/opt/frognet_semantic FROGNET_FLIGHT_DIR=$T/rec FROGNET_FLIGHT=$lv bash "$@"; echo "exit=$?" ) 2>&1; }
want=$(plain else/job.sh --admin a:PASSWORDX)
for lv in off events io calls; do rm -rf "$T/rec"; got=$(rec $lv "$T/opt/frognet_semantic/x/job.sh" --admin a:PASSWORDX)
  [ "$got" = "$want" ]; check $? "at $lv the script's output and exit status are what they are unrecorded (set -eu, its own EXIT trap, \$_, \$?)" "$(diff <(echo "$want") <(echo "$got") | head -5)"; done
L=$(cat "$T"/rec/*.job.*.log)
grep -q 'process.start flight-sh-v' <<<"$L" && grep -q 'argv: .*job.sh --admin <str 11>' <<<"$L"; check $? "the script starting, with its command line; the word after --admin is its length" "$(head -1 <<<"$L")"
grep -q ' cmd job.sh:4:f: grep -q nothing /dev/null' <<<"$L"; check $? "every command before it runs, inside functions too, as written in the script" ""
grep -q 'cmd.status status=4 .*bash -c' <<<"$L"; check $? "at io: a command that ended with a status other than 0, and the status" ""
grep -q 'script.end status=5' <<<"$L"; check $? "the script ending with its exit status, though it has an EXIT trap of its own" "$(tail -2 <<<"$L")"
! grep -rq 'hunter2\|PASSWORDX' "$T/rec"; check $? "no value is written: the secret in a variable and the one on the command line are not in the record" ""
ls "$T"/rec/*.bash.*.log >/dev/null 2>&1 && grep -q 'started_by=job\[' "$T"/rec/*.bash.*.log; check $? "a bash -c started by a recorded script is recorded, and says who started it" "$(ls "$T/rec")"
rm -rf "$T/rec"; rec events "$T/opt/frognet_semantic/x/job.sh" >/dev/null; n=$(cat "$T"/rec/*.job.*.log | grep -c 'cmd\.'); [ "$n" -le 1 ]; check $? "at events a status the script was testing (an if, a || , a grep that found nothing) is not written: only failures nothing tested" "$(cat "$T"/rec/*.job.*.log | grep 'cmd\.' | head -3)"
rm -rf "$T/rec"; got=$(rec events "$T/opt/frognet_semantic/x/dies.sh"); [ "$got" = "$(printf 'before\nexit=1')" ] && grep -q 'script.end status=1' "$T"/rec/*.dies.*.log && grep -q 'cmd.FAILED status=1 at dies.sh:4' "$T"/rec/*.dies.*.log; check $? "a script ended by set -e ends the same way, and its end and the failed command are recorded" "$got"
want=$(plain "$T/opt/frognet_semantic/x/ret.sh"); rm -rf "$T/rec"; got=$(rec io "$T/opt/frognet_semantic/x/ret.sh"); [ "$got" = "$want" ]; check $? "a script with a RETURN trap of its own runs as it did (recorded without functrace)" "$(diff <(echo "$want") <(echo "$got") | head -4)"
rm -rf "$T/rec"; got=$(rec io "$T/else/job.sh" --admin a:PASSWORDX); [ "$got" = "$(plain else/job.sh --admin a:PASSWORDX)" ] && [ ! -e "$T/rec" ]; check $? "a script that is not FrogNet's is untouched: nothing written" "$(ls "$T/rec" 2>&1 | head -2)"
# the assumption functrace rests on: no shipped script other than the ones that say so in their own text uses a RETURN or DEBUG trap from a sourced file
REPO=$(cd "$HERE/../../.." && pwd); n=$(grep -rlE '^[^#]*trap .*(RETURN|DEBUG)' "$REPO/usr/local/bin" "$REPO/opt/fdf/src/fdf-source/fdf/bin" "$HERE" 2>/dev/null | grep -v 'flight\.sh$\|test_flight_sh_oracle' | while read -r f; do head -c 3 "$f" | grep -q '^#!' || echo "$f"; done | wc -l)
[ "$n" = 0 ]; check $? "no sourced (non-executable) shell file in the tree sets a RETURN or DEBUG trap" "$n file(s)"
rm -rf "$T"
[ $ok = 1 ] && echo "ALL FLIGHT SH ORACLE CHECKPOINTS PASS" || { echo "FLIGHT SH ORACLE: FAILED"; exit 1; }
