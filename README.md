# PCB 项目管家

PCB 项目管家是一个面向硬件工程师和其他开发人员的跨平台 Git 版本控制工具。它只负责项目下载、分支、更新、提交、上传和历史查看，不解析、渲染或上传 PCB 设计内容；用户无需记忆 Git 命令。

当前版本支持：

- 在“工作区与 SSH 设置”中选择简体中文或 English，语言偏好会保存在本机；
- 指定一个本地工作区（Workplace）；
- 在可编辑项目列表中添加或停用 GitHub 项目；
- 使用 GitHub SSH 地址下载（Clone）单个或全部已启用项目；
- 查看并切换本地/远程 Branch 和 Tag；
- 从当前版本创建 `feature/*` 功能分支；
- 一键 Fetch，并将当前 `feature/*` 分支 Rebase 到最新的 `origin/devel`；发生冲突时自动恢复到更新前；
- 使用单一的“Commit & Push”操作审阅、提交并上传当前 Feature；
- 在 History 中查看项目近期提交的说明、作者、时间和 Commit ID；
- 在界面底部查看操作记录与诊断信息。

> 重要：“Commit & Push”只处理当前 `feature/*` 分支。有磁盘文件改动时，应用会先列出全部改动供用户审阅，再建立 Commit 并上传；没有新改动时，同一个按钮会上传当前 Feature 已有的本地 Commit。应用没有单独的“仅推送”或“批量推送”入口，也不能替任何设计软件保存尚未写入磁盘的内容。

## 开始前的准备

已打包的应用包含 Python 和图形界面组件，但不包含 Git 或 OpenSSH。电脑上需要有：

- Git 2.23 或更新版本（需要 `git switch`）；
- OpenSSH 客户端，包含 `ssh` 和 `ssh-keygen`；
- 可以访问 GitHub 的网络。

