#!/usr/bin/env bash
# Desktop (1280) and phone (390) screenshots of each direction, trimmed to the page's height.
set -euo pipefail
cd "$(dirname "$0")"
pages=("$@")
[ ${#pages[@]} -eq 0 ] && pages=(a-counter b-rose b2-rose b2-rose-1-story b2-rose-8-stories c-index d-words)
for n in "${pages[@]}"; do
  for v in desktop:1280 phone:390; do
    name=${v%%:*}; w=${v##*:}
    out=shots/$n-$name.png
    chromium --headless=new --hide-scrollbars --screenshot="$out" --window-size="$w,16000" "file://$PWD/$n.html" 2>/dev/null
    g=$(magick "$out" -fuzz 1% -format %@ info:)
    h=$(echo "$g" | sed -E 's/[0-9]+x([0-9]+)\+[0-9]+\+([0-9]+)/\1 \2/' | awk '{print $1+$2+24}')
    magick "$out" -crop "${w}x${h}+0+0" +repage "$out"
  done
done
for n in "${pages[@]}"; do identify shots/$n-*.png; done
