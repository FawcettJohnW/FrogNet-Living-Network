<?php
/* Copyright (C) 2016-2026 Fawcett Innovations LLC
 * SPDX-License-Identifier: GPL-2.0-only
 * See COPYRIGHT and LICENSE at the root of this tree. */
/* core/flight.php -- [EVERYTHING_IS_RECORDED_V1] the flight record of one PHP request: the same record, line, switch
 * and directory as core/flight.py (Python), ribbit/cpp/src/flight.cpp (native) and core/flight.sh (bash) write.
 *
 * No page has a line for this. PHP runs the file named by auto_prepend_file before every script; the installer puts
 *     auto_prepend_file = /opt/frognet_semantic/core/flight.php
 * in a conf.d file of each PHP on the node (apache2, cli, fpm). This file returns at once unless the script is
 * FrogNet's: under /var/www/html, /opt/fdf or /opt/frognet_semantic (FROGNET_FLIGHT_PHP_ROOTS, ':' between).
 *
 *   level    what is written
 *   events   a request that ended with a status of 400 or more, or with a PHP error, or took a second or longer
 *   io       events, and every request arriving (method, script, the names of its parameters and those values that
 *            cannot be a secret, the size of its body, who asked) and ending (status, how long, bytes of memory)
 *   calls    the same as io
 * A parameter's value is written only when it is short and neither its name nor it looks like a secret; otherwise
 * its length. A request's body is never written: only its size.
 *
 * THE SWITCH is the first word of /etc/frognet/flight (FROGNET_FLIGHT_SWITCH; FROGNET_FLIGHT wins): off | events | io
 * | calls; no file: events. WHERE: /var/lib/frognet/flight/<node>.php-<script>.<pid>.log (FROGNET_FLIGHT_DIR).
 * It can never fail the page: everything here is inside try/catch with errors silenced, and it prints nothing. */
if (!function_exists('__frognet_flight')) {
    function __frognet_flight() {
        try {
            $script = (string)($_SERVER['SCRIPT_FILENAME'] ?? '');
            if ($script === '') return;
            $real = @realpath($script) ?: $script;
            $roots = explode(':', getenv('FROGNET_FLIGHT_PHP_ROOTS') ?: '/var/www/html:/opt/fdf:/opt/frognet_semantic');
            $ours = false;
            foreach ($roots as $r) { if ($r !== '' && strncmp($real, rtrim($r, '/') . '/', strlen(rtrim($r, '/')) + 1) === 0) { $ours = true; break; } }
            if (!$ours) return;
            $w = getenv('FROGNET_FLIGHT');
            if ($w === false || $w === '') {
                $sw = getenv('FROGNET_FLIGHT_SWITCH') ?: '/etc/frognet/flight';
                $t = is_readable($sw) ? @file_get_contents($sw, false, null, 0, 32) : false;      // (no failed call: the page's error_get_last() stays as it would be)
                $w = $t === false ? 'events' : (preg_split('/\s+/', trim($t))[0] ?: 'events');
            }
            $level = ['off' => 0, 'events' => 1, 'io' => 2, 'calls' => 3, 'pedantic' => 3][strtolower($w)] ?? 1;
            if ($level < 1) return;
            $dir = getenv('FROGNET_FLIGHT_DIR') ?: '/var/lib/frognet/flight';
            $h = (string)@gethostname();
            $node = strncmp($h, 'FrogNetHost.', 12) === 0 && strlen($h) > 12 ? substr($h, 12) : $h;
            $what = 'php-' . substr(preg_replace('/[^A-Za-z0-9_-]/', '-', basename($real, '.php')), 0, 36);
            $pid = getmypid();
            $file = $dir . '/' . $node . '.' . $what . '.' . $pid . '.log';
            $req = substr(bin2hex(random_bytes(4)), 0, 8);
            $t0 = microtime(true);
            $say = function ($event, $text) use ($file, $dir, $node, $what, $pid, $req) {
                $t = microtime(true); $s = (int)floor($t);
                if (!is_dir($dir)) @mkdir($dir, 0755, true);
                if (!is_writable(is_file($file) ? $file : $dir)) return;
                @file_put_contents($file, sprintf("%s.%06d%s %s %s[%d] thr=%s %s %s\n", date('Y-m-d H:i:s', $s), (int)(($t - $s) * 1e6), date('O', $s), $node, $what, $pid, $req, $event, $text),
                                   FILE_APPEND | LOCK_EX);
            };
            $val = function ($name, $v) {
                if (is_array($v)) return '<array ' . count($v) . '>';
                $v = (string)$v; $low = strtolower((string)$name);
                foreach (['key', 'secret', 'pass', 'pw', 'token', 'mac', 'seed', 'verifier', 'admin', 'auth', 'cred', 'priv'] as $s) if (strpos($low, $s) !== false) return '<str ' . strlen($v) . '>';
                if (strlen($v) > 120 || preg_match('/pass|secret|token|-----begin/i', $v)) return '<str ' . strlen($v) . '>';
                return "'" . preg_replace('/[\x00-\x1f]/', ' ', $v) . "'";
            };
            $params = [];
            foreach ($_GET as $k => $v) $params[] = $k . '=' . $val($k, $v);
            foreach ($_POST as $k => $v) $params[] = 'post:' . $k . '=' . $val($k, $v);
            $from = ($_SERVER['REMOTE_ADDR'] ?? 'cli') . (isset($_SERVER['REMOTE_PORT']) ? ':' . $_SERVER['REMOTE_PORT'] : '');
            $head = sprintf('%s %s from=%s body_B=%d params: %s', $_SERVER['REQUEST_METHOD'] ?? 'CLI', $real, $from, (int)($_SERVER['CONTENT_LENGTH'] ?? 0), implode(' ', array_slice($params, 0, 40)));
            if ($level >= 2) $say('php.request', $head);
            register_shutdown_function(function () use ($say, $level, $t0, $head) {
                try {
                    $ms = (microtime(true) - $t0) * 1000; $st = PHP_SAPI === 'cli' ? 0 : (int)http_response_code(); $e = error_get_last();
                    $fatal = $e && in_array($e['type'], [E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR, E_USER_ERROR, E_RECOVERABLE_ERROR], true);
                    $tail = sprintf('status=%d ms=%.1f peak_memory_B=%d%s', $st, $ms, memory_get_peak_usage(), $e ? sprintf(' last_error=[%d] %s at %s:%d', $e['type'], substr(preg_replace('/\s+/', ' ', $e['message']), 0, 300), basename($e['file']), $e['line']) : '');
                    if ($level >= 2) $say('php.end', $tail);
                    elseif ($st >= 400 || $fatal || $ms >= 1000) $say($fatal ? 'php.ERROR' : ($st >= 400 ? 'php.refused' : 'php.slow'), $tail . ' | ' . $head);
                } catch (\Throwable $x) {}
            });
        } catch (\Throwable $x) {}
    }
    __frognet_flight();
}
