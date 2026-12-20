<?php
$home = dirname($_SERVER['DOCUMENT_ROOT'] ?? __DIR__);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
ini_set('error_log', $home . '/ootrando-php-errors.log');
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex');
date_default_timezone_set('America/New_York');

$file = $home . '/ootrando-seed-count.json';
$logFile = $home . '/ootrando-seed-log.jsonl';
$errorFile = $home . '/ootrando-errors.log';
$feedbackFile = $home . '/ootrando-feedback.txt';
$blank = ['total' => 0, 'days' => [], 'model_total' => 0, 'model_days' => [], 'tally' => []];

function load_counts($file, $blank) {
    $data = is_file($file) ? json_decode((string) @file_get_contents($file), true) : null;
    return is_array($data) ? $data + $blank : $blank;
}

function clean_key($k) {
    return is_string($k) && preg_match('/^[a-z0-9_]{1,40}$/', $k) ? $k : null;
}

function clean_value($v) {
    return is_string($v) && preg_match('/^[A-Za-z0-9 _.#-]{1,40}$/', $v) ? $v : null;
}

function tally(&$data, $group, $value) {
    $value = clean_value($value);
    if ($value === null) {
        return;
    }
    $seen = $data['tally'][$group] ?? [];
    if (!isset($seen[$value]) && count($seen) >= 60) {
        $value = 'Other';
    }
    $data['tally'][$group][$value] = ($seen[$value] ?? 0) + 1;
}

function clean_map($map, $limit) {
    $out = [];
    foreach (is_array($map) ? array_slice($map, 0, $limit, true) : [] as $k => $v) {
        if (($k = clean_key($k)) !== null && ($v = clean_value($v)) !== null) {
            $out[$k] = $v;
        }
    }
    return $out;
}

function log_seed($logFile, $usage, $visitor) {
    if (!is_array($usage)) {
        return;
    }
    $seed = (string) ($usage['seed'] ?? '');
    $string = (string) ($usage['string'] ?? '');
    $secs = $usage['secs'] ?? null;
    $entry = [
        'time' => date('c'),
        'seed' => preg_match('/^\d{1,20}$/', $seed) ? $seed : '',
        'preset' => clean_value($usage['preset'] ?? null) ?? '',
        'string' => preg_match('/^[A-Za-z0-9+\/]{1,8000}$/', $string) ? $string : '',
        // The verification code, as five characters: seed.php hands it back so the Spoiler Log page can tell when the
        // randomizer would place this seed's items somewhere else now.
        'code' => preg_match('/^[0-9a-v]{5}$/', (string) ($usage['code'] ?? '')) ? (string) $usage['code'] : '',
        'secs' => is_numeric($secs) ? round(min(max((float) $secs, 0), 3600), 1) : null,
        'settings' => clean_map($usage['settings'] ?? null, 150),
        'cosmetics' => clean_map($usage['cosmetics'] ?? null, 60),
        'models' => clean_map($usage['models'] ?? null, 10),
        'lang' => preg_match('/^[a-zA-Z]{2,3}(-[a-zA-Z]{2,4})?$/', (string) ($usage['lang'] ?? '')) ? strtolower($usage['lang']) : '',
        'visitor' => $visitor,
    ];
    if (is_file($logFile) && filesize($logFile) > 5 * 1024 * 1024) {
        @rename($logFile, $logFile . '.old');
    }
    if (@file_put_contents($logFile, json_encode($entry) . "\n", FILE_APPEND | LOCK_EX) !== false) {
        @chmod($logFile, 0600);
    }
}

function record(&$data, $usage, $known) {
    $today = date('Y-m-d');
    $data['total']++;
    $data['days'][$today] = ($data['days'][$today] ?? 0) + 1;
    if (!is_array($usage)) {
        return;
    }
    tally($data, 'preset', $usage['preset'] ?? null);
    foreach (['settings' => 'setting:', 'cosmetics' => 'cosmetic:'] as $field => $prefix) {
        $values = is_array($usage[$field] ?? null) ? array_slice($usage[$field], 0, 150, true) : [];
        foreach ($values as $k => $v) {
            // Only keys the site really has, so a crafted request can't grow the file without limit.
            if (($k = clean_key($k)) !== null && isset($known[$field][$k])) {
                tally($data, $prefix . $k, $v);
            }
        }
    }
    $models = is_array($usage['models'] ?? null) ? array_slice($usage['models'], 0, 10, true) : [];
    $used = 0;
    foreach ($models as $k => $ext) {
        if (($k = clean_key($k)) !== null) {
            tally($data, 'model', $k);
            tally($data, 'model_type', $ext);
            $used++;
        }
    }
    tally($data, 'models_per_seed', (string) $used);
    if ($used > 0) {
        $data['model_total']++;
        $data['model_days'][$today] = ($data['model_days'][$today] ?? 0) + 1;
    }
}

$method = $_SERVER['REQUEST_METHOD'] ?? '';

if ($method === 'POST') {
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    $selfHost = preg_replace('/:\d+$/', '', strtolower($_SERVER['HTTP_HOST'] ?? ''));
    if ($origin !== '' && strtolower(parse_url($origin, PHP_URL_HOST) ?? '') !== $selfHost) {
        http_response_code(403);
        exit;
    }
    $ip = $_SERVER['HTTP_CF_CONNECTING_IP'] ?? $_SERVER['REMOTE_ADDR'] ?? 'unknown';
    $limiter = sys_get_temp_dir() . '/ootrando_count_' . substr(hash('sha256', $ip . '|ootrando-count'), 0, 10);
    $recent = (is_file($limiter) && time() - filemtime($limiter) < 3600) ? (int) @file_get_contents($limiter) : 0;
    if ($recent >= 20) {
        http_response_code(204);
        exit;
    }
    @file_put_contents($limiter, (string) ($recent + 1));

    $body = (string) file_get_contents('php://input', false, null, 0, 16384);
    $usage = $body !== '' ? json_decode($body, true) : null;

    $postMeta = json_decode((string) base64_decode('{{STATS_META}}', true), true) ?: [];
    $known = ['settings' => $postMeta['settings'] ?? [], 'cosmetics' => $postMeta['cosmetics'] ?? []];
    $handle = @fopen($file, 'c+');
    if ($handle && flock($handle, LOCK_EX)) {
        $raw = stream_get_contents($handle) ?: '';
        $data = json_decode($raw, true);
        // A file that has content but won't decode is damaged (for example a full disk cut it short). Leave it
        // alone instead of starting over from zero, so the all-time totals can still be recovered by hand.
        if (is_array($data) || trim($raw) === '') {
            $data = is_array($data) ? $data + $blank : $blank;
            record($data, $usage, $known);
            $out = json_encode($data);
            if ($out !== false) {
                ftruncate($handle, 0);
                rewind($handle);
                fwrite($handle, $out);
                fflush($handle);
            }
        } else {
            error_log('ootrando: seed count file could not be decoded, left untouched');
        }
        flock($handle, LOCK_UN);
    }
    if ($handle) {
        fclose($handle);
        @chmod($file, 0600);
    }
    log_seed($logFile, $usage, substr(hash('sha256', $ip . '|ootrando'), 0, 10));
    http_response_code(204);
    exit;
}

