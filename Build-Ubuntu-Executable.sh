#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(realpath -- "$0")")"
python3 -c 'import tkinter'
if [ ! -x .buildenv/bin/python ]; then python3 -m venv .buildenv; fi
if ! .buildenv/bin/python -m PyInstaller --version >/dev/null 2>&1; then
  printf 'Optional build needs PyInstaller 6.22.3 from PyPI in this local build environment. Install? (yes/no): '
  read -r answer; [ "$answer" = yes ] || exit 1
  .buildenv/bin/python -m pip install pyinstaller==6.22.3
fi
.buildenv/bin/python -m unittest -q test_portdesk.py test_portdesk_gui.py
.buildenv/bin/python -m PyInstaller --noconfirm --clean --onefile --noupx --name Paraibis-Port-Desk portdesk_gui.py
printf 'Build complete: dist/Paraibis-Port-Desk\n'
