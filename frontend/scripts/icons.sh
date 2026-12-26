#!/usr/bin/env bash
# Redraw the PNG icons from public/favicon.svg. Needs rsvg-convert (brew install librsvg).
set -euo pipefail
cd "$(dirname "$0")/../public"
rsvg-convert -w 192 -h 192 favicon.svg -o icon-192.png
rsvg-convert -w 512 -h 512 favicon.svg -o icon-512.png
rsvg-convert -w 180 -h 180 favicon.svg -o apple-touch-icon.png
# Android crops maskable icons to a circle, so the drawing is smaller on a full background.
sed -E 's#(<rect width="64" height="64"[^>]*/>)(.*)</svg>#\1<g transform="translate(8 8) scale(.75)">\2</g></svg>#' \
  favicon.svg | rsvg-convert -w 512 -h 512 -o icon-maskable-512.png