$hash = is_file(__DIR__ . '/count-key.php') ? (include __DIR__ . '/count-key.php') : '';
$key = (string) ($_GET['key'] ?? '');
if ($method !== 'GET' || !is_string($hash) || $hash === '' || !hash_equals($hash, hash('sha256', $key))) {
    http_response_code(404);
    exit;
}

$meta = json_decode((string) base64_decode('{{STATS_META}}', true), true) ?: [];
$settingMeta = $meta['settings'] ?? [];
$cosmeticMeta = $meta['cosmetics'] ?? [];
$groupNames = $meta['groups'] ?? [];
$characters = ['link_child' => 'Young Link', 'link_adult' => 'Adult Link', 'zelda' => 'Young Zelda', 'impa' => 'Impa', 'navi' => 'Navi'];
$steps = [
    'engine-load' => 'Loading the randomizer',
    'open-game' => 'Opening a .nup file',
    'open-folder' => 'Opening a RomFS folder',
    'folder-picker' => 'Choosing a folder',
    'folder-version' => 'Unknown game version',
    'folder-missing' => 'RomFS folder missing files',
    'unsupported-format' => 'Unsupported file type',
    'generate' => 'Making the seed',
    'settings-string' => 'Pasting a settings string',
    'feedback' => 'Sending feedback',
    'page' => 'Page script error',
    'promise' => 'Page script error',
    'blocked' => 'Blocked by the browser',
];
$loadSteps = ['engine-load', 'open-game', 'open-folder', 'folder-picker', 'folder-version', 'folder-missing', 'unsupported-format'];

$ranges = ['1' => 'Today', '7' => '7 days', '30' => '30 days', '90' => '90 days', 'all' => 'All time'];
$range = (string) ($_GET['range'] ?? '30');
$range = array_key_exists($range, $ranges) ? $range : '30';
$today = strtotime('today');
$span = $range === 'all' ? null : (int) $range;
$since = $span ? strtotime('-' . ($span - 1) . ' days', $today) : 0;
$prevSince = $span ? strtotime("-$span days", $since) : null;

function h($s) {
    return htmlspecialchars((string) $s, ENT_QUOTES);
}

function nice($s) {
    return ucwords(str_replace('_', ' ', (string) $s));
}

function pct($n, $of) {
    return $of > 0 ? round(100 * $n / $of) . '%' : '0%';
}

function meter($n, $of) {
    $w = $of > 0 ? round(100 * $n / $of, 1) : 0;
    return '<span class="meter"><i style="width:' . $w . '%"></i></span>';
}

function quantile($values, $q) {
    if (!$values) {
        return null;
    }
    sort($values);
    return $values[(int) floor(($q) * (count($values) - 1))];
}

function lines_of($path) {
    $out = [];
    foreach ([$path . '.old', $path] as $p) {
        if (is_file($p)) {
            $out = array_merge($out, @file($p, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) ?: []);
        }
    }
    return $out;
}

function entries_of($path) {
    $text = '';
    foreach ([$path . '.old', $path] as $p) {
        if (is_file($p)) {
            $text .= (string) @file_get_contents($p);
        }
    }
    $text = str_replace("\r\n", "\n", $text);
    preg_match_all('/^=+ (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC =+$(.*?)(?=^=+ \d{4}-|\z)/ms', $text, $found, PREG_SET_ORDER);
    $out = [];
    foreach ($found as $x) {
        $e = ['ts' => strtotime($x[1] . ' UTC')];
        preg_match_all('/^([A-Za-z]+):[ \t]*(.*)$/m', $x[2], $fields, PREG_SET_ORDER);
        foreach ($fields as $kv) {
            $k = strtolower($kv[1]);
            if (!isset($e[$k])) {
                $e[$k] = trim($kv[2]);
            }
        }
        if (preg_match('/^Details:\n((?:  .*\n?)+)/m', $x[2], $d)) {
            $e['details'] = rtrim(preg_replace('/^  /m', '', $d[1]));
        }
        $out[] = $e;
    }
    return $out;
}

function value_label($meta, $key, $value) {
    if (isset($meta[$key]['options'][$value])) {
        return $meta[$key]['options'][$value];
    }
    if ($value === 'true' || $value === 'false') {
        return $value === 'true' ? 'On' : 'Off';
    }
    return nice($value);
}

function changed_settings($e, $meta) {
    $out = [];
    foreach ($e['settings'] ?? [] as $k => $v) {
        $d = $meta[$k]['default'] ?? null;
        if ($d !== null && (string) $v !== (string) $d) {
            $out[$k] = (string) $v;
        }
    }
    return $out;
}

function changed_cosmetics($e, $meta) {
    $out = [];
    foreach ($e['cosmetics'] ?? [] as $k => $v) {
        $d = $meta[$k]['default'] ?? null;
        if ($d === null || strcasecmp(str_replace('_', ' ', (string) $v), $d) !== 0) {
            $out[$k] = (string) $v;
        }
    }
    return $out;
}

function delta($cur, $prev) {
    if ($prev === null) {
        return '';
    }
    if ($prev == 0) {
        return $cur > 0 ? '<span class="up">new</span>' : '';
    }
    $d = round(100 * ($cur - $prev) / $prev);
    return '<span class="' . ($d >= 0 ? 'up' : 'down') . '">' . ($d >= 0 ? '+' : '') . $d . '%</span> vs ' . ($GLOBALS['range'] === '1' ? 'yesterday' : 'the period before');
}

