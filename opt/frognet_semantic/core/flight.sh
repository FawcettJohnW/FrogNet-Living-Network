################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
#  See COPYRIGHT and LICENSE at the root of this tree.         #
################################################################
# core/flight.sh -- [EVERYTHING_IS_RECORDED_V1] the flight record of one bash script: the same record, line, switch and
# directory as core/flight.py (Python) and ribbit/cpp/src/flight.cpp (native) write.
#
# No script has a line for this. bash reads the file named by BASH_ENV before every script it runs; the installer puts
# BASH_ENV=/opt/frognet_semantic/core/flight.sh in /etc/environment and in the services' environment, and every recorded
# FrogNet process (Python, native, bash) hands it to its children. This file returns at once, having touched nothing,
# unless the script is FrogNet's: its file is under the roots (FROGNET_FLIGHT_ROOTS, /opt/frognet_semantic:/opt/fdf), or
# is in /usr/local/bin and says "frognet" or "/opt/fdf" in its first 4096 bytes, or it was started by a recorded FrogNet
# process (FROGNET_FLIGHT_FAMILY is set: a `bash -c ...` of one of ours).
#
#   level    what is written
#   events   the script starting (its command line, pid, parent, who started it) and ending (its exit status, how long
#            it ran); every command that FAILED: ended with a status other than 0 and was not being tested by the
#            script (not an if's or while's condition, not the left of && or ||): bash's own rule for its ERR trap
#   io       events, and every command before it runs: file, line, function, and the command AS WRITTEN IN THE SCRIPT
#            (variables not expanded: a value is never written, so a secret in a variable is never written); and
#            every status other than 0, tested or not
#   calls    the same as io
# The time a command took is the time to the next line of the same script.
#
# THE SWITCH is the first word of /etc/frognet/flight (FROGNET_FLIGHT_SWITCH; FROGNET_FLIGHT in the environment wins):
# off | events | io | calls; no file: events. A running script looks again when the second changes.
# WHERE: /var/lib/frognet/flight/<node>.<script>.<pid>.log (FROGNET_FLIGHT_DIR).
#
# What it does to the script: a DEBUG trap, an ERR trap and an EXIT trap, and functrace and errtrace (set -T -E) so that commands inside functions
# are recorded too. A script that sets its own EXIT trap keeps it: this file's line goes in front of it, with $? as
# the script's trap expects it. A script that itself uses a RETURN or DEBUG trap is recorded without functrace, since
# functrace would change when its own trap runs: its functions are then recorded as one command each.
# Nothing here can fail the script: every write is `2>/dev/null || :`, and $? and $_ are as the script left them.

[ -n "${BASH_VERSION:-}" ] || return 0 2>/dev/null || exit 0
[ -z "${__fl_on:-}" ] || return 0
case $- in *i*) return 0;; esac

__fl_ours() {
    local p=$0 r head
    case $p in /*) ;; */*) p=$PWD/$p;; *) [ -n "${FROGNET_FLIGHT_FAMILY:-}" ]; return;; esac
    local IFS=:
    for r in ${FROGNET_FLIGHT_ROOTS:-/opt/frognet_semantic:/opt/fdf}; do
        case $p in "$r"/*) return 0;; esac
    done
    case $p in /usr/local/bin/*)
        IFS= read -r -d '' -n 4096 head < "$p" 2>/dev/null
        case $head in *frognet*|*/opt/fdf*) return 0;; esac;;
    esac
    [ -n "${FROGNET_FLIGHT_FAMILY:-}" ]
}
__fl_ours || { unset -f __fl_ours; return 0; }
unset -f __fl_ours

