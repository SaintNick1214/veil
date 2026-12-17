#!/bin/zsh
# Double-click from Finder. Keep the server and browser on the same local origin.
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
if [[ ! -x .venv/bin/python || ! -d node_modules || ! -f codec/codecs-source.zip ]]; then
  print 'Finish the local setup in README.md before starting VEIL.'
  exit 1
fi
if [[ "$#" == 0 ]] && /usr/bin/curl --noproxy '*' --max-time 2 -fs http://127.0.0.1:8765/mark.svg | /usr/bin/cmp -s - static/mark.svg; then
  print 'VEIL is already running at http://127.0.0.1:8765/'
  exec /usr/bin/open 'http://127.0.0.1:8765/'
fi
exec .venv/bin/python -E -s -B portable.py "$@"