function columns($series, $max, $titles) {
    $out = '';
    foreach ($titles as $i => $title) {
        $segs = '';
        foreach ($series as $class => $values) {
            $v = $values[$i] ?? 0;
            if ($v > 0 && $max > 0) {
                $segs .= '<i class="' . $class . '" style="height:' . round(100 * $v / $max, 2) . '%"></i>';
            }
        }
        $out .= '<div class="col" title="' . h($title) . '">' . $segs . '</div>';
    }
    return $out;
}

$data = load_counts($file, $blank);
$days = $data['days'];

$allSeeds = [];
foreach (lines_of($logFile) as $line) {
    $e = json_decode($line, true);
    if (is_array($e) && ($t = strtotime($e['time'] ?? ''))) {
        $e['ts'] = $t;
        $allSeeds[] = $e;
    }
}
$seeds = array_values(array_filter($allSeeds, fn($e) => $e['ts'] >= $since));
$logStart = $allSeeds ? $allSeeds[0]['ts'] : null;

$errors = array_values(array_filter(entries_of($errorFile), fn($e) => $e['ts'] >= $since));
$feedback = array_values(array_filter(entries_of($feedbackFile), fn($e) => $e['ts'] >= $since));

$daySum = function ($from, $to) use ($days) {
    $n = 0;
    foreach ($days as $day => $count) {
        $t = strtotime($day);
        if ($t >= $from && $t < $to) {
            $n += $count;
        }
    }
    return $n;
};
$made = $daySum($since, PHP_INT_MAX);
$madePrev = $prevSince !== null ? $daySum($prevSince, $since) : null;
$firstDay = $days ? strtotime(min(array_keys($days))) : $today;
$dayCount = max(1, (int) round(($today - max($since, $firstDay)) / 86400) + 1);

$fails = array_values(array_filter($errors, fn($e) => ($e['where'] ?? '') === 'generate'));
$failRate = ($made + count($fails)) > 0 ? count($fails) / ($made + count($fails)) : 0;
$loadErrors = array_values(array_filter($errors, fn($e) => in_array($e['where'] ?? '', $loadSteps, true)));
$loadVisitors = count(array_unique(array_map(fn($e) => $e['visitor'] ?? '', $loadErrors)));

$stuck = [];
foreach ($loadErrors as $e) {
    $v = $e['visitor'] ?? '';
    $s = &$stuck[$v];
    $s['first'] = min($s['first'] ?? PHP_INT_MAX, $e['ts']);
    $s['last'] = max($s['last'] ?? 0, $e['ts']);
    $s['n'] = ($s['n'] ?? 0) + 1;
    $s['msgs'][mb_substr($e['error'] ?? 'No message', 0, 220)] = true;
    $s['browser'] = $e['browser'] ?? '';
    $s['lang'] = $e['language'] ?? '';
    $s['game'] = $e['game'] ?? ($s['game'] ?? '');
    unset($s);
}
$seedsByVisitor = [];
foreach ($allSeeds as $e) {
    if (!empty($e['visitor'])) {
        $seedsByVisitor[$e['visitor']][] = $e['ts'];
    }
}
foreach ($stuck as $v => &$s) {
    $after = array_filter($seedsByVisitor[$v] ?? [], fn($t) => $t >= $s['first']);
    $s['seeds'] = count($after);
}
unset($s);
uasort($stuck, fn($a, $b) => $b['last'] <=> $a['last']);

$secs = array_values(array_filter(array_map(fn($e) => $e['secs'] ?? null, $seeds), 'is_numeric'));
$withModels = count(array_filter($seeds, fn($e) => !empty($e['models'])));
$changeCounts = array_map(fn($e) => count(changed_settings($e, $settingMeta)), $seeds);
$changedAny = count(array_filter($changeCounts));
$seedNumbers = array_count_values(array_filter(array_map(fn($e) => $e['seed'] ?? '', $seeds)));
$repeated = count(array_filter($seedNumbers, fn($n) => $n > 1));
$logicReports = count(array_filter($feedback, fn($e) => ($e['type'] ?? '') === 'Logic Problem'));
$noEmailLogic = count(array_filter($feedback, fn($e) => ($e['type'] ?? '') === 'Logic Problem' && ($e['email'] ?? '') === '(not given)'));

$chartDays = $span ?? min(90, $dayCount);
$chartStart = strtotime('-' . ($chartDays - 1) . ' days', $today);
$failDays = [];
foreach ($fails as $e) {
    $failDays[date('Y-m-d', $e['ts'])] = ($failDays[date('Y-m-d', $e['ts'])] ?? 0) + 1;
}
$okSeries = $modelSeries = $failSeries = $dayTitles = [];
$dayMax = 0;
for ($i = 0; $i < $chartDays; $i++) {
    $d = date('Y-m-d', strtotime("+$i days", $chartStart));
    $total = $days[$d] ?? 0;
    $m = min($total, $data['model_days'][$d] ?? 0);
    $f = $failDays[$d] ?? 0;
    $modelSeries[] = $m;
    $okSeries[] = $total - $m;
    $failSeries[] = $f;
    $dayMax = max($dayMax, $total + $f);
    $dayTitles[] = date('D M j', strtotime($d)) . ": $total seed" . ($total === 1 ? '' : 's') . ($m ? ", $m with models" : '') . ($f ? ", $f failed" : '');
}

$daily = [];
for ($i = $chartDays - 1; $i >= 0; $i--) {
    $d = date('Y-m-d', strtotime("+$i days", $chartStart));
    $daily[$d] = ['seeds' => $days[$d] ?? 0, 'models' => $data['model_days'][$d] ?? 0, 'failed' => $failDays[$d] ?? 0,
                  'errors' => 0, 'people' => [], 'feedback' => 0, 'secs' => []];
}
foreach ($errors as $e) {
    $d = date('Y-m-d', $e['ts']);
    if (isset($daily[$d]) && !in_array($e['where'] ?? '', ['generate', 'blocked'], true)) {
        $daily[$d]['errors']++;
        $daily[$d]['people'][$e['visitor'] ?? ''] = true;
    }
}
foreach ($feedback as $e) {
    $d = date('Y-m-d', $e['ts']);
    if (isset($daily[$d])) {
        $daily[$d]['feedback']++;
    }
}
foreach ($seeds as $e) {
    $d = date('Y-m-d', $e['ts']);
    if (isset($daily[$d]) && is_numeric($e['secs'] ?? null)) {
        $daily[$d]['secs'][] = $e['secs'];
    }
}

