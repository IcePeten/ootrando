<?php
// Looks a seed up in the seed log by its number, for the Spoiler Log page. It hands back only the settings strings the
// seed was made with and their verification codes: never when, by whom or how often.
$home = dirname($_SERVER['DOCUMENT_ROOT'] ?? __DIR__);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
ini_set('error_log', $home . '/ootrando-php-errors.log');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex');
header('X-Content-Type-Options: nosniff');

// When items last moved in existing seeds: the item pool update (Hookshot, Song of Time, Dampé's prizes, floor keys,
// scrub seeds), live on Dec 20, 2026 (set a little after the deploy finished, so no seed from the old code counts as
// new). A seed logged without its verification code that was made before this would get a log that doesn't match the
// game, so such seeds are only counted, never handed back. Move this forward whenever a change moves items in existing
// seeds. Seeds logged with their code don't need it: the page checks the code itself.
const ITEMS_LAST_MOVED = '2026-12-20T23:00:00-05:00';
const MOST = 8;

function reply($status, $body = null) {
    http_response_code($status);
    if ($body !== null) {
        echo json_encode($body);
    }
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    reply(405);
}
$seed = (string) ($_GET['seed'] ?? '');
if (!preg_match('/^\d{1,20}$/', $seed)) {
    reply(400);
}

$ip = $_SERVER['HTTP_CF_CONNECTING_IP'] ?? $_SERVER['REMOTE_ADDR'] ?? 'unknown';
$limiter = sys_get_temp_dir() . '/ootrando_seed_' . substr(hash('sha256', $ip . '|ootrando-seed'), 0, 10);
$recent = (is_file($limiter) && time() - filemtime($limiter) < 600) ? (int) @file_get_contents($limiter) : 0;
if ($recent >= 30) {
    reply(429);
}
@file_put_contents($limiter, (string) ($recent + 1));

$logFile = $home . '/ootrando-seed-log.jsonl';
$cutoff = strtotime(ITEMS_LAST_MOVED);
// The log writes each entry with json_encode, so a seed always appears exactly like this.
$needle = '"seed":"' . $seed . '"';
$found = [];
$old = 0;
foreach ([$logFile . '.old', $logFile] as $path) {
    $handle = is_file($path) ? @fopen($path, 'r') : false;
    if (!$handle) {
        continue;
    }
    while (($line = fgets($handle)) !== false) {
        if (strpos($line, $needle) === false) {
            continue;
        }
        $e = json_decode($line, true);
        if (!is_array($e) || (string) ($e['seed'] ?? '') !== $seed) {
            continue;
        }
        $string = (string) ($e['string'] ?? '');
        if (!preg_match('/^[A-Za-z0-9+\/]{1,8000}$/', $string)) {
            continue;
        }
        $code = (string) ($e['code'] ?? '');
        $code = preg_match('/^[0-9a-v]{5}$/', $code) ? $code : '';
        $made = strtotime((string) ($e['time'] ?? ''));
        if ($code === '' && ($made === false || $made < $cutoff)) {
            $old++;
            continue;
        }
        // Oldest first in the files: put each one last again, so the newest ends up at the end.
        $key = $string . '|' . $code;
        unset($found[$key]);
        $found[$key] = ['s' => $string, 'code' => $code];
    }
    fclose($handle);
}

reply(200, ['found' => array_slice(array_reverse(array_values($found)), 0, MOST), 'old' => $old]);
