# Zion 技能家族

支持小说创作与修订、影视改编、资产设计、导演分镜和独立验收。

五个技能可以一起安装使用，也可以各自单独取用。安装后可在 Codex 与 Google Antigravity 中调用。

## 一、五个技能

| 技能 | 阶段 | 解决什么问题 | 主要交付 |
|---|---|---|---|
| [`zion-novel`](zion-novel/SKILL.md) | 小说 | 如何构思、续写和修订小说 | 大纲、分章、正文、剧情修改方案 |
| [`zion-script`](zion-script/SKILL.md) | 剧本 | 故事发生什么 | 故事结构、场次式剧本、对白、人物动机与结局 |
| [`zion-assets`](zion-assets/SKILL.md) | 资产 | 画面中有什么、长什么样、如何稳定复用 | 人物／场景／道具资产卡、稳定 ID、版本、参考图需求、图像提示词与登记 |
| [`zion-storyboard`](zion-storyboard/SKILL.md) | 分镜 | 故事如何被拍出来 | 粗分镜、导演分镜、调度、镜头时间线、画幅适配、视频提示词 |
| [`zion-qa`](zion-qa/SKILL.md) | 校验 | 内容是否正确、连续、可生成、可使用 | 分级问题、证据、修改建议、通过项与复验结论 |

快速判断：

- 写小说、改剧情、按样章续写 → `zion-novel`
- 写剧本、改剧本对白、补戏 → `zion-script`
- 做人物、场景、道具、服装变体或图像提示词 → `zion-assets`
- 拆镜、设计运镜灯光转场、制作视频提示词 → `zion-storyboard`
- 检查小说、剧本、资产、分镜、提示词或生成结果 → `zion-qa`

## 二、推荐流程

**小说**　用 `zion-novel` 构思和写作，需要独立审读时用 `zion-qa`。先按阅读顺序盲读，再查设定与跨章证据。采纳意见后回到小说技能修订，最后复验受影响的段落。只写小说时可以停在这里。

**影视**　改编或原创剧本后，按制作需要安排资产和分镜。

```text
zion-script          锁定故事事实、人物动机、场次、对白与结局
      ↓
zion-storyboard      粗分镜：判断实际需要哪些人物角度、场景方向、道具状态
      ↓
zion-assets          建立并锁定资产，登记真实文件、版本与可用状态
      ↓
zion-storyboard      正式分镜：挂载真实资产，完成镜头时间线与视频提示词
      ↓
zion-qa              投喂前检查与生成后验收
```

简单项目可以跳过粗分镜回路；只做文字剧本时不必进入资产或分镜阶段。

### 多模型分镜

可直接指定模型与入口。纯导演稿不需要目标模型。已有项目沿用原选择，换模型时重新核对时长、素材和引用。

| 视频任务 | 使用说明 |
|---|---|
| 普通生成、时长和默认选择 | [模型目录与单次预算](zion-storyboard/references/10-engine-constraints.md) |
| Wan3 / HappyWan | [通道、首尾帧、分类型参考和编辑](zion-storyboard/references/wan-adapter.md) |
| MAGI-2 | [分镜时间线和入口限制](zion-storyboard/references/magi-adapter.md) |
| MiniMax H3 | [三字段和六字段](zion-storyboard/references/16-minimax-h3-adapter.md) |

图像选择见[图像引擎](zion-assets/references/18-image-engines.md)。`--list` 只列常用视频模型，`--model` 可用原项目 ID 查询具体版本及别名。技能交付提示词和结构化制作数据，不代替上传、生成请求或成品验收。

```bash
python -B zion-storyboard/scripts/video_models.py --list
python -B zion-storyboard/scripts/video_models.py --model Wan3 --entry comfy-router
python -B zion-storyboard/scripts/export_output.py input.json --validate --audit --format markdown --output output.md
```

## 三、一键安装或更新

### 已有源码时安装到 Antigravity

在解压后的项目根目录运行以下命令。Windows 可将 `python3` 换成 `py -3`。

```bash
python3 -B install.py --target antigravity
```

