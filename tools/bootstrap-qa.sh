#!/bin/sh
# Isolated Linux x86-64 test dependencies. No credentials or system install.
set -eu
QA="${SLIMSHOT_QA:-/tmp/slimshot-qa}"
mkdir -p "$QA"; cd "$QA"
if [ ! -x node-v22.24.0-linux-x64/bin/node ]; then
 curl -fsSLo node.tar.xz https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-x64.tar.xz
 echo 'd97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2  node.tar.xz' | sha256sum -c -
 python3 -m tarfile -e node.tar.xz .
fi
export PATH="$QA/node-v22.24.0-linux-x64/bin:$PATH"
if [ ! -x node_modules/.bin/web-ext ]; then
 npm install --prefix "$QA" --ignore-scripts --no-audit --no-fund --save-exact web-ext@10.10.0
fi
if [ ! -x firefox/firefox ]; then
 curl -fsSLo firefox.tar.xz https://archive.mozilla.org/pub/firefox/releases/153.9.0esr/linux-x86_64/en-US/firefox-153.9.0esr.tar.xz
 echo '59d3245692ab4522bac50a8fe06d55e5783f95fe0bae9416bc93b113d3d8bc99  firefox.tar.xz' | sha256sum -c -
 python3 -m tarfile -e firefox.tar.xz .
fi
if [ ! -x geckodriver ]; then
 curl -fsSLo geckodriver.tar.gz https://github.com/mozilla/geckodriver/releases/download/v0.37.1/geckodriver-v0.37.1-linux64.tar.gz
 echo 'e815130ea95983e162ae91843b48d3a3ce991735635fce83a647afde21e09f7e  geckodriver.tar.gz' | sha256sum -c -
 python3 -m tarfile -e geckodriver.tar.gz .
fi
node_modules/.bin/web-ext --version
firefox/firefox --version
./geckodriver --version
