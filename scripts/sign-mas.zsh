#!/usr/bin/env zsh
# Mac App Store 版を作る。build/macos の .app を build/mas に複製し、
# GPL-2.0 の ClamAV 関連ファイルを除いたうえで App Sandbox つきで
# Apple Distribution 署名して .pkg にまとめる。
#
# 使い方: ./scripts/sign-mas.zsh [ビルド番号]
#
# 前提:
#   - ./scripts/build.zsh と ./scripts/sign.zsh を済ませてあること
#   - build/mas/embedded.provisionprofile（./scripts/mas-profile.zsh で取る）
#   - キーチェーンに Apple Distribution と 3rd Party Mac Developer Installer の証明書
set -euo pipefail

cd "${0:A:h}/.."

SRC="$(find build/macos -maxdepth 1 -name "*.app" 2>/dev/null | head -1)"
APP="build/mas/${SRC:t}"
PROFILE="build/mas/embedded.provisionprofile"
IDENTITY="Apple Distribution: Satoru Nakamura (Q6S8JS6GWV)"
INSTALLER="3rd Party Mac Developer Installer: Satoru Nakamura (Q6S8JS6GWV)"
ENT_APP="scripts/entitlements-mas.plist"
ENT_CHILD="scripts/entitlements-mas-inherit.plist"
BUILD_NO="${1:-$(date +%Y%m%d%H%M)}"

[[ -d "$SRC" ]] || { print -u2 "アプリが見つかりません（./scripts/build.zsh を先に）"; exit 1 }
[[ -x "$SRC/Contents/Resources/bin/sf" ]] || { print -u2 "同梱ツールが未配置です（./scripts/sign.zsh を先に）"; exit 1 }
[[ -f "$PROFILE" ]] || { print -u2 "profile がありません: $PROFILE（./scripts/mas-profile.zsh を先に）"; exit 1 }

print "[1/5] 複製・ClamAV 除去・Info.plist"
rm -rf "$APP"
mkdir -p build/mas
ditto "$SRC" "$APP"

# GPL-2.0 の ClamAV 関連バイナリ・ライブラリ・証明書は Mac App Store 版には同梱しない。
BIN="$APP/Contents/Resources/bin"
rm -rf "$BIN/clamscan" "$BIN/freshclam" "$BIN/clamav-certs" "$BIN"/libclam* "$BIN"/libfreshclam*

# NOTICE からも ClamAV の同梱記載を除く（実物と一致させる）。
python3 - "$APP/Contents/Resources/NOTICE" <<'PYEOF'
import re, sys
from pathlib import Path

p = Path(sys.argv[1])
if p.is_file():
    text = p.read_text(encoding="utf-8")
    text = re.sub(r"### ClamAV .*?(?=### siegfried )", "", text, flags=re.S)
    text = text.replace(
        "このファイルは配布物に必ず同梱してください。**とくに ClamAV は GPL-2.0 であり、\n"
        "表示だけでなくソースコードの入手手段を示す義務があります**（後述）。",
        "このファイルは配布物に必ず同梱してください。Mac App Store 版には ClamAV（GPL-2.0）は同梱していません。",
    )
    p.write_text(text, encoding="utf-8")
PYEOF

PLIST="$APP/Contents/Info.plist"
VERSION=$(plutil -extract CFBundleShortVersionString raw "$PLIST")
plutil -replace LSApplicationCategoryType -string "public.app-category.productivity" "$PLIST"
plutil -replace ITSAppUsesNonExemptEncryption -bool NO "$PLIST"
plutil -replace CFBundleVersion -string "$BUILD_NO" "$PLIST"
cp "$PROFILE" "$APP/Contents/embedded.provisionprofile"
print "  $VERSION ($BUILD_NO) / bin: $(ls "$BIN" | tr '\n' ' ')"

if [[ -n "$(find "$APP" -type l -exec sh -c 'case "$(readlink "$1")" in /*) echo "$1";; esac' _ {} \; 2>/dev/null)" ]]; then
  print -u2 "バンドルの外を指す symlink が残っています（./scripts/sign.zsh を先に）"; exit 1
fi

print "[2/5] バンドル内の Mach-O を署名（深い順）"
typeset -a machos
while IFS= read -r f; do
  [[ -n "$f" ]] && machos+=("$f")
done < <(find "$APP" -type f -exec sh -c 'file -b "$1" | grep -q "Mach-O" && echo "$1"' _ {} \; 2>/dev/null \
         | awk -F/ '{print NF"\t"$0}' | sort -rn | cut -f2-)
print "  対象 ${#machos[@]} 件"
SF="$BIN/sf"
JAVA="$BIN/jre/bin/java"
JSPAWN="$BIN/jre/lib/jspawnhelper"
for f in "${machos[@]}"; do
  [[ "$f" == "$APP/Contents/MacOS/"* ]] && continue
  if [[ "$f" == "$SF" || "$f" == "$JAVA" || "$f" == "$JSPAWN" ]]; then
    codesign --force -s "$IDENTITY" --entitlements "$ENT_CHILD" "$f" 2>/dev/null
  else
    codesign --force -s "$IDENTITY" "$f" 2>/dev/null
  fi
done
while IFS= read -r fw; do
  [[ -n "$fw" ]] && codesign --force -s "$IDENTITY" "$fw" 2>/dev/null
done < <(find "$APP" -type d -name "*.framework" 2>/dev/null | awk -F/ '{print NF"\t"$0}' | sort -rn | cut -f2-)

print "[3/5] アプリ本体を署名（サンドボックス）"
codesign --force -s "$IDENTITY" --entitlements "$ENT_APP" "$APP"

print "[4/5] 検証"
codesign --verify --strict --deep "$APP" && print "  codesign --verify --strict --deep: OK"
codesign -d --entitlements - --xml "$APP" 2>/dev/null | plutil -p - | grep -E "sandbox|application-identifier" | sed 's/^/  /'

print "[5/5] .pkg にまとめる"
PKG="build/mas/ArchivalPackager-${VERSION}-${BUILD_NO}.pkg"
rm -f "$PKG"
productbuild --component "$APP" /Applications --sign "$INSTALLER" "$PKG" >/dev/null
pkgutil --check-signature "$PKG" | grep -E "Status|3rd Party" | sed 's/^/  /'
print "  $PKG ($(du -h "$PKG" | cut -f1))"
print
print "  次: op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/upload-mas.zsh $PKG"
