import json
import tempfile
import unittest
from pathlib import Path

from pcb_project_manager.config_store import ConfigStore
from pcb_project_manager.i18n import current_language
from pcb_project_manager.models import (
    AppSettings,
    ProjectConfig,
    is_valid_branch_name,
    suggested_folder,
)


class ModelAndConfigTests(unittest.TestCase):
    def test_suggested_folder_is_safe(self) -> None:
        self.assertEqual(suggested_folder(" Power Board Rev A "), "Power-Board-Rev-A")
        self.assertEqual(suggested_folder("中文"), "pcb-project")
        self.assertEqual(suggested_folder("CON"), "CON-project")

    def test_cross_platform_folder_and_branch_validation(self) -> None:
        for folder in ("CON", "nul.txt", "COM1", "board."):
            with self.subTest(folder=folder):
                project = ProjectConfig("Demo", "git@github.com:org/demo.git", folder=folder)
                self.assertTrue(project.validate())
        for branch in ("main", "release/rev-a", "feature/usb-c"):
            self.assertTrue(is_valid_branch_name(branch))
        for branch in (
            "main..old",
            "bad branch",
            "-danger",
            "refs/@{bad",
            "topic.lock",
            "topic.lock/rev-a",
        ):
            self.assertFalse(is_valid_branch_name(branch))

    def test_project_rejects_nested_folder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = ProjectConfig("Demo", "git@github.com:org/demo.git", "../demo")
            self.assertTrue(project.validate())
            with self.assertRaises(ValueError):
                project.local_path(Path(directory))

    def test_config_round_trip_and_unknown_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "config" / "settings.json"
            store = ConfigStore(path)
            settings = AppSettings(
                workspace=str(root / "work"),
                ssh_key_path=str(root / "id_ed25519"),
                git_user_name="PCB Engineer",
                git_user_email="pcb@example.invalid",
                auto_update_enabled=True,
                auto_update_minutes=15,
                projects=[ProjectConfig("Demo", "git@github.com:org/demo.git")],
            )
            store.save(settings)
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["future_option"] = True
            path.write_text(json.dumps(raw), encoding="utf-8")

            loaded = store.load()

            self.assertEqual(loaded.workspace, settings.workspace)
            self.assertEqual(loaded.projects[0].name, "Demo")
            self.assertEqual(loaded.projects[0].folder, "Demo")
            self.assertEqual(loaded.auto_update_minutes, 15)
            self.assertEqual(loaded.git_user_name, "PCB Engineer")
            self.assertEqual(loaded.git_user_email, "pcb@example.invalid")
            self.assertEqual(loaded.language, "zh_CN")

    def test_legacy_config_without_language_preserves_all_known_fields(self) -> None:
        project_id = "existing-project-id"
        raw = {
            "schema_version": 1,
            "workspace": "/tmp/pcb-workspace",
            "ssh_key_path": "/tmp/id_ed25519",
            "git_user_name": "Hardware Engineer",
            "git_user_email": "hardware@example.invalid",
            "auto_update_enabled": True,
            "auto_update_minutes": 45,
            "projects": [
                {
                    "name": "Controller",
                    "ssh_url": "git@github.com:org/controller.git",
                    "folder": "controller",
                    "project_id": project_id,
                }
            ],
        }

        settings = AppSettings.from_dict(raw)

        self.assertEqual(settings.language, "zh_CN")
        self.assertEqual(settings.workspace, raw["workspace"])
        self.assertEqual(settings.ssh_key_path, raw["ssh_key_path"])
        self.assertEqual(settings.projects[0].project_id, project_id)
        self.assertEqual(settings.projects[0].base_branch, "devel")
        self.assertTrue(settings.auto_update_enabled)

    def test_legacy_project_base_branch_is_migrated_to_devel(self) -> None:
        for legacy_branch in ("main", "master", "release/old-board"):
            with self.subTest(legacy_branch=legacy_branch):
                settings = AppSettings.from_dict(
                    {
                        "projects": [
                            {
                                "name": "Controller",
                                "ssh_url": "git@github.com:org/controller.git",
                                "folder": "controller",
                                "base_branch": legacy_branch,
                            }
                        ]
                    }
                )

                self.assertEqual(settings.projects[0].base_branch, "devel")
                self.assertEqual(settings.to_dict()["projects"][0]["base_branch"], "devel")

    def test_legacy_altium_view_url_is_ignored_and_not_saved(self) -> None:
        settings = AppSettings.from_dict(
            {
                "projects": [
                    {
                        "name": "Controller",
                        "ssh_url": "git@github.com:org/controller.git",
                        "folder": "controller",
                        "altium_view_url": "https://example.invalid/legacy-viewer",
                    }
                ]
            }
        )

        project = settings.projects[0]
        self.assertFalse(hasattr(project, "altium_view_url"))
        self.assertNotIn("altium_view_url", settings.to_dict()["projects"][0])

    def test_language_alias_round_trip_and_invalid_value_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                json.dumps({"language": "en-US", "projects": []}), encoding="utf-8"
            )

            store = ConfigStore(path)
            loaded = store.load()
            self.assertEqual(loaded.language, "en")
            self.assertEqual(current_language(), "en")

            store.save(loaded)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["language"], "en")

            for invalid in (None, "", "klingon", 42):
                self.assertEqual(AppSettings.from_dict({"language": invalid}).language, "zh_CN")

    def test_config_store_rejects_project_paths_that_escape_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                json.dumps(
                    {
                        "workspace": str(Path(directory) / "workspace"),
                        "projects": [
                            {
                                "name": "Unsafe",
                                "ssh_url": "git@github.com:org/unsafe.git",
                                "folder": "../escape",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "项目配置无效"):
                ConfigStore(path).load()


if __name__ == "__main__":
    unittest.main()