__fl_on=1
__fl_dir=${FROGNET_FLIGHT_DIR:-/var/lib/frognet/flight}
__fl_switch=${FROGNET_FLIGHT_SWITCH:-/etc/frognet/flight}
__fl_node=${HOSTNAME:-node}; case $__fl_node in FrogNetHost.?*) __fl_node=${__fl_node#FrogNetHost.};; esac
if [ -d /run/netns ]; then for __fl_n in /run/netns/*; do      # in a named network namespace (a machine of the simulator), that name
    if [ /proc/self/ns/net -ef "$__fl_n" ]; then __fl_node=${__fl_n##*/}; __fl_node=${__fl_node//[^A-Za-z0-9_-]/-}; break; fi; done; unset __fl_n; fi
__fl_what=${0##*/}; __fl_what=${__fl_what%.sh}; __fl_what=${__fl_what%.bash}; __fl_what=${__fl_what//[^A-Za-z0-9_-]/-}; __fl_what=${__fl_what:0:40}
__fl_pid=$$
__fl_file=$__fl_dir/$__fl_node.$__fl_what.$__fl_pid.log
__fl_level=1 __fl_sec=-1 __fl_last= __fl_trapped= __fl_st=0 __fl_t0=$EPOCHREALTIME
__fl_parent=${FROGNET_FLIGHT_FAMILY:-}

__fl_read_level() {                     # the first word of the switch; the environment's FROGNET_FLIGHT wins
    local w=${FROGNET_FLIGHT:-}
    [ -n "$w" ] || { read -r w _ < "$__fl_switch" || w=events; } 2>/dev/null
    case ${w,,} in off) __fl_level=0;; io) __fl_level=2;; calls|pedantic) __fl_level=3;; *) __fl_level=1;; esac
}
__fl_say() {                            # __fl_say EVENT TEXT : one line, one write, appended
    local e=$EPOCHREALTIME
    printf '%(%Y-%m-%d %H:%M:%S)T.%s%(%z)T %s %s[%d] thr=%d %s %s\n' "${e%.*}" "${e#*.}" "${e%.*}" "$__fl_node" "$__fl_what" "$__fl_pid" "$BASHPID" "$1" "$2" >> "$__fl_file" || :
} 2>/dev/null
__fl_words() {                          # a command line as it may be written: the word after an option named for a secret is its length
    local out= a hide= low
    for a in "$@"; do
        low=${a,,}
        if [ -n "$hide" ]; then out+=" <str ${#a}>"; hide=
        else
            case $low in *pass*|*secret*|*token*|*-----begin*) case $a in -*) out+=" $a";; *) out+=" <str ${#a}>";; esac;;
                         *) out+=" ${a:0:200}";; esac
            case $low in -*key*|-*secret*|-*pass*|-*pw*|-*token*|-*mac*|-*seed*|-*verifier*|-*admin*|-*auth*|-*cred*|-*priv*) case $a in *=*) ;; *) hide=1;; esac;; esac
        fi
    done
    printf '%s' "${out# }"
}
__fl_debug() {                          # before every command: $1 the status of the one before, $2 its line, $3 the function, $4 $_
    case $3 in __fl_*) return 0;; esac  # this file's own functions (functrace reaches them from the EXIT trap)
    local st=$1
    if [ -n "$__fl_trapped" ]; then     # the script has just set a trap: if it was EXIT, ours goes in front of it again
        __fl_trapped=
        local t; t=$(builtin trap -p EXIT)
        case $t in *__fl_end*) ;; *) eval "set -- $st $2 \"\$3\" \"\$4\" $t"; __fl_chain "${7-}";; esac
    fi
    if [ "$SECONDS" != "$__fl_sec" ]; then __fl_sec=$SECONDS; local was=$__fl_level; __fl_read_level
        [ "$was" = "$__fl_level" ] || { local l=$__fl_level; __fl_level=1; __fl_say flight.level "was=$was now=$l switch=$__fl_switch"; __fl_level=$l; }; fi
    local c=$BASH_COMMAND
    case $c in trap\ *) __fl_trapped=1;; esac
    if [ "$__fl_level" -ge 1 ]; then
        # the status is the one in $? as this line was reached; the command it belongs to is the one that ran just
        # before, which is the last one recorded unless that was a ( subshell ), whose commands are on their own thr=
        if [ "$st" != 0 ] && [ "$__fl_level" -ge 2 ]; then __fl_say cmd.status "status=$st on reaching ${BASH_SOURCE[1]##*/}:$2; the last command recorded before it: ${__fl_last:-(none)}"; fi
        case ${c,,} in *pass*|*secret*|*token*|*-----begin*) c="<a command that names a secret, ${#c} characters>";; esac
        __fl_last="${BASH_SOURCE[1]##*/}:$2:${3:-main}: ${c:0:300}"
        [ "$__fl_level" -lt 2 ] || __fl_say cmd "$__fl_last"
    fi
    return 0
}
__fl_err() {                            # a command failed and nothing in the script was testing it (bash's own rule for ERR:
    # not the condition of an if or while, not the left of && or ||, not after !): $1 its status, $2 the line, $3 the function
    case $3 in __fl_*) return 0;; esac
    [ "${__fl_level:-1}" -lt 1 ] || __fl_say cmd.FAILED "status=$1 at ${BASH_SOURCE[1]##*/}:$2:${3:-main}; the last command recorded: ${__fl_last:-(none)}"
    return 0
}
__fl_ret() { return "$1"; }
__fl_chain() {                          # the script's own EXIT trap ($1; may be empty), with this file's line in front of it.
    # Its text runs exactly as it was written and with $? as it expects (the script's exit status). Under `set -e` a
    # command that only sets $? would end the trap, so the status is set on the left of || , where set -e does not look.
    if [ -z "$1" ]; then builtin trap -- '__fl_end $?' EXIT
    else builtin trap -- '__fl_end $?
if [ "$__fl_st" = 0 ]; then
'"$1"'
else __fl_ret "$__fl_st" || {
'"$1"'
}
fi' EXIT; fi
}
__fl_end() {                            # the script is ending: $1 its exit status (kept in __fl_st for the script's own trap)
    __fl_st=$1
    local e=$EPOCHREALTIME
    [ "$BASHPID" = "$__fl_pid" ] || return 0              # a subshell ending is not the script ending
    if [ "${__fl_level:-1}" -ge 1 ]; then
        [ "$__fl_st" = 0 ] || [ -z "$__fl_last" ] || __fl_say cmd.status "status=$__fl_st as the script ended; the last command recorded: $__fl_last"
        __fl_say script.end "status=$__fl_st ran_s=$((${e%.*} - ${__fl_t0%.*})) the script is exiting"
    fi
    return 0
}

