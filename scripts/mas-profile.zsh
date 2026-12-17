#!/usr/bin/env zsh
# Mac App Store 用の provisioning profile を App Store Connect から取り、
# build/mas/embedded.provisionprofile に置く（sign-mas.zsh が使う）。
#
# 使い方:
#   op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/mas-profile.zsh
set -euo pipefail
cd "${0:A:h}/.."

NAME="Archival Packager Mac App Store"
OUT="build/mas/embedded.provisionprofile"
mkdir -p "${OUT:h}"
uv run -q --no-project --with pyjwt --with cryptography python -I scripts/asc.py GET \
  "/v1/profiles?filter[name]=${NAME// /%20}&filter[profileState]=ACTIVE" \
  | python3 -c "
import base64, json, sys
d = json.load(sys.stdin)['data']
if not d:
    sys.exit('有効な profile がありません: $NAME')
a = d[0]['attributes']
open('$OUT', 'wb').write(base64.b64decode(a['profileContent']))
print('  ', a['name'], a['profileType'], '期限', a['expirationDate'][:10])
"
print "  $OUT"
