"""Offline integration tests for :mod:`pcb_project_manager.services.git_service`."""

import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from pcb_project_manager.services.git_service import (  # noqa: E402
    BranchAlreadyExistsError,
    CommitFailedError,
    DestinationNotEmptyError,
    DirtyWorkingTreeError,
    EmptyCommitMessageError,
    ForcePushRequiredError,
    GitCommandError,
    GitService,
    GitServiceError,
    InvalidFeatureBranchError,
    InvalidGitHubSSHURLError,
    NoChangesToCommitError,
    NotFeatureBranchError,
    PushFailedError,
    RebaseConflictError,
    RemoteMismatchError,
    WorkingTreeChangedError,
    is_valid_github_ssh_url,
    normalize_github_ssh_url,
)


class GitServiceIntegrationTests(unittest.TestCase):
    """Each test gets a real working repository and local bare remote."""

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "source"
        self.remote = self.root / "remote.git"
        self.git_environment = os.environ.copy()
        self.git_environment.update(
            {
                "GIT_AUTHOR_NAME": "PCB Test",
                "GIT_AUTHOR_EMAIL": "pcb-test@example.invalid",
                "GIT_COMMITTER_NAME": "PCB Test",
                "GIT_COMMITTER_EMAIL": "pcb-test@example.invalid",
                "GIT_TERMINAL_PROMPT": "0",
                "LC_ALL": "C",
            }
        )
        self.service = GitService(
            environment={
                "GIT_AUTHOR_NAME": "PCB Test",
                "GIT_AUTHOR_EMAIL": "pcb-test@example.invalid",
                "GIT_COMMITTER_NAME": "PCB Test",
                "GIT_COMMITTER_EMAIL": "pcb-test@example.invalid",
            }
        )

        self.source.mkdir()
        self.git("init", "-b", "main", cwd=self.source)
        self.git("config", "user.name", "PCB Test", cwd=self.source)
        self.git("config", "user.email", "pcb-test@example.invalid", cwd=self.source)
        (self.source / "board.txt").write_text("base\n", encoding="utf-8")
        self.git("add", "--", "board.txt", cwd=self.source)
        self.git("commit", "-m", "initial board", cwd=self.source)
        self.git("tag", "v1.0", cwd=self.source)

        self.git("init", "--bare", str(self.remote), cwd=self.root)
        self.git("remote", "add", "origin", str(self.remote), cwd=self.source)
        self.git("push", "--set-upstream", "origin", "main", cwd=self.source)
        self.git("push", "origin", "refs/tags/v1.0", cwd=self.source)
        self.git(
            "--git-dir",
            str(self.remote),
            "symbolic-ref",
            "HEAD",
            "refs/heads/main",
            cwd=self.root,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def git(self, *arguments: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git"] + list(arguments),
            cwd=str(cwd),
            env=self.git_environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )

    def clone(self, name: str = "work") -> Path:
        destination = self.root / name
        result = self.service.clone(self.remote, destination, allow_local=True)
        self.git("config", "user.name", "PCB Test", cwd=destination)
        self.git("config", "user.email", "pcb-test@example.invalid", cwd=destination)
        self.assertEqual(destination.resolve(), result.path)
        return destination

    def commit_file(self, repository: Path, filename: str, text: str, message: str) -> str:
        (repository / filename).write_text(text, encoding="utf-8")
        self.git("add", "--", filename, cwd=repository)
        self.git("commit", "-m", message, cwd=repository)
        return self.git("rev-parse", "HEAD", cwd=repository).stdout.strip()

    def create_remote_devel(self) -> None:
        self.git("switch", "-c", "devel", "main", cwd=self.source)
        self.git("push", "--set-upstream", "origin", "devel", cwd=self.source)

    def test_normalizes_and_validates_only_github_ssh_urls(self) -> None:
        self.assertEqual(
            "git@github.com:OpenAI/pcb-tools.git",
            normalize_github_ssh_url(" git@github.com:OpenAI/pcb-tools "),
        )
        self.assertEqual(
            "git@github.com:OpenAI/pcb-tools.git",
            normalize_github_ssh_url("ssh://git@github.com:22/OpenAI/pcb-tools.git"),
        )
        self.assertTrue(is_valid_github_ssh_url("git@github.com:owner/repository.git"))
        self.assertFalse(is_valid_github_ssh_url("https://github.com/owner/repository.git"))
        for invalid in (
            "https://github.com/owner/repository.git",
            "git@gitlab.com:owner/repository.git",
            "git@github.com:owner/nested/repository.git",
            "ssh://root@github.com/owner/repository.git",
            "git@github.com:-owner/repository.git",
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(InvalidGitHubSSHURLError) as raised:
                    normalize_github_ssh_url(invalid)
                self.assertEqual("invalid_github_ssh_url", raised.exception.error_code)
                self.assertEqual("invalid_github_ssh_url", raised.exception.to_dict()["code"])

    def test_clone_status_branch_and_tag_listing_are_structured(self) -> None:
        repository = self.clone()
        status = self.service.status(repository)
        self.assertTrue(status.clean)
        self.assertEqual("main", status.branch)
        self.assertEqual("origin/main", status.upstream)
        self.assertEqual(0, status.ahead)
        self.assertEqual(0, status.behind)

        branches = self.service.list_branches(repository, include_remote=True)
        branch_by_name = {branch.name: branch for branch in branches}
        self.assertTrue(branch_by_name["main"].current)
        self.assertFalse(branch_by_name["main"].remote)
        self.assertTrue(branch_by_name["origin/main"].remote)

        tags = self.service.list_tags(repository)
        self.assertEqual(["v1.0"], [tag.name for tag in tags])
        self.assertFalse(tags[0].annotated)

        (repository / "notes.txt").write_text("uncommitted\n", encoding="utf-8")
        dirty = self.service.status(repository)
        self.assertTrue(dirty.dirty)
        self.assertEqual(("notes.txt",), dirty.untracked_paths)

    def test_lists_recent_commit_history(self) -> None:
        repository = self.clone("history")
        commit = self.commit_file(
            repository,
            "history.txt",
            "history entry\n",
            "Record controller history",
        )

        history = self.service.list_history(repository, limit=1)

        self.assertEqual(1, len(history))
        self.assertEqual(commit, history[0].commit)
        self.assertEqual(commit[: len(history[0].short_commit)], history[0].short_commit)
        self.assertEqual("PCB Test", history[0].author)
        self.assertEqual("Record controller history", history[0].subject)
        self.assertTrue(history[0].authored_at)

    def test_verifies_configured_github_repository_before_network_writes(self) -> None:
        repository = self.clone()
        self.git(
            "remote",
            "set-url",
            "origin",
            "git@github.com:Example/controller.git",
            cwd=repository,
        )
        self.assertEqual(
            "git@github.com:Example/controller.git",
            self.service.verify_remote_matches(
                repository, "ssh://git@github.com/Example/controller"
            ),
        )
        with self.assertRaises(RemoteMismatchError):
            self.service.verify_remote_matches(repository, "git@github.com:Example/power-board.git")

        self.git(
            "remote",
            "set-url",
            "--add",
            "--push",
            "origin",
            "git@github.com:Example/wrong-push-target.git",
            cwd=repository,
        )
        with self.assertRaises(RemoteMismatchError):
            self.service.verify_remote_matches(repository, "git@github.com:Example/controller.git")

    def test_equivalent_ssh_origin_cannot_be_redirected_by_canonical_instead_of(self) -> None:
        repository = self.clone("canonical-rewrite")
        intended_remote = self.root / "intended.git"
        wrong_remote = self.root / "wrong.git"
        self.git("init", "--bare", str(intended_remote), cwd=self.root)
        self.git("init", "--bare", str(wrong_remote), cwd=self.root)

        canonical_url = "git@github.com:Example/controller.git"
        ssh_url = "ssh://git@github.com/Example/controller.git"
        self.git("remote", "set-url", "origin", ssh_url, cwd=repository)
        self.git(
            "config",
            f"url.{wrong_remote.resolve().as_uri()}.insteadOf",
            canonical_url,
            cwd=repository,
        )
        self.assertEqual(
            ssh_url,
            self.git("remote", "get-url", "--push", "origin", cwd=repository).stdout.strip(),
        )
        self.assertEqual(
            wrong_remote.resolve().as_uri(),
            self.git("ls-remote", "--get-url", canonical_url, cwd=repository).stdout.strip(),
        )

        fake_ssh = self.root / "fake_ssh.py"
        fake_ssh.write_text(
            "import os\n"
            "import subprocess\n"
            "import sys\n"
            "result = subprocess.run(\n"
            "    ['git-receive-pack', os.environ['PCB_PM_TEST_SSH_REMOTE']],\n"
            "    check=False,\n"
            ")\n"
            "raise SystemExit(result.returncode)\n",
            encoding="utf-8",
        )
        ssh_command = "{} {}".format(
            shlex.quote(sys.executable), shlex.quote(str(fake_ssh.resolve()))
        )
        guarded_service = GitService(
            environment={
                "GIT_AUTHOR_NAME": "PCB Test",
                "GIT_AUTHOR_EMAIL": "pcb-test@example.invalid",
                "GIT_COMMITTER_NAME": "PCB Test",
                "GIT_COMMITTER_EMAIL": "pcb-test@example.invalid",
                "GIT_SSH_COMMAND": ssh_command,
                "GIT_SSH_VARIANT": "ssh",
                "PCB_PM_TEST_SSH_REMOTE": str(intended_remote.resolve()),
            }
        )
        self.assertEqual(
            canonical_url, guarded_service.verify_remote_matches(repository, canonical_url)
        )

        guarded_service.create_feature_branch(repository, "canonical-rewrite")
        (repository / "board.txt").write_text("reviewed rewrite guard\n", encoding="utf-8")
        reviewed = guarded_service.status(repository, include_commit_tree=True)
        result = guarded_service.commit_and_push_feature(
            repository,
            "Push only to the verified origin",
            expected_status=reviewed,
            expected_remote_url=canonical_url,
        )

        intended_refs = self.git(
            "ls-remote",
            "--heads",
            str(intended_remote),
            "refs/heads/feature/canonical-rewrite",
            cwd=self.root,
        ).stdout
        wrong_refs = self.git(
            "ls-remote",
            "--heads",
            str(wrong_remote),
            "refs/heads/feature/canonical-rewrite",
            cwd=self.root,
        ).stdout
        self.assertIn(result.commit_hash, intended_refs)
        self.assertEqual("", wrong_refs.strip())

    def test_clone_refuses_a_nonempty_destination(self) -> None:
        destination = self.root / "occupied"
        destination.mkdir()
        (destination / "keep.txt").write_text("do not overwrite", encoding="utf-8")
        with self.assertRaises(DestinationNotEmptyError):
            self.service.clone(self.remote, destination, allow_local=True)
        self.assertEqual("do not overwrite", (destination / "keep.txt").read_text(encoding="utf-8"))

    def test_failed_clone_leaves_no_destination_or_staging_directory(self) -> None:
        invalid_source = self.root / "not-a-repository"
        invalid_source.mkdir()
        (invalid_source / "ordinary.txt").write_text("not git\n", encoding="utf-8")
        destination = self.root / "retry-safe"

        with self.assertRaises(GitCommandError):
            self.service.clone(invalid_source, destination, allow_local=True)

        self.assertFalse(destination.exists())
        self.assertEqual([], list(self.root.glob(".retry-safe.clone-*")))

    def test_clone_atomically_replaces_an_existing_empty_destination(self) -> None:
        destination = self.root / "empty-destination"
        destination.mkdir()

        result = self.service.clone(self.remote, destination, allow_local=True)

        self.assertEqual(destination.resolve(), result.path)
        self.assertTrue((destination / ".git").is_dir())
        self.assertEqual([], list(self.root.glob(".empty-destination.clone-*")))

    def test_switches_tags_branches_and_tracks_a_remote_branch(self) -> None:
        repository = self.clone()
        tag_result = self.service.switch_tag(repository, "v1.0")
        self.assertEqual("tag", tag_result.kind)
        self.assertTrue(tag_result.status.detached)

        branch_result = self.service.switch_branch(repository, "main")
        self.assertEqual("main", branch_result.status.branch)

        self.git("switch", "-c", "hardware/rev-b", cwd=self.source)
        self.commit_file(self.source, "revision.txt", "B\n", "add revision B")
        self.git("push", "--set-upstream", "origin", "hardware/rev-b", cwd=self.source)
        self.git("switch", "main", cwd=self.source)
        self.service.fetch_and_rebase(repository)

        tracked = self.service.switch_branch(repository, "origin/hardware/rev-b")
        self.assertEqual("hardware/rev-b", tracked.status.branch)
        self.assertEqual("origin/hardware/rev-b", tracked.status.upstream)

    def test_creates_only_valid_feature_branches(self) -> None:
        repository = self.clone()
        created = self.service.create_feature_branch(repository, "power-board")
        self.assertEqual("feature/power-board", created.name)
        self.assertEqual("feature/power-board", created.status.branch)

        with self.assertRaises(BranchAlreadyExistsError):
            self.service.create_feature_branch(repository, "feature/power-board")
        with self.assertRaises(InvalidFeatureBranchError):
            self.service.create_feature_branch(repository, "feature/bad branch")

    def test_dirty_tree_blocks_fetch_and_rebase_before_fetching(self) -> None:
        repository = self.clone()
        before_remote_tip = self.git(
            "rev-parse", "refs/remotes/origin/main", cwd=repository
        ).stdout.strip()
        self.commit_file(self.source, "server.txt", "remote\n", "remote work")
        self.git("push", "origin", "main", cwd=self.source)
        (repository / "board.txt").write_text("unsaved local edit\n", encoding="utf-8")

        with self.assertRaises(DirtyWorkingTreeError) as raised:
            self.service.fetch_and_rebase(repository)
        after_remote_tip = self.git(
            "rev-parse", "refs/remotes/origin/main", cwd=repository
        ).stdout.strip()
        self.assertEqual(before_remote_tip, after_remote_tip)
        self.assertEqual("dirty_working_tree", raised.exception.error_code)

    def test_fetch_and_rebase_replays_local_commit_on_remote_commit(self) -> None:
        repository = self.clone()
        local_original = self.commit_file(
            repository, "local.txt", "local\n", "local feature preparation"
        )
        self.commit_file(self.source, "remote.txt", "remote\n", "remote board update")
        self.git("tag", "v2.0", cwd=self.source)
        self.git("push", "origin", "main", cwd=self.source)
        self.git("push", "origin", "refs/tags/v2.0", cwd=self.source)

        result = self.service.fetch_and_rebase(repository)
        self.assertTrue(result.changed)
        self.assertNotEqual(local_original, result.after_head)
        status = self.service.status(repository)
        self.assertTrue(status.clean)
        self.assertEqual(1, status.ahead)
        self.assertEqual(0, status.behind)
        self.assertIn("v2.0", {tag.name for tag in self.service.list_tags(repository)})
        messages = self.git("log", "-2", "--format=%s", cwd=repository).stdout.splitlines()
        self.assertEqual(["local feature preparation", "remote board update"], messages)

    def test_fetch_and_rebase_can_target_the_configured_base_branch(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "controller-update")
        self.commit_file(repository, "controller.txt", "local\n", "feature controller update")
        self.commit_file(self.source, "remote.txt", "remote\n", "new main board revision")
        self.git("push", "origin", "main", cwd=self.source)

        result = self.service.fetch_and_rebase(repository, "main")
        self.assertEqual("origin/main", result.upstream)
        status = self.service.status(repository)
        self.assertEqual("feature/controller-update", status.branch)
        messages = self.git("log", "-2", "--format=%s", cwd=repository).stdout.splitlines()
        self.assertEqual(["feature controller update", "new main board revision"], messages)

    def test_conflicted_feature_rebase_is_aborted_and_restored_automatically(self) -> None:
        self.create_remote_devel()
        repository = self.clone()
        self.service.create_feature_branch(repository, "conflicting-controller")
        original_local_head = self.commit_file(
            repository, "board.txt", "local revision\n", "local board revision"
        )
        self.git("switch", "devel", cwd=self.source)
        self.commit_file(self.source, "board.txt", "remote revision\n", "remote board revision")
        self.git("push", "origin", "devel", cwd=self.source)

        with self.assertRaises(RebaseConflictError) as raised:
            self.service.fetch_and_rebase(repository, "devel")
        self.assertEqual(["board.txt"], raised.exception.details["conflicts"])
        self.assertTrue(raised.exception.details["auto_recovered"])
        restored = self.service.status(repository)
        self.assertTrue(restored.clean)
        self.assertFalse(restored.rebase_in_progress)
        self.assertEqual("feature/conflicting-controller", restored.branch)
        self.assertEqual(original_local_head, restored.head)
        self.assertEqual("local revision\n", (repository / "board.txt").read_text(encoding="utf-8"))

    def test_published_feature_rebases_onto_devel_and_requires_force_lease(self) -> None:
        self.create_remote_devel()
        repository = self.clone("published-feature")
        self.service.create_feature_branch(repository, "published-controller")
        published_head = self.commit_file(
            repository,
            "controller.txt",
            "feature controller\n",
            "Feature controller update",
        )
        first_push = self.service.push_current_feature(repository)
        self.assertFalse(first_push.forced_with_lease)
        self.assertEqual("origin/feature/published-controller", first_push.status.upstream)

        self.git("switch", "devel", cwd=self.source)
        devel_head = self.commit_file(
            self.source,
            "devel.txt",
            "latest devel\n",
            "Advance devel",
        )
        self.git("push", "origin", "devel", cwd=self.source)

        rebased = self.service.fetch_and_rebase(repository, "devel")
        self.assertEqual("origin/devel", rebased.upstream)
        self.assertNotEqual(published_head, rebased.after_head)
        self.assertEqual(
            devel_head,
            self.git("rev-parse", "HEAD^", cwd=repository).stdout.strip(),
        )

        with self.assertRaises(ForcePushRequiredError) as raised:
            self.service.push_current_feature(repository)
        self.assertEqual(published_head, raised.exception.details["expected_remote_head"])

        uploaded = self.service.push_current_feature(
            repository, allow_force_with_lease=True
        )
        self.assertTrue(uploaded.forced_with_lease)
        remote_head = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/published-controller",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(rebased.after_head, remote_head)

    def test_noop_feature_rebase_does_not_require_force_push(self) -> None:
        self.create_remote_devel()
        repository = self.clone("noop-feature-rebase")
        self.service.create_feature_branch(repository, "already-current")
        self.commit_file(repository, "current.txt", "current\n", "Current Feature")
        self.service.push_current_feature(repository)

        rebased = self.service.fetch_and_rebase(repository, "devel")
        uploaded = self.service.push_current_feature(repository)

        self.assertFalse(rebased.changed)
        self.assertFalse(uploaded.forced_with_lease)

    def test_force_confirmation_is_required_before_creating_a_new_commit(self) -> None:
        self.create_remote_devel()
        repository = self.clone("commit-after-rebase")
        self.service.create_feature_branch(repository, "commit-after-rebase")
        published_head = self.commit_file(
            repository, "feature.txt", "published\n", "Published Feature"
        )
        self.service.push_current_feature(repository)

        self.git("switch", "devel", cwd=self.source)
        self.commit_file(self.source, "devel.txt", "new base\n", "Advance devel")
        self.git("push", "origin", "devel", cwd=self.source)
        rebased = self.service.fetch_and_rebase(repository, "devel")
        (repository / "reviewed.txt").write_text("reviewed\n", encoding="utf-8")
        reviewed = self.service.status(repository, include_commit_tree=True)

        with self.assertRaises(ForcePushRequiredError):
            self.service.commit_and_push_feature(
                repository,
                "Commit after Rebase",
                expected_status=reviewed,
            )

        not_committed = self.service.status(repository)
        self.assertEqual(rebased.after_head, not_committed.head)
        self.assertTrue(not_committed.dirty)
        remote_before_confirmation = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/commit-after-rebase",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(published_head, remote_before_confirmation)

        uploaded = self.service.commit_and_push_feature(
            repository,
            "Commit after Rebase",
            expected_status=reviewed,
            allow_force_with_lease=True,
        )
        self.assertTrue(uploaded.status.clean)
        remote_after_confirmation = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/commit-after-rebase",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(uploaded.commit_hash, remote_after_confirmation)

    def test_force_with_lease_refuses_a_remote_race(self) -> None:
        self.create_remote_devel()
        repository = self.clone("lease-owner")
        self.service.create_feature_branch(repository, "lease-race")
        self.commit_file(repository, "owner.txt", "owner\n", "Owner Feature")
        self.service.push_current_feature(repository)

        self.git("switch", "devel", cwd=self.source)
        self.commit_file(self.source, "devel.txt", "new base\n", "Advance devel")
        self.git("push", "origin", "devel", cwd=self.source)
        self.service.fetch_and_rebase(repository, "devel")

        collaborator = self.clone("lease-collaborator")
        self.service.switch_branch(collaborator, "origin/feature/lease-race")
        collaborator_head = self.commit_file(
            collaborator,
            "collaborator.txt",
            "concurrent remote work\n",
            "Concurrent Feature work",
        )
        self.git("push", "origin", "feature/lease-race", cwd=collaborator)

        local_head = self.service.status(repository).head
        with self.assertRaises(GitCommandError):
            self.service.push_current_feature(
                repository, allow_force_with_lease=True
            )

        remote_head = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/lease-race",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(collaborator_head, remote_head)
        self.assertEqual(local_head, self.service.status(repository).head)

    def test_commit_refuses_an_unresolved_non_rebase_merge(self) -> None:
        repository = self.clone("merge-conflict")
        self.service.create_feature_branch(repository, "merge-conflict")
        feature_head = self.commit_file(
            repository, "board.txt", "feature revision\n", "feature board revision"
        )
        self.git("switch", "-c", "conflicting-work", "main", cwd=repository)
        self.commit_file(repository, "board.txt", "other revision\n", "other board revision")
        self.git("switch", "feature/merge-conflict", cwd=repository)

        merge = subprocess.run(
            ["git", "merge", "conflicting-work"],
            cwd=str(repository),
            env=self.git_environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        self.assertNotEqual(0, merge.returncode)
        reviewed = self.service.status(repository)
        self.assertFalse(reviewed.rebase_in_progress)
        self.assertEqual(("board.txt",), reviewed.conflicts)

        with self.assertRaises(GitServiceError):
            self.service.commit_and_push_feature(
                repository, "Must not commit conflict markers", expected_status=reviewed
            )

        after = self.service.status(repository)
        self.assertEqual(feature_head, after.head)
        self.assertEqual(("board.txt",), after.conflicts)
        remote_feature = self.git(
            "ls-remote",
            "--heads",
            str(self.remote),
            "refs/heads/feature/merge-conflict",
            cwd=self.root,
        )
        self.assertEqual("", remote_feature.stdout.strip())

    def test_publishes_every_local_feature_branch_to_the_remote(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "one")
        self.commit_file(repository, "one.txt", "one\n", "feature one")
        self.service.switch_branch(repository, "main")
        self.service.create_feature_branch(repository, "feature/two")
        self.commit_file(repository, "two.txt", "two\n", "feature two")

        published = self.service.publish_feature_branches(repository)
        self.assertTrue(published.ok)
        self.assertEqual(
            ["feature/one", "feature/two"],
            [branch.branch for branch in published.successful],
        )
        for name in ("feature/one", "feature/two"):
            remote_tip = self.git(
                "--git-dir", str(self.remote), "rev-parse", "refs/heads/" + name, cwd=self.root
            ).stdout.strip()
            local_tip = self.git("rev-parse", "refs/heads/" + name, cwd=repository).stdout.strip()
            self.assertEqual(local_tip, remote_tip)

        local_branches = {branch.name: branch for branch in self.service.list_branches(repository)}
        self.assertEqual("origin/feature/one", local_branches["feature/one"].upstream)
        self.assertEqual("origin/feature/two", local_branches["feature/two"].upstream)

    def test_gone_upstream_does_not_block_listing_or_republishing_feature(self) -> None:
        repository = self.clone("gone-upstream")
        self.service.create_feature_branch(repository, "gone-upstream")
        local_tip = self.commit_file(repository, "gone.txt", "restore me\n", "feature to restore")
        first_publish = self.service.publish_feature_branches(repository)
        self.assertTrue(first_publish.ok)
        self.git("push", "--delete", "origin", "feature/gone-upstream", cwd=repository)
        tracking_state = self.git(
            "for-each-ref",
            "--format=%(upstream:track)",
            "refs/heads/feature/gone-upstream",
            cwd=repository,
        ).stdout.strip()
        self.assertEqual("[gone]", tracking_state)

        branches = {branch.name: branch for branch in self.service.list_branches(repository)}
        self.assertIn("feature/gone-upstream", branches)
        self.assertIsNone(branches["feature/gone-upstream"].ahead)
        self.assertIsNone(branches["feature/gone-upstream"].behind)

        republished = self.service.publish_feature_branches(repository)
        self.assertTrue(republished.ok)
        remote_tip = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/gone-upstream",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(local_tip, remote_tip)

    def test_commit_and_push_feature_saves_all_changes_and_sets_upstream(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "usb-power")
        (repository / "board.txt").write_text("updated board\n", encoding="utf-8")
        (repository / "manufacturing.txt").write_text("release notes\n", encoding="utf-8")
        reviewed = self.service.status(repository, include_commit_tree=True)

        result = self.service.commit_and_push_feature(
            repository, "Update USB power design", expected_status=reviewed
        )

        self.assertEqual("feature/usb-power", result.branch)
        self.assertTrue(result.before_status.dirty)
        self.assertTrue(result.status.clean)
        self.assertEqual("origin/feature/usb-power", result.status.upstream)
        self.assertEqual(
            "Update USB power design",
            self.git("log", "-1", "--format=%s", cwd=repository).stdout.strip(),
        )
        remote_tip = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/usb-power",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(result.commit_hash, remote_tip)

    def test_commit_and_push_rejects_non_feature_branch_without_staging(self) -> None:
        repository = self.clone()
        (repository / "board.txt").write_text("main branch edit\n", encoding="utf-8")

        with self.assertRaises(NotFeatureBranchError):
            self.service.commit_and_push_feature(repository, "Should not commit")

        status = self.service.status(repository)
        self.assertEqual("main", status.branch)
        self.assertTrue(status.dirty)
        self.assertFalse(status.changes[0].is_staged)

    def test_commit_and_push_rejects_empty_message_and_no_changes(self) -> None:
        dirty_repository = self.clone("dirty-message")
        self.service.create_feature_branch(dirty_repository, "message-check")
        (dirty_repository / "note.txt").write_text("changed\n", encoding="utf-8")
        with self.assertRaises(EmptyCommitMessageError):
            self.service.commit_and_push_feature(dirty_repository, "   ")
        self.assertFalse(self.service.status(dirty_repository).changes[0].is_staged)

        clean_repository = self.clone("clean-feature")
        self.service.create_feature_branch(clean_repository, "nothing-to-save")
        with self.assertRaises(NoChangesToCommitError):
            self.service.commit_and_push_feature(clean_repository, "No changes")

    def test_commit_rejects_files_changed_after_ui_review(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "review-race")
        (repository / "board.txt").write_text("reviewed\n", encoding="utf-8")
        reviewed = self.service.status(repository, include_commit_tree=True)
        # Keep the same path and porcelain status while changing its exact
        # content, which exercises the isolated-index tree fingerprint.
        (repository / "board.txt").write_text("changed after review\n", encoding="utf-8")

        with self.assertRaises(WorkingTreeChangedError):
            self.service.commit_and_push_feature(
                repository, "reviewed change", expected_status=reviewed
            )

        status = self.service.status(repository)
        self.assertFalse(any(change.is_staged for change in status.changes))

    def test_commit_tree_cannot_be_changed_by_a_pre_commit_hook(self) -> None:
        repository = self.clone("hook-safe-commit")
        self.service.create_feature_branch(repository, "hook-safe-commit")
        (repository / "board.txt").write_text("reviewed design\n", encoding="utf-8")

        hooks_directory = repository / ".git" / "hooks"
        hook = hooks_directory / "pre-commit"
        hook.write_text(
            "#!/bin/sh\n"
            "printf 'not reviewed\\n' > injected-by-hook.txt\n"
            "git add -- injected-by-hook.txt\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        self.git("config", "core.hooksPath", str(hooks_directory), cwd=repository)
        reviewed = self.service.status(repository, include_commit_tree=True)
        self.assertIsNotNone(reviewed.commit_tree)

        result = self.service.commit_and_push_feature(
            repository, "Commit exactly the reviewed tree", expected_status=reviewed
        )

        committed_tree = self.git(
            "rev-parse", f"{result.commit_hash}^{{tree}}", cwd=repository
        ).stdout.strip()
        self.assertEqual(reviewed.commit_tree, committed_tree)
        committed_paths = self.git(
            "ls-tree", "-r", "--name-only", result.commit_hash, cwd=repository
        ).stdout.splitlines()
        self.assertNotIn("injected-by-hook.txt", committed_paths)
        remote_tip = self.git(
            "--git-dir",
            str(self.remote),
            "rev-parse",
            "refs/heads/feature/hook-safe-commit",
            cwd=self.root,
        ).stdout.strip()
        self.assertEqual(result.commit_hash, remote_tip)

    def test_commit_failure_preserves_staged_changes(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "identity-error")
        (repository / "board.txt").write_text("staged revision\n", encoding="utf-8")
        service_without_identity = GitService(
            environment={
                "GIT_AUTHOR_NAME": "",
                "GIT_AUTHOR_EMAIL": "",
                "GIT_COMMITTER_NAME": "",
                "GIT_COMMITTER_EMAIL": "",
            }
        )

        with self.assertRaises(CommitFailedError) as raised:
            service_without_identity.commit_and_push_feature(repository, "Save revision")

        self.assertEqual("commit_failed", raised.exception.error_code)
        self.assertTrue(raised.exception.status.dirty)
        self.assertTrue(all(change.is_staged for change in raised.exception.status.changes))

    def test_push_failure_preserves_the_new_local_commit(self) -> None:
        repository = self.clone()
        self.service.create_feature_branch(repository, "offline-push")
        (repository / "offline.txt").write_text("local design\n", encoding="utf-8")
        before_head = self.service.status(repository).head
        invalid_remote = self.root / "not-a-bare-remote"
        invalid_remote.mkdir()
        self.git("remote", "set-url", "origin", str(invalid_remote), cwd=repository)

        with self.assertRaises(PushFailedError) as raised:
            self.service.commit_and_push_feature(repository, "Keep this local commit")

        after = self.service.status(repository)
        self.assertNotEqual(before_head, after.head)
        self.assertEqual(after.head, raised.exception.commit_hash)
        self.assertEqual("push_failed", raised.exception.error_code)
        self.assertTrue(after.clean)
        self.assertEqual(
            "Keep this local commit",
            self.git("log", "-1", "--format=%s", cwd=repository).stdout.strip(),
        )


if __name__ == "__main__":
    unittest.main()
