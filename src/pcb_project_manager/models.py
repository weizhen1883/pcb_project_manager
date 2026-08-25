from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from pcb_project_manager.i18n import DEFAULT_LANGUAGE, normalize_language, tr

DEFAULT_BASE_BRANCH = "devel"
_FOLDER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


def is_valid_branch_name(value: str) -> bool:
    if not value or value == "@" or value.startswith(("-", "/")) or value.endswith(("/", ".")):
        return False
    if ".." in value or "//" in value or "@{" in value:
        return False
    if any(ord(character) < 32 or character in " ~^:?*[\\" for character in value):
        return False
    return all(
        segment and not segment.startswith(".") and not segment.endswith(".lock")
        for segment in value.split("/")
    )


def _new_id() -> str:
    return uuid.uuid4().hex


def suggested_folder(name: str) -> str:
    """Return a conservative, single-segment folder name."""
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip(".-")
    value = value or "pcb-project"
    if value.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES:
        value += "-project"
    return value


@dataclass
class ProjectConfig:
    name: str
    ssh_url: str
    folder: str = ""
    base_branch: str = DEFAULT_BASE_BRANCH
    enabled: bool = True
    project_id: str = field(default_factory=_new_id)

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.ssh_url = self.ssh_url.strip()
        self.folder = (self.folder or suggested_folder(self.name)).strip()
        self.base_branch = DEFAULT_BASE_BRANCH

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not self.name:
            errors.append(tr("项目名称不能为空"))
        if not self.ssh_url:
            errors.append(tr("GitHub SSH 地址不能为空"))
        if not _FOLDER_RE.fullmatch(self.folder):
            errors.append(tr("本地文件夹只能包含字母、数字、点、横线和下划线"))
        windows_stem = self.folder.split(".", 1)[0].upper()
        if self.folder in {".", ".."} or self.folder.endswith((".", " ")):
            errors.append(tr("本地文件夹名称无效"))
        if windows_stem in _WINDOWS_RESERVED_NAMES:
            errors.append(tr("本地文件夹不能使用 Windows 保留名称"))
        if not is_valid_branch_name(self.base_branch):
            errors.append(tr("基准分支名称无效"))
        return errors

    def local_path(self, workspace: Path) -> Path:
        root = workspace.expanduser().resolve()
        destination = (root / self.folder).resolve()
        if destination.parent != root:
            raise ValueError(tr("项目文件夹必须直接位于工作区中"))
        return destination

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "ProjectConfig":
        return cls(
            name=str(raw.get("name", "")),
            ssh_url=str(raw.get("ssh_url", "")),
            folder=str(raw.get("folder", "")),
            base_branch=DEFAULT_BASE_BRANCH,
            enabled=bool(raw.get("enabled", True)),
            project_id=str(raw.get("project_id") or _new_id()),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AppSettings:
    workspace: str = ""
    ssh_key_path: str = ""
    git_user_name: str = ""
    git_user_email: str = ""
    auto_update_enabled: bool = False
    auto_update_minutes: int = 30
    language: str = DEFAULT_LANGUAGE
    projects: List[ProjectConfig] = field(default_factory=list)
    schema_version: int = 1

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "AppSettings":
        projects: List[ProjectConfig] = []
        for item in raw.get("projects", []):
            if isinstance(item, dict):
                projects.append(ProjectConfig.from_dict(item))
        try:
            minutes = max(5, min(1440, int(raw.get("auto_update_minutes", 30))))
        except (TypeError, ValueError):
            minutes = 30
        return cls(
            workspace=str(raw.get("workspace", "")),
            ssh_key_path=str(raw.get("ssh_key_path", "")),
            git_user_name=str(raw.get("git_user_name", "")),
            git_user_email=str(raw.get("git_user_email", "")),
            auto_update_enabled=bool(raw.get("auto_update_enabled", False)),
            auto_update_minutes=minutes,
            language=normalize_language(raw.get("language", DEFAULT_LANGUAGE)),
            projects=projects,
            schema_version=1,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "workspace": self.workspace,
            "ssh_key_path": self.ssh_key_path,
            "git_user_name": self.git_user_name,
            "git_user_email": self.git_user_email,
            "auto_update_enabled": self.auto_update_enabled,
            "auto_update_minutes": self.auto_update_minutes,
            "language": normalize_language(self.language),
            "projects": [project.to_dict() for project in self.projects],
        }

    def project_by_id(self, project_id: str) -> Optional[ProjectConfig]:
        return next((item for item in self.projects if item.project_id == project_id), None)

    def replace_projects(self, projects: Iterable[ProjectConfig]) -> None:
        self.projects = list(projects)
