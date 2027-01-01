#!/bin/sh
# Toglie Metal da macOS 27 e rimette quello che c'era prima.
M=$(cd "$(dirname "$0")" && pwd)/metal
echo "Scrivi la password di macOS e premi Invio. Mentre la scrivi non si vede niente: e' giusto."
exec sudo sh "$M/i" undo
