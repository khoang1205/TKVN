<?php
declare(strict_types=1);

const GM_COINS = ['gold' => -100, 'balens' => -400, 'bound_balens' => -500];
const GM_MAX_ATTACHMENTS = 5;
const GM_MAX_AMOUNT = 2147483647;

function admin_redirect(): never
{
    header('Location: /admin', true, 303);
    exit;
}

function admin_text(string $name): string
{
    $value = $_POST[$name] ?? '';
    return is_string($value) ? trim($value) : '';
}

function admin_number(string $raw, int $minimum): int
{
    $value = filter_var($raw, FILTER_VALIDATE_INT, ['options' => ['min_range' => $minimum, 'max_range' => GM_MAX_AMOUNT]]);
    if ($value === false) {
        throw new InvalidArgumentException('Số lượng hoặc lựa chọn nhân vật không hợp lệ.');
    }
    return $value;
}

function admin_items(): array
{
    $source = file_get_contents(env_value('WARTUNE_GAME_ASSETS') . '/xml/tempinfos.xml');
    $xml = is_string($source) && str_starts_with($source, "\x78") ? gzuncompress($source, 32 * 1024 * 1024) : $source;
    $doc = new DOMDocument();
    if (!is_string($xml) || !@$doc->loadXML($xml, LIBXML_NONET)) {
        text_response('Không đọc được danh mục vật phẩm.', 503);
    }
    $rows = (new DOMXPath($doc))->query('/root/ItemTempInfos/*');
    $items = [];
    foreach ($rows as $row) {
        $id = (int)$row->getAttribute('TemplateId');
        $name = trim($row->getAttribute('TemplateName'));
        if ($id > 0 && $name !== '' && !isset($items[$id])) {
            $items[$id] = [
                'id' => $id,
                'name' => $name,
                'stack' => max(1, (int)$row->getAttribute('MaxCount')),
                'level' => max(1, (int)$row->getAttribute('NeedGrades')),
            ];
        }
    }
    ksort($items, SORT_NUMERIC);
    $names = array_count_values(array_column($items, 'name'));
    foreach ($items as &$item) {
        $item['label'] = $item['name'];
        if ($names[$item['name']] > 1) {
            $item['label'] .= ' · Cấp cần ' . $item['level'];
        }
    }
    unset($item);
    $labels = array_count_values(array_column($items, 'label'));
    $versions = [];
    foreach ($items as &$item) {
        $label = $item['label'];
        if ($labels[$label] > 1) {
            $versions[$label] = ($versions[$label] ?? 0) + 1;
            $item['label'] .= ' · Bản ' . $versions[$label];
        }
    }
    unset($item);
    return $items;
}