$hours = array_fill(0, 24, 0);
$weekdays = array_fill(0, 7, 0);
foreach ($seeds as $e) {
    $hours[(int) date('G', $e['ts'])]++;
    $weekdays[(int) date('N', $e['ts']) - 1]++;
}
$hourTitles = array_map(fn($hr) => date('g A', mktime($hr, 0, 0)) . ': ' . $hours[$hr] . ' seeds', range(0, 23));
$weekNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
$weekTitles = array_map(fn($i) => $weekNames[$i] . ': ' . $weekdays[$i] . ' seeds', range(0, 6));
$peakHour = $seeds ? array_search(max($hours), $hours) : null;
$peakDay = $seeds ? array_search(max($weekdays), $weekdays) : null;

$setStats = [];
foreach ($seeds as $e) {
    foreach ($e['settings'] ?? [] as $k => $v) {
        $setStats[$k]['seen'] = ($setStats[$k]['seen'] ?? 0) + 1;
    }
    foreach (changed_settings($e, $settingMeta) as $k => $v) {
        $setStats[$k]['changed'] = ($setStats[$k]['changed'] ?? 0) + 1;
        $setStats[$k]['values'][$v] = ($setStats[$k]['values'][$v] ?? 0) + 1;
    }
}
$changedRows = array_filter($setStats, fn($s) => !empty($s['changed']));
uasort($changedRows, fn($a, $b) => ($b['changed'] / $b['seen']) <=> ($a['changed'] / $a['seen']));
$untouched = [];
foreach ($setStats as $k => $s) {
    if (empty($s['changed']) && isset($settingMeta[$k]['default'])) {
        $untouched[] = $k;
    }
}

$presets = array_count_values(array_map(fn($e) => ($e['preset'] ?? '') ?: 'Custom', $seeds));
arsort($presets);

$langNames = ['en' => 'English', 'fr' => 'French', 'es' => 'Spanish', 'de' => 'German', 'it' => 'Italian', 'pt' => 'Portuguese',
    'nl' => 'Dutch', 'ru' => 'Russian', 'pl' => 'Polish', 'ja' => 'Japanese', 'ko' => 'Korean',
    'zh-hans' => 'Chinese (Simplified)', 'zh-hant' => 'Chinese (Traditional)'];
$langs = array_count_values(array_map(fn($e) => $langNames[$e['lang'] ?? ''] ?? (($e['lang'] ?? '') ?: 'English'), $seeds));
arsort($langs);

$cosStats = [];
$cosAny = 0;
foreach ($seeds as $e) {
    $c = changed_cosmetics($e, $cosmeticMeta);
    if ($c) {
        $cosAny++;
    }
    foreach ($c as $k => $v) {
        $cosStats[$k]['n'] = ($cosStats[$k]['n'] ?? 0) + 1;
        $cosStats[$k]['values'][$v] = ($cosStats[$k]['values'][$v] ?? 0) + 1;
    }
}
uasort($cosStats, fn($a, $b) => $b['n'] <=> $a['n']);

$modelChars = $modelTypes = [];
foreach ($seeds as $e) {
    foreach ($e['models'] ?? [] as $k => $ext) {
        $modelChars[$k] = ($modelChars[$k] ?? 0) + 1;
        $modelTypes[$ext] = ($modelTypes[$ext] ?? 0) + 1;
    }
}
arsort($modelChars);
arsort($modelTypes);

$stepRows = [];
foreach ($errors as $e) {
    $w = $e['where'] ?? 'unknown';
    $label = $steps[$w] ?? nice($w);
    $stepRows[$label]['n'] = ($stepRows[$label]['n'] ?? 0) + 1;
    $stepRows[$label]['visitors'][$e['visitor'] ?? ''] = true;
    $stepRows[$label]['last'] = max($stepRows[$label]['last'] ?? 0, $e['ts']);
}
uasort($stepRows, fn($a, $b) => $b['n'] <=> $a['n']);

$failMessages = [];
foreach ($fails as $e) {
    $msg = preg_replace('/\d+/', '#', mb_substr($e['error'] ?? 'No message', 0, 160));
    $failMessages[$msg]['n'] = ($failMessages[$msg]['n'] ?? 0) + 1;
    $failMessages[$msg]['last'] = max($failMessages[$msg]['last'] ?? 0, $e['ts']);
    $failMessages[$msg]['seed'] = $e['seed'] ?? '';
}
uasort($failMessages, fn($a, $b) => $b['n'] <=> $a['n']);

function browser_of($ua) {
    foreach (['Edg/' => 'Edge', 'OPR/' => 'Opera', 'Firefox/' => 'Firefox', 'CriOS' => 'Chrome iOS', 'Chrome/' => 'Chrome', 'Safari/' => 'Safari'] as $needle => $name) {
        if (strpos((string) $ua, $needle) !== false) {
            $os = preg_match('/Android|iPhone|iPad|Windows|Mac OS|Linux|CrOS/', (string) $ua, $m) ? $m[0] : '';
            return trim("$name $os");
        }
    }
    return 'Other';
}

$stepMessages = [];
foreach ($errors as $e) {
    $w = $e['where'] ?? 'unknown';
    if ($w === 'generate') {
        continue;
    }
    $label = $steps[$w] ?? nice($w);
    $msg = preg_replace('/\d+/', '#', mb_substr(($e['error'] ?? 'No message') . (isset($e['source']) && $w === 'blocked' ? ' ' . $e['source'] : ''), 0, 200));
    $row = &$stepMessages[$label][$msg];
    $row['n'] = ($row['n'] ?? 0) + 1;
    $row['visitors'][$e['visitor'] ?? ''] = true;
    if ($e['ts'] >= ($row['last'] ?? 0)) {
        $row['latest'] = $e;
    }
    $row['last'] = max($row['last'] ?? 0, $e['ts']);
    $row['browsers'][browser_of($e['browser'] ?? '')] = ($row['browsers'][browser_of($e['browser'] ?? '')] ?? 0) + 1;
    if (!empty($e['file'])) {
        $row['files'][preg_replace('/[\d.]+ GB/', '', $e['file'])] = true;
    }
    unset($row);
}
foreach ($stepMessages as &$list) {
    uasort($list, fn($a, $b) => $b['n'] <=> $a['n']);
}
unset($list);
uksort($stepMessages, fn($a, $b) => array_search($a, array_keys($stepRows)) <=> array_search($b, array_keys($stepRows)));

$feedbackTypes = array_count_values(array_map(fn($e) => $e['type'] ?? 'Feedback', $feedback));
arsort($feedbackTypes);

