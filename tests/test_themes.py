from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mijia_assistant.core.settings_store import SettingsStore
from mijia_assistant.core.themes import DEFAULT_THEME, THEMES, build_qss, get_theme


class ThemeTest(unittest.TestCase):
    def test_every_theme_generates_readable_qss(self):
        ids = {theme.id for theme in THEMES}
        self.assertEqual(len(ids), len(THEMES))
        self.assertIn(DEFAULT_THEME, ids)

        for theme in THEMES:
            qss = build_qss(theme)
            self.assertIn(theme.primary, qss)
            self.assertIn(theme.card, qss)
            self.assertIn("#PluginCard", qss)
            self.assertIn("QTableWidget::item:selected", qss)
            self.assertIn("QComboBox QAbstractItemView::item:selected", qss)

    def test_unknown_theme_falls_back_to_default(self):
        self.assertEqual(get_theme("not-exists").id, DEFAULT_THEME)

    def test_theme_selection_is_persisted_by_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            settings = SettingsStore(path)
            settings.set("theme", "dark")

            reloaded = SettingsStore(path)
            self.assertEqual(reloaded.get("theme"), "dark")


if __name__ == "__main__":
    unittest.main()