安装器使用 [Google 官方工具列出的用户级目录](https://github.com/google-gemini/gemini-api-cli/blob/3dcbb6e542c222dad1e6f5b6e43cb390561d0cca/internal/cli/custom/install_skill.go#L42-L47) `~/.gemini/config/skills/`。只给一个项目使用时，可将五个 `zion-*` 技能目录直接复制到该项目的 `.agents/skills/`。两种方式任选一种，避免同名技能重复出现。

### 直接发给 Agent

把下面整段复制到目标电脑的 Antigravity 或 Codex 对话框。首次安装和以后更新使用同一段指令。

```text
请直接帮我安装或更新最新版 Zion Skills。请执行安装并验证结果。
来源：https://github.com/Pika7077/Zion-Skills 的 main 分支。
安装全部五个技能：zion-novel、zion-script、zion-assets、zion-storyboard、zion-qa。

1. 识别当前宿主（Antigravity 或 Codex）和它实际使用的用户级技能安装入口。先检查已安装版本。
2. 从上面的仓库获取最新源码。优先下载 https://codeload.github.com/Pika7077/Zion-Skills/zip/main 并在临时目录解压；直连受限时，用可用的 GitHub 工具读取同一提交的五个完整技能目录。若通过 GitHub 工具获取文件，同时取根目录 install.py 和 .workbuddy/tools 下的 install_skills.py、sync_skills.py，保持原目录结构。
3. 在仓库根目录运行 python3 -B install.py --target antigravity。若当前宿主是 Codex，改用 --target codex。Windows 可使用 py -3。只更新当前宿主，保留其他应用中的副本。
4. 逐一核对五个技能的 SKILL.md 和随附文件是否与源目录一致。告诉我实际安装位置、哪些已安装或更新、哪些原本已是最新版。若受网络或权限限制，说明具体卡在哪一步，以及我需要做什么。
```

<details>
<summary>终端备用方式</summary>

同一段命令安装或更新五个 Zion 技能。终端方式需要 Python 3.8+ 和 GitHub 下载访问权限，无需预先克隆仓库或安装 Git。

### Windows PowerShell

把整段粘贴到 PowerShell 执行。示例安装到 Antigravity。用于 Codex 时把 `$target` 的值改为 `codex`。

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $target = 'antigravity'
    $temp = Join-Path ([IO.Path]::GetTempPath()) ('zion-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $temp | Out-Null
    try {
        $archive = Join-Path $temp 'zion.zip'
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 90 -Uri 'https://codeload.github.com/Pika7077/Zion-Skills/zip/main' -OutFile $archive
        Expand-Archive -LiteralPath $archive -DestinationPath $temp
        $installer = Join-Path $temp 'Zion-Skills-main/install.py'
        foreach ($candidate in @('py', 'python', 'python3')) {
            if (-not (Get-Command $candidate -ErrorAction SilentlyContinue)) { continue }
            $pythonArgs = @()
            if ($candidate -eq 'py') { $pythonArgs = @('-3') }
            & $candidate @pythonArgs -c 'import sys; sys.exit(sys.version_info < (3, 8))'
            if ($LASTEXITCODE -ne 0) { continue }
            & $candidate @pythonArgs -B $installer --target $target
            if ($LASTEXITCODE -ne 0) { throw "Zion installer exited with code $LASTEXITCODE." }
            return
        }
        throw 'Python 3.8 or later is required.'
    } finally {
        Remove-Item -LiteralPath $temp -Recurse -Force
    }
}
```

### macOS / Linux

把整段粘贴到终端执行。用于 Codex 时，把 `--target antigravity` 改为 `--target codex`。

```bash
(
  set -eu
  temp="$(mktemp -d)"
  trap 'rm -rf -- "$temp"' EXIT
  curl -fsSL --connect-timeout 15 --max-time 90 --retry 2 --retry-max-time 120 -o "$temp/zion.zip" https://codeload.github.com/Pika7077/Zion-Skills/zip/main
  python3 -m zipfile -e "$temp/zion.zip" "$temp"
  python3 -B "$temp/Zion-Skills-main/install.py" --target antigravity
)
```

</details>

### 安装位置与验证

- Codex 写入 `~/.agents/skills/`。如果五个 Zion 目录曾安装在 `~/.codex/skills/` 或自定义 `$CODEX_HOME/skills/`，安装器会备份并迁移这些旧副本，避免同名技能重复出现。
- Antigravity 桌面版与 IDE 使用 `~/.gemini/config/skills/`，Windows 对应 `%USERPROFILE%\.gemini\config\skills`。部分 CLI 版本使用[专用目录](https://github.com/google/agents-cli/blob/0a7dacd87a6785c8b842f3edf3110af2bccf256c/src/google/agents/cli/setup/_antigravity.py#L15-L31) `~/.gemini/antigravity-cli/skills/`，仅在确认客户端使用该目录时改用 `--target antigravity-cli`。
- 更新前自动把被替换的旧副本备份到对应 `skills/` 旁的 `zion-backups/`。重复运行可复核文件是否一致。旧宿主副本保留在原处。
- 例如检查 `~/.gemini/config/skills/zion-script/SKILL.md`。在 Antigravity 中开启新会话，输入“使用 zion-script 将这段文字改编成一场戏”。在 Codex 中可搜索 `$zion-script`。
- 这些命令针对运行终端的那台电脑。ChatGPT 网页的个人技能库有独立安装入口。
- 已经下载并解压 [GitHub 源码包](https://github.com/Pika7077/Zion-Skills/archive/refs/heads/main.zip) 时，可以在仓库根目录运行 `python -B install.py --target codex`（macOS / Linux 用 `python3`）。需要只安装其中一个技能时，可以手动复制对应的完整技能目录。

### 维护者同步与验证

在开发工作区修改源文件后，按 [AGENTS.md](AGENTS.md) 校验并同步已有的安装副本：

```bash
python -B .workbuddy/tools/sync_skills.py --target antigravity --dry --require-all
python -B .workbuddy/tools/sync_skills.py --target antigravity
```

维护同步仅处理目标目录中已存在的技能。省略目标时检查或同步 Codex 和 Antigravity 的标准目录，独立 CLI 目录需要显式选择。完整安装时加 `--dry --require-all` 检查五个入口，缺装会返回非零状态。宿主专用 `_user_meta.json` 不随源码分发。源入口或本地引用无效时会停止。同步后再次运行 `--dry`，应显示 `added=0 updated=0 removed=0`，并确认没有目标目录被跳过。首次安装、跨电脑安装和日常更新可将上面的一键指令发给 Agent。

## 四、目录与文档

| 位置 | 内容与读取时机 |
|---|---|
| 五个 `zion-*/SKILL.md` | 技能入口；仅按当前任务加载相关参考档 |
| 各技能 `references/`、`scripts/`、`tests/` | 详细判据、工具和回归资料；目录随技能完整分发 |
| [Zion技能使用手册.md](Zion技能使用手册.md) | 调用示例、任务路由与交付说明 |
| [AGENTS.md](AGENTS.md) | 维护流程、并发规则与提交条件的唯一来源 |
| [CHANGELOG.md](CHANGELOG.md) | 当前版本、规模、验证状态与本轮变化 |
| `install.py` | 安装或更新当前电脑上的五个技能。未指定目标时沿用 Codex |
| `.workbuddy/tools/` | 仓库内部工具目录，无需安装其同名软件。lint、并发守卫、安装镜像和模型清单。`python -B .workbuddy/tools/model_catalog.py` 检查三个技能的独立副本 |
| `.workbuddy/memory/MEMORY.md` | 长期事实与已知限制 |
| `.workbuddy/memory/style-single-source.md` | 内容归属地图 |
| `.workbuddy/memory/material-intake.md` | 外部材料的吸收规则 |
| [.workbuddy/archive/README.md](.workbuddy/archive/README.md) | 历史记录索引；仅回溯具体问题时读取 |

参考档编号用于路由，不是阅读顺序。维护步骤按 AGENTS 执行，不在本入口重复；版本规则在 CHANGELOG 维护，技能正文不写版本号。
