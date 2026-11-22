#!/bin/sh
# 確認 #1: どの Python があるかを、Python のパスに頼らずに調べる（/bin/sh で動く）
echo "Content-Type: text/plain; charset=utf-8"
echo ""
echo "== whoami / home =="
id
echo "HOME=$HOME"
echo ""
echo "== python の候補 =="
for p in /usr/local/bin/python3 /usr/local/bin/python3.* /usr/bin/python3 /usr/local/bin/python "$HOME/local/bin/python3"; do
  if [ -x "$p" ]; then
    echo "$p -> $("$p" --version 2>&1)"
  fi
done
echo ""
echo "== which =="
which python3 python 2>&1
echo ""
echo "== OpenSSL =="
openssl version 2>&1
echo ""
echo "== uname =="
uname -a
