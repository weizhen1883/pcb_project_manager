from pcb_project_manager.i18n import set_language
from pcb_project_manager.models import AppSettings
from pcb_project_manager.services.ssh_service import SshResult, SshService
from pcb_project_manager.ui import settings_dialog as settings_dialog_module
from pcb_project_manager.ui.commit_dialog import CommitDialog
from pcb_project_manager.ui.project_dialog import ProjectDialog
from pcb_project_manager.ui.settings_dialog import SettingsDialog


def test_new_settings_do_not_import_personal_git_identity(
    qtbot, tmp_path, monkeypatch
) -> None:
    global_config = tmp_path / "global-git-config"
    global_config.write_text(
        "[user]\n\tname = Personal Name\n\temail = personal@example.com\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))

    dialog = SettingsDialog(AppSettings())
    qtbot.addWidget(dialog)

    assert dialog.workspace_edit.text() == ""
    assert dialog.key_edit.text() == ""
    assert dialog.git_name_edit.text() == ""
    assert dialog.git_email_edit.text() == ""
    assert dialog.git_name_edit.placeholderText() == "请输入用于 Commit 的作者姓名"
    assert dialog.git_email_edit.placeholderText() == "请输入用于 Commit 的作者邮箱"


def test_other_new_text_inputs_are_empty(qtbot, tmp_path) -> None:
    project_dialog = ProjectDialog()
    qtbot.addWidget(project_dialog)
    assert project_dialog.name_edit.text() == ""
    assert project_dialog.url_edit.text() == ""
    assert project_dialog.folder_edit.text() == ""

    commit_dialog = CommitDialog("Board", tmp_path, [])
    qtbot.addWidget(commit_dialog)
    assert commit_dialog.message_edit.text() == ""


def test_generated_ssh_key_comment_does_not_include_system_identity(
    qtbot, tmp_path, monkeypatch
) -> None:
    dialog = SettingsDialog(AppSettings())
    qtbot.addWidget(dialog)
    captured = {}
    key_path = tmp_path / "generated-key"

    monkeypatch.setattr(
        settings_dialog_module.QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (str(key_path), ""),
    )

    def fake_generate(private_key, comment):
        captured.update(private_key=private_key, comment=comment)
        return SshResult(False, "test complete")

    monkeypatch.setattr(SshService, "generate_key", fake_generate)

    dialog._generate_key()

    assert captured == {
        "private_key": key_path,
        "comment": "pcb-project-manager-generated-key",
    }


def test_settings_dialog_keeps_explicitly_saved_identity(qtbot) -> None:
    settings = AppSettings(
        git_user_name="Saved Team Member",
        git_user_email="saved@example.invalid",
    )

    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)

    assert dialog.git_name_edit.text() == "Saved Team Member"
    assert dialog.git_email_edit.text() == "saved@example.invalid"


def test_identity_placeholders_are_generic_in_english(qtbot) -> None:
    set_language("en")
    dialog = SettingsDialog(AppSettings())
    qtbot.addWidget(dialog)

    assert dialog.git_name_edit.placeholderText() == "Enter the author name to use for commits"
    assert dialog.git_email_edit.placeholderText() == "Enter the author email to use for commits"
