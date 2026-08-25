from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from pcb_project_manager.i18n import tr


@dataclass
class SshResult:
    ok: bool
    message: str
    output: str = ""


class SshService:
    @staticmethod
    def suggested_key_path() -> Path:
        return Path.home() / ".ssh" / "pcb_project_manager_ed25519"

    @staticmethod
    def public_key_path(private_key: Path) -> Path:
        return Path(str(private_key) + ".pub")

    @staticmethod
    def read_public_key(private_key: Path) -> str:
        public_path = SshService.public_key_path(private_key)
        if not public_path.is_file():
            raise FileNotFoundError(tr("找不到公钥文件：{path}", path=public_path))
        return public_path.read_text(encoding="utf-8").strip()

    @staticmethod
    def validate_private_key(private_key: Path) -> SshResult:
        if not private_key.is_file():
            return SshResult(False, tr("找不到所选 SSH 私钥"))
        if not SshService.public_key_path(private_key).is_file():
            return SshResult(False, tr("找不到对应的 .pub 公钥文件"))
        if os.name != "nt" and private_key.stat().st_mode & 0o077:
            return SshResult(False, tr("私钥权限过宽，请将权限改为 600"))
        return SshResult(True, tr("SSH 密钥可用"))

    @staticmethod
    def git_environment(private_key: Path) -> Dict[str, str]:
        """Build a per-process Git environment without changing ~/.ssh/config."""
        executable = shutil.which("ssh") or "ssh"
        arguments = [
            executable,
            "-i",
            str(private_key),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "BatchMode=yes",
        ]
        # Git interprets GIT_SSH_COMMAND through a POSIX-style shell, including
        # in Git for Windows.  Native Windows quoting leaves unquoted
        # backslashes in paths such as C:\Users\..., which that shell treats as
        # escape characters.  Forward slashes and shell quoting preserve both
        # the selected executable and private-key path.
        if os.name == "nt":
            arguments = [item.replace("\\", "/") for item in arguments]
        command = " ".join(shlex.quote(item) for item in arguments)
        return {
            "GIT_SSH_COMMAND": command,
            "GIT_SSH_VARIANT": "ssh",
            "GIT_TERMINAL_PROMPT": "0",
        }

    @staticmethod
    def generate_key(private_key: Path, comment: str) -> SshResult:
        executable = shutil.which("ssh-keygen")
        if not executable:
            return SshResult(False, tr("系统中未找到 ssh-keygen"))
        if private_key.exists() or SshService.public_key_path(private_key).exists():
            return SshResult(False, tr("该位置已经存在密钥，为避免覆盖请换一个名称"))
        private_key.parent.mkdir(parents=True, exist_ok=True)
        command = [
            executable,
            "-t",
            "ed25519",
            "-a",
            "64",
            "-f",
            str(private_key),
            "-C",
            comment,
            "-N",
            "",
        ]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        output = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
        if completed.returncode != 0:
            return SshResult(False, tr("SSH 密钥生成失败"), output)
        if os.name != "nt":
            private_key.chmod(0o600)
        return SshResult(True, tr("已生成新的 SSH 密钥"), output)

    @staticmethod
    def test_github(private_key: Path, timeout: int = 20) -> SshResult:
        executable = shutil.which("ssh")
        if not executable:
            return SshResult(False, tr("系统中未找到 ssh"))
        validation = SshService.validate_private_key(private_key)
        if not validation.ok:
            return validation
        command: List[str] = [
            executable,
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-i",
            str(private_key),
            "git@github.com",
        ]
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, check=False, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            return SshResult(False, tr("连接 GitHub 超时，请检查网络"))
        output = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
        authenticated = "successfully authenticated" in output.lower()
        if authenticated:
            return SshResult(True, tr("GitHub SSH 连接成功"), output)
        return SshResult(
            False, tr("GitHub SSH 连接失败，请确认公钥已添加到 GitHub"), output
        )
