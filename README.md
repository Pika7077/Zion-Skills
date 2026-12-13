# Zion 技能家族

支持小说创作与修订、影视改编、资产设计、导演分镜和独立验收。

五个技能可在 Codex 和 Google Antigravity 中使用，支持单独取用或[一键安装全部技能](#三一键安装或更新)。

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

把下面这句话发给 Codex 或 Antigravity，首次安装和后续更新都用同一条指令。

```text
请自动识别当前智能体，从 https://github.com/Pika7077/Zion-Skills 安装或更新全部技能至最新版本，并验证安装结果。
```

## 四、目录与文档

| 位置 | 内容与读取时机 |
|---|---|
| 五个 `zion-*/SKILL.md` | 技能入口；仅按当前任务加载相关参考档 |
| 各技能 `references/`、`scripts/`、`tests/` | 详细判据、工具和回归资料；目录随技能完整分发 |
| [Zion技能使用手册.md](Zion技能使用手册.md) | 调用示例、任务路由与交付说明 |
| [AGENTS.md](AGENTS.md) | 维护流程、并发规则与提交条件的唯一来源 |
| [CHANGELOG.md](CHANGELOG.md) | 当前版本、规模、验证状态与本轮变化 |
| [`install.py`](install.py) | 安装器支持 `codex`、`antigravity` 和使用独立目录的 `antigravity-cli`，默认目标为 `codex` |
| `.workbuddy/tools/` | 仓库内部工具目录，无需安装其同名软件。lint、并发守卫、安装镜像和模型清单。`python -B .workbuddy/tools/model_catalog.py` 检查三个技能的独立副本 |
| `.workbuddy/memory/MEMORY.md` | 长期事实与已知限制 |
| `.workbuddy/memory/style-single-source.md` | 内容归属地图 |
| `.workbuddy/memory/material-intake.md` | 外部材料的吸收规则 |
| [.workbuddy/archive/README.md](.workbuddy/archive/README.md) | 历史记录索引；仅回溯具体问题时读取 |

参考档编号用于路由，不是阅读顺序。维护步骤按 AGENTS 执行，不在本入口重复；版本规则在 CHANGELOG 维护，技能正文不写版本号。
