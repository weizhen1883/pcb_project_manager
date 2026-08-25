"""Safe, UI-friendly Git operations for PCB project workspaces.

The service deliberately uses the system Git executable instead of a Python Git
binding.  Every process is invoked with an argument vector and with prompting
disabled, which makes failures deterministic for a desktop application's worker
thread.  No operation in this module discards user work.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, Mapping, Optional, Sequence, Tuple, Union
from urllib.parse import unquote, urlsplit

PathLike = Union[str, os.PathLike]


@dataclass(frozen=True)
class GitCommandResult:
    """The complete, non-interactive result of one Git invocation."""

    argv: Tuple[str, ...]
    cwd: Optional[Path]
    returncode: int
    stdout: str
    stderr: str


class GitServiceError(RuntimeError):
    """Base class for failures that a UI can render without parsing text."""

    error_code = "git_service_error"

    def __init__(
        self,
        message: str,
        *,
        result: Optional[GitCommandResult] = None,
        details: Optional[Mapping[str, object]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.result = result
        self.details: Dict[str, object] = dict(details or {})

    def to_dict(self) -> Dict[str, object]:
        payload: Dict[str, object] = {
            "code": self.error_code,
            "message": self.message,
            "details": dict(self.details),
        }
        if self.result is not None:
            payload["command"] = {
                "argv": list(self.result.argv),
                "cwd": str(self.result.cwd) if self.result.cwd else None,
                "returncode": self.result.returncode,
                "stdout": self.result.stdout,
                "stderr": self.result.stderr,
            }
        return payload


class GitExecutableNotFoundError(GitServiceError):
    error_code = "git_executable_not_found"


class GitCommandTimeoutError(GitServiceError):
    error_code = "git_command_timeout"


class GitCommandError(GitServiceError):
    error_code = "git_command_failed"


class InvalidGitHubSSHURLError(GitServiceError):
    error_code = "invalid_github_ssh_url"


class RepositoryNotFoundError(GitServiceError):
    error_code = "repository_not_found"


class DestinationNotEmptyError(GitServiceError):
    error_code = "destination_not_empty"


class DirtyWorkingTreeError(GitServiceError):
    error_code = "dirty_working_tree"


class RebaseInProgressError(GitServiceError):
    error_code = "rebase_in_progress"


class RebaseConflictError(GitServiceError):
    error_code = "rebase_conflict"


class RebaseRecoveryError(GitServiceError):
    error_code = "rebase_recovery_failed"


class RemoteFeatureDivergedError(GitServiceError):
    error_code = "remote_feature_diverged"


class ForcePushRequiredError(GitServiceError):
    error_code = "force_push_required"


class RepositoryOperationInProgressError(GitServiceError):
    error_code = "repository_operation_in_progress"


class DetachedHeadError(GitServiceError):
    error_code = "detached_head"


class RefNotFoundError(GitServiceError):
    error_code = "ref_not_found"


class BranchAlreadyExistsError(GitServiceError):
    error_code = "branch_already_exists"


class InvalidFeatureBranchError(GitServiceError):
    error_code = "invalid_feature_branch"


class NoUpstreamError(GitServiceError):
    error_code = "no_upstream"


class InvalidRemoteError(GitServiceError):
    error_code = "invalid_remote"


class RemoteMismatchError(GitServiceError):
    error_code = "remote_mismatch"


class NotFeatureBranchError(GitServiceError):
    error_code = "not_feature_branch"


class InvalidCommitMessageError(GitServiceError):
    error_code = "invalid_commit_message"


class EmptyCommitMessageError(InvalidCommitMessageError):
    error_code = "empty_commit_message"


class NoChangesToCommitError(GitServiceError):
    error_code = "no_changes_to_commit"


class WorkingTreeChangedError(GitServiceError):
    error_code = "working_tree_changed_after_review"


class CommitFailedError(GitServiceError):
    """Commit failed after staging; ``status`` describes the preserved index."""

    error_code = "commit_failed"

    def __init__(
        self,
        message: str,
        *,
        result: GitCommandResult,
        add: GitCommandResult,
        status: "RepositoryStatus",
        details: Optional[Mapping[str, object]] = None,
    ) -> None:
        super().__init__(message, result=result, details=details)
        self.add = add
        self.status = status


class PushFailedError(GitServiceError):
    """Push failed after commit; the local commit and its status are preserved."""

    error_code = "push_failed"

    def __init__(
        self,
        message: str,
        *,
        result: GitCommandResult,
        commit: GitCommandResult,
        commit_hash: str,
        status: "RepositoryStatus",
        details: Optional[Mapping[str, object]] = None,
    ) -> None:
        super().__init__(message, result=result, details=details)
        self.commit = commit
        self.commit_hash = commit_hash
        self.status = status


@dataclass(frozen=True)
class FileChange:
    path: str
    index_status: str
    worktree_status: str
    original_path: Optional[str] = None

    @property
    def code(self) -> str:
        return self.index_status + self.worktree_status

    @property
    def is_untracked(self) -> bool:
        return self.code == "??"

    @property
    def is_conflict(self) -> bool:
        return self.code in {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}

    @property
    def is_staged(self) -> bool:
        return self.index_status not in {" ", "?"}

    @property
    def is_unstaged(self) -> bool:
        return self.worktree_status not in {" ", "?"}


@dataclass(frozen=True)
class RepositoryStatus:
    path: Path
    branch: Optional[str]
    head: Optional[str]
    upstream: Optional[str]
    ahead: Optional[int]
    behind: Optional[int]
    changes: Tuple[FileChange, ...]
    rebase_in_progress: bool
    commit_tree: Optional[str] = None

    @property
    def detached(self) -> bool:
        return self.branch is None and self.head is not None

    @property
    def clean(self) -> bool:
        return not self.changes

    @property
    def dirty(self) -> bool:
        return not self.clean

    @property
    def conflicts(self) -> Tuple[str, ...]:
        return tuple(change.path for change in self.changes if change.is_conflict)

    @property
    def untracked_paths(self) -> Tuple[str, ...]:
        return tuple(change.path for change in self.changes if change.is_untracked)


@dataclass(frozen=True)
class BranchInfo:
    name: str
    commit: str
    current: bool
    remote: bool
    upstream: Optional[str] = None
    ahead: Optional[int] = None
    behind: Optional[int] = None


@dataclass(frozen=True)
class TagInfo:
    name: str
    target: str
    annotated: bool


@dataclass(frozen=True)
class CommitInfo:
    commit: str
    short_commit: str
    author: str
    authored_at: str
    subject: str
    refs: str


@dataclass(frozen=True)
class CloneResult:
    path: Path
    remote_url: str
    status: RepositoryStatus
    command: GitCommandResult


@dataclass(frozen=True)
class SwitchResult:
    kind: str
    name: str
    status: RepositoryStatus
    command: GitCommandResult


@dataclass(frozen=True)
class FeatureBranchResult:
    name: str
    start_point: Optional[str]
    status: RepositoryStatus
    command: GitCommandResult


@dataclass(frozen=True)
class SyncResult:
    branch: str
    upstream: str
    before_head: str
    after_head: str
    fetch: GitCommandResult
    rebase: GitCommandResult

    @property
    def changed(self) -> bool:
        return self.before_head != self.after_head

    @property
    def up_to_date(self) -> bool:
        return not self.changed


@dataclass(frozen=True)
class PublishBranchResult:
    branch: str
    remote_ref: str
    success: bool
    command: GitCommandResult
    error: Optional[str] = None


@dataclass(frozen=True)
class PublishResult:
    remote: str
    branches: Tuple[PublishBranchResult, ...]

    @property
    def successful(self) -> Tuple[PublishBranchResult, ...]:
        return tuple(item for item in self.branches if item.success)

    @property
    def failed(self) -> Tuple[PublishBranchResult, ...]:
        return tuple(item for item in self.branches if not item.success)

    @property
    def ok(self) -> bool:
        return not self.failed


@dataclass(frozen=True)
class AbortRebaseResult:
    aborted: bool
    status: RepositoryStatus
    command: Optional[GitCommandResult]


@dataclass(frozen=True)
class CommitPushResult:
    branch: str
    commit_hash: str
    before_status: RepositoryStatus
    add: GitCommandResult
    commit: GitCommandResult
    push: GitCommandResult
    status: RepositoryStatus


@dataclass(frozen=True)
class PushCurrentResult:
    branch: str
    commit_hash: str
    remote_ref: str
    forced_with_lease: bool
    command: GitCommandResult
    status: RepositoryStatus


_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def normalize_github_ssh_url(url: str) -> str:
    """Validate a GitHub SSH clone URL and return canonical scp syntax.

    Accepted forms are ``git@github.com:owner/repository(.git)`` and
    ``ssh://git@github.com[:22]/owner/repository(.git)``.  HTTPS URLs are
    intentionally rejected so the caller cannot accidentally bypass the app's
    configured SSH identity.
    """

    if not isinstance(url, str):
        raise InvalidGitHubSSHURLError("GitHub SSH URL must be text")
    value = url.strip()
    if not value or any(ord(character) < 32 for character in value):
        raise InvalidGitHubSSHURLError("GitHub SSH URL is empty or contains control characters")

    path: Optional[str] = None
    scp_match = re.fullmatch(r"git@github\.com:(.+)", value, flags=re.IGNORECASE)
    if scp_match:
        path = scp_match.group(1)
    elif value.lower().startswith("ssh://"):
        parsed = urlsplit(value)
        try:
            port = parsed.port
        except ValueError as exc:
            raise InvalidGitHubSSHURLError("GitHub SSH URL has an invalid port") from exc
        if (
            parsed.scheme.lower() != "ssh"
            or (parsed.hostname or "").lower() != "github.com"
            or parsed.username != "git"
            or parsed.password is not None
            or port not in {None, 22}
            or parsed.query
            or parsed.fragment
        ):
            raise InvalidGitHubSSHURLError(
                "Use an SSH URL in the form git@github.com:owner/repository.git"
            )
        path = parsed.path.lstrip("/")
    else:
        raise InvalidGitHubSSHURLError(
            "Use an SSH URL in the form git@github.com:owner/repository.git"
        )

    if path.endswith("/"):
        path = path[:-1]
    if "%" in path:
        raise InvalidGitHubSSHURLError("Percent-encoded GitHub repository paths are not supported")
    parts = path.split("/")
    if len(parts) != 2:
        raise InvalidGitHubSSHURLError(
            "GitHub SSH URL must contain exactly an owner and repository"
        )
    owner, repository = parts
    if repository.lower().endswith(".git"):
        repository = repository[:-4]
    if not _OWNER_RE.fullmatch(owner):
        raise InvalidGitHubSSHURLError("GitHub owner name is invalid", details={"owner": owner})
    if not repository or repository in {".", ".."} or not _REPOSITORY_RE.fullmatch(repository):
        raise InvalidGitHubSSHURLError(
            "GitHub repository name is invalid", details={"repository": repository}
        )
    return "git@github.com:{}/{}.git".format(owner, repository)


def is_valid_github_ssh_url(url: str) -> bool:
    try:
        normalize_github_ssh_url(url)
    except InvalidGitHubSSHURLError:
        return False
    return True


def normalize_feature_branch_name(name: str) -> str:
    """Turn a short human-entered name into the required ``feature/*`` form."""

    if not isinstance(name, str):
        raise InvalidFeatureBranchError("Feature branch name must be text")
    value = name.strip()
    if not value:
        raise InvalidFeatureBranchError("Feature branch name cannot be empty")
    if any(ord(character) < 32 for character in value):
        raise InvalidFeatureBranchError("Feature branch name contains control characters")
    if not value.startswith("feature/"):
        value = "feature/" + value
    if value == "feature/":
        raise InvalidFeatureBranchError("Feature branch name needs a name after feature/")
    return value


class GitService:
    """A synchronous Git boundary intended to run inside a UI worker thread."""

    def __init__(
        self,
        git_executable: str = "git",
        *,
        environment: Optional[Mapping[str, str]] = None,
        timeout_seconds: float = 300.0,
    ) -> None:
        self.git_executable = git_executable
        self.timeout_seconds = timeout_seconds
        self._environment = dict(environment or {})

    @staticmethod
    def normalize_github_ssh_url(url: str) -> str:
        return normalize_github_ssh_url(url)

    @staticmethod
    def is_valid_github_ssh_url(url: str) -> bool:
        return is_valid_github_ssh_url(url)

    def clone(
        self,
        remote_url: PathLike,
        destination: PathLike,
        *,
        branch: Optional[str] = None,
        allow_local: bool = False,
    ) -> CloneResult:
        """Clone a GitHub SSH repository into ``destination``.

        ``allow_local`` exists for offline tests and controlled migrations.  The
        production default accepts only normalized GitHub SSH URLs.
        """

        clone_url = self._clone_url(remote_url, allow_local=allow_local)
        target = Path(destination).expanduser().resolve()
        if target.exists():
            if not target.is_dir() or any(target.iterdir()):
                raise DestinationNotEmptyError(
                    "Clone destination already exists and is not empty",
                    details={"path": str(target)},
                )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)

        target_existed = target.exists()
        arguments = ["clone", "--origin", "origin"]
        if branch is not None:
            self._validate_argument(branch, "branch")
            arguments.extend(["--branch", branch])
        temporary = Path(
            tempfile.mkdtemp(prefix=".{}.clone-".format(target.name), dir=str(target.parent))
        )
        removed_empty_target = False
        try:
            command = self._run(arguments + ["--", clone_url, str(temporary)])
            if target.exists():
                if not target_existed:
                    raise DestinationNotEmptyError(
                        "Clone destination appeared while the repository was downloading",
                        details={"path": str(target)},
                    )
                try:
                    target.rmdir()
                except OSError as exc:
                    raise DestinationNotEmptyError(
                        "Clone destination is no longer empty",
                        details={"path": str(target)},
                    ) from exc
                removed_empty_target = True
            try:
                os.replace(str(temporary), str(target))
            except OSError as exc:
                if removed_empty_target and not target.exists():
                    try:
                        target.mkdir()
                    except OSError:
                        pass
                raise GitServiceError(
                    "Repository downloaded, but could not be moved into its destination",
                    details={"path": str(target)},
                ) from exc
        finally:
            if temporary.exists():
                shutil.rmtree(temporary, ignore_errors=True)
        return CloneResult(
            path=target,
            remote_url=clone_url,
            status=self.status(target),
            command=command,
        )

    def status(
        self, repository: PathLike, *, include_commit_tree: bool = False
    ) -> RepositoryStatus:
        root = self._repository_root(repository)
        branch_result = self._run(
            ["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=root, check=False
        )
        if branch_result.returncode not in {0, 1}:
            self._raise_command("Could not determine the current branch", branch_result)
        branch = branch_result.stdout.strip() if branch_result.returncode == 0 else None

        head_result = self._run(["rev-parse", "--verify", "HEAD"], cwd=root, check=False)
        if head_result.returncode not in {0, 128}:
            self._raise_command("Could not determine the current commit", head_result)
        head = head_result.stdout.strip() if head_result.returncode == 0 else None

        status_result = self._run(
            ["status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=root
        )
        changes = self._parse_porcelain(status_result.stdout)

        upstream: Optional[str] = None
        ahead: Optional[int] = None
        behind: Optional[int] = None
        if head is not None:
            upstream_result = self._run(
                ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
                cwd=root,
                check=False,
            )
            if upstream_result.returncode == 0:
                upstream = upstream_result.stdout.strip()
                counts_result = self._run(
                    ["rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
                    cwd=root,
                    check=False,
                )
                if counts_result.returncode == 0:
                    counts = counts_result.stdout.split()
                    if len(counts) == 2:
                        ahead, behind = int(counts[0]), int(counts[1])

        commit_tree = None
        if include_commit_tree:
            with self._candidate_index(root) as (_, tree, _):
                commit_tree = tree

        return RepositoryStatus(
            path=root,
            branch=branch,
            head=head,
            upstream=upstream,
            ahead=ahead,
            behind=behind,
            changes=changes,
            rebase_in_progress=self._is_rebase_in_progress(root),
            commit_tree=commit_tree,
        )

    def list_branches(
        self, repository: PathLike, *, include_remote: bool = False
    ) -> Tuple[BranchInfo, ...]:
        root = self._repository_root(repository)
        output = self._run(
            [
                "for-each-ref",
                "--sort=refname",
                (
                    "--format=%(refname:short)%09%(HEAD)%09%(objectname)"
                    "%09%(upstream:short)%09%(upstream)"
                ),
                "refs/heads",
            ],
            cwd=root,
        ).stdout
        branches = []
        for line in output.splitlines():
            fields = line.split("\t")
            if len(fields) != 5:
                continue
            name, head_marker, commit, upstream, upstream_ref = fields
            ahead: Optional[int] = None
            behind: Optional[int] = None
            if upstream_ref:
                counts_result = self._run(
                    [
                        "rev-list",
                        "--left-right",
                        "--count",
                        "refs/heads/{}...{}".format(name, upstream_ref),
                    ],
                    cwd=root,
                    check=False,
                )
                if counts_result.returncode == 0:
                    counts = counts_result.stdout.split()
                    if len(counts) == 2:
                        ahead, behind = int(counts[0]), int(counts[1])
            branches.append(
                BranchInfo(
                    name=name,
                    commit=commit,
                    current=head_marker == "*",
                    remote=False,
                    upstream=upstream or None,
                    ahead=ahead,
                    behind=behind,
                )
            )

        if include_remote:
            remote_output = self._run(
                [
                    "for-each-ref",
                    "--sort=refname",
                    "--format=%(refname:short)%09%(objectname)%09%(symref)",
                    "refs/remotes",
                ],
                cwd=root,
            ).stdout
            for line in remote_output.splitlines():
                fields = line.split("\t")
                if len(fields) != 3 or fields[2]:
                    continue
                branches.append(
                    BranchInfo(
                        name=fields[0],
                        commit=fields[1],
                        current=False,
                        remote=True,
                    )
                )
        return tuple(branches)

    def list_tags(self, repository: PathLike) -> Tuple[TagInfo, ...]:
        root = self._repository_root(repository)
        output = self._run(
            [
                "for-each-ref",
                "--sort=-creatordate",
                "--format=%(refname:short)%09%(objecttype)%09%(objectname)%09%(*objectname)",
                "refs/tags",
            ],
            cwd=root,
        ).stdout
        tags = []
        for line in output.splitlines():
            fields = line.split("\t")
            if len(fields) != 4:
                continue
            name, object_type, object_name, peeled_name = fields
            tags.append(
                TagInfo(
                    name=name,
                    target=peeled_name or object_name,
                    annotated=object_type == "tag",
                )
            )
        return tuple(tags)

    def list_history(
        self, repository: PathLike, *, limit: int = 50
    ) -> Tuple[CommitInfo, ...]:
        root = self._repository_root(repository)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("History limit must be an integer from 1 to 200")
        head = self._run(["rev-parse", "--verify", "HEAD"], cwd=root, check=False)
        if head.returncode in {1, 128}:
            return ()
        if head.returncode != 0:
            self._raise_command("Could not inspect project history", head)
        output = self._run(
            [
                "log",
                "--max-count={}".format(limit),
                "--no-show-signature",
                "--no-color",
                "--format=%H%x00%h%x00%aN%x00%aI%x00%s%x00%D",
            ],
            cwd=root,
        ).stdout
        history = []
        for line in output.splitlines():
            fields = line.split("\0")
            if len(fields) != 6:
                continue
            history.append(
                CommitInfo(
                    commit=fields[0],
                    short_commit=fields[1],
                    author=fields[2],
                    authored_at=fields[3],
                    subject=fields[4],
                    refs=fields[5],
                )
            )
        return tuple(history)

    def switch_branch(
        self,
        repository: PathLike,
        branch: str,
        *,
        remote: str = "origin",
        require_clean: bool = True,
    ) -> SwitchResult:
        root = self._repository_root(repository)
        self._validate_argument(branch, "branch")
        self._validate_remote(remote)
        if require_clean:
            self._require_clean(root)

        local_name = branch
        if branch.startswith(remote + "/"):
            local_name = branch[len(remote) + 1 :]
        self._check_branch_format(root, local_name)
        if self._ref_exists(root, "refs/heads/" + local_name):
            command = self._run(["switch", "--", local_name], cwd=root)
        else:
            remote_ref = "refs/remotes/{}/{}".format(remote, local_name)
            if not self._ref_exists(root, remote_ref):
                raise RefNotFoundError(
                    "Branch does not exist locally or on the selected remote",
                    details={"branch": branch, "remote": remote},
                )
            command = self._run(["switch", "--track", "-c", local_name, remote_ref], cwd=root)
        return SwitchResult(
            kind="branch", name=local_name, status=self.status(root), command=command
        )

    def switch_tag(
        self, repository: PathLike, tag: str, *, require_clean: bool = True
    ) -> SwitchResult:
        root = self._repository_root(repository)
        self._validate_argument(tag, "tag")
        if require_clean:
            self._require_clean(root)
        tag_ref = "refs/tags/" + tag
        if not self._ref_exists(root, tag_ref):
            raise RefNotFoundError("Tag does not exist", details={"tag": tag})
        command = self._run(["switch", "--detach", "--", tag_ref], cwd=root)
        return SwitchResult(kind="tag", name=tag, status=self.status(root), command=command)

    def create_feature_branch(
        self,
        repository: PathLike,
        name: str,
        *,
        start_point: Optional[str] = None,
        require_clean: bool = True,
    ) -> FeatureBranchResult:
        root = self._repository_root(repository)
        branch = normalize_feature_branch_name(name)
        self._check_branch_format(root, branch)
        if require_clean:
            self._require_clean(root)
        if self._ref_exists(root, "refs/heads/" + branch):
            raise BranchAlreadyExistsError(
                "Feature branch already exists", details={"branch": branch}
            )

        arguments = ["switch", "-c", branch]
        if start_point is not None:
            self._validate_argument(start_point, "start point")
            verify = self._run(
                ["rev-parse", "--verify", "{}^{{commit}}".format(start_point)],
                cwd=root,
                check=False,
            )
            if verify.returncode != 0:
                raise RefNotFoundError(
                    "Feature branch start point does not exist",
                    result=verify,
                    details={"start_point": start_point},
                )
            arguments.append(start_point)
        command = self._run(arguments, cwd=root)
        return FeatureBranchResult(
            name=branch,
            start_point=start_point,
            status=self.status(root),
            command=command,
        )

    def fetch_and_rebase(
        self,
        repository: PathLike,
        base_branch: Optional[str] = None,
        *,
        remote: str = "origin",
    ) -> SyncResult:
        """Fetch and rebase the current clean branch.

        When ``base_branch`` is supplied, the target is that branch on ``remote``.
        Only that base branch itself or a ``feature/*`` branch may use this mode,
        which prevents an unrelated branch from being rewritten onto the base.
        Otherwise the current branch's upstream is used.
        """

        root = self._repository_root(repository)
        self._validate_remote(remote)
        initial = self._require_clean(root)
        if initial.detached or initial.branch is None or initial.head is None:
            raise DetachedHeadError("Switch to a branch before updating the project")
        self._ensure_remote(root, remote)

        fetch_result = self._run(["fetch", "--prune", "--tags", "--", remote], cwd=root)
        if base_branch is not None:
            self._validate_argument(base_branch, "base branch")
            base_name = base_branch
            if base_name.startswith(remote + "/"):
                base_name = base_name[len(remote) + 1 :]
            base_check = self._run(
                ["check-ref-format", "--branch", base_name], cwd=root, check=False
            )
            if base_check.returncode != 0:
                raise RefNotFoundError(
                    "Configured base branch name is invalid",
                    result=base_check,
                    details={"base_branch": base_branch},
                )
            upstream_ref = "refs/remotes/{}/{}".format(remote, base_name)
            upstream_name = "{}/{}".format(remote, base_name)
            if not self._ref_exists(root, upstream_ref):
                raise NoUpstreamError(
                    "Configured base branch does not exist on the selected remote",
                    details={"base_branch": base_name, "remote": remote},
                )
            if initial.branch != base_name and not initial.branch.startswith("feature/"):
                raise NotFeatureBranchError(
                    "Only a feature/* branch can be rebased onto the project base branch",
                    details={"branch": initial.branch, "base_branch": base_name},
                )
        else:
            upstream_ref, upstream_name = self._current_upstream(root)
        if upstream_ref is None:
            candidate = "refs/remotes/{}/{}".format(remote, initial.branch)
            if self._ref_exists(root, candidate):
                upstream_ref = candidate
                upstream_name = "{}/{}".format(remote, initial.branch)
            else:
                raise NoUpstreamError(
                    "Current branch has no upstream branch to rebase onto",
                    details={"branch": initial.branch, "remote": remote},
                )

        lease_head: Optional[str] = None
        if initial.branch.startswith("feature/") and base_branch is not None:
            lease_head = self._prepare_feature_rebase_lease(
                root, initial.branch, initial.head, remote
            )

        before_rebase = self.status(root)
        if (
            before_rebase.branch != initial.branch
            or before_rebase.head != initial.head
            or before_rebase.dirty
            or before_rebase.rebase_in_progress
        ):
            raise WorkingTreeChangedError(
                "The branch or working tree changed while the remote was being fetched",
                details={
                    "initial_branch": initial.branch,
                    "current_branch": before_rebase.branch,
                    "initial_head": initial.head,
                    "current_head": before_rebase.head,
                },
            )

        rebase_result = self._run(["rebase", upstream_ref], cwd=root, check=False)
        if rebase_result.returncode != 0:
            if self._is_rebase_in_progress(root):
                conflicted = self.status(root)
                abort_result = self._run(["rebase", "--abort"], cwd=root, check=False)
                recovered = self.status(root)
                recovered_cleanly = (
                    abort_result.returncode == 0
                    and recovered.branch == initial.branch
                    and recovered.head == initial.head
                    and recovered.clean
                    and not recovered.rebase_in_progress
                )
                if not recovered_cleanly:
                    raise RebaseRecoveryError(
                        "Rebase conflicted and automatic recovery did not restore the original branch",
                        result=abort_result,
                        details={
                            "branch": initial.branch,
                            "initial_head": initial.head,
                            "current_branch": recovered.branch,
                            "current_head": recovered.head,
                            "conflicts": list(conflicted.conflicts),
                        },
                    )
                raise RebaseConflictError(
                    "Rebase stopped because files conflict; the project was restored automatically",
                    result=rebase_result,
                    details={
                        "branch": initial.branch,
                        "upstream": upstream_name,
                        "conflicts": list(conflicted.conflicts),
                        "auto_recovered": True,
                    },
                )
            self._raise_command("Could not rebase the current branch", rebase_result)

        final = self.status(root)
        if final.head is None:
            raise GitServiceError("Rebase completed without a readable HEAD")
        if initial.branch.startswith("feature/") and base_branch is not None:
            self._record_feature_rebase_lease(root, initial.branch, lease_head, final.head)
        return SyncResult(
            branch=initial.branch,
            upstream=upstream_name or upstream_ref,
            before_head=initial.head,
            after_head=final.head,
            fetch=fetch_result,
            rebase=rebase_result,
        )

    # A short alias reads naturally in UI/controller code.
    sync = fetch_and_rebase

    def publish_feature_branches(
        self,
        repository: PathLike,
        *,
        remote: str = "origin",
        require_clean: bool = True,
        expected_remote_url: Optional[str] = None,
    ) -> PublishResult:
        """Push every local ``feature/*`` tip, continuing after per-branch errors."""

        root = self._repository_root(repository)
        self._validate_remote(remote)
        if require_clean:
            self._require_clean(root)
        elif self._is_rebase_in_progress(root):
            raise RebaseInProgressError("Finish or abort the current rebase before publishing")
        if expected_remote_url is not None:
            self.verify_remote_matches(root, expected_remote_url, remote=remote)
        else:
            self._ensure_remote(root, remote)
        push_target = remote

        feature_branches = sorted(
            branch.name
            for branch in self.list_branches(root)
            if not branch.remote and branch.name.startswith("feature/")
        )
        published = []
        for branch in feature_branches:
            if expected_remote_url is not None:
                # Re-resolve the same named remote Git will use for this push.
                # Pushing the separately canonicalized URL would allow a
                # form-specific url.*.insteadOf rule to select another target.
                self.verify_remote_matches(root, expected_remote_url, remote=remote)
            refspec = "refs/heads/{0}:refs/heads/{0}".format(branch)
            command = self._run(["push", "--", push_target, refspec], cwd=root, check=False)
            error = None
            if command.returncode != 0:
                error = command.stderr.strip() or command.stdout.strip() or "Git push failed"
            else:
                try:
                    self._set_feature_upstream(root, remote, branch)
                except GitServiceError as exc:
                    error = "Uploaded, but local tracking setup failed: {}".format(exc.message)
            published.append(
                PublishBranchResult(
                    branch=branch,
                    remote_ref="{}/{}".format(remote, branch),
                    success=command.returncode == 0 and error is None,
                    command=command,
                    error=error,
                )
            )
        return PublishResult(remote=remote, branches=tuple(published))

    # Explicit long form for discoverability.
    publish_all_feature_branches = publish_feature_branches

    def push_current_feature(
        self,
        repository: PathLike,
        *,
        remote: str = "origin",
        expected_remote_url: Optional[str] = None,
        allow_force_with_lease: bool = False,
    ) -> PushCurrentResult:
        """Upload the current clean ``feature/*`` HEAD without creating a commit."""

        root = self._repository_root(repository)
        self._validate_remote(remote)
        initial = self._require_clean(root)
        self._ensure_no_unfinished_operation(root, initial)
        if (
            initial.branch is None
            or initial.head is None
            or not initial.branch.startswith("feature/")
        ):
            raise NotFeatureBranchError(
                "Switch to a feature/* branch before uploading",
                details={"branch": initial.branch},
            )
        if expected_remote_url is not None:
            self.verify_remote_matches(root, expected_remote_url, remote=remote)
        else:
            self._ensure_remote(root, remote)
        lease = self._feature_push_lease(root, initial.branch, initial.head, remote)
        if lease is not None and not allow_force_with_lease:
            raise ForcePushRequiredError(
                "Uploading this rebased Feature requires force-with-lease confirmation",
                details={
                    "branch": initial.branch,
                    "commit": initial.head,
                    "expected_remote_head": lease,
                },
            )
        command, forced_with_lease = self._push_feature_head(
            root, initial.branch, initial.head, remote, lease
        )
        if command.returncode != 0:
            self._raise_command("Could not upload the current Feature", command)
        self._set_feature_upstream(root, remote, initial.branch, commit_hash=initial.head)
        return PushCurrentResult(
            branch=initial.branch,
            commit_hash=initial.head,
            remote_ref="{}/{}".format(remote, initial.branch),
            forced_with_lease=forced_with_lease,
            command=command,
            status=self.status(root),
        )

    def verify_remote_matches(
        self,
        repository: PathLike,
        expected_url: str,
        *,
        remote: str = "origin",
    ) -> str:
        """Refuse network writes when a local checkout belongs to another repository."""

        root = self._repository_root(repository)
        self._validate_remote(remote)
        expected = normalize_github_ssh_url(expected_url)
        checks = (("fetch", ["remote", "get-url", "--all", remote]),)
        checks += (("push", ["remote", "get-url", "--push", "--all", remote]),)
        for purpose, arguments in checks:
            result = self._run(arguments, cwd=root, check=False)
            actual_urls = [line.strip() for line in result.stdout.splitlines() if line.strip()]
            if result.returncode != 0 or not actual_urls:
                raise InvalidRemoteError(
                    "Git remote does not exist",
                    result=result,
                    details={"remote": remote, "purpose": purpose, "expected": expected},
                )
            normalized_urls = []
            try:
                normalized_urls = [normalize_github_ssh_url(url) for url in actual_urls]
            except InvalidGitHubSSHURLError as exc:
                raise RemoteMismatchError(
                    "The local repository remote is not the configured GitHub SSH repository",
                    result=result,
                    details={
                        "remote": remote,
                        "purpose": purpose,
                        "expected": expected,
                        "actual": actual_urls,
                    },
                ) from exc
            if any(url.casefold() != expected.casefold() for url in normalized_urls):
                raise RemoteMismatchError(
                    "The local repository remote does not match the configured project",
                    result=result,
                    details={
                        "remote": remote,
                        "purpose": purpose,
                        "expected": expected,
                        "actual": normalized_urls,
                    },
                )
        return expected

    def commit_and_push_feature(
        self,
        repository: PathLike,
        message: str,
        *,
        remote: str = "origin",
        expected_status: Optional["RepositoryStatus"] = None,
        expected_remote_url: Optional[str] = None,
        allow_force_with_lease: bool = False,
    ) -> CommitPushResult:
        """Commit all current changes and push the current ``feature/*`` branch.

        This is the deliberate high-level action used by non-coding users after
        the UI has shown ``status(repository)`` for confirmation.  A rebased
        Feature may use exact ``force-with-lease`` only after explicit approval.
        """

        root = self._repository_root(repository)
        self._validate_remote(remote)
        initial = self.status(root)
        if initial.rebase_in_progress:
            raise RebaseInProgressError(
                "Finish or abort the current rebase before saving a design revision",
                details={"path": str(root), "conflicts": list(initial.conflicts)},
            )
        self._ensure_no_unfinished_operation(root, initial)
        if initial.branch is None or not initial.branch.startswith("feature/"):
            raise NotFeatureBranchError(
                "Switch to a feature/* branch before saving and uploading changes",
                details={"branch": initial.branch},
            )
        if not isinstance(message, str) or not message.strip():
            raise EmptyCommitMessageError("Commit message cannot be empty")
        if "\x00" in message:
            raise InvalidCommitMessageError("Commit message contains an invalid null character")
        if initial.clean:
            raise NoChangesToCommitError(
                "There are no file changes to commit", details={"branch": initial.branch}
            )
        if expected_status is not None and (
            expected_status.path.resolve() != initial.path
            or expected_status.branch != initial.branch
            or expected_status.head != initial.head
            or expected_status.changes != initial.changes
            or expected_status.rebase_in_progress != initial.rebase_in_progress
        ):
            raise WorkingTreeChangedError(
                "Files changed after review; review the current file list again before committing",
                details={
                    "reviewed_head": expected_status.head,
                    "current_head": initial.head,
                    "reviewed_changes": [change.path for change in expected_status.changes],
                    "current_changes": [change.path for change in initial.changes],
                },
            )
        if expected_remote_url is not None:
            self.verify_remote_matches(root, expected_remote_url, remote=remote)
        else:
            self._ensure_remote(root, remote)
        push_lease = self._feature_push_lease(root, initial.branch, initial.head, remote)
        if push_lease is not None and not allow_force_with_lease:
            raise ForcePushRequiredError(
                "Uploading this rebased Feature requires force-with-lease confirmation",
                details={
                    "branch": initial.branch,
                    "commit": initial.head,
                    "expected_remote_head": push_lease,
                },
            )

        index_path = self._git_path(root, "index")
        index_lock = Path(str(index_path) + ".lock")
        index_lock.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(index_lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise GitServiceError(
                "Another Git operation is using this repository; wait for it to finish and retry",
                details={"path": str(root), "lock": str(index_lock)},
            ) from exc
        os.close(descriptor)
        installed_index = False
        try:
            locked_head = self._run(["rev-parse", "--verify", "HEAD"], cwd=root).stdout.strip()
            locked_branch_result = self._run(
                ["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=root, check=False
            )
            locked_branch = (
                locked_branch_result.stdout.strip()
                if locked_branch_result.returncode == 0
                else None
            )
            if locked_head != initial.head or locked_branch != initial.branch:
                raise WorkingTreeChangedError(
                    "The branch changed after review; review the project again before committing",
                    details={
                        "reviewed_head": initial.head,
                        "current_head": locked_head,
                        "reviewed_branch": initial.branch,
                        "current_branch": locked_branch,
                    },
                )

            locked_status = self.status(root)
            self._ensure_no_unfinished_operation(root, locked_status)

            with self._candidate_index(root) as (candidate_index, candidate_tree, add_result):
                if (
                    expected_status is not None
                    and expected_status.commit_tree is not None
                    and expected_status.commit_tree != candidate_tree
                ):
                    raise WorkingTreeChangedError(
                        "File contents changed after review; review the current files again",
                        details={
                            "reviewed_tree": expected_status.commit_tree,
                            "current_tree": candidate_tree,
                        },
                    )

                # Create the commit from the exact reviewed tree.  ``commit-tree``
                # deliberately does not run repository hooks, so a pre-commit or
                # prepare-commit-msg hook cannot add files after the user review.
                commit_result = self._run(
                    [
                        "commit-tree",
                        candidate_tree,
                        "-p",
                        locked_head,
                        "-m",
                        message.strip(),
                    ],
                    cwd=root,
                    check=False,
                )
                commit_hash = commit_result.stdout.strip()
                update_result: Optional[GitCommandResult] = None
                if commit_result.returncode == 0 and commit_hash:
                    committed_tree_result = self._run(
                        ["rev-parse", "--verify", "{}^{{tree}}".format(commit_hash)],
                        cwd=root,
                        check=False,
                    )
                    if (
                        committed_tree_result.returncode != 0
                        or committed_tree_result.stdout.strip() != candidate_tree
                    ):
                        commit_result = committed_tree_result
                    else:
                        update_result = self._run(
                            [
                                "update-ref",
                                "-m",
                                "PCB Project Manager: save reviewed revision",
                                "refs/heads/{}".format(initial.branch),
                                commit_hash,
                                locked_head,
                            ],
                            cwd=root,
                            check=False,
                        )
                self._install_candidate_index(candidate_index, index_path, index_lock)
                installed_index = True
                if (
                    commit_result.returncode != 0
                    or not commit_hash
                    or update_result is None
                    or update_result.returncode != 0
                ):
                    staged_status = self.status(root)
                    failure_result = update_result or commit_result
                    detail = failure_result.stderr.strip() or failure_result.stdout.strip()
                    raise CommitFailedError(
                        "Commit failed; the selected changes remain staged{}".format(
                            ": " + detail if detail else ""
                        ),
                        result=failure_result,
                        add=add_result,
                        status=staged_status,
                        details={
                            "branch": initial.branch,
                            "changes": [change.path for change in staged_status.changes],
                        },
                    )
        finally:
            if not installed_index:
                try:
                    index_lock.unlink()
                except FileNotFoundError:
                    pass

        committed = self.status(root)
        if committed.head is None:
            raise GitServiceError(
                "Commit completed without a readable commit ID",
                result=commit_result,
                details={"branch": initial.branch},
            )
        if committed.head != commit_hash:
            raise GitServiceError(
                "The local branch moved immediately after the reviewed commit was created",
                details={
                    "branch": initial.branch,
                    "expected_commit": commit_hash,
                    "current_commit": committed.head,
                },
            )
        if expected_remote_url is not None:
            # Validate immediately before the network write, then push via the
            # exact named remote whose effective fetch/push URLs were checked.
            self.verify_remote_matches(root, expected_remote_url, remote=remote)
        push_result, _ = self._push_feature_head(
            root, initial.branch, commit_hash, remote, push_lease
        )
        if push_result.returncode != 0:
            local_status = self.status(root)
            detail = push_result.stderr.strip() or push_result.stdout.strip()
            raise PushFailedError(
                "Changes were committed locally, but push failed{}".format(
                    ": " + detail if detail else ""
                ),
                result=push_result,
                commit=commit_result,
                commit_hash=committed.head,
                status=local_status,
                details={
                    "branch": initial.branch,
                    "commit": committed.head,
                    "remote": remote,
                },
            )
        self._set_feature_upstream(root, remote, initial.branch, commit_hash=commit_hash)

        return CommitPushResult(
            branch=initial.branch,
            commit_hash=committed.head,
            before_status=initial,
            add=add_result,
            commit=commit_result,
            push=push_result,
            status=self.status(root),
        )

    def abort_rebase(self, repository: PathLike) -> AbortRebaseResult:
        root = self._repository_root(repository)
        if not self._is_rebase_in_progress(root):
            return AbortRebaseResult(aborted=False, status=self.status(root), command=None)
        command = self._run(["rebase", "--abort"], cwd=root)
        return AbortRebaseResult(aborted=True, status=self.status(root), command=command)

    def _run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Optional[Path] = None,
        check: bool = True,
        extra_environment: Optional[Mapping[str, str]] = None,
    ) -> GitCommandResult:
        argv = (self.git_executable,) + tuple(str(argument) for argument in arguments)
        environment = os.environ.copy()
        environment.update(self._environment)
        environment.update(extra_environment or {})
        environment.setdefault("GIT_TERMINAL_PROMPT", "0")
        environment.setdefault("GIT_PAGER", "cat")
        environment.setdefault("LC_ALL", "C")
        try:
            completed = subprocess.run(
                list(argv),
                cwd=str(cwd) if cwd is not None else None,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise GitExecutableNotFoundError(
                "Git executable was not found", details={"executable": self.git_executable}
            ) from exc
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr = exc.stderr if isinstance(exc.stderr, str) else ""
            result = GitCommandResult(argv, cwd, -1, stdout, stderr)
            raise GitCommandTimeoutError(
                "Git command timed out",
                result=result,
                details={"timeout_seconds": self.timeout_seconds},
            ) from exc

        result = GitCommandResult(
            argv=argv,
            cwd=cwd,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
        if check and result.returncode != 0:
            self._raise_command("Git command failed", result)
        return result

    def _git_path(self, root: Path, name: str) -> Path:
        result = self._run(["rev-parse", "--git-path", name], cwd=root)
        path = Path(result.stdout.strip())
        if not path.is_absolute():
            path = root / path
        return path.resolve()

    @contextmanager
    def _candidate_index(self, root: Path) -> Iterator[Tuple[Path, str, GitCommandResult]]:
        """Stage into an isolated index and expose the exact candidate tree."""

        index_path = self._git_path(root, "index")
        descriptor, temporary_name = tempfile.mkstemp(prefix="pcb-review-index-", suffix=".tmp")
        os.close(descriptor)
        candidate = Path(temporary_name)
        candidate_lock = Path(str(candidate) + ".lock")
        try:
            if index_path.is_file():
                shutil.copy2(index_path, candidate)
            else:
                candidate.unlink()
            environment = {"GIT_INDEX_FILE": str(candidate)}
            add_result = self._run(
                ["add", "-A", "--", "."], cwd=root, extra_environment=environment
            )
            tree = self._run(["write-tree"], cwd=root, extra_environment=environment).stdout.strip()
            if not tree:
                raise GitServiceError("Could not create a stable review snapshot")
            yield candidate, tree, add_result
        finally:
            for path in (candidate_lock, candidate):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass

    @staticmethod
    def _install_candidate_index(candidate: Path, index_path: Path, index_lock: Path) -> None:
        shutil.copyfile(candidate, index_lock)
        if index_path.exists():
            try:
                shutil.copymode(index_path, index_lock)
            except OSError:
                pass
        os.replace(index_lock, index_path)

    def _set_feature_upstream(
        self,
        root: Path,
        remote: str,
        branch: str,
        *,
        commit_hash: Optional[str] = None,
    ) -> None:
        remote_ref = "refs/remotes/{}/{}".format(remote, branch)
        source = commit_hash or "refs/heads/{}".format(branch)
        self._run(["update-ref", remote_ref, source], cwd=root)
        self._run(
            ["branch", "--set-upstream-to", "{}/{}".format(remote, branch), branch],
            cwd=root,
        )

    def _repository_root(self, repository: PathLike) -> Path:
        candidate = Path(repository).expanduser().resolve()
        if not candidate.is_dir():
            raise RepositoryNotFoundError(
                "Repository directory does not exist", details={"path": str(candidate)}
            )
        probe = self._run(
            ["rev-parse", "--show-toplevel", "--is-inside-work-tree"],
            cwd=candidate,
            check=False,
        )
        lines = probe.stdout.splitlines()
        if probe.returncode != 0 or len(lines) < 2 or lines[-1].strip() != "true":
            raise RepositoryNotFoundError(
                "Directory is not a Git working tree",
                result=probe,
                details={"path": str(candidate)},
            )
        return Path(lines[0].strip()).resolve()

    def _require_clean(self, root: Path) -> RepositoryStatus:
        current = self.status(root)
        if current.rebase_in_progress:
            raise RebaseInProgressError(
                "Finish or abort the current rebase before starting another Git operation",
                details={"path": str(root), "conflicts": list(current.conflicts)},
            )
        if current.dirty:
            raise DirtyWorkingTreeError(
                "Commit or discard the current file changes before continuing",
                details={
                    "path": str(root),
                    "changes": [change.path for change in current.changes],
                },
            )
        return current

    def _is_rebase_in_progress(self, root: Path) -> bool:
        for name in ("rebase-merge", "rebase-apply"):
            result = self._run(["rev-parse", "--git-path", name], cwd=root)
            git_path = Path(result.stdout.strip())
            if not git_path.is_absolute():
                git_path = root / git_path
            if git_path.exists():
                return True
        return False

    def _in_progress_operations(self, root: Path) -> Tuple[str, ...]:
        operation_paths = {
            "merge": "MERGE_HEAD",
            "cherry-pick": "CHERRY_PICK_HEAD",
            "revert": "REVERT_HEAD",
            "sequenced Git operation": "sequencer",
        }
        return tuple(
            label
            for label, git_path in operation_paths.items()
            if self._git_path(root, git_path).exists()
        )

    def _ensure_no_unfinished_operation(self, root: Path, status: RepositoryStatus) -> None:
        operations = self._in_progress_operations(root)
        if not status.conflicts and not operations:
            return
        raise RepositoryOperationInProgressError(
            "Resolve or abort the unfinished Git operation before saving a design revision",
            details={
                "path": str(root),
                "operations": list(operations),
                "conflicts": list(status.conflicts),
            },
        )

    def _ref_exists(self, root: Path, ref: str) -> bool:
        result = self._run(["show-ref", "--verify", "--quiet", ref], cwd=root, check=False)
        if result.returncode not in {0, 1}:
            self._raise_command("Could not inspect Git references", result)
        return result.returncode == 0

    def _check_branch_format(self, root: Path, branch: str) -> None:
        result = self._run(["check-ref-format", "--branch", branch], cwd=root, check=False)
        if result.returncode != 0:
            raise InvalidFeatureBranchError(
                "Branch name is not valid for Git",
                result=result,
                details={"branch": branch},
            )

    def _ensure_remote(self, root: Path, remote: str) -> None:
        result = self._run(["remote", "get-url", remote], cwd=root, check=False)
        if result.returncode != 0:
            raise InvalidRemoteError(
                "Git remote does not exist",
                result=result,
                details={"remote": remote},
            )

    @staticmethod
    def _rebase_marker_key(branch: str, name: str) -> str:
        return "branch.{}.pcb-project-manager-{}".format(branch, name)

    def _local_config_value(self, root: Path, key: str) -> Optional[str]:
        result = self._run(["config", "--local", "--get", key], cwd=root, check=False)
        if result.returncode == 0:
            return result.stdout.strip() or None
        if result.returncode == 1:
            return None
        self._raise_command("Could not read local Git safety metadata", result)
        return None

    def _set_local_config_value(self, root: Path, key: str, value: str) -> None:
        self._run(["config", "--local", key, value], cwd=root)

    def _clear_feature_rebase_lease(self, root: Path, branch: str) -> None:
        for name in ("rebase-lease", "rebased-head"):
            self._run(
                [
                    "config",
                    "--local",
                    "--unset-all",
                    self._rebase_marker_key(branch, name),
                ],
                cwd=root,
                check=False,
            )

    def _resolve_commit(self, root: Path, ref: str) -> Optional[str]:
        result = self._run(
            ["rev-parse", "--verify", "{}^{{commit}}".format(ref)], cwd=root, check=False
        )
        if result.returncode == 0:
            return result.stdout.strip()
        if result.returncode in {1, 128}:
            return None
        self._raise_command("Could not inspect a Git reference", result)
        return None

    def _is_ancestor(self, root: Path, ancestor: str, descendant: str) -> bool:
        result = self._run(
            ["merge-base", "--is-ancestor", ancestor, descendant], cwd=root, check=False
        )
        if result.returncode in {0, 1}:
            return result.returncode == 0
        self._raise_command("Could not compare Feature history", result)
        return False

    def _prepare_feature_rebase_lease(
        self, root: Path, branch: str, initial_head: str, remote: str
    ) -> Optional[str]:
        remote_head = self._resolve_commit(root, "refs/remotes/{}/{}".format(remote, branch))
        expected = self._local_config_value(
            root, self._rebase_marker_key(branch, "rebase-lease")
        )
        rebased_head = self._local_config_value(
            root, self._rebase_marker_key(branch, "rebased-head")
        )
        if (expected is None) != (rebased_head is None):
            raise RemoteFeatureDivergedError(
                "Feature safety metadata is incomplete; refusing to rewrite remote history",
                details={"branch": branch, "remote": remote},
            )
        if expected is not None and rebased_head is not None:
            if remote_head != expected or not self._is_ancestor(
                root, rebased_head, initial_head
            ):
                raise RemoteFeatureDivergedError(
                    "The remote Feature or local rebased history changed",
                    details={
                        "branch": branch,
                        "expected_remote_head": expected,
                        "current_remote_head": remote_head,
                    },
                )
            return expected
        if remote_head is None:
            return None
        if not self._is_ancestor(root, remote_head, initial_head):
            raise RemoteFeatureDivergedError(
                "The remote Feature contains commits that are not in the local branch",
                details={
                    "branch": branch,
                    "remote_head": remote_head,
                    "local_head": initial_head,
                },
            )
        return remote_head

    def _record_feature_rebase_lease(
        self, root: Path, branch: str, expected_remote_head: Optional[str], rebased_head: str
    ) -> None:
        if expected_remote_head is None or self._is_ancestor(
            root, expected_remote_head, rebased_head
        ):
            self._clear_feature_rebase_lease(root, branch)
            return
        self._set_local_config_value(
            root,
            self._rebase_marker_key(branch, "rebase-lease"),
            expected_remote_head,
        )
        self._set_local_config_value(
            root,
            self._rebase_marker_key(branch, "rebased-head"),
            rebased_head,
        )

    def _feature_push_lease(
        self, root: Path, branch: str, current_head: str, remote: str
    ) -> Optional[str]:
        expected = self._local_config_value(
            root, self._rebase_marker_key(branch, "rebase-lease")
        )
        rebased_head = self._local_config_value(
            root, self._rebase_marker_key(branch, "rebased-head")
        )
        if expected is None and rebased_head is None:
            return None
        remote_head = self._resolve_commit(root, "refs/remotes/{}/{}".format(remote, branch))
        if (
            expected is None
            or rebased_head is None
            or remote_head != expected
            or not self._is_ancestor(root, rebased_head, current_head)
        ):
            raise RemoteFeatureDivergedError(
                "The Feature changed after Rebase; refusing to overwrite the remote branch",
                details={
                    "branch": branch,
                    "expected_remote_head": expected,
                    "current_remote_head": remote_head,
                    "rebased_head": rebased_head,
                    "current_head": current_head,
                },
            )
        return expected

    def _push_feature_head(
        self,
        root: Path,
        branch: str,
        commit_hash: str,
        remote: str,
        lease: Optional[str],
    ) -> Tuple[GitCommandResult, bool]:
        refspec = "{}:refs/heads/{}".format(commit_hash, branch)
        arguments = ["push"]
        if lease is not None:
            arguments.append(
                "--force-with-lease=refs/heads/{}:{}".format(branch, lease)
            )
        arguments.extend(["--", remote, refspec])
        result = self._run(arguments, cwd=root, check=False)
        if result.returncode == 0:
            self._clear_feature_rebase_lease(root, branch)
        return result, lease is not None

    def _current_upstream(self, root: Path) -> Tuple[Optional[str], Optional[str]]:
        full = self._run(
            ["rev-parse", "--symbolic-full-name", "@{upstream}"], cwd=root, check=False
        )
        if full.returncode != 0:
            return None, None
        short = self._run(
            ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"], cwd=root
        )
        return full.stdout.strip(), short.stdout.strip()

    @staticmethod
    def _validate_remote(remote: str) -> None:
        if not isinstance(remote, str) or not _REMOTE_RE.fullmatch(remote):
            raise InvalidRemoteError("Git remote name is invalid", details={"remote": remote})

    @staticmethod
    def _validate_argument(value: str, label: str) -> None:
        if (
            not isinstance(value, str)
            or not value
            or value.startswith("-")
            or any(ord(character) < 32 for character in value)
        ):
            raise GitServiceError(
                "{} is invalid".format(label.capitalize()), details={label: value}
            )

    @staticmethod
    def _parse_porcelain(output: str) -> Tuple[FileChange, ...]:
        records = output.split("\0")
        changes = []
        index = 0
        while index < len(records):
            record = records[index]
            index += 1
            if not record:
                continue
            if len(record) < 3:
                continue
            code = record[:2]
            path = record[3:] if record[2:3] == " " else record[2:]
            original_path = None
            if code[0] in {"R", "C"} and index < len(records):
                original_path = records[index] or None
                index += 1
            changes.append(
                FileChange(
                    path=path,
                    index_status=code[0],
                    worktree_status=code[1],
                    original_path=original_path,
                )
            )
        return tuple(changes)

    @staticmethod
    def _raise_command(message: str, result: GitCommandResult) -> None:
        detail = result.stderr.strip() or result.stdout.strip()
        if detail:
            message = "{}: {}".format(message, detail)
        raise GitCommandError(message, result=result)

    @staticmethod
    def _clone_url(remote_url: PathLike, *, allow_local: bool) -> str:
        raw = os.fspath(remote_url)
        if allow_local:
            if raw.startswith("file://"):
                parsed = urlsplit(raw)
                if parsed.hostname not in {None, "", "localhost"}:
                    raise InvalidGitHubSSHURLError("Only local file URLs are allowed in local mode")
                local_path = Path(unquote(parsed.path)).expanduser().resolve()
            else:
                local_path = Path(raw).expanduser().resolve()
            if not local_path.exists():
                raise RepositoryNotFoundError(
                    "Local clone source does not exist", details={"path": str(local_path)}
                )
            return str(local_path)
        return normalize_github_ssh_url(raw)


__all__ = [
    "AbortRebaseResult",
    "BranchAlreadyExistsError",
    "BranchInfo",
    "CloneResult",
    "CommitInfo",
    "CommitFailedError",
    "CommitPushResult",
    "DestinationNotEmptyError",
    "DetachedHeadError",
    "DirtyWorkingTreeError",
    "EmptyCommitMessageError",
    "FeatureBranchResult",
    "FileChange",
    "ForcePushRequiredError",
    "GitCommandError",
    "GitCommandResult",
    "GitCommandTimeoutError",
    "GitExecutableNotFoundError",
    "GitService",
    "GitServiceError",
    "InvalidFeatureBranchError",
    "InvalidGitHubSSHURLError",
    "InvalidCommitMessageError",
    "InvalidRemoteError",
    "RemoteMismatchError",
    "NoUpstreamError",
    "WorkingTreeChangedError",
    "NoChangesToCommitError",
    "NotFeatureBranchError",
    "PublishBranchResult",
    "PublishResult",
    "PushCurrentResult",
    "PushFailedError",
    "RebaseConflictError",
    "RebaseInProgressError",
    "RebaseRecoveryError",
    "RemoteFeatureDivergedError",
    "RepositoryOperationInProgressError",
    "RefNotFoundError",
    "RepositoryNotFoundError",
    "RepositoryStatus",
    "SwitchResult",
    "SyncResult",
    "TagInfo",
    "is_valid_github_ssh_url",
    "normalize_feature_branch_name",
    "normalize_github_ssh_url",
]
