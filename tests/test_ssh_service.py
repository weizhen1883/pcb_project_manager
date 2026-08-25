import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pcb_project_manager.services import ssh_service as ssh_service_module
from pcb_project_manager.services.ssh_service import SshService


class SshServiceTests(unittest.TestCase):
    def test_validates_existing_key_pair(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "id_ed25519"
            key.write_text("private", encoding="utf-8")
            Path(str(key) + ".pub").write_text("ssh-ed25519 test", encoding="utf-8")
            if os.name != "nt":
                key.chmod(0o600)

            result = SshService.validate_private_key(key)

            self.assertTrue(result.ok)

    def test_git_environment_uses_selected_identity_without_disabling_host_checks(self) -> None:
        key = Path("/tmp/PCB Key/id_ed25519")

        environment = SshService.git_environment(key)

        command = environment["GIT_SSH_COMMAND"]
        self.assertIn("IdentitiesOnly=yes", command)
        self.assertIn("StrictHostKeyChecking=accept-new", command)
        self.assertNotIn("StrictHostKeyChecking=no", command)
        self.assertEqual("ssh", environment["GIT_SSH_VARIANT"])
        self.assertEqual("0", environment["GIT_TERMINAL_PROMPT"])

    def test_windows_git_ssh_command_uses_shell_safe_paths(self) -> None:
        executable = r"C:\Program Files\Git\usr\bin\ssh.exe"
        key = r"C:\Users\hardware.engineer\.ssh\id_ed25519"

        with (
            mock.patch.object(ssh_service_module.os, "name", "nt"),
            mock.patch.object(ssh_service_module.shutil, "which", return_value=executable),
        ):
            environment = SshService.git_environment(key)  # type: ignore[arg-type]

        command = environment["GIT_SSH_COMMAND"]
        self.assertNotIn("\\", command)
        self.assertIn("'C:/Program Files/Git/usr/bin/ssh.exe'", command)
        self.assertIn("-i C:/Users/hardware.engineer/.ssh/id_ed25519", command)

    @unittest.skipUnless(os.name == "nt", "Git for Windows integration test")
    def test_git_for_windows_can_invoke_the_configured_ssh_command(self) -> None:
        git = shutil.which("git")
        if not git:
            self.skipTest("Git is not installed")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_ssh = root / "fake-ssh.cmd"
            capture = root / "ssh-arguments.txt"
            key = root / "keys" / "id_ed25519"
            key.parent.mkdir()
            key.write_text("test", encoding="utf-8")
            fake_ssh.write_text(
                '@echo off\r\n> "%PCB_SSH_CAPTURE%" echo %*\r\nexit /b 1\r\n',
                encoding="utf-8",
            )

            with mock.patch.object(
                ssh_service_module.shutil, "which", return_value=str(fake_ssh)
            ):
                environment = os.environ.copy()
                environment.update(SshService.git_environment(key))
            environment["PCB_SSH_CAPTURE"] = str(capture)

            completed = subprocess.run(
                [git, "ls-remote", "ssh://git@127.0.0.1/repository.git"],
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
                env=environment,
            )

            self.assertNotEqual(0, completed.returncode)
            self.assertTrue(capture.is_file(), completed.stderr)
            arguments = capture.read_text(encoding="utf-8").replace("\\", "/")
            self.assertIn(str(key).replace("\\", "/"), arguments)


if __name__ == "__main__":
    unittest.main()
