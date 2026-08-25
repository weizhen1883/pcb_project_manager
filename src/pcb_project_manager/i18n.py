from __future__ import annotations

from typing import Dict, Tuple

DEFAULT_LANGUAGE = "zh_CN"
SUPPORTED_LANGUAGES: Tuple[str, ...] = ("zh_CN", "en")
LANGUAGE_LABELS: Dict[str, str] = {
    "zh_CN": "简体中文",
    "en": "English",
}

_current_language = DEFAULT_LANGUAGE


def normalize_language(language: object) -> str:
    value = str(language or "").strip().replace("-", "_").casefold()
    aliases = {
        "zh": "zh_CN",
        "zh_cn": "zh_CN",
        "zh_hans": "zh_CN",
        "en": "en",
        "en_us": "en",
        "en_gb": "en",
    }
    return aliases.get(value, DEFAULT_LANGUAGE)


def set_language(language: object) -> str:
    global _current_language
    _current_language = normalize_language(language)
    return _current_language


def current_language() -> str:
    return _current_language


def language_options() -> Tuple[Tuple[str, str], ...]:
    return tuple((code, LANGUAGE_LABELS[code]) for code in SUPPORTED_LANGUAGES)


_ENGLISH: Dict[str, str] = {
    "PCB 项目管家": "PCB Project Manager",
    "配置文件需要修复": "The settings file needs repair",
    "{error}\n\n应用将使用空配置启动；保存设置后会写入新配置。": (
        "{error}\n\nThe app will start with empty settings. Saving settings will write a new file."
    ),
    "工作区与 SSH 设置": "Workspace and SSH Settings",
    "选择…": "Browse…",
    "生成新密钥": "Generate New Key",
    "请输入用于 Commit 的作者姓名": "Enter the author name to use for commits",
    "请输入用于 Commit 的作者邮箱": "Enter the author email to use for commits",
    "应用运行时自动更新已启用项目": "Automatically update enabled projects while the app is running",
    " 分钟": " minutes",
    "选择或生成密钥后，请把公钥添加到 GitHub。": (
        "After selecting or generating a key, add the public key to GitHub."
    ),
    "复制公钥": "Copy Public Key",
    "打开 GitHub SSH 设置": "Open GitHub SSH Settings",
    "测试 GitHub 连接": "Test GitHub Connection",
    "语言 / Language": "Language / 语言",
    "语言更改将在重新启动应用后生效。": "Language changes take effect after restarting the app.",
    "语言设置已保存": "Language Setting Saved",
    "重新启动应用后，界面将切换为所选语言。": (
        "Restart the app to switch the interface to the selected language."
    ),
    "工作区（Workplace）*": "Workspace *",
    "SSH 私钥 *": "SSH private key *",
    "版本作者姓名 *": "Version author name *",
    "版本作者邮箱 *": "Version author email *",
    "自动更新": "Automatic updates",
    "更新间隔": "Update interval",
    "保存设置": "Save Settings",
    "取消": "Cancel",
    "选择 PCB 项目工作区": "Select PCB Project Workspace",
    "选择 SSH 私钥": "Select SSH Private Key",
    "保存新的 SSH 私钥": "Save New SSH Private Key",
    "无法复制公钥": "Could Not Copy Public Key",
    "公钥已复制。请粘贴到 GitHub 的 SSH key 页面。": (
        "Public key copied. Paste it into GitHub's SSH key page."
    ),
    "正在连接 GitHub…": "Connecting to GitHub…",
    "请选择工作区": "Select a workspace",
    "无法创建工作区：{error}": "Could not create the workspace: {error}",
    "请选择或生成 SSH 私钥": "Select or generate an SSH private key",
    "请填写版本作者姓名": "Enter the version author name",
    "请填写有效的版本作者邮箱": "Enter a valid version author email address",
    "设置尚未完成": "Settings Are Incomplete",
    "编辑项目": "Edit Project",
    "添加 GitHub 项目": "Add GitHub Project",
    "例如：主控板": "Example: Main Controller Board",
    "工作区中的文件夹名称": "Folder name inside the workspace",
    "包含在批量操作和自动更新中": "Include in batch operations and automatic updates",
    "项目已下载。为防止上传到错误仓库，此项已锁定。": (
        "This project is already downloaded. This field is locked to prevent uploading to the wrong repository."
    ),
    "支持粘贴 GitHub HTTPS 地址；保存时会转换为 SSH 地址。所有 Feature 更新都会统一 Rebase 到最新的 origin/devel。": (
        "You may paste a GitHub HTTPS URL; it will be converted to SSH when saved. Every Feature update is rebased onto the latest origin/devel."
    ),
    "项目名称 *": "Project name *",
    "GitHub 地址 *": "GitHub URL *",
    "本地文件夹 *": "Local folder *",
    "保存": "Save",
    "请检查项目设置": "Check Project Settings",
    "本工具只能提交已经写入磁盘的内容。请先在编辑软件中保存全部文件，最好关闭对应工程，再检查下面的列表。": (
        "This tool can only commit content already written to disk. Save all files in your editing software, preferably close the project, and then review the list below."
    ),
    "状态": "Status",
    "文件": "File",
    "提醒": "Warning",
    "简要说明本次更改，例如：更新 USB-C 电源与 PCB 布线": (
        "Briefly describe this change, for example: Update USB-C power and PCB routing"
    ),
    "发现 {count} 个可能敏感或体积较大的文件，请在继续前认真检查。": (
        "Found {count} potentially sensitive or large file(s). Review them carefully before continuing."
    ),
    "未发现常见密钥文件；仍请确认列表内容。": (
        "No common key files were detected; still verify everything in the list."
    ),
    "版本说明 *": "Version description *",
    "新增": "Added",
    "删除": "Deleted",
    "重命名": "Renamed",
    "修改": "Modified",
    "更改": "Changed",
    "可能包含密钥或凭证": "May contain a key or credential",
    "文件名可能涉及敏感信息": "The filename may contain sensitive information",
    "大文件（{size:.1f} MB）": "Large file ({size:.1f} MB)",
    "需要版本说明": "Version Description Required",
    "请用一句话说明本次更改。": "Describe this change in one sentence.",
    "版本说明无效": "Invalid Version Description",
    "版本说明应为不超过 200 字的一行文字。": (
        "The version description must be a single line of no more than 200 characters."
    ),
    "请先检查文件": "Review the Files First",
    "确认文件列表后，请勾选检查确认框。": (
        "After reviewing the file list, select the confirmation checkbox."
    ),
    "项目名称不能为空": "Project name is required",
    "GitHub SSH 地址不能为空": "GitHub SSH URL is required",
    "本地文件夹只能包含字母、数字、点、横线和下划线": (
        "The local folder may contain only letters, numbers, periods, hyphens, and underscores"
    ),
    "本地文件夹名称无效": "The local folder name is invalid",
    "本地文件夹不能使用 Windows 保留名称": (
        "The local folder cannot use a Windows reserved name"
    ),
    "基准分支名称无效": "The base branch name is invalid",
    "项目文件夹必须直接位于工作区中": (
        "The project folder must be directly inside the workspace"
    ),
    "配置文件根节点必须是对象": "The settings file root must be an object",
    "{name}：{errors}": "{name}: {errors}",
    "项目配置无效：{errors}": "Invalid project settings: {errors}",
    "无法读取配置文件 {path}: {error}": "Could not read settings file {path}: {error}",
    "主要操作": "Main Actions",
    "＋ 添加项目": "+ Add Project",
    "移出列表": "Remove from List",
    "下载全部": "Clone All",
    "一键更新全部": "Update All",
    "项目": "Project",
    "当前版本": "Current Version",
    "同步": "Sync",
    "本地文件夹": "Local Folder",
    "刷新项目状态": "Refresh Project Status",
    "选择一个项目": "Select a project",
    "从左侧列表选择项目后即可操作。": "Select a project from the list to begin.",
    "常用操作": "Common Actions",
    "下载到本机（Clone）": "Clone to This Computer",
    "打开项目文件夹": "Open Project Folder",
    "选择 Branch 或 Tag": "Select a Branch or Tag",
    "切换版本": "Switch Version",
    "开始新工作（Feature Branch）": "Start New Work (Feature Branch)",
    "操作记录与诊断": "Operation Log and Diagnostics",
    "就绪": "Ready",
    "尚未设置工作区": "Workspace not configured",
    "工作区：{workspace}": "Workspace: {workspace}",
    "无法保存配置": "Could Not Save Settings",
    "尚未配置 SSH 密钥，请打开“工作区与 SSH 设置”": (
        "No SSH key is configured. Open Workspace and SSH Settings."
    ),
    "SSH 身份不可用：{message}。为安全起见不会回退到其他密钥": (
        "SSH identity unavailable: {message}. For safety, the app will not fall back to another key."
    ),
    "请先设置工作区": "Configure a Workspace First",
    "请选择工作区并完成 SSH 设置。": "Select a workspace and complete SSH setup.",
    "工作区不可用": "Workspace Unavailable",
    "项目路径无效": "Invalid Project Path",
    "此项目不参与批量操作和自动更新": (
        "This project is excluded from batch operations and automatic updates"
    ),
    "还没有项目": "No projects yet",
    "点击工具栏中的“添加项目”，粘贴 GitHub 仓库地址。": (
        "Click Add Project in the toolbar and paste a GitHub repository URL."
    ),
    "未下载": "Not Cloned",
    "等待刷新": "Waiting",
    "更新冲突": "Update Conflict",
    "有本地改动": "Local Changes",
    "正常": "Normal",
    "只读版本": "Read-only Version",
    "未关联远程": "No Upstream",
    "已是最新": "Up to Date",
    "请选择项目": "Select a Project",
    "请先从列表中选择要编辑的项目。": "Select the project you want to edit from the list.",
    "已下载项目不能更换仓库": "Repository Cannot Be Changed After Cloning",
    "为避免把文件上传到错误仓库，已下载项目不能修改 GitHub 地址或本地文件夹。": (
        "To prevent uploading files to the wrong repository, the GitHub URL and local folder cannot be changed after cloning."
    ),
    "本地文件夹重复": "Duplicate Local Folder",
    "每个项目必须使用不同的本地文件夹。": "Each project must use a different local folder.",
    "项目重复": "Duplicate Project",
    "该 GitHub 项目已经在列表中。": "This GitHub project is already in the list.",
    "从列表移出项目": "Remove Project from List",
    "要把“{project}”从项目列表移出吗？\n\n本地项目文件不会被删除。": (
        "Remove “{project}” from the project list?\n\nLocal project files will not be deleted."
    ),
    "操作失败": "Operation Failed",
    "配置中的仓库": "configured repository",
    "本地 origin": "local origin",
    "为防止上传到错误仓库，操作已停止。\n\n配置：{expected}\n本地：{actual}": (
        "The operation stopped to prevent uploading to the wrong repository.\n\nConfigured: {expected}\nLocal: {actual}"
    ),
    "文件列表在审阅后发生了变化。没有提交任何文件，请重新点击并检查最新列表。": (
        "The file list changed after review. No files were committed; click again and review the latest list."
    ),
    "电脑上没有找到 Git。请安装 Git 后完全退出并重新打开应用。": (
        "Git was not found on this computer. Install Git, completely quit the app, and reopen it."
    ),
    "本地文件夹不是可用的 Git 项目。请确认项目已完整下载。": (
        "The local folder is not a usable Git repository. Confirm that the project was fully cloned."
    ),
    "目标文件夹不是空文件夹。为避免覆盖文件，下载已停止；请改用新的本地文件夹名。": (
        "The destination folder is not empty. Cloning stopped to avoid overwriting files; use a new local folder name."
    ),
    "当前打开的是只读 Tag。请先切换到 Branch，或从当前版本开始新 Feature。": (
        "The current version is a read-only Tag. Switch to a Branch or start a new Feature from this version."
    ),
    "项目有未完成的合并、拣选或文件冲突。为防止提交冲突标记，操作已停止；请让熟悉 Git 的同事先完成或中止该操作。": (
        "The project has an unfinished merge, cherry-pick, or file conflict. The operation stopped to avoid committing conflict markers; ask a teammate familiar with Git to finish or abort it."
    ),
    "所选 Branch 或 Tag 已不存在。请刷新项目状态后重新选择。": (
        "The selected Branch or Tag no longer exists. Refresh project status and select again."
    ),
    "同名 Feature Branch 已经存在，请换一个工作名称。": (
        "A Feature Branch with that name already exists. Use a different work name."
    ),
    "Feature 名称不能被 Git 使用，请仅使用简短的字母、数字、横线或下划线。": (
        "Git cannot use that Feature name. Use a short name containing letters, numbers, hyphens, or underscores."
    ),
    "当前不是 feature/* 分支。请先点击“开始新工作”。": (
        "The current branch is not feature/*. Click Start New Work first."
    ),
    "当前没有可建立 Git 版本的文件改动。": "There are no file changes to commit.",
    "本地项目缺少 origin 远程仓库。为避免误传，操作已停止。": (
        "The local project has no origin remote. The operation stopped to prevent uploading to the wrong place."
    ),
    "Git 操作超时。请检查网络后重试。": "The Git operation timed out. Check the network and try again.",
    "Git 操作未完成。请查看底部“操作记录与诊断”，或请熟悉 Git 的同事协助。": (
        "The Git operation did not complete. Check Operation Log and Diagnostics at the bottom, or ask a teammate familiar with Git for help."
    ),
    "请输入 GitHub SSH 地址，例如 git@github.com:owner/repository.git": (
        "Enter a GitHub SSH URL such as git@github.com:owner/repository.git"
    ),
    "未知错误": "Unknown error",
    "刷新状态失败": "Status Refresh Failed",
    "正在刷新项目状态…": "Refreshing project status…",
    "Tag · {name}（只读）": "Tag · {name} (read-only)",
    "正在读取 {project} 的版本…": "Reading versions for {project}…",
    "无需下载": "Nothing to Clone",
    "所有已启用项目都已经下载到工作区。": (
        "All enabled projects have already been cloned to the workspace."
    ),
    "正在下载项目…": "Cloning projects…",
    "没有可更新项目": "No Projects to Update",
    "请先下载项目。": "Clone a project first.",
    "正在 Fetch 并 Rebase…": "Fetching and rebasing…",
    "请先设置版本作者": "Set the Version Author First",
    "保存 Git 版本需要作者姓名和邮箱，请在设置中填写。": (
        "Creating a Git version requires an author name and email address. Enter them in Settings."
    ),
    "请先开始 Feature 工作": "Start Feature Work First",
    "上传失败，本地 Commit 已保留": "Upload Failed; Local Commit Preserved",
    "Commit 失败，暂存状态已保留": "Commit Failed; Staging State Preserved",
    "文件已保留在 Git 暂存区，没有丢失。请查看诊断信息后重试。\n\n{error}": (
        "Files remain in the Git staging area and were not lost. Review the diagnostics and try again.\n\n{error}"
    ),
    "正在检查 {project} 的文件更改…": "Checking file changes in {project}…",
    "{name}：{message}": "{name}: {message}",
    "成功：{count} 个项目": "Succeeded: {count} project(s)",
    "失败或安全跳过：\n": "Failed or safely skipped:\n",
    "批量操作已完成": "Batch Operation Complete",
    "操作完成": "Operation Complete",
    "自动更新需要处理": "Automatic Update Needs Attention",
    "以下项目需要人工处理：\n\n{projects}": (
        "The following projects need manual attention:\n\n{projects}"
    ),
    "Tag {name}（只读版本）": "Tag {name} (read-only)",
    "确定切换到 {label} 吗？": "Switch to {label}?",
    "已切换 {project}": "Switched {project}",
    "正在切换 {project}…": "Switching {project}…",
    "开始新工作": "Start New Work",
    "输入简短的工作名称（会自动添加 feature/）：\n例如：usb-c-power": (
        "Enter a short work name (feature/ will be added automatically):\nExample: usb-c-power"
    ),
    "已创建 {project} 功能分支": "Created Feature Branch for {project}",
    "正在创建 feature/{name}…": "Creating feature/{name}…",
    "操作仍在进行": "Operation Still Running",
    "Git 操作仍在进行。立即退出可能使操作中断，是否仍要退出？": (
        "A Git operation is still running. Quitting now may interrupt it. Quit anyway?"
    ),
    "找不到公钥文件：{path}": "Public key file not found: {path}",
    "找不到所选 SSH 私钥": "The selected SSH private key was not found",
    "找不到对应的 .pub 公钥文件": "The matching .pub public key file was not found",
    "私钥权限过宽，请将权限改为 600": (
        "The private key permissions are too broad; change them to 600"
    ),
    "SSH 密钥可用": "SSH key is ready",
    "系统中未找到 ssh-keygen": "ssh-keygen was not found on this system",
    "该位置已经存在密钥，为避免覆盖请换一个名称": (
        "A key already exists at this location. Choose another name to avoid overwriting it"
    ),
    "SSH 密钥生成失败": "SSH key generation failed",
    "已生成新的 SSH 密钥": "New SSH key generated",
    "系统中未找到 ssh": "ssh was not found on this system",
    "连接 GitHub 超时，请检查网络": "Connection to GitHub timed out. Check the network",
    "GitHub SSH 连接成功": "GitHub SSH connection succeeded",
    "GitHub SSH 连接失败，请确认公钥已添加到 GitHub": (
        "GitHub SSH connection failed. Confirm that the public key was added to GitHub"
    ),
    "GitHub SSH 身份验证失败。请在“工作区与 SSH 设置”重新测试连接，并确认所选公钥已添加到有权访问此仓库的 GitHub 账号。": (
        "GitHub SSH authentication failed. Test the connection again in Workspace and SSH "
        "Settings, and confirm that the selected public key belongs to a GitHub account "
        "with access to this repository."
    ),
    "GitHub 找不到该仓库，或当前账号没有访问权限。请检查项目 GitHub 地址、测试连接显示的账号，以及组织仓库的 SSO 授权。": (
        "GitHub could not find this repository, or the current account does not have access. "
        "Check the project's GitHub URL, the account shown by the connection test, and SSO "
        "authorization for organization repositories."
    ),
    "Commit": "Commit",
    "Commit & Push": "Commit & Push",
    "Commit && Push": "Commit && Push",
    "Commit & Push 完成": "Commit & Push Complete",
    "Commit & Push 已完成：{project}": "Commit & Push complete: {project}",
    "Commit 失败": "Commit Failed",
    "History": "History",
    "确认 Commit & Push": "Confirm Commit & Push",
    "以下是“{project}”中将通过 Commit & Push 提交并上传的全部磁盘更改。请确认没有私钥、密码或不应分享的临时文件。": (
        "These are all disk changes in “{project}” that Commit & Push will commit and upload. "
        "Confirm that the list contains no private keys, passwords, or temporary files that "
        "should not be shared."
    ),
    "我已检查上述文件，同意提交全部更改并上传当前 Feature": (
        "I reviewed the files above and agree to commit all changes and upload the current Feature"
    ),
    "提交全部已审阅的改动，并上传当前 Feature；没有改动时会重试上传现有 Commit。": (
        "Commit every reviewed change and upload the current Feature. If there are no changes, "
        "retry uploading the existing Commit."
    ),
    "更新到最新 devel（Fetch + Rebase）": "Update onto Latest devel (Fetch + Rebase)",
    "安全规则：切换版本和 Rebase 遇到未提交改动时会停止；Commit & Push 会先列出磁盘上的全部改动供审阅。Rebase 冲突会自动恢复；如上传需要 Force Push，会先说明风险并等待确认。工具不会丢弃未提交改动。": (
        "Safety rules: switching versions and Rebase stop when uncommitted changes exist. "
        "Commit & Push lists every disk change for review first. Rebase conflicts are restored "
        "automatically. If an upload needs Force Push, the app explains the risk and waits for "
        "confirmation. The app never discards uncommitted changes."
    ),
    "自动更新会将 Feature Fetch 后 Rebase 到最新 origin/devel。存在未提交改动的项目会安全跳过，冲突会自动恢复；自动更新不会上传或 Force Push。Rebase 会更新受版本控制的工程文件，请先保存文件并关闭可能持续写入该项目的软件。": (
        "Automatic updates Fetch each Feature and Rebase it onto the latest origin/devel. "
        "Projects with uncommitted changes are safely skipped, and conflicts are restored "
        "automatically. Automatic update never uploads or Force Pushes. Rebase updates "
        "version-controlled files, so save your work and close software that may keep writing "
        "to the project first."
    ),
    "时间": "Time",
    "作者": "Author",
    "说明": "Message",
    "分支 / Tag": "Branch / Tag",
    "刷新 History": "Refresh History",
    "选择一个已下载项目以查看 History。": (
        "Select a cloned project to view its History."
    ),
    "项目尚未下载，暂无 History。": "The project is not cloned, so History is unavailable.",
    "正在读取 {project} 的最近提交…": "Loading recent commits for {project}…",
    "无法读取 History：{error}": "Could not load History: {error}",
    "当前项目还没有 Git 提交。": "This project has no Git commits yet.",
    "最近 {count} 条提交（最新在前）": (
        "Latest {count} commits (newest first)"
    ),
    "读取 History 失败": "Could Not Load History",
    "正在读取 {project} 的 History…": "Loading History for {project}…",
    "项目有尚未提交的磁盘改动。请先使用 Commit & Push，或请同事协助处理。": (
        "The project has uncommitted disk changes. Use Commit & Push first, or ask a teammate "
        "for help."
    ),
    "找不到 origin/devel。请确认 GitHub 上存在 devel 分支并重试。": (
        "origin/devel was not found. Confirm that the devel branch exists on GitHub and retry."
    ),
    "更新遇到文件冲突，操作已停止，项目已自动安全恢复到更新前的状态。请让熟悉 Git 的同事处理冲突后再试。": (
        "The update found file conflicts and stopped. The project was safely restored to its "
        "pre-update state. Ask a Git-experienced teammate to resolve the conflict before retrying."
    ),
    "更新遇到冲突，且自动恢复未能完整完成。请不要继续操作该项目，并让熟悉 Git 的同事协助检查。": (
        "The update found a conflict and automatic recovery did not finish completely. Stop "
        "working in this project and ask a Git-experienced teammate to inspect it."
    ),
    "项目中存在旧的未完成 Rebase。为避免损坏文件，操作已停止；请让熟悉 Git 的同事协助恢复。": (
        "The project contains an older unfinished Rebase. The operation stopped to protect the "
        "files; ask a Git-experienced teammate to recover it."
    ),
    "远端 Feature 在上次 Fetch 后发生了变化。为避免覆盖同事的新提交，上传已拒绝；请先与团队确认并重新更新。": (
        "The remote Feature changed after the last Fetch. Upload was refused to protect a "
        "teammate's new commits; coordinate with the team and update again."
    ),
    "这个 Feature 的 Commit 历史已被 Rebase 改写，需要确认 Force Push 后才能上传。": (
        "This Feature's Commit history was rewritten by Rebase. Confirm Force Push before uploading."
    ),
    "需要 Force Push 确认": "Force Push Confirmation Required",
    "“{branch}”已经 Rebase 到最新 devel，Commit 历史因此发生了变化。\n\n继续上传需要使用带租约的 Force Push 更新远端 Feature。如果远端在 Fetch 后被其他人修改，上传会自动拒绝，不会覆盖对方的新提交。\n\n确认继续吗？": (
        "“{branch}” was rebased onto the latest devel, so its Commit history changed.\n\n"
        "Continuing requires a leased Force Push to update the remote Feature. If someone changed "
        "the remote after Fetch, the upload will be refused automatically and their new commits "
        "will not be overwritten.\n\nContinue?"
    ),
    "只有 feature/* 分支可以 Commit & Push。请先点击“开始新工作”。": (
        "Only a feature/* branch can use Commit & Push. Select Start New Work first."
    ),
    "正在 Commit & Push {project}…": "Running Commit & Push for {project}…",
    "“{project}”的当前 Feature 已提交并上传。": (
        "The current Feature for “{project}” was committed and uploaded."
    ),
    "“{project}”的当前 Feature 已上传。": (
        "The current Feature for “{project}” was uploaded."
    ),
    "用户取消了 Force Push": "Force Push canceled by user",
    "本地 Commit 已保留，但上传失败": "Local Commit Preserved, but Upload Failed",
    "本地 Commit {commit} 已安全保留。\n修复网络、SSH 或权限后，再次点击 Commit & Push 即可重试上传。\n\n{error}": (
        "Local Commit {commit} was preserved safely.\nAfter fixing the network, SSH, or "
        "permissions, click Commit & Push again to retry the upload.\n\n{error}"
    ),
    "是": "Yes",
    "否": "No",
    "确定": "OK",
}


def tr(source: str, **values: object) -> str:
    template = _ENGLISH.get(source, source) if _current_language == "en" else source
    return template.format(**values) if values else template
