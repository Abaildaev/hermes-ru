#!/usr/bin/env bash
# Оригинальный Hermes из проверенного коммита. Изменения в рабочем дереве донора не копируются.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")/.." && pwd -P)"
pin=a6a705983d77be85fa50121eb5f7768f4f6c321d
patch="$here/patches/hermes-ru.patch"
target=${1:?Нужен новый каталог для Hermes}
if [[ -e "$target" || -L "$target" ]]; then echo 'Папка назначения уже занята.' >&2; exit 1; fi
mkdir -p "$(dirname "$target")"
parent="$(cd "$(dirname "$target")" && pwd -P)"
stage="$(mktemp -d "$parent/.hermes-build-XXXXXXXX")"
cleanup() { rm -rf -- "$stage"; }
trap cleanup EXIT
donor=${HERMES_UPSTREAM:-"$here/hermes"}
if ! git -C "$donor" cat-file -e "$pin^{commit}" 2>/dev/null; then
    donor="$stage/upstream"
    git init -q "$donor"
    git -C "$donor" -c transfer.fsckObjects=true fetch --no-tags --depth 1 \
        https://github.com/NousResearch/hermes-agent.git "$pin"
fi
[[ "$(git -C "$donor" rev-parse "$pin^{commit}")" = "$pin" ]]
mkdir "$stage/src"
git -C "$donor" archive "$pin" | tar -xf - -C "$stage/src"
(
    cd "$stage/src"
    export GIT_CEILING_DIRECTORIES="$stage"
    git apply --no-index --check "$patch"
    git apply --no-index "$patch"
    test -s hermes_cli/ru_catalog.py
    test -s plugins/model-providers/openuncensored/plugin.yaml
    test -s apps/desktop/scripts/build-webapp.mjs
    printf '%s\n' "$pin" > .ru-upstream
    python3 -c 'import sys,hashlib;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$patch" > .ru-patch
)
mv "$stage/src" "$target"
printf 'Подготовлен исходный код Hermes Agent 1.0.8 RU в %s\n' "$target"
