#!/bin/sh
# Installe Awaike au premier lancement, puis ouvre le tableau de bord. Options : ./lancer.sh --demo, --port 8800
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/pret ]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10 ou plus est nécessaire : https://www.python.org/downloads/" >&2; exit 1; }
  python3 -m venv .venv
  .venv/bin/python -m pip install --disable-pip-version-check -r debat/requirements.txt
  touch .venv/pret
fi
exec .venv/bin/python -m awaike local --ouvrir "$@"
