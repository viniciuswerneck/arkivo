"""Configuração de internacionalização (i18n) com gettext."""

from __future__ import annotations

import gettext
import locale
import os
import sys
from pathlib import Path

# Domínio de tradução
GETTEXT_DOMAIN = "arkivo"


def _has_translation(directory: Path) -> bool:
    """True se o diretório contém ``<lang>/LC_MESSAGES/arkivo.mo``."""
    try:
        return any(directory.glob("*/LC_MESSAGES/arkivo.mo"))
    except OSError:
        return False


# Diretório onde ficam os arquivos .mo compilados
# Em desenvolvimento: po/ ; instalado: /usr/share/locale ou ~/.local/share/locale
def get_locale_dir() -> Path:
    """Retorna o diretório de locale apropriado que contém o arquivo .mo."""
    # 1. Variável de ambiente (para desenvolvimento/testes)
    if env_dir := os.environ.get("ARKIVO_LOCALE_DIR"):
        return Path(env_dir)

    project_dir = Path(__file__).parent.parent.parent / "po"
    local_dir = Path.home() / ".local" / "share" / "locale"
    candidates = [
        project_dir,
        local_dir,
        Path("/usr/share/locale"),
        Path(sys.prefix) / "share" / "locale",
        Path("/app/share/locale"),
    ]
    for directory in candidates:
        if _has_translation(directory):
            return directory

    return local_dir if local_dir.is_dir() else Path("/usr/share/locale")


def setup_gettext() -> gettext.NullTranslations:
    """Configura e retorna o objeto de tradução gettext."""
    locale_dir = get_locale_dir()

    # Tenta obter o locale do sistema
    try:
        lang = locale.getlocale()[0] or os.environ.get("LANG", "C")
    except Exception:
        lang = os.environ.get("LANG", "C")

    # Normaliza o código de idioma (ex: pt_BR.UTF-8 -> pt_BR)
    lang = lang.split(".")[0]

    # Fallback para inglês se não for suportado
    supported = {"pt_BR", "en"}
    if lang not in supported:
        lang = "en"

    try:
        translation = gettext.translation(
            GETTEXT_DOMAIN,
            localedir=str(locale_dir),
            languages=[lang],
            fallback=True,
        )
        return translation
    except Exception:
        # Fallback para tradução nula (strings originais)
        return gettext.NullTranslations()


# Instância global de tradução
_translation: gettext.NullTranslations = setup_gettext()


def _(message: str) -> str:
    """Traduz ``message`` com o idioma em vigor *no momento da chamada*.

    Antes ``_`` era o ``gettext`` do idioma carregado na importação: quem
    fazia ``from .i18n import _`` ficava preso a ele, e :func:`set_language`
    não tinha efeito nesses módulos.
    """
    return _translation.gettext(message)


def ngettext(singular: str, plural: str, n: int) -> str:
    """Plural no idioma em vigor no momento da chamada."""
    return _translation.ngettext(singular, plural, n)


def get_language() -> str:
    """Retorna o código do idioma atual (ex: 'pt_BR', 'en')."""
    try:
        lang = locale.getlocale()[0] or os.environ.get("LANG", "C")
        lang = lang.split(".")[0]
        return lang if lang in {"pt_BR", "en"} else "en"
    except Exception:
        return "en"


def apply_language(choice: str) -> bool:
    """Aplica a preferência de idioma: ``"system"``, ``"pt_BR"`` ou ``"en"``."""
    global _translation
    if choice == "system":
        _translation = setup_gettext()
        return True
    return set_language(choice)


def set_language(lang: str) -> bool:
    """Define o idioma e recarrega a tradução.

    Args:
        lang: Código do idioma ('pt_BR' ou 'en').

    Returns:
        True se o idioma foi alterado com sucesso.
    """
    global _translation
    if lang not in {"pt_BR", "en"}:
        return False

    locale_dir = get_locale_dir()
    try:
        _translation = gettext.translation(
            GETTEXT_DOMAIN,
            localedir=str(locale_dir),
            languages=[lang],
            fallback=True,
        )
        # Atualiza variável de ambiente para subprocessos
        os.environ["LANG"] = f"{lang}.UTF-8"
        return True
    except Exception:
        return False
