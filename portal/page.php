<?php
declare(strict_types=1);

function redirect_home(): never
{
    header('Location: /', true, 303);
    exit;
}

function authenticate(string $action): ?string
{
    if (!is_string($_POST['username'] ?? null) || !is_string($_POST['password'] ?? null)) {
        return 'Tên tài khoản hoặc mật khẩu không hợp lệ.';
    }
    $name = strtolower(trim($_POST['username']));
    $password = $_POST['password'];
    if (!preg_match('/^[a-z0-9_.-]{3,32}$/D', $name) || $password === '' || strlen($password) > 72
        || str_contains($password, "\0")) {
        return 'Tên tài khoản hoặc mật khẩu không hợp lệ.';
    }

    $account = query('SELECT id, password_hash, banned FROM accounts WHERE lower(username) = ? LIMIT 1', [$name])
        ->fetch(PDO::FETCH_ASSOC);
    if ($action === 'register') {
        if (strlen($password) < 8) {
            return 'Mật khẩu cần ít nhất 8 ký tự.';
        }
        if ($account) {
            return 'Tên tài khoản này đã được sử dụng.';
        }
    } elseif (!$account || !password_verify($password, $account['password_hash']) || $account['banned']) {
        return 'Không đăng nhập được. Hãy kiểm tra tên tài khoản và mật khẩu.';
    }

    $newHash = $action === 'register' ? password_hash($password, PASSWORD_DEFAULT) : null;
    db()->beginTransaction();
    try {
        if ($newHash !== null) {
            query('INSERT INTO accounts (username, password_hash, created_at) VALUES (?, ?, ?)',
                [$name, $newHash, utc()]);
        }
        $accountId = $newHash !== null ? (int)db()->lastInsertId() : (int)$account['id'];
        query('UPDATE accounts SET last_login_at = ? WHERE id = ?', [utc(), $accountId]);
        query("INSERT INTO login_history (account_id, source, ip, user_agent) VALUES (?, 'portal', ?, ?)",
            [$accountId, $_SERVER['REMOTE_ADDR'] ?? '', substr($_SERVER['HTTP_USER_AGENT'] ?? '', 0, 512)]);
        db()->commit();
    } catch (Throwable $error) {
        db()->rollBack();
        if ($action === 'register' && $error instanceof PDOException && ($error->errorInfo[1] ?? null) === 19) {
            return 'Tên tài khoản này đã được sử dụng.';
        }
        throw $error;
    }
    session_regenerate_id(true);
    $_SESSION = ['account_id' => $accountId];
    redirect_home();
}

function prepare_player(array $account, array $server): array
{
    $origin = env_value('WARTUNE_PORTAL_ORIGIN');
    $ticket = bin2hex(random_bytes(32));
    query('DELETE FROM play_tickets WHERE account_id = ? AND expires_at < ?', [$account['id'], utc()]);
    query('INSERT INTO play_tickets (token, account_id, server_id, created_at, expires_at) VALUES (?, ?, ?, ?, ?)',
        [$ticket, $account['id'], $server['id'], utc(), utc(300)]);
    return [
        'url' => $origin . '/game/client/Loading.swf?v=' . rawurlencode(CDN_RESOURCE_REVISION),
        'parameters' => [
            'user' => $account['username'], 'key' => $ticket, 'site' => $server['site'],
            'config' => $origin . '/game/client/config.xml', 'playfb' => '0',
        ],
        'socketProxy' => client_endpoints($origin, $server)['proxies'],
    ];
}

header('Content-Type: text/html; charset=UTF-8');
header('Cache-Control: no-store');
header('Referrer-Policy: no-referrer');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
session_name('wartune_portal_' . parse_url(env_value('WARTUNE_PORTAL_ORIGIN'), PHP_URL_PORT));
session_start(['use_strict_mode' => 1, 'cookie_httponly' => 1, 'cookie_samesite' => 'Lax']);
$_SESSION['csrf'] ??= bin2hex(random_bytes(32));
$csrf = $_SESSION['csrf'];
$account = isset($_SESSION['account_id'])
    ? query('SELECT id, username FROM accounts WHERE id = ? AND banned = 0', [$_SESSION['account_id']])->fetch(PDO::FETCH_ASSOC)
    : false;
const RECHARGE_GOLD_PACKS = [
    '500' => ['balens' => 500, 'gold' => 100000, 'label' => '500 Kim Cương (tính Nạp)'],
    '5000' => ['balens' => 5000, 'gold' => 1000000, 'label' => '5.000 Kim Cương (tính Nạp)'],
    '30000' => ['balens' => 30000, 'gold' => 5000000, 'label' => '30.000 Kim Cương (tính Nạp)'],
];

