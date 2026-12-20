#!/bin/sh
# SideDock: a local UI; this installs only SideDock's own source.
# Credentials, pairing, and signing are never handled by this script.
if [ "${TERM_PROGRAM:-}" = "a-Shell" ]; then
  dir="$HOME/Documents/SideDock"
  base="https://raw.githubusercontent.com/codexzzzz/SideDock/main"
  if mkdir -p "$dir"; then
    rm -f "$dir/.verified"
    curl -fSL "$base/index.html" -o "$dir/index.html"
    curl -fSL "$base/sidedock.py" -o "$dir/sidedock.py"
    printf '%s\n' \
      'import hashlib' \
      'from pathlib import Path' \
      'root=Path(__file__).parent' \
      'expected={"index.html":"3a2a61f6aff523dc5309efc4a10495d13ee85552971cc5fbf660d86c3e43fab6","sidedock.py":"f9c149dfe1285b2e29cd35ab938f3443002b603886f82f49c786bd36879bb9b0"}' \
      'try:' \
      '    ok=all(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest for name,digest in expected.items())' \
      'except OSError:' \
      '    ok=False' \
      'if ok:' \
      '    (root/".verified").write_text("ok")' \
      'else:' \
      '    print("SideDock: verification failed; do not launch.")' > "$dir/.verify.py"
    python3 "$dir/.verify.py"
    if [ -f "$dir/.verified" ]; then
      rm -f "$dir/.verified" "$dir/.verify.py"
      python3 -I "$dir/sidedock.py"
    else
      printf '%s\n' 'SideDock: files could not be verified.'
    fi
  fi
else
  printf '%s\n' 'Open a-Shell or a-Shell mini on your iPhone.'
fi