function admin_catalog(): never
{
    $items = array_map(
        static fn(array $item): array => array_intersect_key($item, ['label' => true, 'stack' => true]),
        admin_items()
    );
    header('Content-Type: application/json; charset=UTF-8');
    echo json_encode(array_values($items), JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    exit;
}

function admin_send(array $form, array $itemNames, array $quantities): int
{
    if (!preg_match('/^[a-f0-9]{32}$/D', $form['request_id']) || $form['title'] === '') {
        throw new InvalidArgumentException('Hãy nhập tiêu đề thư và thử lại.');
    }
    $character = admin_number($form['character_id'], 1);
    $attachments = [];
    foreach (GM_COINS as $key => $template) {
        $count = admin_number($form[$key] === '' ? '0' : $form[$key], 0);
        if ($count > 0) {
            $attachments[] = ['template_id' => $template, 'count' => $count];
        }
    }
    $itemsByName = null;
    foreach ($itemNames as $index => $item) {
        $quantity = $quantities[$index];
        if ($item === '' && $quantity === '') {
            continue;
        }
        $itemsByName ??= array_column(admin_items(), null, 'label');
        if (!isset($itemsByName[$item])) {
            throw new InvalidArgumentException('Hãy mở Sổ vật phẩm và chọn vật phẩm.');
        }
        $selected = $itemsByName[$item];
        $count = $quantity === '' ? 1 : admin_number($quantity, 1);
        if ($count > $selected['stack']) {
            throw new InvalidArgumentException($selected['label'] . ' chỉ xếp được ' . $selected['stack'] . ' mỗi ô thư.');
        }
        $attachments[] = ['template_id' => $selected['id'], 'count' => $count];
    }
    if (count($attachments) < 1 || count($attachments) > GM_MAX_ATTACHMENTS) {
        throw new InvalidArgumentException('Mỗi thư cần từ 1 đến 5 ô đính kèm, tính cả các loại xu.');
    }
    $body = json_encode([
        'request_id' => $form['request_id'],
        'character_id' => $character,
        'title' => $form['title'],
        'contents' => str_replace(["\r\n", "\r"], "\n", $form['contents']),
        'attachments' => $attachments,
    ], JSON_THROW_ON_ERROR);
    $secret = env_value('WARTUNE_GM_SECRET');
    if (strpbrk($secret, "\r\n") !== false) {
        throw new RuntimeException('Cấu hình GM không hợp lệ.');
    }
    $port = (int)env_value('WARTUNE_PORTAL_GAME_HTTP_PORT');
    $context = stream_context_create(['http' => [
        'method' => 'POST',
        'header' => ['Content-Type: application/json', 'X-GM-Secret: ' . $secret],
        'content' => $body,
        'timeout' => 8,
        'ignore_errors' => true,
        'follow_location' => 0,
    ]]);
    $reply = @file_get_contents("http://127.0.0.1:$port/gm/mail", false, $context, 0, 4096);
    $result = is_string($reply) ? json_decode($reply, true) : null;
    if (is_array($result) && ($result['ok'] ?? false) === true && is_int($result['mail_id'] ?? null)) {
        return $result['mail_id'];
    }
    if (is_array($result) && is_string($result['error'] ?? null)) {
        throw new InvalidArgumentException($result['error']);
    }
    throw new RuntimeException('Chưa nhận được xác nhận từ máy chủ. Bấm Gửi thư lại để kiểm tra cùng yêu cầu.');
}

$code = getenv('WARTUNE_PORTAL_ADMIN_CODE');
if (!is_string($code) || $code === '' || ($_SERVER['REMOTE_ADDR'] ?? '') !== '127.0.0.1') {
    text_response('Không tìm thấy trang.', 404);
}
if (!in_array($_SERVER['REQUEST_METHOD'], ['GET', 'POST'], true)) {
    header('Allow: GET, POST');
    text_response('', 405);
}
header('Cache-Control: no-store');
header('Referrer-Policy: no-referrer');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header("Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");

session_name('wartune_gm_' . parse_url(env_value('WARTUNE_PORTAL_ORIGIN'), PHP_URL_PORT));
session_start(['use_strict_mode' => 1, 'use_only_cookies' => 1, 'cookie_path' => '/admin',
    'cookie_httponly' => 1, 'cookie_samesite' => 'Strict']);
$stamp = hash('sha256', $code);
$authenticated = isset($_SESSION['gm']) && hash_equals($stamp, $_SESSION['gm']);
if ($path === '/admin/items') {
    session_write_close();
    if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
        header('Allow: GET');
        text_response('', 405);
    }
    if (!$authenticated) {
        text_response('Phiên GM đã hết hạn.', 403);
    }
    admin_catalog();
}
header('Content-Type: text/html; charset=UTF-8');

$csrf = $_SESSION['csrf'] ??= bin2hex(random_bytes(32));
$error = '';
$sentMail = $authenticated ? ($_SESSION['sent_mail'] ?? null) : null;
unset($_SESSION['sent_mail']);
$form = ['character_id' => '', 'title' => 'Quà từ GM', 'contents' => '', 'request_id' => bin2hex(random_bytes(16))]
    + array_fill_keys(array_keys(GM_COINS), '');