function buy_recharge_pack(int $accountId, int $serverId, string $packKey): array
{
    $pack = RECHARGE_GOLD_PACKS[$packKey] ?? null;
    if (!$pack) {
        return ['error' => 'Gói nạp không hợp lệ.', 'notice' => null];
    }
    $pdo = db();
    $pdo->beginTransaction();
    try {
        $stmt = $pdo->prepare('SELECT id, nickname, gold, point, gift_token FROM characters WHERE account_id = ? AND server_id = ? LIMIT 1');
        $stmt->execute([$accountId, $serverId]);
        $char = $stmt->fetch(PDO::FETCH_ASSOC);
        if (!$char) {
            $pdo->rollBack();
            return ['error' => 'Hãy vào game tạo nhân vật trước khi mua gói nạp.', 'notice' => null];
        }
        if ((int)$char['gold'] < $pack['gold']) {
            $pdo->rollBack();
            return ['error' => 'Không đủ Vàng (cần ' . number_format($pack['gold']) . ' Vàng).', 'notice' => null];
        }
        $newGold = (int)$char['gold'] - $pack['gold'];
        $newPoint = (int)$char['point'] + $pack['balens'];
        $pdo->prepare('UPDATE characters SET gold = ?, point = ? WHERE id = ?')->execute([$newGold, $newPoint, $char['id']]);
        $pdo->prepare('INSERT INTO cash_ledger (character_id, delta_point, delta_gift_token, balance_point, balance_gift_token, reason, ref, gm, created_at) VALUES (?, ?, 0, ?, ?, ?, ?, NULL, ?)')
            ->execute([$char['id'], $pack['balens'], $newPoint, (int)$char['gift_token'], 'recharge', 'gold_pack:' . $packKey, utc()]);
        $pdo->commit();
        return ['error' => null, 'notice' => 'Đã đổi ' . number_format($pack['gold']) . ' Vàng lấy ' . $pack['label'] . ' cho ' . $char['nickname'] . '. Bấm Vào game để nhận!'];
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) {
            $pdo->rollBack();
        }
        throw $e;
    }
}

