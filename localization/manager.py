import json
from pathlib import Path

from PyQt6.QtCore import QObject, QSettings, pyqtSignal


BASE_DIR = Path(__file__).resolve().parent
LANGUAGES_DIR = BASE_DIR / "languages"

LANGUAGES = {
    "es": "Español",
    "pt_BR": "Português (Brasil)",
    "en": "English",
}

DEFAULT_LANGUAGE = "es"


class LanguageManager(QObject):
    language_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()

        self.settings = QSettings("MARK-LVII", "MARK-LVII")
        self.language = self.settings.value(
            "interface_language",
            DEFAULT_LANGUAGE,
            type=str
        )

        if self.language not in LANGUAGES:
            self.language = DEFAULT_LANGUAGE

        self.translations = {}
        self.load_language(self.language, emit=False)

    def load_language(self, language, emit=True):
        if language not in LANGUAGES:
            language = DEFAULT_LANGUAGE

        path = LANGUAGES_DIR / f"{language}.json"

        try:
            with path.open("r", encoding="utf-8-sig") as file:
                translations = json.load(file)
        except (OSError, json.JSONDecodeError):
            if language != DEFAULT_LANGUAGE:
                return self.load_language(DEFAULT_LANGUAGE, emit=emit)
            translations = {}

        self.language = language
        self.translations = translations

        self.settings.setValue("interface_language", language)
        self.settings.sync()

        if emit:
            self.language_changed.emit(language)

    def set_language(self, language):
        if language != self.language:
            self.load_language(language)

    def tr(self, key, **kwargs):
        value = self.translations.get(key, key)

        if not isinstance(value, str):
            return key

        try:
            return value.format(**kwargs)
        except (KeyError, ValueError):
            return value

    def available_languages(self):
        return LANGUAGES.copy()
