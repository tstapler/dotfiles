#!/bin/sh
# Install or update Claude Desktop from Anthropic's apt repo without apt/dpkg
# (Anthropic ships Debian packages only). Idempotent: exits 0 when current.
#   claude-desktop-update           install/update to the newest release
#   claude-desktop-update --latest  print "<version> <pool path> <sha256>" only
#   claude-desktop-update --notify  if newer, ask via desktop notification
#                                   ("Update now" button) and install on click
set -eu

BASE=${CLAUDE_DESKTOP_REPO:-https://downloads.claude.ai/claude-desktop/apt/stable}
ROOT=${CLAUDE_DESKTOP_ROOT:-$HOME/.local/opt/claude-desktop}
BIN=${CLAUDE_DESKTOP_BIN:-$HOME/.local/bin}
SHARE=${CLAUDE_DESKTOP_SHARE:-$HOME/.local/share}

case $(uname -m) in
x86_64) deb_arch=amd64 ;;
aarch64 | arm64) deb_arch=arm64 ;;
*) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

packages_index() {
    if [ -n "${CLAUDE_DESKTOP_PACKAGES_FILE:-}" ]; then
        cat "$CLAUDE_DESKTOP_PACKAGES_FILE"
    else
        curl -fsSL "$BASE/dists/stable/main/binary-$deb_arch/Packages"
    fi
}

# Highest version wins via sort -V; the index lists every release ever shipped.
latest() {
    packages_index | awk -v RS= -F'\n' '{
        v = f = s = ""
        for (i = 1; i <= NF; i++) {
            if ($i ~ /^Version: /) v = substr($i, 10)
            else if ($i ~ /^Filename: /) f = substr($i, 11)
            else if ($i ~ /^SHA256: /) s = substr($i, 9)
        }
        if (v != "" && f != "" && s != "") print v, f, s
    }' | sort -V -k1,1 | tail -n 1
}

entry=$(latest)
[ -n "$entry" ] || { echo "no claude-desktop release found in index" >&2; exit 1; }
if [ "${1:-}" = "--latest" ]; then echo "$entry"; exit 0; fi

version=${entry%% *}
rest=${entry#* }
pool_path=${rest% *}
sha256=${rest##* }

installed=$(cat "$ROOT/.version" 2>/dev/null || true)
if [ "$installed" = "$version" ] && [ -x "$ROOT/current/usr/lib/claude-desktop/claude-desktop" ]; then
    echo "claude-desktop $version is current"
    exit 0
fi

# Only reached when an update exists. A dismissed or ignored prompt is simply
# asked again on the next timer run.
if [ "${1:-}" = "--notify" ]; then
    action=$(timeout 3600 notify-send --app-name="Claude Desktop" --icon=claude-desktop \
        --action=update="Update now" --wait \
        "Claude Desktop $version is available" "Installed: ${installed:-none}" || true)
    [ "$action" = "update" ] || exit 0
fi

echo "claude-desktop: ${installed:-none} -> $version"
mkdir -p "$ROOT" "$BIN" "$SHARE/applications" "$SHARE/icons" "$SHARE/mime/packages"
tmp=$(mktemp -d "$ROOT/.download.XXXXXX")
trap 'rm -rf "$tmp"' EXIT

curl -fsSL -o "$tmp/pkg.deb" "$BASE/$pool_path"
echo "$sha256  $tmp/pkg.deb" | sha256sum -c - >/dev/null || { echo "sha256 mismatch for $pool_path" >&2; exit 1; }

(cd "$tmp" && ar x pkg.deb)
mkdir "$tmp/root"
tar -xf "$tmp"/data.tar.* -C "$tmp/root"

rm -rf "${ROOT:?}/$version"
mv "$tmp/root" "$ROOT/$version"
ln -sfn "$ROOT/$version" "$ROOT/current.new"
mv -T "$ROOT/current.new" "$ROOT/current"
echo "$version" > "$ROOT/.version"

ln -sfn "$ROOT/current/usr/lib/claude-desktop/claude-desktop" "$BIN/claude-desktop"
sed "s|^Exec=claude-desktop|Exec=$BIN/claude-desktop|" \
    "$ROOT/current/usr/share/applications/com.anthropic.Claude.desktop" \
    > "$SHARE/applications/com.anthropic.Claude.desktop"
cp -r "$ROOT/current/usr/share/icons/hicolor" "$SHARE/icons/"
cp "$ROOT/current/usr/lib/claude-desktop/resources/linux-mime/com.anthropic.Claude.xml" \
    "$SHARE/mime/packages/com.anthropic.Claude.xml"
update-mime-database "$SHARE/mime" >/dev/null 2>&1 || true
update-desktop-database "$SHARE/applications" >/dev/null 2>&1 || true
gtk-update-icon-cache -q -t "$SHARE/icons/hicolor" >/dev/null 2>&1 || true

# Keep the previous release for rollback; drop anything older.
find "$ROOT" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*' | sort -V | head -n -2 |
    while read -r old; do rm -rf "$old"; done
echo "claude-desktop $version installed"
if [ "${1:-}" = "--notify" ]; then
    notify-send --app-name="Claude Desktop" --icon=claude-desktop \
        "Claude Desktop $version installed" "Restart the app to use it." || true
fi
