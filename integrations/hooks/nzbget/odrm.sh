#!/bin/sh
# NZBGet's post-processing success, failure and skipped exit codes.
result=$("${ODRM_BIN:-odrm}" queue hook nzbget) || exit 94
case "$result" in
  *'"skipped":true'*) exit 95 ;;
  *'"queued":true'*) exit 93 ;;
  *) exit 94 ;;
esac