$recent = array_reverse(array_slice($seeds, -60));
$rangeLabel = $range === 'all' ? 'all time' : ($range === '1' ? 'today' : 'the last ' . $ranges[$range]);

header('Content-Type: text/html; charset=utf-8');
?><!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Seed stats</title>
<style>
:root { --paper: #f3ead6; --paper-3: #fbf6ea; --ink: #2b251c; --muted: #6b604e; --rule: #c7b48c; --green: #2e5a3b; --green-2: #6f9a6a; --gold: #8a6620; --red: #a8432f; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1180px; margin: 0 auto; padding: 28px 28px 60px; }
h1, h2 { font-family: "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif; font-weight: 400; }
h1 { font-size: 30px; margin: 0; }
h2 { font-size: 22px; margin: 0 0 2px; }
h3 { font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin: 18px 0 6px; font-weight: 600; }
.head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; border-bottom: 1px solid var(--rule); padding-bottom: 14px; }
.head p { margin: 4px 0 0; color: var(--muted); font-size: 13.5px; }
.ranges { display: flex; gap: 4px; }
.ranges a { padding: 5px 12px; border: 1px solid var(--rule); border-radius: 6px; color: var(--ink); text-decoration: none; font-size: 14px; background: var(--paper-3); }
.ranges a.on { background: var(--green); border-color: var(--green); color: #fff; }
.kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 12px; margin: 20px 0 8px; }
.kpi { background: var(--paper-3); border: 1px solid var(--rule); border-radius: 8px; padding: 12px 14px; }
.kpi b { display: block; font-size: 28px; font-weight: 600; line-height: 1.2; font-variant-numeric: tabular-nums; }
.kpi .label { font-size: 13.5px; color: var(--ink); }
.kpi .sub { font-size: 12.5px; color: var(--muted); }
.up { color: var(--green); font-weight: 600; }
.down { color: var(--red); font-weight: 600; }
.warn b { color: var(--red); }
section { margin-top: 30px; }
section > .why { margin: 0 0 12px; color: var(--muted); font-size: 13.5px; max-width: 760px; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 24px 32px; }
.card { background: var(--paper-3); border: 1px solid var(--rule); border-radius: 8px; padding: 14px 16px; }
.card + .card, .grid2 + .card { margin-top: 14px; }
.bad { color: var(--red); }
details.older > summary { cursor: pointer; margin: 10px 0 6px; font-size: 14px; color: var(--muted, #6b5f48); }
.chart { display: flex; align-items: flex-end; gap: 2px; height: 170px; border-bottom: 1px solid var(--ink); padding-top: 6px; }
.chart.short { height: 110px; }
.chart .col { flex: 1; height: 100%; display: flex; flex-direction: column-reverse; min-width: 3px; }
.chart .col:hover { background: rgba(138, 102, 32, .12); }
.chart i { display: block; width: 100%; }
.chart .model { background: var(--green); }
.chart .ok { background: var(--green-2); }
.chart .fail { background: var(--red); }
.chart .one { background: var(--gold); }
.axis { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-top: 4px; }
.legend { display: flex; gap: 16px; font-size: 12.5px; color: var(--muted); margin-top: 8px; flex-wrap: wrap; }
.legend span::before { content: ""; display: inline-block; width: 10px; height: 10px; margin-right: 6px; vertical-align: -1px; background: var(--c); }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th { text-align: left; font-weight: 600; font-size: 12.5px; color: var(--muted); border-bottom: 1px solid var(--ink); padding: 5px 8px; }
td { padding: 6px 8px; border-bottom: 1px solid #e3d6b8; vertical-align: top; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
td.dim { color: var(--muted); }
.meter { display: inline-block; width: 90px; height: 8px; background: #e6dbc1; border-radius: 4px; vertical-align: middle; margin-right: 8px; overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--green-2); }
.empty { color: var(--muted); font-style: italic; margin: 6px 0; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { background: #efe4c9; border: 1px solid var(--rule); border-radius: 12px; padding: 1px 9px; font-size: 13px; }
details.err summary { cursor: pointer; list-style: none; }
details.err summary::-webkit-details-marker { display: none; }
.err-info { margin: 8px 0 4px; font-size: 13px; line-height: 1.5; word-break: break-word; }
.err-info pre { white-space: pre-wrap; max-height: 320px; overflow: auto; background: #f6eedb; padding: 8px; margin: 6px 0 0; font-size: 12px; }
details.seed { border-bottom: 1px solid #e3d6b8; }
details.seed summary { display: grid; grid-template-columns: 130px 120px 110px 1fr 70px; gap: 12px; padding: 7px 8px; cursor: pointer; list-style: none; font-size: 14px; }
details.seed summary::-webkit-details-marker { display: none; }
details.seed summary:hover { background: #f6eedb; }
details.seed[open] summary { background: #f6eedb; }
.seed-body { padding: 8px 8px 16px; }
.seed-body textarea { width: 100%; font: 12px ui-monospace, Consolas, monospace; background: #fff; border: 1px solid var(--rule); padding: 6px; resize: vertical; }
.seeds-head { display: grid; grid-template-columns: 130px 120px 110px 1fr 70px; gap: 12px; padding: 5px 8px; font-size: 12.5px; font-weight: 600; color: var(--muted); border-bottom: 1px solid var(--ink); }
.foot { margin-top: 36px; color: var(--muted); font-size: 13px; }
@media (max-width: 700px) { .grid2 { grid-template-columns: 1fr; } details.seed summary, .seeds-head { grid-template-columns: 110px 1fr 60px; } .hide-sm { display: none; } }
</style>
</head>
<body>
<main>
<div class="head">
  <div>
    <h1>Seed stats</h1>
    <p>ootrando.com &middot; Times are Eastern &middot; Updated <?= h(date('M j, g:i A')) ?></p>
  </div>
  <nav class="ranges"><?php foreach ($ranges as $r => $label): ?><a href="?key=<?= h(rawurlencode($key)) ?>&amp;range=<?= h($r) ?>" class="<?= (string) $r === $range ? 'on' : '' ?>"><?= h($label) ?></a><?php endforeach; ?></nav>
</div>

<div class="kpis">
  <div class="kpi"><span class="label">Seeds made</span><b><?= (int) $made ?></b><span class="sub"><?= $span ? delta($made, $madePrev) : (int) $data['total'] . ' all time' ?></span></div>
  <div class="kpi"><span class="label">Seeds per day</span><b><?= h(number_format($made / $dayCount, 1)) ?></b><span class="sub">Busiest: <?= $peakDay !== null ? h($weekNames[$peakDay]) . ', around ' . h(date('g A', mktime($peakHour, 0, 0))) : 'not enough data' ?></span></div>
  <div class="kpi <?= $failRate >= 0.1 ? 'warn' : '' ?>"><span class="label">Seeds that failed to build</span><b><?= h(pct(count($fails), $made + count($fails))) ?></b><span class="sub"><?= count($fails) ?> failed, <?= (int) $made ?> finished</span></div>
  <div class="kpi <?= $loadVisitors > 0 ? 'warn' : '' ?>"><span class="label">Stuck before making a seed</span><b><?= (int) $loadVisitors ?></b><span class="sub">people who hit an error loading the game</span></div>
  <div class="kpi"><span class="label">Build time</span><b><?= $secs ? h(round(quantile($secs, 0.5))) . 's' : '&ndash;' ?></b><span class="sub"><?= $secs ? 'median, slowest 10% take ' . h(round(quantile($secs, 0.9))) . 's or more' : 'starts showing on new seeds' ?></span></div>
  <div class="kpi"><span class="label">Changed the settings</span><b><?= h(pct($changedAny, count($seeds))) ?></b><span class="sub"><?= $seeds ? h(number_format(array_sum($changeCounts) / count($seeds), 1)) . ' settings changed per seed on average' : 'no seeds yet' ?></span></div>
  <div class="kpi"><span class="label">Used the Model Loader</span><b><?= h(pct($withModels, count($seeds))) ?></b><span class="sub"><?= (int) $withModels ?> seeds with custom models</span></div>
  <div class="kpi"><span class="label">Seed numbers made twice or more</span><b><?= (int) $repeated ?></b><span class="sub">shared seeds, races, or rebuilds</span></div>
  <div class="kpi <?= $noEmailLogic > 0 ? 'warn' : '' ?>"><span class="label">Logic reports</span><b><?= (int) $logicReports ?></b><span class="sub"><?= (int) $noEmailLogic ?> with no email, answer on Logic Help</span></div>
</div>

<section>
  <h2>Seeds per day</h2>
  <p class="why">Watch for drops after an update. A red cap means some people tried to make a seed that day and it failed.</p>
  <div class="card">
    <div class="chart"><?= columns(['model' => $modelSeries, 'ok' => $okSeries, 'fail' => $failSeries], $dayMax, $dayTitles) ?></div>
    <div class="axis"><span><?= h(date('M j', $chartStart)) ?></span><span>Busiest day: <?= (int) max($okSeries ? array_map(fn($a, $b) => $a + $b, $okSeries, $modelSeries) : [0]) ?></span><span><?= h(date('M j', $today)) ?></span></div>
    <div class="legend"><span style="--c: var(--green-2)">Seeds</span><span style="--c: var(--green)">With custom models</span><span style="--c: var(--red)">Failed to build</span></div>
  </div>
  <div class="card">
    <h3>Day by day</h3>
    <?php
    $dayRow = function ($d, $r) {
        $q = quantile($r['secs'], 0.5);
        return '<tr><td>' . h(date('D M j', strtotime($d))) . '</td><td class="n">' . (int) $r['seeds'] . '</td><td class="n">' . (int) $r['models']
            . '</td><td class="n">' . ($r['failed'] ? '<b class="bad">' . (int) $r['failed'] . '</b>' : '0') . '</td><td class="n">' . (int) $r['errors']
            . '</td><td class="n">' . count($r['people']) . '</td><td class="n">' . (int) $r['feedback'] . '</td><td class="n dim">'
            . ($q !== null ? h(round($q) . 's') : '') . '</td></tr>';
    };
    $head = '<tr><th>Day</th><th class="n">Seeds</th><th class="n">With models</th><th class="n">Failed</th><th class="n">Other errors</th><th class="n">People with errors</th><th class="n">Feedback</th><th class="n">Median build</th></tr>';
    $recentDays = array_slice($daily, 0, 14, true);
    $olderDays = array_slice($daily, 14, null, true);
    ?>
    <table><?= $head ?><?php foreach ($recentDays as $d => $r) { echo $dayRow($d, $r); } ?></table>
    <?php if ($olderDays): ?>
    <details class="older"><summary>Older days (<?= count($olderDays) ?>)</summary>
      <table><?= $head ?><?php foreach ($olderDays as $d => $r) { echo $dayRow($d, $r); } ?></table>
    </details>
    <?php endif; ?>
    <p class="why">Other errors leave out failed builds and browser blocks. People with errors counts different visitors who hit any of those that day.</p>
  </div>
</section>

<section class="grid2">
  <div>
    <h2>Time of day</h2>
    <p class="why">When people make seeds, Eastern time. Good times to post updates or run events.</p>
    <div class="card">
      <div class="chart short"><?= columns(['one' => $hours], max($hours) ?: 1, $hourTitles) ?></div>
      <div class="axis"><span>12 AM</span><span>6 AM</span><span>12 PM</span><span>6 PM</span><span>11 PM</span></div>
    </div>
  </div>
  <div>
    <h2>Day of week</h2>
    <p class="why">Which days get the most seeds.</p>
    <div class="card">
      <div class="chart short"><?= columns(['one' => $weekdays], max($weekdays) ?: 1, $weekTitles) ?></div>
      <div class="axis"><?php foreach ($weekNames as $n): ?><span><?= h($n) ?></span><?php endforeach; ?></div>
    </div>
  </div>
</section>

<section>
  <h2>Where people run into trouble</h2>
  <p class="why">Every error the site reported in <?= h($rangeLabel) ?>, by the step it happened on. Problems before "Making the seed" are people who left without a seed.</p>
  <div class="grid2">
    <div class="card">
      <h3>By step</h3>
      <?php if (!$stepRows): ?><p class="empty">No errors reported.</p><?php else: ?>
      <table><tr><th>Step</th><th class="n">Errors</th><th class="n">People</th><th class="n">Last seen</th></tr>
      <?php foreach ($stepRows as $label => $r): ?><tr><td><?= h($label) ?></td><td class="n"><?= (int) $r['n'] ?></td><td class="n"><?= count($r['visitors']) ?></td><td class="n dim"><?= h(date('M j', $r['last'])) ?></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
    <div class="card">
      <h3>Why seeds failed to build</h3>
      <?php if (!$failMessages): ?><p class="empty">No failed seeds.</p><?php else: ?>
      <table><tr><th>Error</th><th class="n">Times</th><th class="n">Last seen</th></tr>
      <?php foreach (array_slice($failMessages, 0, 10, true) as $msg => $r): ?><tr><td><?= h($msg) ?><?= $r['seed'] !== '' ? ' <span class="dim">(seed ' . h($r['seed']) . ')</span>' : '' ?></td><td class="n"><?= (int) $r['n'] ?></td><td class="n dim"><?= h(date('M j', $r['last'])) ?></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
  </div>
  <?php if ($stepMessages): ?>
  <div class="card">
    <h3>What each error says</h3>
    <table><tr><th>Message</th><th>Browsers</th><th class="n">Times</th><th class="n">People</th><th class="n">Last seen</th></tr>
    <?php foreach ($stepMessages as $label => $list): ?>
      <tr><td colspan="5"><b><?= h($label) ?></b></td></tr>
      <?php foreach (array_slice($list, 0, 8, true) as $msg => $r): arsort($r['browsers']); ?>
      <?php $x = $r['latest'] ?? []; $info = array_filter(['Source' => $x['source'] ?? '', 'Step' => $x['step'] ?? '', 'Game' => $x['game'] ?? '', 'Build' => $x['build'] ?? '', 'Language' => $x['language'] ?? '', 'Device' => $x['device'] ?? '', 'Browser' => $x['browser'] ?? '', 'Settings' => $x['settings'] ?? '']); ?>
      <tr><td><details class="err"><summary><?= h($msg) ?><?= !empty($r['files']) ? ' <span class="dim">(' . h(implode(', ', array_slice(array_keys($r['files']), 0, 3))) . ')</span>' : '' ?></summary>
        <div class="err-info"><div class="dim">Latest report, <?= h(date('M j, g:i A', $x['ts'] ?? 0)) ?></div><?php if (!empty($x['error'])): ?><div><?= h($x['error']) ?></div><?php endif; ?>
        <?php foreach ($info as $k => $v): ?><div><b><?= h($k) ?>:</b> <?= h($v) ?></div><?php endforeach; ?>
        <?php if (!empty($x['details'])): ?><pre><?= h($x['details']) ?></pre><?php endif; ?></div></details></td>
        <td class="dim"><?= h(implode(', ', array_map(fn($b, $n) => "$b $n", array_keys(array_slice($r['browsers'], 0, 3, true)), array_slice($r['browsers'], 0, 3, true)))) ?></td>
        <td class="n"><?= (int) $r['n'] ?></td><td class="n"><?= count($r['visitors']) ?></td><td class="n dim"><?= h(date('M j', $r['last'])) ?></td></tr>
      <?php endforeach; ?>
    <?php endforeach; ?>
    </table>
  </div>
  <?php endif; ?>
  <?php if ($stuck): $tracked = min(array_merge([PHP_INT_MAX], ...array_values($seedsByVisitor))); ?>
  <div class="card">
    <h3>Who got stuck</h3>
    <table><tr><th>When</th><th>What they hit</th><th>Browser</th><th class="n">Errors</th><th>Made a seed after</th></tr>
    <?php foreach ($stuck as $v => $s): ?>
      <tr><td class="dim"><?= h(date('M j, g:i A', $s['last'])) ?></td>
        <td><?= implode('<br>', array_map('h', array_keys($s['msgs']))) ?><?= $s['game'] !== '' ? ' <span class="dim">(' . h($s['game']) . ')</span>' : '' ?></td>
        <td class="dim"><?= h(browser_of($s['browser'])) ?><?= $s['lang'] !== '' ? ', ' . h($s['lang']) : '' ?></td>
        <td class="n"><?= (int) $s['n'] ?></td>
        <td><?= $s['seeds'] ? 'Yes (' . (int) $s['seeds'] . ')' : ($s['first'] < $tracked ? '<span class="dim">Not tracked yet</span>' : 'No') ?></td></tr>
    <?php endforeach; ?>
    </table>
  </div>
  <?php endif; ?>
</section>

<section>
  <h2>Settings people change</h2>
  <p class="why">How often each setting was moved off its default. A setting almost everyone changes might deserve a new default, and one nobody touches might not need to be on the page.</p>
  <div class="card">
    <?php if (!$changedRows): ?><p class="empty">No seeds with changed settings yet.</p><?php else: ?>
    <table><tr><th>Setting</th><th class="hide-sm">Tab</th><th>Changed</th><th>Most picked instead</th><th class="hide-sm">Default</th></tr>
    <?php foreach ($changedRows as $k => $s): arsort($s['values']); $top = array_key_first($s['values']); $m = $settingMeta[$k] ?? []; ?>
    <tr><td><?= h($m['label'] ?? nice($k)) ?></td><td class="dim hide-sm"><?= h($groupNames[$m['group'] ?? ''] ?? '') ?></td><td class="n" style="text-align:left"><?= meter($s['changed'], $s['seen']) ?><?= h(pct($s['changed'], $s['seen'])) ?></td><td><?= h(value_label($settingMeta, $k, $top)) ?> <span class="dim">(<?= (int) $s['values'][$top] ?>)</span></td><td class="dim hide-sm"><?= h(value_label($settingMeta, $k, $m['default'] ?? '')) ?></td></tr>
    <?php endforeach; ?>
    </table><?php endif; ?>
    <?php if ($untouched): ?>
    <h3>Never changed in <?= h($rangeLabel) ?></h3>
    <div class="chips"><?php foreach ($untouched as $k): ?><span class="chip"><?= h($settingMeta[$k]['label'] ?? nice($k)) ?></span><?php endforeach; ?></div>
    <?php endif; ?>
  </div>
</section>

<section class="grid2">
  <div>
    <h2>Presets</h2>
    <p class="why">Which preset the final settings matched. Custom means they didn't match any preset.</p>
    <div class="card">
      <?php if (!$presets): ?><p class="empty">No seeds yet.</p><?php else: ?>
      <table><tr><th>Preset</th><th class="n">Seeds</th><th>Share</th></tr>
      <?php foreach ($presets as $p => $n): ?><tr><td><?= h($p) ?></td><td class="n"><?= (int) $n ?></td><td><?= meter($n, count($seeds)) ?><?= h(pct($n, count($seeds))) ?></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
    <h2>Site language</h2>
    <p class="why">Which language the site was in when the seed was made. Seeds from before languages were added count as English.</p>
    <div class="card">
      <?php if (!$langs): ?><p class="empty">No seeds yet.</p><?php else: ?>
      <table><tr><th>Language</th><th class="n">Seeds</th><th>Share</th></tr>
      <?php foreach ($langs as $l => $n): ?><tr><td><?= h($l) ?></td><td class="n"><?= (int) $n ?></td><td><?= meter($n, count($seeds)) ?><?= h(pct($n, count($seeds))) ?></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
  </div>
  <div>
    <h2>Messages</h2>
    <p class="why">What came in through the feedback form in <?= h($rangeLabel) ?>.</p>
    <div class="card">
      <?php if (!$feedbackTypes): ?><p class="empty">No messages.</p><?php else: ?>
      <table><tr><th>Type</th><th class="n">Messages</th><th class="n">No email</th></tr>
      <?php foreach ($feedbackTypes as $t => $n): $ne = count(array_filter($feedback, fn($e) => ($e['type'] ?? 'Feedback') === $t && ($e['email'] ?? '') === '(not given)')); ?><tr><td><?= h($t) ?></td><td class="n"><?= (int) $n ?></td><td class="n"><?= (int) $ne ?></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
  </div>
</section>

<section class="grid2">
  <div>
    <h2>Model Loader</h2>
    <p class="why">Which characters get custom models and what files people bring.</p>
    <div class="card">
      <?php if (!$modelChars): ?><p class="empty">No custom models in <?= h($rangeLabel) ?>.</p><?php else: ?>
      <table><tr><th>Character</th><th class="n">Seeds</th><th>Share of model seeds</th></tr>
      <?php foreach ($modelChars as $k => $n): ?><tr><td><?= h($characters[$k] ?? nice($k)) ?></td><td class="n"><?= (int) $n ?></td><td><?= meter($n, $withModels) ?><?= h(pct($n, $withModels)) ?></td></tr><?php endforeach; ?>
      </table>
      <h3>File types</h3>
      <div class="chips"><?php foreach ($modelTypes as $t => $n): ?><span class="chip">.<?= h($t) ?> &times; <?= (int) $n ?></span><?php endforeach; ?></div>
      <?php endif; ?>
    </div>
  </div>
  <div>
    <h2>Cosmetics</h2>
    <p class="why"><?= h(pct($cosAny, count($seeds))) ?> of seeds changed at least one color or body.</p>
    <div class="card">
      <?php if (!$cosStats): ?><p class="empty">Nobody changed cosmetics in <?= h($rangeLabel) ?>.</p><?php else: ?>
      <table><tr><th>Slot</th><th class="n">Changed</th><th>Most picked</th></tr>
      <?php foreach ($cosStats as $k => $s): arsort($s['values']); $top = array_key_first($s['values']); ?><tr><td><?= h($cosmeticMeta[$k]['label'] ?? nice($k)) ?></td><td class="n"><?= (int) $s['n'] ?></td><td><?= h(nice($top)) ?> <span class="dim">(<?= (int) $s['values'][$top] ?>)</span></td></tr><?php endforeach; ?>
      </table><?php endif; ?>
    </div>
  </div>
</section>

<section>
  <h2>Recent seeds</h2>
  <p class="why">Open one to see only what was changed from the defaults, plus the settings string to rebuild it.</p>
  <?php if (!$recent): ?><p class="empty">No seeds logged in <?= h($rangeLabel) ?>.</p><?php else: ?>
  <div class="card" style="padding:6px 8px">
  <div class="seeds-head"><span>Made</span><span>Seed</span><span class="hide-sm">Preset</span><span class="hide-sm">Changes</span><span style="text-align:right">Build</span></div>
  <?php foreach ($recent as $s): $c = changed_settings($s, $settingMeta); $cc = changed_cosmetics($s, $cosmeticMeta); ?>
  <details class="seed">
    <summary><span class="dim"><?= h(date('M j, g:i A', $s['ts'])) ?></span><span><?= h(($s['seed'] ?? '') ?: 'Unknown') ?></span><span class="hide-sm"><?= h(($s['preset'] ?? '') ?: 'Custom') ?></span><span class="hide-sm dim"><?= count($c) ? count($c) . ' setting' . (count($c) > 1 ? 's' : '') : 'Defaults' ?><?= $cc ? ' &middot; ' . count($cc) . ' cosmetic' . (count($cc) > 1 ? 's' : '') : '' ?><?= !empty($s['models']) ? ' &middot; ' . count($s['models']) . ' model' . (count($s['models']) > 1 ? 's' : '') : '' ?></span><span class="n dim" style="text-align:right"><?= isset($s['secs']) && $s['secs'] !== null ? h(round($s['secs'])) . 's' : '&ndash;' ?></span></summary>
    <div class="seed-body">
      <?php if ($c): ?><h3>Changed settings</h3><div class="chips"><?php foreach ($c as $k => $v): ?><span class="chip"><?= h($settingMeta[$k]['label'] ?? nice($k)) ?>: <?= h(value_label($settingMeta, $k, $v)) ?></span><?php endforeach; ?></div><?php endif; ?>
      <?php if ($cc): ?><h3>Cosmetics</h3><div class="chips"><?php foreach ($cc as $k => $v): ?><span class="chip"><?= h($cosmeticMeta[$k]['label'] ?? nice($k)) ?>: <?= h(nice($v)) ?></span><?php endforeach; ?></div><?php endif; ?>
      <?php if (!empty($s['models'])): ?><h3>Custom models</h3><div class="chips"><?php foreach ($s['models'] as $k => $ext): ?><span class="chip"><?= h($characters[$k] ?? nice($k)) ?> (.<?= h($ext) ?>)</span><?php endforeach; ?></div><?php endif; ?>
      <?php if (!empty($s['string'])): ?><h3>Settings string</h3><textarea readonly rows="2" onclick="this.select()"><?= h($s['string']) ?></textarea><?php endif; ?>
    </div>
  </details>
  <?php endforeach; ?>
  </div>
  <?php endif; ?>
</section>

<p class="foot">Seed totals go back to the start. Everything else comes from the seed log<?= $logStart ? ', which starts ' . h(date('M j, Y', $logStart)) : '' ?>. Each seed's number and settings are kept so it can be rebuilt. No names, IP addresses, game files or model files are stored.</p>
</main>
</body>
</html>
