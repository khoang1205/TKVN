<?php
declare(strict_types=1);

define('CDN_RESOURCE_REVISION', getenv('WARTUNE_LOCAL_TRANSLATIONS') ? 'vi-local-1220f' : 'vi-mine-click9');
const CDN_PREVIOUS_REVISIONS = ['vi-mine-click9', 'vi-mine-click8', 'vi-mine-click7', 'vi-mine-click6', 'vi-mine-click5', 'vi-mine-click4', 'vi-mine-click3', 'vi-mine-click2', 'vi-mine-click1', 'vi-icons-fix4', 'vi-icons-fix3', 'vi-icons-fix2', 'vi-icons-fix1', 'vi-icons-kc4', 'vi-icons-kc3', 'vi-icons-kc2', 'vi-icons-kc1', 'vi-web-fast5', 'vi-web-fast4', 'vi-web-fast3', 'vi-web-fast2', 'vi-web-fast1', 'vi-bag-diag7', 'vi-bag-diag6', 'vi-bag-diag5', 'vi-bag-check1', 'vi-bag-diag4', 'vi-bag-diag3', 'vi-bag-diag2', 'vi-bag-diag1', 'vi-skill-art', 'vi-font-fixed', 'vi-tutorial-vip', 'vi-quests'];

function escape(string|int|null $value): string
{
    return htmlspecialchars((string)$value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function env_value(string $name): string
{
    $value = getenv($name);
    if ($value === false || $value === '') {
        throw new RuntimeException('Thiếu cấu hình ' . $name);
    }
    return $value;
}

function db(): PDO
{
    static $db;
    if (!$db) {
        $filename = env_value('WARTUNE_PORTAL_DB');
        if (!is_file($filename)) {
            throw new RuntimeException('Máy chủ chưa tạo cơ sở dữ liệu.');
        }
        $db = new PDO('sqlite:' . $filename);
        $db->exec('PRAGMA foreign_keys=ON');
        $db->exec('PRAGMA busy_timeout=5000');
    }
    return $db;
}

function query(string $sql, array $params = []): PDOStatement
{
    $statement = db()->prepare($sql);
    $statement->execute($params);
    return $statement;
}

function utc(int $offset = 0): string
{
    return gmdate('Y-m-d H:i:s', time() + $offset) . '.000000';
}

function public_server(int $id): array|false
{
    return query('SELECT * FROM game_servers WHERE id = ?', [$id])->fetch(PDO::FETCH_ASSOC);
}

function online(array $server): bool
{
    $expectedHost = getenv('WARTUNE_PUBLIC_HOST') ?: '127.0.0.1';
    if (!in_array($server['public_host'], [$expectedHost, '127.0.0.1'], true) ||
        (int)$server['id'] !== (int)env_value('WARTUNE_PORTAL_SERVER_ID') ||
        empty($server['rsa_modulus']) || empty($server['rsa_exponent'])) {
        return false;
    }
    $socket = @stream_socket_client('tcp://127.0.0.1:' . (int)$server['socket_port'], $errno, $error, 0.15);
    if (!$socket) {
        return false;
    }
    fclose($socket);
    return true;
}

function text_response(string $text, int $status = 200): never
{
    http_response_code($status);
    header('Content-Type: text/plain; charset=UTF-8');
    echo $text;
    exit;
}

// Ruffle must reach the portal host, even when the backend binds to loopback.
function client_endpoints(string $origin, array $server): array
{
    $host = parse_url($origin, PHP_URL_HOST);
    $scheme = parse_url($origin, PHP_URL_SCHEME);
    if (!$host || !in_array($scheme, ['http', 'https'], true)) {
        throw new RuntimeException('Invalid WARTUNE_PORTAL_ORIGIN');
    }
    $local = $scheme === 'http' && in_array($host, ['127.0.0.1', 'localhost', '[::1]'], true);
    $base = rtrim($origin, '/');
    $http = $local ? 'http://127.0.0.1:' . (int)$server['http_port'] . '/' : $base . '/api-game/';
    $ws = $local ? 'ws://127.0.0.1:' . (int)$server['websocket_port'] . '/'
                 : preg_replace('~^http~', 'ws', $base) . '/ws';
    // The login reply may still advertise the backend's local socket address.
    $hosts = array_unique([$host, $server['public_host'], '127.0.0.1']);
    $proxies = [];
    foreach ($hosts as $alias) {
        $proxies[] = ['host' => $alias, 'port' => (int)$server['socket_port'], 'proxyUrl' => $ws];
    }
    return ['http' => $http, 'host' => $host, 'proxies' => $proxies];
}

function client_config(int $serverId): never
{
    $server = public_server($serverId);
    if (!$server || !online($server)) {
        text_response('Máy chủ chưa sẵn sàng.', 404);
    }
    $origin = env_value('WARTUNE_PORTAL_ORIGIN');
    $endpoints = client_endpoints($origin, $server);
    $gameHttp = $endpoints['http'];
    $doc = new DOMDocument();
    $file = env_value('WARTUNE_GAME_ASSETS') . '/client/config.xml';
    if (!@$doc->load($file, LIBXML_NONET)) {
        throw new RuntimeException('Không đọc được config.xml của máy khách.');
    }
    $xpath = new DOMXPath($doc);
    $values = [
        'LANGUAGE' => 'zh_cn', 'REQUEST_PATH' => $gameHttp,
        'CastleServicePath' => $gameHttp . 'messagebroker/amf',
        'OuterCityServicePath' => $gameHttp . 'messagebroker/amf',
        'SocktPath' => $endpoints['host'], 'TEMPLATE_PATH' => $origin . '/game/' . CDN_RESOURCE_REVISION . '/xml/',
        'ResourcePath' => $origin . '/cdn/' . CDN_RESOURCE_REVISION . '/', 'UPLOAD_PATH' => $origin . '/',
        'CustomerPath' => $origin . '/', 'FOWARDSITE' => $origin . '/',
    ];
    foreach ($values as $tag => $value) {
        $element = $xpath->query('/root/config/' . $tag)->item(0);
        if (!$element instanceof DOMElement) {
            throw new RuntimeException('config.xml thiếu ' . $tag);
        }
        $element->setAttribute('value', $value);
    }
    $xpath->query('/root/config/SocktPath')->item(0)->setAttribute('SocketPort', (string)$server['socket_port']);
    $node = $xpath->query('/root/config/SITES/NODE')->item(0);
    $key = $xpath->query('./RSAKey', $node)->item(0);
    foreach ([$node, $key] as $siteNode) {
        $siteNode->setAttribute('site', $server['site']);
    }
    $key->setAttribute('PublicKeyModulus', $server['rsa_modulus']);
    $key->setAttribute('publicExponent', $server['rsa_exponent']);
    foreach ($xpath->query('./SITE|./ONLINE|./PAY|./STEAMPAY|./STEAMSITE|./CLIENT_LOGIN_PATH|./NOVICE_SURVEY_BEFORE_NICK|./NOVICE_SURVEY_AFTER_NICK', $node) as $element) {
        $element->setAttribute('value', $origin . '/');
    }
    $xpath->query('./PAY_SWITCH', $node)->item(0)?->setAttribute('value', 'false');
    $xpath->query('/root/config/sounds')->item(0)?->setAttribute('source', $origin . '/cdn/audio.swf');
    $xpath->query('/root/config/musics')->item(0)?->setAttribute('root', $origin . '/cdn/sounds/');
    foreach ($xpath->query('/root/corssdomainfiles/corssdomainfile') as $element) {
        $element->setAttribute('value', $origin . '/game/crossdomain.xml');
    }
    header('Content-Type: text/xml; charset=UTF-8');
    header('Cache-Control: no-store');
    header('Access-Control-Allow-Origin: *');
    echo $doc->saveXML();
    exit;
}