{ [ -d "$__fl_dir" ] || mkdir -p "$__fl_dir"; } 2>/dev/null
__fl_read_level
__fl_l=$__fl_level; __fl_level=1
__fl_say process.start "flight-sh-v1-20261201a level=$__fl_l switch=$__fl_switch file=$__fl_file ppid=$PPID cwd=$PWD bash=$BASH_VERSION started_by=${__fl_parent:--} unit=${INVOCATION_ID:--} argv: $(__fl_words "$0" "$@")"
__fl_level=$__fl_l; unset __fl_l
export FROGNET_FLIGHT_FAMILY="$__fl_what[$__fl_pid]"
export BASH_ENV="${BASH_ENV:-${BASH_SOURCE[0]}}"

__fl_own=; [ ! -f "$0" ] || IFS= read -r -d '' __fl_own < "$0" 2>/dev/null
case $__fl_own in *trap*RETURN*|*trap*DEBUG*) ;; *) set -T;; esac      # see the header: functrace only where it cannot change the script
case $__fl_own in *trap*ERR*) ;; *) set -E; trap '__fl_err $? $LINENO "${FUNCNAME[0]-}"' ERR;; esac   # and errtrace only where the script has no ERR trap of its own
unset __fl_own
trap '__fl_end $?' EXIT
trap '__fl_debug $? $LINENO "${FUNCNAME[0]-}" "$_"' DEBUG        # "$_" last: bash leaves $_ as the script had it
