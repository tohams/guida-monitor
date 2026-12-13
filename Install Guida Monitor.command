#!/bin/zsh
set -eu
cd -- "${0:A:h}"
python3 -B mac_install.py install
/usr/bin/open "http://127.0.0.1:8765/"
