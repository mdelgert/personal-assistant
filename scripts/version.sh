#!/usr/bin/env bash
# What to call the current commit: the release tag first, then how far it is past it.
#   v2026.12.30.6                        the release itself
#   v2026.12.30.6 + 2 commits (2afb64f)  a later build from main
#   v2026.12.30.6 (3dd0c9d, dev)         built elsewhere, unless BUILT_FROM=main
set -euo pipefail
from=${BUILT_FROM:-dev}
sha=$(git rev-parse HEAD)
sha=${sha:0:7}
past=0
if described=$(git describe --tags --long --match 'v[0-9]*' 2>/dev/null); then
  described=${described%-g*}
  version=${described%-*}
  past=${described##*-}
elif [ "$from" = main ]; then
  echo "The release tags are missing. Get them with: git fetch --tags --unshallow" >&2
  exit 1
else
  version="no release"
fi
case $past in
  0) ;;
  1) version+=" + 1 commit" ;;
  *) version+=" + $past commits" ;;
esac
if [ "$from" != main ]; then
  version+=" ($sha, $from)"
elif [ "$past" != 0 ]; then
  version+=" ($sha)"
fi
echo "$version"
