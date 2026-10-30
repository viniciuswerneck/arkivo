#!/usr/bin/env bash
# Executa o Arkivo a partir do código-fonte, sem instalar nada.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export PYTHONPATH="${PWD}/src${PYTHONPATH:+:${PYTHONPATH}}"
exec python3 -m arkivo "$@"
