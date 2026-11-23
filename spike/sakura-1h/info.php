<?php
// 確認 #7: PHP のバージョンと SQLite（phpinfo() 全体は出さない）
header('Content-Type: text/plain; charset=utf-8');
echo "PHP " . PHP_VERSION . "\n";
echo "SAPI " . PHP_SAPI . "\n";
foreach (['pdo_sqlite', 'sqlite3', 'curl', 'openssl', 'mbstring', 'json'] as $ext) {
    echo str_pad($ext, 12) . (extension_loaded($ext) ? "OK" : "なし") . "\n";
}
if (extension_loaded('openssl')) {
    echo "OpenSSL " . OPENSSL_VERSION_TEXT . "\n";
}
