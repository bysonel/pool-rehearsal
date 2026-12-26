#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .evidence/assets/data
cd .evidence/assets
if shasum -a 256 -c ../../pins.txt >/dev/null 2>&1; then
    exit 0
fi
get() {
    curl -fsSL --retry 2 --proto '=https' --proto-redir '=https' "$1" -o "$2"
}
for v in 2.5.8 2.6.0 2.7.0; do
    mkdir -p "$v"
    root="https://github.com/256foundation/hydrapool/releases/download/v$v"
    name=hydrapool-aarch64-unknown-linux-gnu
    get "$root/config-example.toml" "$v/config-example.toml"
    get "$root/$name.tar.xz" "$v/bundle.tar.xz"
    case "$v" in
        2.5.8) digest=7ac5c7e5bf01dad508903c3acc6131ac8f1aa2511ca445735cb584d3d0f59234 ;;
        2.6.0) digest=1a64d00f5b83c70d26d47ca66d5cdb616753d1e9d9ea19ef71d3d1e4c0c7b4ac ;;
        2.7.0) digest=ca2a7c61f1d60b6d01a15e119915d0d885d30a6058e601f338a7877b7462c461 ;;
    esac
    echo "$digest  $v/bundle.tar.xz" | shasum -a 256 -c -
    tar -xJf "$v/bundle.tar.xz" -C "$v" --strip-components=1 "$name/hydrapool" "$name/hydrapool_cli"
done
files=https://raw.githubusercontent.com/p2poolv2/p2poolv2/a7122aaff145d89aff5d70d956c644e42a435c04/p2poolv2_tests/test_data
get "$files/gbt/signet/gbt-no-transactions.json" data/gbt-no-transactions.json
get "$files/validation/stratum/gbt_with_transactions.json" data/gbt_with_transactions.json
python3 -m pip download --disable-pip-version-check --only-binary=:all: --no-deps --platform manylinux2014_aarch64 --python-version 312 -d data rocksdict==0.3.29 python-bitcoinlib==0.12.2
shasum -a 256 -c ../../pins.txt