$itemNames = $quantities = array_fill(0, GM_MAX_ATTACHMENTS, '');

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $action = admin_text('action');
    if (!hash_equals($csrf, admin_text('csrf'))) {
        http_response_code(403);
        $error = 'Phiên GM đã đổi. Hãy tải lại trang rồi thử lại.';
    } elseif ($action === 'login' && !$authenticated) {
        if (hash_equals($code, admin_text('code'))) {
            session_regenerate_id(true);
            $_SESSION = ['gm' => $stamp];
            admin_redirect();
        }
        http_response_code(403);
        $error = 'Mã GM không đúng. Xem mã trong cửa sổ chạy Wartune.';
    } elseif ($action === 'logout' && $authenticated) {
        $_SESSION = [];
        session_destroy();
        admin_redirect();
    } elseif ($action === 'send' && $authenticated) {
        foreach (array_keys($form) as $key) {
            $form[$key] = admin_text($key);
        }
        $postedItems = (array)($_POST['item_name'] ?? []);
        $postedQuantities = (array)($_POST['quantity'] ?? []);
        foreach (array_keys($itemNames) as $index) {
            $item = $postedItems[$index] ?? '';
            $quantity = $postedQuantities[$index] ?? '';
            $itemNames[$index] = is_string($item) ? trim($item) : '';
            $quantities[$index] = is_string($quantity) ? trim($quantity) : '';
        }
        try {
            $_SESSION['sent_mail'] = admin_send($form, $itemNames, $quantities);
            admin_redirect();
        } catch (InvalidArgumentException $failure) {
            http_response_code(422);
            $error = $failure->getMessage();
        } catch (RuntimeException $failure) {
            http_response_code(503);
            $error = $failure->getMessage();
        }
    } else {
        http_response_code(403);
        $error = 'Hãy mở khóa trang GM trước.';
    }
}
session_write_close();

$players = $authenticated ? query(
    'SELECT c.id, c.nickname, a.username FROM characters c JOIN accounts a ON a.id = c.account_id
     WHERE c.server_id = ? AND c.active = 1 ORDER BY c.nickname, c.id', [env_value('WARTUNE_PORTAL_SERVER_ID')]
)->fetchAll(PDO::FETCH_ASSOC) : [];
$coinLabels = ['gold' => 'Vàng', 'balens' => 'Kim cương', 'bound_balens' => 'Kim cương khóa'];
?>
<!doctype html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Gửi thư GM · Wartune Reborn</title>
    <link rel="stylesheet" href="/portal.css">
    <link rel="stylesheet" href="/admin.css?v=2">
</head>
<body>
<header class="top">
    <a class="brand" href="/">Wartune <span>Reborn</span></a>
    <nav class="portal-nav" aria-label="Điều hướng">
        <a href="/">Web chơi game</a>
        <?php if ($authenticated): ?>
            <form method="post">
                <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                <button class="plain" name="action" value="logout">Khóa trang GM</button>
            </form>
        <?php endif ?>
    </nav>
</header>
<?php if (!$authenticated): ?>
    <main class="portal-page">
        <section class="card">
            <h1>Quản trị GM</h1>
            <p class="gm-hint">Nhập mã GM hiển thị trong cửa sổ chạy Wartune.</p>
            <?php if ($error !== ''): ?><p class="error" role="alert"><?= escape($error) ?></p><?php endif ?>
            <form method="post" class="login">
                <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
                <label>Mã GM <input name="code" type="password" autocomplete="off" required autofocus></label>
                <button name="action" value="login">Mở khóa</button>
            </form>
        </section>
    </main>
