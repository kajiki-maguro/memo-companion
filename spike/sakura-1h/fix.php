<?php
// 救済策アの確認: PHP から同じフォルダの noperm.cgi を 755 にできるか
// 対象はこのファイルと同じフォルダの noperm.cgi だけ（ほかのファイルには触らない）
header('Content-Type: text/plain; charset=utf-8');
$target = __DIR__ . '/noperm.cgi';
clearstatcache();
if (!file_exists($target)) {
    echo "noperm.cgi が見つからない\n";
    exit;
}
$before = substr(sprintf('%o', fileperms($target)), -4);
$owner = fileowner($target);
$me = function_exists('posix_geteuid') ? posix_geteuid() : getmyuid();
$ok = @chmod($target, 0755);
clearstatcache();
$after = substr(sprintf('%o', fileperms($target)), -4);
echo "SAPI: " . PHP_SAPI . "\n";
echo "ファイルの持ち主: $owner / PHP の実行ユーザー: $me\n";
echo "前: $before → 後: $after\n";
echo $ok ? "chmod: OK（次に noperm.cgi を開く）\n" : "chmod: NG\n";
