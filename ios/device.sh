#!/bin/bash
# Build an archive for real iPhone hardware. Apple signing stays on the owner's Mac.
set -euo pipefail
cd "$(dirname "$0")/.."
dest="${1:?Specify output directory}"
mkdir -p "$dest"
dest="$(cd "$dest" && pwd)"
archive="$dest/AlQuran.xcarchive"
xcodebuild -project ios/AlQuran.xcodeproj -scheme AlQuran -configuration Release \
    -destination 'generic/platform=iOS' -archivePath "$archive" \
    -derivedDataPath "$dest/derived" CODE_SIGNING_ALLOWED=NO archive
app="$archive/Products/Applications/AlQuran.app"
plutil -lint "$app/Info.plist" "$app/PrivacyInfo.xcprivacy"
xcrun lipo "$app/AlQuran" -verify_arch arm64
xcrun vtool -show-build "$app/AlQuran" | grep -E 'platform +IOS$'
test -s "$app/Reader/Prayer.js"
test -s "$app/Reader/index.html"
test -s "$app/Reader/data/ara-quranuthmanihaf.bin"
test -s "$app/AppIcon60@3x.png"
test -s "$app/AppIcon60@2x.png"
test "$(plutil -extract CFBundleIdentifier raw "$app/Info.plist")" = com.barzandh.alquran.travel
plutil -extract NSLocationAlwaysAndWhenInUseUsageDescription raw "$app/Info.plist"
ditto -c -k --keepParent "$archive" "$dest/AlQuran-unsigned.xcarchive.zip"
cd "$dest"
unzip -tq AlQuran-unsigned.xcarchive.zip
shasum -a 256 AlQuran-unsigned.xcarchive.zip > SHA256.txt
cat SHA256.txt
