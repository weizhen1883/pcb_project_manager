import os
import tempfile
import unittest
from pathlib import Path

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
        self.assertEqual("0", environment["GIT_TERMINAL_PROMPT"])


if __name__ == "__main__":
    unittest.main()
