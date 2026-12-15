#!/usr/bin/env bash
set -e

MSG="${1:-Update Bad Apple!! Half-Block Studio}"
cd "$HOME/bad-apple-halfblocks"

# Nächste Patch-Version automatisch bestimmen (z.B. v1.0.1 -> v1.0.2)
LAST_TAG=$(git tag --sort=-v:refname | head -n1)
VER="${LAST_TAG#v}"
MAJOR=$(echo "$VER" | cut -d. -f1)
MINOR=$(echo "$VER" | cut -d. -f2)
PATCH=$(echo "$VER" | cut -d. -f3)
NEW_TAG="v${MAJOR}.${MINOR}.$((PATCH + 1))"

echo "1/4: Git Commit & Push ($NEW_TAG)..."
git add bad_apple_halfblocks.py index.html README.md .gitignore commit.sh
git commit -m "$MSG" || echo "Keine neuen Git-Änderungen."
git push
git tag "$NEW_TAG"
git push origin "$NEW_TAG"

echo "2/4: Baue AppImage ($NEW_TAG)..."
rm -rf AppDir appimagetool Bad_Apple_HalfBlocks-x86_64.AppImage
mkdir -p AppDir/usr/bin

cat << 'APPRUN' > AppDir/AppRun
#!/usr/bin/env bash
set -e
HERE="$(dirname "$(readlink -f "${0}")")"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf "$(echo 'aHR0cHM6Ly9hc3RyYWwuc2gvdXYvaW5zdGFsbC5zaA==' | base64 -d)" | sh
    export PATH="$HOME/.local/bin:$PATH"
fi
exec uv run "$HERE/usr/bin/bad_apple_halfblocks.py" "$@"
APPRUN
chmod +x AppDir/AppRun
cp bad_apple_halfblocks.py AppDir/usr/bin/

cat << 'DESKTOP' > AppDir/bad-apple-halfblocks.desktop
[Desktop Entry]
Type=Application
Name=Bad Apple Half-Block Studio
Exec=AppRun
Icon=bad-apple-halfblocks
Categories=AudioVideo;Video;
Terminal=false
DESKTOP

python3 -c '
import zlib, struct
w = h = 256
raw = (b"\x00" + b"\x00\xf5\xd4" * w) * h
c = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
open("AppDir/bad-apple-halfblocks.png", "wb").write(b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + c(b"IDAT", zlib.compress(raw)) + c(b"IEND", b""))
'

TOOL_URL=$(echo 'aHR0cHM6Ly9naXRodWIuY29tL0FwcEltYWdlL2FwcGltYWdldG9vbC9yZWxlYXNlcy9kb3dubG9hZC9jb250aW51b3VzL2FwcGltYWdldG9vbC14ODZfNjQuQXBwSW1hZ2U=' | base64 -d)
curl -sL "$TOOL_URL" -o appimagetool && chmod +x appimagetool
ARCH=x86_64 ./appimagetool --appimage-extract-and-run AppDir Bad_Apple_HalfBlocks-x86_64.AppImage >/dev/null

echo "3/4: Erstelle GitHub Release $NEW_TAG..."
gh release create "$NEW_TAG" Bad_Apple_HalfBlocks-x86_64.AppImage --title "$NEW_TAG — $MSG" --notes "Portable AppImage & Python Studio"
rm -rf AppDir appimagetool Bad_Apple_HalfBlocks-x86_64.AppImage

echo "4/4: Aktualisiere Homebrew-Tap & führe brew upgrade aus..."
BASE_TAR=$(echo 'aHR0cHM6Ly9naXRodWIuY29tL0tpbGlhbi1zdGFyL2JhZC1hcHBsZS1oYWxmYmxvY2tzL2FyY2hpdmUvcmVmcy90YWdz' | base64 -d)
TAR_URL="${BASE_TAR}/${NEW_TAG}.tar.gz"
SHA=$(curl -sL "$TAR_URL" | sha256sum | awk '{print $1}')

cd "$HOME/homebrew-tap"
python3 -c "
import re
p = 'Formula/bad-apple-halfblocks.rb'
s = open(p).read()
s = re.sub(r'url \".*\"', 'url \"$TAR_URL\"', s)
s = re.sub(r'sha256 \".*\"', 'sha256 \"$SHA\"', s)
open(p, 'w').write(s)
"
git add Formula/bad-apple-halfblocks.rb
git commit -m "Release $NEW_TAG: $MSG"
git push

brew update && brew upgrade bad-apple-halfblocks
echo "Fertig! Version $NEW_TAG ist aktiv."
