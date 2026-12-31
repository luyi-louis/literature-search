#!/bin/sh
# Literature Search on Linux.  ./literature-search.sh : the window; closing it stops everything.
# ./literature-search.sh --icon : puts an icon on the desktop that runs this file with a double click.
# ./literature-search.sh search | duplicates | names | rename | export | compare | bibtex | open | file | show | wanted | overview | update … : the library asked from a terminal or by another program (--help).
HERE="$(dirname "$(readlink -f "$0")")"

if [ "${1:-}" = "--icon" ]; then
  FILE="$(xdg-user-dir DESKTOP)/literature-search.desktop"
  cat > "$FILE" <<END
[Desktop Entry]
Type=Application
Name=Literature Search
Exec="$HERE/literature-search.sh"
Icon=$HERE/src/interface/web/favicon.svg
StartupWMClass=LiteratureSearch
Terminal=false
END
  chmod 755 "$FILE" && gio set "$FILE" metadata::trusted true
  echo "$FILE"
  exit 0
fi

PY="${BIB_PYTHON:-python3}"
MISSING=""
"$PY" -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 11) or sqlite3.sqlite_version_info < (3, 43))' 2>/dev/null || MISSING="Python 3.11 with SQLite 3.43, or later (python3)"
command -v pdftotext >/dev/null || MISSING="${MISSING:+$MISSING and }Poppler (poppler-utils)"
if [ -n "$MISSING" ]; then
  TEXT="Literature Search needs $MISSING."
  echo "$TEXT" >&2
  [ -t 2 ] || zenity --error --no-markup --text="$TEXT" 2>/dev/null
  exit 1
fi
case "${1:-}" in
  search|duplicates|names|rename|read|reader|export|compare|bibtex|open|file|show|wanted|overview|update|--help|-h) PYTHONPATH="$HERE/src" exec "$PY" -B -m library "$@" ;;
esac
exec "$PY" -B "$HERE/src/interface/server.py" "$@"
