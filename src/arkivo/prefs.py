"""Persistência de preferências do usuário (JSON em ~/.config/arkivo)."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CONFIG_DIR = Path.home() / ".config" / "arkivo"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Versão do esquema gravado. Ao mudar o formato, aumente-a e ensine
# :func:`_migrate` a converter a versão anterior.
SCHEMA_VERSION = 2

# Chaves estáveis das colunas: não dependem do idioma nem do título exibido.
COLUMN_IDS = ("name", "size", "packed", "modified", "crc", "method")

# v1 guardava as colunas pelo título em português.
_V1_COLUMNS = {
    "Nome": "name",
    "Tamanho": "size",
    "Compactado": "packed",
    "Modificado": "modified",
    "CRC32": "crc",
    "Método": "method",
}

DEFAULTS: dict[str, Any] = {
    "version": SCHEMA_VERSION,
    "large_icons": True,
    "visible_columns": {
        "name": True,
        "size": True,
        "packed": True,
        "modified": True,
        "crc": True,
        "method": False,
    },
    "window_width": 1000,
    "window_height": 660,
    # "system" segue o idioma do sistema; senão "pt_BR" ou "en" (F12-7).
    "language": "system",
    # Modo navegador (F16-12): mostrar itens ".ocultos".
    "show_hidden": False,
}

LANGUAGES = ("system", "pt_BR", "en")

# Faixa aceita para o tamanho da janela; fora dela, vale o padrão.
_MIN_SIZE, _MAX_SIZE = 200, 20000


def _migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Converte um config de versão antiga para :data:`SCHEMA_VERSION`."""
    version = data.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        version = 1
    if version < 2:
        columns = data.get("visible_columns")
        if isinstance(columns, dict):
            data = {
                **data,
                "visible_columns": {
                    _V1_COLUMNS.get(key, key): value for key, value in columns.items()
                },
            }
    # Versão mais nova que esta (o usuário voltou a uma versão anterior do
    # app): o que for reconhecível é aproveitado pela validação.
    return {**data, "version": SCHEMA_VERSION}


def _sanitize(data: object) -> dict[str, Any]:
    """Preferências válidas a partir do que estava no disco.

    Um arquivo editado à mão ou de outra versão pode ter tipos errados
    (``"window_width": "abc"``, uma lista no lugar do objeto...). Antes isso
    impedia o app de abrir; agora cada valor inválido volta ao padrão.
    """
    prefs = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return prefs
    data = _migrate(data)
    for key in ("large_icons", "show_hidden"):
        if isinstance(data.get(key), bool):
            prefs[key] = data[key]
    if data.get("language") in LANGUAGES:
        prefs["language"] = data["language"]
    columns = data.get("visible_columns")
    if isinstance(columns, dict):
        for name in prefs["visible_columns"]:
            if isinstance(columns.get(name), bool):
                prefs["visible_columns"][name] = columns[name]
    for key in ("window_width", "window_height"):
        value = data.get(key)
        # bool é subclasse de int: "true" não é tamanho.
        if (
            isinstance(value, int)
            and not isinstance(value, bool)
            and _MIN_SIZE <= value <= _MAX_SIZE
        ):
            prefs[key] = value
    return prefs


def load() -> dict[str, Any]:
    """Lê as preferências; nunca falha (no pior caso, os padrões)."""
    try:
        text = CONFIG_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)
    except (OSError, UnicodeDecodeError) as exc:
        log.warning("não foi possível ler %s: %s", CONFIG_FILE, exc)
        return copy.deepcopy(DEFAULTS)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        log.warning("%s inválido, usando os padrões: %s", CONFIG_FILE, exc)
        return copy.deepcopy(DEFAULTS)
    return _sanitize(data)


def save(prefs: dict[str, Any]) -> None:
    """Grava de forma atômica (arquivo temporário + ``os.replace``).

    Uma queda no meio da gravação não deixa um JSON pela metade; uma pasta
    sem permissão vira aviso no log, não erro na tela ao fechar a janela.
    """
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=CONFIG_DIR)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(prefs, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, CONFIG_FILE)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    except OSError as exc:
        log.warning("não foi possível gravar %s: %s", CONFIG_FILE, exc)