<?php else: ?>
    <main class="gm-page">
        <h1>Gửi thư GM</h1>
        <?php if ($error !== ''): ?><p class="error" role="alert"><?= escape($error) ?></p><?php endif ?>
        <?php if ($sentMail !== null): ?>
            <p class="gm-success" role="status">Đã gửi thư #<?= escape($sentMail) ?>. Người chơi có thể mở hộp thư để nhận quà.</p>
        <?php endif ?>
        <form method="post" class="gm-form">
            <input type="hidden" name="csrf" value="<?= escape($csrf) ?>">
            <input type="hidden" name="request_id" value="<?= escape($form['request_id']) ?>">
            <div class="gm-columns">
                <fieldset class="card gm-card">
                    <legend>Thông tin thư</legend>
                    <label>Nhân vật nhận
                        <select name="character_id" required>
                            <option value="">Chọn nhân vật</option>
                            <?php foreach ($players as $player): ?>
                                <option value="<?= escape($player['id']) ?>" <?= (string)$player['id'] === $form['character_id'] ? 'selected' : '' ?>>
                                    <?= escape($player['nickname']) ?> · <?= escape($player['username']) ?>
                                </option>
                            <?php endforeach ?>
                        </select>
                    </label>
                    <?php if (!$players): ?><p class="gm-hint">Nhân vật sẽ xuất hiện sau khi tạo trong game.</p><?php endif ?>
                    <label>Tiêu đề
                        <input name="title" maxlength="64" required value="<?= escape($form['title']) ?>">
                    </label>
                    <label>Nội dung
                        <textarea name="contents" maxlength="300" rows="5"><?= escape($form['contents']) ?></textarea>
                    </label>
                </fieldset>
                <fieldset class="card gm-card">
                    <legend>Quà đính kèm</legend>
                    <p class="gm-hint">Tối đa 5 ô mỗi thư, tính cả các loại xu.</p>
                    <div class="gm-coins">
                        <?php foreach ($coinLabels as $key => $label): ?>
                            <label><?= escape($label) ?>
                                <input type="number" min="0" max="<?= GM_MAX_AMOUNT ?>" step="1" name="<?= escape($key) ?>"
                                       value="<?= escape($form[$key]) ?>" placeholder="0">
                            </label>
                        <?php endforeach ?>
                    </div>
                    <div class="gm-attachment-actions">
                        <button class="secondary" type="button" id="gm-open-catalog" aria-haspopup="dialog">Sổ vật phẩm</button>
                        <span class="gm-hint" id="gm-slot-count" role="status"></span>
                    </div>
                    <p class="gm-hint" id="gm-empty-items">Chưa chọn vật phẩm.</p>
                    <div class="gm-items">
                        <?php foreach ($itemNames as $index => $item): ?>
                            <div class="gm-item" <?= $item === '' && $quantities[$index] === '' ? 'hidden' : '' ?>>
                                <label>Vật phẩm
                                    <input name="item_name[]" value="<?= escape($item) ?>" readonly>
                                </label>
                                <label>Số lượng
                                    <input type="number" name="quantity[]" min="1" max="<?= GM_MAX_AMOUNT ?>" step="1"
                                           value="<?= escape($quantities[$index]) ?>" placeholder="1">
                                </label>
                                <button class="plain" type="button">Bỏ</button>
                            </div>
                        <?php endforeach ?>
                    </div>
                </fieldset>
            </div>
            <div class="gm-submit">
                <button name="action" value="send" <?= !$players ? 'disabled' : '' ?>>Gửi thư</button>
            </div>
        </form>
    </main>
    <dialog class="gm-catalog" id="gm-catalog" aria-labelledby="gm-catalog-title">
        <header class="gm-catalog-header">
            <h2 id="gm-catalog-title">Sổ vật phẩm</h2>
            <button class="plain" type="button" id="gm-close-catalog">Đóng</button>
        </header>
        <label>Tìm theo tên
            <input class="gm-catalog-search" id="gm-catalog-search" type="search" placeholder="Ví dụ Loa Nhỏ" autocomplete="off">
        </label>
        <p class="gm-hint" id="gm-catalog-status" role="status"></p>
        <ul class="gm-catalog-list" id="gm-catalog-list" aria-label="Danh sách vật phẩm"></ul>
        <nav class="gm-catalog-nav" id="gm-catalog-nav" aria-label="Trang của sổ vật phẩm" hidden>
            <button class="plain" id="gm-catalog-prev" type="button">Trang trước</button>
            <span id="gm-catalog-page"></span>
            <button class="plain" id="gm-catalog-next" type="button">Trang sau</button>
        </nav>
    </dialog>
    <script src="/admin.js?v=2" defer></script>
<?php endif ?>
</body>
</html>
