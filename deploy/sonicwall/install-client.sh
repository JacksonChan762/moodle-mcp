#!/bin/bash
set -euo pipefail
case "$1" in
  amd64) file=ConnectTunnel_Linux64-12.43.00281.tar
    sum=42b240d6700551e58098b51eca2fd8408f6c623c7a28a5ad1d8c51d97a8e6c38 ;;
  arm64) file=ConnectTunnel_Linux_arm64-12.43.00281.tar
    sum=9307b627f8a8b30ff6c3ac9ca6553363925bbbc562eead9f6a2121797f230b27 ;;
  *) echo "Unsupported CPU" >&2; exit 1 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 -o client.tar "https://www.eduhk.hk/ocio/webdoc/all_res/sw/$file"
echo "$sum  client.tar" | sha256sum -c -
tar xf client.tar
tar xjf ConnectTunnel*.tar.bz2 -C /
cd /usr/local/Aventail
cp "$work/version" .
chown -R root:root .
chmod 4755 AvConnect
chmod 755 startct.sh startctui.sh
ln -s /etc/ssl/certs certs
ln -s "$PWD/startctui.sh" /usr/bin/startctui
ln -s "$PWD/startct.sh" /usr/bin/startct
