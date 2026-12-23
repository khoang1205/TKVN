<?php
declare(strict_types=1);

require __DIR__ . '/runtime.php';

function resolve_case_insensitive(string $dir, array $parts): string|false
{
    if ($parts === []) {
        $real = realpath($dir);
        return ($real && is_file($real)) ? $real : false;
    }
    $part = array_shift($parts);
    if ($part === '') {
        return resolve_case_insensitive($dir, $parts);
    }
    $exact = $dir . DIRECTORY_SEPARATOR . $part;
    if (file_exists($exact)) {
        $found = resolve_case_insensitive($exact, $parts);
        if ($found !== false) {
            return $found;
        }
    }
    if (!is_dir($dir)) {
        return false;
    }
    foreach (scandir($dir) ?: [] as $entry) {
        if ($entry === '.' || $entry === '..' || $entry === $part) {
            continue;
        }
        if (strcasecmp($entry, $part) === 0) {
            $found = resolve_case_insensitive($dir . DIRECTORY_SEPARATOR . $entry, $parts);
            if ($found !== false) {
                return $found;
            }
        }
    }
    return false;
}

function serve_asset(string $root, string $relative): never
{
    if (!in_array($_SERVER['REQUEST_METHOD'], ['GET', 'HEAD'], true)) {
        text_response('', 405);
    }
    $types = [
        'swf' => 'application/x-shockwave-flash', 'bswf' => 'application/octet-stream',
        'wasm' => 'application/wasm', 'flv' => 'video/x-flv',
        'js' => 'application/javascript', 'css' => 'text/css; charset=UTF-8',
        'xml' => 'application/xml', 'txt' => 'application/octet-stream',
        'png' => 'image/png', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'gif' => 'image/gif',
        'mp3' => 'audio/mpeg', 'ogg' => 'audio/ogg', 'wav' => 'audio/wav',
        'a' => 'application/octet-stream', 'sq' => 'application/octet-stream',
        'maps' => 'application/octet-stream', 'titles' => 'application/octet-stream',
        'rd' => 'application/octet-stream', 'path' => 'application/octet-stream',
        'dat' => 'application/octet-stream', 'bin' => 'application/octet-stream',
        'zip' => 'application/zip', 'json' => 'application/json', 'map' => 'application/json',
        'ttf' => 'font/ttf', 'woff2' => 'font/woff2',
    ];
    $root = realpath($root);
    $type = $types[strtolower(pathinfo($relative, PATHINFO_EXTENSION))] ?? null;
    if (!$root || !$type || strpbrk($relative, "\\:\0") !== false ||
        preg_match('~(?:^|/)\.\.?(?:/|$)~', $relative)) {
        error_log("404 asset invalid: " . ($_SERVER['REQUEST_URI'] ?? $relative));
        text_response('', 404);
    }
    $overlay = getenv('WARTUNE_LOCAL_TRANSLATIONS');
    if ($overlay && in_array(basename($root), ['s134-bmclas-sq.7road.net', 'res134-bmclas-sq.7road.net'], true)) {
        $translated = realpath($overlay . DIRECTORY_SEPARATOR . basename($root));
        if ($translated && is_file($translated . DIRECTORY_SEPARATOR . $relative)) {
            $root = $translated;
        }
    }
    $file = realpath($root . DIRECTORY_SEPARATOR . $relative);
    if (!$file || !is_file($file)) {
        $file = resolve_case_insensitive($root, explode('/', str_replace('\\', '/', $relative)));
    }
    $prefix = $root . DIRECTORY_SEPARATOR;
    if (!$file || strncasecmp($file, $prefix, strlen($prefix)) !== 0 || !is_file($file)) {
        error_log("404 asset missing: " . ($_SERVER['REQUEST_URI'] ?? $relative));
        text_response('', 404);
    }
    header('Content-Type: ' . $type);
    header('Content-Length: ' . filesize($file));
    header('Access-Control-Allow-Origin: *');
    header('Cache-Control: ' . (preg_match('~(?:^|/)(?:Loading\.swf|tempinfos\.xml|language\.txt|resouececheck\.sq|size\.xml|player\.js|portal\.css|admin\.js|admin\.css)$~', $relative)
        ? 'no-cache' : 'public, max-age=3600'));
    if ($_SERVER['REQUEST_METHOD'] === 'GET') {
        readfile($file);
    }
    exit;
}

