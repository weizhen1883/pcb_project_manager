from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

from pcb_project_manager.i18n import normalize_language, set_language, tr
from pcb_project_manager.models import AppSettings

APP_DIRECTORY = "PCBProjectManager"


def default_config_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIRECTORY
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / APP_DIRECTORY
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "pcb-project-manager"


class ConfigStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (default_config_dir() / "settings.json")

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict):
                raise ValueError(tr("配置文件根节点必须是对象"))
            set_language(normalize_language(raw.get("language")))
            settings = AppSettings.from_dict(raw)
            invalid_projects = []
            for project in settings.projects:
                errors = project.validate()
                if errors:
                    invalid_projects.append(
                        tr(
                            "{name}：{errors}",
                            name=project.name or project.project_id,
                            errors="; ".join(errors),
                        )
                    )
            if invalid_projects:
                raise ValueError(tr("项目配置无效：{errors}", errors=" | ".join(invalid_projects)))
            return settings
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(tr("无法读取配置文件 {path}: {error}", path=self.path, error=exc)) from exc

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="settings-", suffix=".tmp", dir=str(self.path.parent)
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(settings.to_dict(), handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temporary_path), str(self.path))
        except Exception:
            try:
                temporary_path.unlink()
            except OSError:
                pass
            raise