Windows 用户可安装 [Git for Windows](https://git-scm.com/download/win)，并保留安装器默认的 OpenSSH 选择。macOS 可安装 [Git](https://git-scm.com/download/mac)；Ubuntu 可安装 `git` 和 `openssh-client` 软件包。

如果使用 GitHub 组织的 SAML SSO，将 SSH key 添加到账号后，可能还需要在 GitHub 上为该组织单独授权。

## 打开已打包应用

获得团队发布的对应操作系统压缩包后：

- Windows：解压完整 `PCBProjectManager` 文件夹，运行其中的 `PCBProjectManager.exe`；
- macOS：解压后打开 `PCBProjectManager.app`；
- Ubuntu：解压 `.tar.gz`，在文件管理器中运行 `PCBProjectManager/PCBProjectManager`。

请保留整个解压目录或 `.app`，不要只复制主可执行文件，否则图形界面所需的 Qt 平台资源会丢失。当前 CI 产物未使用受信任的发布证书签名；请仅运行来自团队可靠渠道的构建。

## 首次设置

第一次打开时，应用会自动打开“工作区与 SSH 设置”。

设置页第一行是“语言 / Language”。选择“简体中文”或“English”并保存后，重新启动应用即可让整个界面使用所选语言；已有旧版配置会继续使用中文，除非用户主动切换。

### 1. 选择工作区

工作区是所有 PCB 项目本地副本的上级文件夹。建议使用一个专用空文件夹，例如：

```text
Windows: D:\PCB-Workspace
macOS:   /Users/你的用户名/PCB-Workspace
Linux:   /home/你的用户名/PCB-Workspace
```

每个项目会在这个文件夹下拥有一个独立子文件夹。

### 2. 选择或生成 SSH key

如果已有 GitHub SSH key，可选择私钥文件。私钥旁必须有同名的 `.pub` 公钥文件，例如 `id_ed25519` 和 `id_ed25519.pub`。

如果没有：

1. 点击“生成新密钥”；
2. 选择保存位置，应用不会覆盖旧密钥；
3. 生成成功后公钥会复制到剪贴板；
4. 点击“打开 GitHub SSH 设置”，给 key 填写易识别的标题，并粘贴公钥；
5. 回到应用，点击“测试 GitHub 连接”。

当前版本自动生成的 Ed25519 私钥不设置口令，请勿共享私钥文件，也不要将它放入项目仓库。在 macOS/Linux 上，私钥权限必须是 `600`。如选择了有口令的现有私钥，请先用系统 `ssh-agent` 解锁；应用不会弹出私钥口令输入框。

首次连接 `github.com` 时，应用会接受新的主机密钥，以后如果密钥发生变化则 SSH 会拒绝连接。对首次连接有严格安全要求的团队，请按 [GitHub 公布的 SSH 指纹](https://docs.github.com/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints) 进行核对。

### 3. 填写版本作者

“版本作者姓名”和“版本作者邮箱”会写入由本工具新建的 Git Commit。新配置中这两项默认留空，应用不会从电脑的 Git 全局配置或系统账户读取姓名和邮箱。请使用团队可识别、且 GitHub 允许的姓名和邮箱。已保存的值会在下次打开设置时继续显示。

## 管理项目列表

点击“＋ 添加项目”，填写：

- **项目名称**：界面中显示的名字；
- **GitHub 地址**：推荐 `git@github.com:organization/repository.git`。粘贴标准 `https://github.com/...` 地址时，保存前会转成 SSH 地址；
- **本地文件夹**：只能是工作区下的单层文件夹名；
- **包含在批量操作和自动更新中**：取消勾选后，项目仍保留在列表中，但不参与“全部”操作。

更新基准无需填写：当前工作流固定使用 `devel`，所有 Feature 的一键更新目标都是 `origin/devel`。旧版配置中保存的 `main`、`master` 或其他基准分支会自动迁移为 `devel`。

“移出列表”只会移除配置，**不会删除本地项目文件**。

## 下载项目（Clone）

选中项目后点击“下载到本机”，或点击工具栏的“下载全部”。

- 仅允许 `github.com` 的 SSH 仓库地址；
- 目标文件夹必须不存在或为空；
- 每次更新、提交或上传前都会核对本地 `origin` 与项目配置，二者不一致时会停止，避免写入错误仓库；
- 配置的 SSH 私钥或配套 `.pub` 文件缺失时会停止，不会静默改用电脑上的其他密钥；
- 批量操作中某个项目失败时，其他项目仍会继续，最后统一显示结果；
- 如仓库使用 Git LFS，电脑上还需要安装并正确配置 Git LFS；
- 当前版本不会自动初始化 Git submodule。

## 切换 Branch 和 Tag

下载后，从“选择 Branch 或 Tag”列表中选择版本，再点击“切换版本”。

- 切换本地 Branch 会直接切换工作区；
- 首次切换远程 Branch 时，应用会建立对应的本地跟踪分支；
- Tag 会以“只读版本”方式打开，此时 HEAD 处于 Detached 状态；
- 存在未提交改动时，切换会被安全阻止。

需要在某个 Tag 上开始工作时，先切换到 Tag，再创建 Feature Branch。

## 创建 Feature Branch

1. 先切换到希望作为起点的 Branch 或 Tag；
2. 确保没有未提交改动；
3. 点击“开始新工作（Feature Branch）”；
4. 输入简短的英文工作名，例如 `usb-c-power`。

应用会自动添加 `feature/` 前缀，得到 `feature/usb-c-power`。新分支从**当前已切换的版本**建立，不会自动切换或更新基准分支。

## 一键更新（Fetch + Rebase）

“一键更新”会对每个项目依次执行：

1. 从 `origin` Fetch 最新引用，并清理已不存在的远程跟踪引用；
2. 确认当前处于 `feature/*` 分支，并且工作区没有尚未提交的文件改动；
3. 将当前 Feature 上的本地 Commit 依次重放到最新的 `origin/devel` 上。

无论 Feature 是否已经上传、是否已经关联远程分支，Rebase 的目标始终是 `origin/devel`，不会改为跟随 `origin/feature/...`。更新只适用于 `feature/*`；Tag/Detached 状态、其他 Branch、未提交文件或已有未完成的 Git 操作都会被安全阻止。

如果 Rebase 遇到文件冲突，应用会自动中止本次 Rebase，并把当前 Feature 恢复到更新开始前的分支和 Commit。用户不需要点击“中止冲突更新”，应用也不会自动选择某一侧内容来掩盖冲突。请查看操作记录，并请熟悉该设计的同事处理 `devel` 与 Feature 之间的冲突后再更新。

可在设置中开启定时自动更新。它执行的也是完整 Fetch + Rebase，**不只是检查更新**。建议先在设计工具中保存并关闭对应工程，避免工程打开时磁盘文件被替换。有本地改动的项目会安全跳过。

> Rebase 会改变 Feature Commit 的 ID。尚未上传的 Feature 可以直接 Push；已经上传过的 Feature 可能需要更新远端历史。此时应用会显示明确警告，只有用户确认后才会执行针对当前 Feature 和预期远端 Commit 的精确 `force-with-lease`。如果远端在 Fetch 后被其他人更新，保护条件会失败，上传会自动拒绝，不会覆盖他人的新 Commit。

## Commit & Push 当前 Feature

这个操作只能在当前 `feature/*` 分支上使用：

1. 在所使用的设计工具中保存全部文件；
2. 点击“Commit & Push”；
3. 应用会列出所有新增、修改、删除和重命名的文件，并标记常见密钥/凭证名称以及超过 50 MB 的大文件；
4. 认真审阅列表，填写不超过 200 字的单行版本说明；
5. 勾选确认后再次点击“Commit & Push”。

确认后，应用会先重新检查分支、Commit 基点，以及全部文件内容和模式所形成的 Git tree。只有它们与刚才审阅的不可变快照完全一致，才会使用设置中的作者姓名/邮箱和用户填写的版本说明建立 Commit；网络写入前会再次核验 `origin` 的 Fetch/Push 目标，并通过同一个已核验的远程名称上传精确 Commit SHA，随后把本地分支关联回 `origin`。如审阅期间任何文件又发生变化，操作会在 Commit 前停止并要求重新审阅。

为保证 Commit 精确等于用户审阅的 Git tree，这个操作使用 Git 的底层 `commit-tree` 建立单父提交，不执行仓库中的本地 commit hooks；GitHub 的分支保护、服务端检查和普通 Push 拒绝规则仍会生效。若项目必须依赖本地 hook 生成文件或完成检查，请使用团队原有提交流程。存在未解决冲突，或有未完成的 Merge、Cherry-pick、Revert/Rebase 时，工具会在 Add/Commit 前停止。

当前版本不支持只勾选部分文件。如果列表中有不应提交的临时文件、密钥或输出物，请取消，先在外部删除/移走或为仓库正确配置 `.gitignore`。在审阅和提交期间，请暂停其他工具继续写入项目；只要工作区与审阅快照不同，本次提交就会安全停止。

如当前 Feature 没有新的磁盘文件改动，“Commit & Push”不会建立空 Commit，而是直接尝试上传当前分支已有的本地 Commit。这也用于重试前一次因网络、SSH 或权限问题失败的上传；不会影响其他本地 Feature Branch。

如 Commit 阶段失败，已 Add 的文件会保留在 staged 状态；如 Push 阶段失败，新 Commit 会安全保留在本地，不会回滚。修复问题后，再次点击同一个“Commit & Push”即可重试。

通常上传使用普通 Push。如果当前 Feature 曾经上传过，之后又 Rebase 到新的 `origin/devel`，普通 Push 会因为历史已改变而无法完成。应用只有在确认以下条件后才会提供受保护的上传：

- 上传目标仍是项目配置所对应的 `origin`；
- 目标是当前明确选中的 `feature/*`，而不是其他本地分支；
- 用户已看到远端历史将被更新的警告并明确确认；
- `force-with-lease` 中的远端 Commit 与本次 Fetch 后记录的精确 Commit ID 一致。

满足这些条件后，应用才会对当前 Feature 执行精确 `force-with-lease`。若另一位开发者在此期间更新了远端，Git 会拒绝上传，用户需要重新 Fetch、检查并 Rebase。应用不会使用无条件 `--force`。

## Commit History

选中已经下载的项目后，在版本控制工作台下方即可直接查看 History，包括近期 Commit 的说明、作者、提交时间和 Commit ID。它可以帮助用户确认当前 Feature 的起点、最近更新以及 Commit & Push 是否成功。

History 是只读信息，不会切换版本、恢复文件或修改提交。切换 Branch/Tag、完成一键更新或 Commit & Push 后，History 会随项目状态刷新；需要进一步查看某个历史版本时，仍应使用 Branch/Tag 选择功能。

## 故障恢复

### 提示“有未提交改动”

应用会阻止切换版本和 Rebase。如当前位于 `feature/*`，可使用“Commit & Push”审阅、Commit 并上传；否则请使用团队既有的 Git 流程，或让熟悉 Git 的同事确认如何处理。应用不会自动丢弃、隐藏或暂存文件。

### Rebase 冲突

一键更新遇到冲突时会停止，并自动中止该次 Rebase。当前 Feature 会恢复到更新前的分支和 Commit，界面不会提供单独的“中止冲突更新”按钮。请查看“操作记录与诊断”中的冲突文件，再由熟悉项目内容的同事协调 `devel` 与 Feature 的修改；应用不会自动选择一侧内容，也不会静默丢弃文件改动。

### Tag 状态无法更新

Tag 是只读历史快照。请切换到 Branch，或从该 Tag 创建 Feature Branch 后再操作。

### 上传被拒绝

先在“操作记录与诊断”中查看详细错误。常见原因包括：

- 未向 GitHub 账号添加所选公钥；
- 组织要求 SAML SSO 但 key 尚未授权；
- 公司网络阻断 GitHub SSH 的 22 端口；
- 没有该仓库的写权限；
- 远程分支已经被其他人更新，导致普通 Push 或精确 `force-with-lease` 的保护检查拒绝上传；
- GitHub 分支保护规则不允许更新该 Feature。

如“Commit & Push”在 Push 阶段失败，界面可能已不再显示未提交改动，这是因为 Commit 已安全保留在本地。修复 SSH、权限或网络问题后，再次点击“Commit & Push”即可重试当前 Feature。应用不会自动切换到 SSH 443 端口。

如果警告说明上传需要更新已经发布的 Feature 历史，请先确认自己仍在正确的 Feature、已经审阅 Rebase 结果，并确认没有需要保留的他人远端提交。取消警告不会丢失本地 Commit；确认后应用也只会使用带精确预期 Commit ID 的 `force-with-lease`。如果远端发生变化，上传会被拒绝，请重新一键更新并检查 History，不要改用无条件 Force Push。

### 无法下载到已有文件夹

为避免覆盖用户数据，Clone 目标不为空时会停止。请在项目设置中换一个本地文件夹名，或由人工确认旧文件夹的用途。

### 无法找到 Git 或 SSH

重新安装 Git/OpenSSH，然后完全退出并重新打开应用，让它读取新的系统 PATH。在 Windows 上安装 Git for Windows 时，请保留“Use bundled OpenSSH”。

## 配置与日志位置

项目列表、工作区、SSH 私钥路径、版本作者姓名/邮箱、界面语言与自动更新设置保存在用户配置目录的 `settings.json` 中：

- Windows：`%APPDATA%\PCBProjectManager\settings.json`
- macOS：`~/Library/Application Support/PCBProjectManager/settings.json`
- Linux：`$XDG_CONFIG_HOME/pcb-project-manager/settings.json`，未设置 `XDG_CONFIG_HOME` 时为 `~/.config/pcb-project-manager/settings.json`

日志位于同一目录下的 `logs/application.log`。配置中只保存私钥**路径**，不复制私钥内容。

## 当前不包含的功能

为避免误解，当前版本不提供：

- 部分文件勾选提交、Commit Amend/签名或历史编辑（History 仅提供只读预览）；
- Git 冲突可视化合并；
- 无条件 Force Push、删除分支、`reset --hard` 或 `git clean`；更新已发布 Feature 时仅允许用户确认后的精确 `force-with-lease`；
- GitHub Pull Request 创建或 GitHub 组织仓库自动发现；
- 原理图、PCB、BOM 或 3D 内容预览，以及任何设计文件外部上传；
- 应用自身的在线升级。界面中的“自动更新”仅指 Git 项目 Fetch + Rebase。

## 从源码运行

面向开发人员：

使用 Conda：

```bash
conda create -n pcb-project-manager python=3.11
conda activate pcb-project-manager
python -m pip install -e ".[dev]"
python -m pytest
python -m pcb_project_manager
```

或使用 Python 自带的虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell 使用：.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest
python -m pcb_project_manager
```

`python -m pcb_project_manager` 的意思是运行 Python 包中的 [`src/pcb_project_manager/__main__.py`](src/pcb_project_manager/__main__.py)，因此项目根目录下不需要名为 `pcb_project_manager.py` 的单独文件。应用支持 Python 3.9 及以上版本。已经打包好的桌面应用自带 Python 运行时，普通用户不需要安装 Conda 或项目依赖。

## 构建桌面应用

PyInstaller 不支持在一个操作系统上交叉生成另一个操作系统的可执行文件，因此 Windows、macOS 和 Linux 需要分别构建。

```bash
python -m pip install -e ".[dev]"
python scripts/build.py --clean
```

输出位于 `dist/`：

- Windows/Linux：`dist/PCBProjectManager/`
- macOS：`dist/PCBProjectManager.app`

采用文件夹模式是为了稳定携带 Qt 平台插件、运行资源和动态库。应用不携带浏览器引擎；分发时请保留整个目录/应用包，不要只复制主可执行文件。

发布包会同时包含 `LICENSE`、`THIRD_PARTY_NOTICES.md`、`DISTRIBUTION_CHECKLIST.md`、`BUILD_MANIFEST.json` 和 `LICENSES/`。其中说明 Python、PySide6/Qt 与 PyInstaller 的许可、源码位置和替换动态库要求；每个产物实际使用的操作系统、架构、Python 与固定依赖版本记录在自己的 Build Manifest 中。构建脚本会拒绝意外收集的已知未使用或受限 Qt 模块，但该 denylist **不是**完整的许可合规证明。分发时不要删除这些文件；详情见[第三方许可说明](THIRD_PARTY_NOTICES.md)。

GitHub Actions 工作流会在 Windows、macOS 和 Ubuntu 上分别执行测试、构建并上传压缩包。当前 CI 产物未使用受信任的发布证书签名，macOS 产物也未 notarize，适合内部测试。正式对外分发前必须完成[外部分发检查清单](DISTRIBUTION_CHECKLIST.md)，包括逐平台第三方组件清单、对应源码交付与签名。
