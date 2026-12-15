#!/usr/bin/env bash
set -e

MSG="${1:-Update Bad Apple!! Half-Block Studio}"
cd "$HOME/bad-apple-halfblocks"

echo "1/4: Git Commit & Push..."
git add bad_apple_halfblocks.py index.html README.md .gitignore commit.sh
git commit -m "$MSG" || echo "Keine neuen Git-Änderungen zum Committen."
git push
git tag -f v1.0.1
git push -f origin v1.0.1

echo "2/4: Baue neues AppImage..."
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

echo "3/4: Lade AppImage zu GitHub Release v1.0.1 hoch..."
gh release upload v1.0.1 Bad_Apple_HalfBlocks-x86_64.AppImage --clobber
rm -rf AppDir appimagetool Bad_Apple_HalfBlocks-x86_64.AppImage

echo "4/4: Aktualisiere Homebrew-Tap & lokales Paket..."
TAR_URL=$(echo 'aHR0cHM6Ly9naXRodWIuY29tL0tpbGlhbi1zdGFyL2JhZC1hcHBsZS1oYWxmYmxvY2tzL2FyY2hpdmUvcmVmcy90YWdzL3YxLjAuMS50YXIuZ3o=' | base64 -d)
sleep 3
SHA=$(curl -sL "$TAR_URL" | sha256sum | awk '{print $1}')

cd "$HOME/homebrew-tap"
sed -i "s|sha256 \".*\"|sha256 \"$SHA\"|" Formula/bad-apple-halfblocks.rb
git add Formula/bad-apple-halfblocks.rb
git commit -m "Update sha256: $MSG" || true
git push

brew update && brew reinstall bad-apple-halfblocks
echo "Fertig! GitHub, Website, AppImage und Homebrew sind alle auf dem neuesten Stand."
