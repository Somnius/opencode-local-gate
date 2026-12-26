#!/usr/bin/env bash
# install-rea.sh TARGET : put the pinned REA in TARGET (an absolute path that does not exist yet) and write TARGET/mcp-rea.json.
# The files beside this script (package.json, package-lock.json, mcp-rea.template.json) are the pin. No install scripts run.
# OC_REA_NODE picks another node. Remove with: rm -rf TARGET
set -euo pipefail
VERSION=7.2.0
INTEGRITY='sha512-cI5q3PhNHIhvpKtY3tqkIDcdfo79S2gcM3xtzzkkz1YYqEyfk7uvu20niLCqvMqyS4Eel03cEfxzg3xj8Ku4pg=='
here=$(cd "$(dirname "$0")" && pwd)
die() { echo "install-rea: $*" >&2; exit 1; }
[ $# = 1 ] || die "usage: install-rea.sh TARGET"
target=$1
[[ $target =~ ^/[A-Za-z0-9._/-]+$ ]] || die "TARGET must be an absolute path of letters, digits and . _ - /"
[ ! -e "$target" ] || die "$target already exists; remove it first"

node=${OC_REA_NODE:-$(command -v node || true)}; [ -n "$node" ] || die "node not found"
node=$("$node" -p process.execPath)   # the real program, not a mise or asdf shim
"$node" -e 'const [a,b,c]=process.versions.node.split(".").map(Number),ge=(x,y,z)=>a>x||a==x&&(b>y||b==y&&c>=z);
  process.exit(a==22&&ge(22,23,4)||a==24&&ge(24,22,1)||ge(26,12,1)?0:1)' || die "$node does not fit REA $VERSION (needs ^22.23.4, ^24.22.1 or >=26.12.1)"
npm=$(command -v npm) || die "npm not found"

"$node" -e 'const l=require(process.argv[1]),p=l.packages["node_modules/rea-agents"],r=l.packages[""].dependencies["rea-agents"];
  if(r!==process.argv[2]||p.version!==process.argv[2]||p.integrity!==process.argv[3]){console.error(r,p.version,p.integrity);process.exit(1)}' \
  "$here/package-lock.json" "$VERSION" "$INTEGRITY" || die "the lockfile does not match the pinned version and checksum"

mkdir -p "$(dirname "$target")"
tmp=$(mktemp -d "$target.new.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/app" "$tmp/cache" "$tmp/home"
cp "$here/package.json" "$here/package-lock.json" "$tmp/app/"
# npm checks every download against the lockfile's checksum and stops on a mismatch
(cd "$tmp/app" && env -i PATH="$(dirname "$node"):/usr/bin" HOME="$tmp/home" npm_config_cache="$tmp/cache" npm_config_userconfig=/dev/null \
  npm_config_registry=https://registry.npmjs.org/ nice -n 10 "$npm" ci --ignore-scripts --no-audit --no-fund)
got=$("$node" -p 'require(process.argv[1]).version' "$tmp/app/node_modules/rea-agents/package.json")
[ "$got" = "$VERSION" ] || die "installed $got, wanted $VERSION"
sed -e "s#@NODE@#$node#" -e "s#@TARGET@#$target#" "$here/mcp-rea.template.json" > "$tmp/app/mcp-rea.json"
[ ! -e "$target" ] || die "$target appeared meanwhile"
mv "$tmp/app" "$target"
echo "REA $VERSION is in $target (node: $node); server entry: $target/mcp-rea.json"
