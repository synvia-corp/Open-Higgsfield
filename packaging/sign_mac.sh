#!/usr/bin/env bash
# Builds the Mac app, signs it with a Developer ID certificate, has Apple notarize it, staples the ticket, and makes
# a signed, notarized Open-Higgsfield-mac-apple-silicon.dmg. Run it on your own Mac from the repository root:
#
#   packaging/sign_mac.sh
#
# Needs: Python with `pip install -r requirements.txt pyinstaller pywebview`, a "Developer ID Application" certificate in
# your keychain, and a notarytool profile (`xcrun notarytool store-credentials <name>`). Override the defaults with
#   CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"   NOTARY_PROFILE=<name>
set -euo pipefail

NOTARY_PROFILE="${NOTARY_PROFILE:-videorouter-notary}"
: "${CODESIGN_IDENTITY:=$(security find-identity -v -p codesigning | sed -nE 's/.*"(Developer ID Application:[^"]+)".*/\1/p' | head -1)}"
[ -n "$CODESIGN_IDENTITY" ] || { echo "No Developer ID Application certificate found." >&2; exit 1; }
export CODESIGN_IDENTITY
APP="dist/Open Higgsfield.app"
DMG="Open-Higgsfield-mac-apple-silicon.dmg"

echo "== build and sign: $CODESIGN_IDENTITY"
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging/open-higgsfield.spec
codesign --verify --deep --strict --verbose=2 "$APP"

echo "== notarize the app"
rm -rf build/notarize && mkdir -p build/notarize
ditto -c -k --keepParent "$APP" build/notarize/app.zip
xcrun notarytool submit build/notarize/app.zip --keychain-profile "$NOTARY_PROFILE" --wait
xcrun stapler staple "$APP"

echo "== disk image"
rm -rf build/dmg "$DMG" && mkdir -p build/dmg
cp -R "$APP" build/dmg/ && ln -s /Applications build/dmg/Applications
hdiutil create -volname "Open Higgsfield" -srcfolder build/dmg -ov -format UDZO "$DMG"
codesign --sign "$CODESIGN_IDENTITY" --timestamp "$DMG"

echo "== notarize the disk image"
xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
xcrun stapler staple "$DMG"

echo "== check"
spctl -a -t exec -vv "$APP"
spctl -a -t open --context context:primary-signature -vv "$DMG"
xcrun stapler validate "$DMG"
echo "done: $DMG"