try {
    $origin = env_value('WARTUNE_PORTAL_ORIGIN');
    $host = parse_url($origin, PHP_URL_HOST);
    $port = parse_url($origin, PHP_URL_PORT);
    $allowed = $port ? ["$host:$port", "localhost:$port"] : [$host, "$host:80", "127.0.0.1:8090", "localhost:8090"];
    if (!in_array($_SERVER['HTTP_HOST'] ?? '', $allowed, true)) {
        text_response('Địa chỉ portal không hợp lệ.', 400);
    }

    $path = rawurldecode(explode('?', $_SERVER['REQUEST_URI'], 2)[0]);
    if ($path === '/health') {
        text_response('ok');
    }
    if ($path === '/resouececheck.sq') {
        serve_asset(env_value('WARTUNE_GAME_ASSETS'), 'client/resouececheck.sq');
    }
    $templatePrefix = '/game/' . CDN_RESOURCE_REVISION . '/xml/';
    if (str_starts_with($path, $templatePrefix)) {
        $path = '/game/xml/' . substr($path, strlen($templatePrefix));
    }
    if ($path === '/game/xml/resource.xml' && !is_file(env_value('WARTUNE_GAME_ASSETS') . '/xml/resource.xml')) {
        // The offline mirror can omit the list of background downloads.
        if (!in_array($_SERVER['REQUEST_METHOD'], ['GET', 'HEAD'], true)) {
            text_response('', 405);
        }
        header('Content-Type: application/xml; charset=UTF-8');
        header('Cache-Control: no-cache');
        if ($_SERVER['REQUEST_METHOD'] === 'GET') {
            echo '<?xml version="1.0" encoding="UTF-8"?><root/>';
        }
        exit;
    }
    if (preg_match('~^/(game|cdn|ruffle)/(.+)$~D', $path, $match)) {
        $roots = ['game' => 'WARTUNE_GAME_ASSETS', 'cdn' => 'WARTUNE_RESOURCE_ASSETS', 'ruffle' => 'WARTUNE_RUFFLE_ASSETS'];
        if ($match[1] === 'game' && $match[2] === 'client/config.xml') {
            client_config((int)env_value('WARTUNE_PORTAL_SERVER_ID'));
        }
        $relative = $match[2];
        if ($match[1] === 'cdn') {
            [$revision, $asset] = array_pad(explode('/', $relative, 2), 2, '');
            if (in_array($revision, [CDN_RESOURCE_REVISION, ...CDN_PREVIOUS_REVISIONS], true)) {
                $relative = $asset;
            }
        }
        serve_asset(env_value($roots[$match[1]]), $relative);
    }
    if ($path === '/client-log' && $_SERVER['REQUEST_METHOD'] === 'POST') {
        $line = (string)file_get_contents('php://input', false, null, 0, 2000);
        error_log('client ' . preg_replace('~[\x00-\x1F\x7F]+~', ' ', $line));
        http_response_code(204);
        exit;
    }
    if ($path === '/favicon.ico') {
        http_response_code(204);
        exit;
    }
    if (in_array($path, ['/portal.css', '/player.js', '/admin.css', '/admin.js'], true) ||
        preg_match('~^/fonts/[a-zA-Z0-9_.-]+\.(?:ttf|woff2)$~D', $path)) {
        serve_asset(__DIR__ . '/public', substr($path, 1));
    }
    if (in_array($path, ['/wartune-reborn/', '/wartune-reborn/portal/'], true)) {
        header('Location: /', true, 302);
        exit;
    }
    if ($path === '/client-config.php') {
        client_config((int)filter_input(INPUT_GET, 'server', FILTER_VALIDATE_INT));
    }
    if (in_array($path, ['/admin', '/admin/items'], true)) {
        require __DIR__ . '/admin.php';
        exit;
    }
    if ($path !== '/') {
        error_log("404 route: " . ($_SERVER['REQUEST_URI'] ?? $path));
        text_response('', 404);
    }
    require __DIR__ . '/page.php';
} catch (Throwable $error) {
    error_log($error->getMessage());
    text_response('Portal gặp lỗi. Xem nhật ký để biết chi tiết.', 500);
}