$error = null;
$notice = null;
$player = null;
$projectorUrl = null;
$server = null;
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $action = $_POST['action'] ?? '';
    if (!is_string($_POST['csrf'] ?? null) || !hash_equals($csrf, $_POST['csrf'])) {
        $error = 'Phiên đã đổi. Hãy tải lại trang và thử lại.';
        http_response_code(403);
    } elseif ($action === 'logout') {
        $_SESSION = [];
        session_destroy();
        redirect_home();
    } elseif (!$account && in_array($action, ['login', 'register'], true)) {
        $error = authenticate($action);
    } elseif ($account && in_array($action, ['play', 'projector'], true)) {
        $server = public_server((int)filter_input(INPUT_POST, 'server', FILTER_VALIDATE_INT));
        if (!$server || !online($server)) {
            $error = 'Máy chủ chưa sẵn sàng.';
        } else {
            $ticketData = prepare_player($account, $server);
            if ($action === 'projector') {
                $projectorUrl = $ticketData['url'] . '&' . http_build_query($ticketData['parameters'], '', '&', PHP_QUERY_RFC3986);
            } else {
                $player = $ticketData;
            }
        }
    } elseif ($account && $action === 'recharge_gold') {
        $serverId = (int)filter_input(INPUT_POST, 'server', FILTER_VALIDATE_INT);
        $packKey = is_string($_POST['pack'] ?? null) ? $_POST['pack'] : '';
        $res = buy_recharge_pack((int)$account['id'], $serverId, $packKey);
        $error = $res['error'];
        $notice = $res['notice'];
    }
}
$servers = $account && !$player
    ? query('SELECT s.*, c.nickname, c.grades, c.gold, c.point FROM game_servers s LEFT JOIN characters c
        ON c.server_id = s.id AND c.account_id = ? WHERE s.id = ?', [$account['id'], env_value('WARTUNE_PORTAL_SERVER_ID')])
        ->fetchAll(PDO::FETCH_ASSOC)
    : [];
session_write_close();
?>
<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wartune Reborn</title>
<link rel="stylesheet" href="/portal.css">
</head>
<body>
<header class="top">
    <a class="brand" href="/">Wartune <span>Reborn</span></a>
    <nav class="portal-nav" aria-label="Điều hướng">
        <?php if (getenv('WARTUNE_PORTAL_ADMIN_CODE')): ?><a href="/admin">Quản trị GM</a><?php endif ?>
        <?php if ($account): ?>
            <form method="post" class="account">
                <span><?= escape($account['username']) ?></span>
                <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                <button class="plain" name="action" value="logout">Đăng xuất</button>
            </form>
        <?php endif ?>
    </nav>
</header>
<main class="<?= $player ? 'game-page' : 'portal-page' ?>">
    <?php if ($error): ?><p class="error" role="alert"><?= escape($error) ?></p><?php endif ?>
    <?php if ($notice): ?><p role="status"><?= escape($notice) ?></p><?php endif ?>
    <?php if (!$account): ?>
        <section class="card" aria-labelledby="form-heading">
            <h1 id="form-heading">Đăng nhập</h1>
            <form method="post" class="login">
                <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                <label>Tên tài khoản<input name="username" autocomplete="username" maxlength="32" required></label>
                <label>Mật khẩu<input type="password" name="password" autocomplete="current-password" maxlength="72" required></label>
                <div class="actions">
                    <button name="action" value="login">Đăng nhập</button>
                    <button class="secondary" name="action" value="register">Tạo tài khoản</button>
                </div>
            </form>
        </section>
    <?php elseif (!$player): ?>
        <section class="card" aria-labelledby="servers-heading">
            <h1 id="servers-heading">Chọn máy chủ</h1>
            <?php if (!$servers): ?><p>Máy chủ đang khởi động. <a href="/">Tải lại</a></p><?php endif ?>
            <?php foreach ($servers as $entry): $ready = online($entry); ?>
                <form method="post" class="server">
                    <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                    <input type="hidden" name="server" value="<?= escape($entry['id']) ?>">
                    <div><strong><?= escape($entry['name']) ?></strong><br>
                        <small><?= $entry['nickname'] ? escape($entry['nickname']) . ' · Cấp ' . escape($entry['grades']) : 'Chưa tạo nhân vật' ?></small>
                    </div>
                    <button name="action" value="play" <?= $ready ? '' : 'disabled' ?>><?= $ready ? 'Vào game' : 'Ngoại tuyến' ?></button>
                    <button name="action" value="projector" class="secondary" <?= $ready ? '' : 'disabled' ?>>Lấy link Flash Projector</button>
                </form>
                <?php if ($projectorUrl): ?>
                    <div style="margin-top:12px;padding:10px;border:1px solid rgba(255,255,255,.18);border-radius:6px">
                        <small>Vé Flash Projector (không chạy Ruffle ở nền, dùng 1 lần trong 5 phút):</small>
                        <div style="display:flex;gap:8px;margin-top:6px">
                            <input id="projector-only-url" readonly value="<?= escape($projectorUrl) ?>" style="flex:1">
                            <button type="button" class="secondary" onclick="navigator.clipboard?.writeText(document.getElementById('projector-only-url').value);this.textContent='Đã copy'">Copy</button>
                        </div>
                    </div>
                <?php endif ?>
                <?php if ($entry['nickname']): ?>
                    <div style="margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,.12)">
                        <small>Đổi Vàng lấy gói Nạp Kim Cương (tính mốc nạp sự kiện · hiện có <?= escape(number_format((int)$entry['gold'])) ?> Vàng, <?= escape(number_format((int)$entry['point'])) ?> Kim Cương):</small>
                        <form method="post" style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
                            <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                            <input type="hidden" name="server" value="<?= escape($entry['id']) ?>">
                            <input type="hidden" name="action" value="recharge_gold">
                            <?php foreach (RECHARGE_GOLD_PACKS as $k => $p): ?>
                                <button type="submit" name="pack" value="<?= escape($k) ?>" class="secondary"><?= escape($p['label']) ?> · <?= escape(number_format($p['gold'])) ?> Vàng</button>
                            <?php endforeach ?>
                        </form>
                    </div>
                <?php endif ?>
            <?php endforeach ?>
        </section>
    <?php else: ?>
        <div class="game-toolbar"><a href="/">Đổi máy chủ</a><h1><?= escape($server['name']) ?></h1></div>
        <section id="player" class="player" aria-label="Khung game Wartune"></section>
        <p id="player-status" role="status">Đang tải máy khách…</p>
        <details>
            <summary>Mở bằng Flash Player Projector</summary>
            <p>Sao chép liên kết vào mục Mở của Flash Player Projector trước khi vé hết hạn sau 5 phút.</p>
            <input id="projector-url" aria-label="Liên kết Flash Player Projector" readonly
                value="<?= escape($player['url'] . '&' . http_build_query($player['parameters'], '', '&', PHP_QUERY_RFC3986)) ?>">
        </details>
        <script id="player-options" type="application/json"><?= json_encode($player, JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_THROW_ON_ERROR) ?></script>
        <script src="/ruffle/ruffle.js" defer></script>
        <script src="/player.js?v=<?= escape(CDN_RESOURCE_REVISION) ?>" defer></script>
    <?php endif ?>
</main>
</body>
</html>
