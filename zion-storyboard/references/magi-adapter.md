# MAGI-2 提示词与入口选择

核验日期 2026-12-13。按 [SandAI 提示词指南](https://github.com/SandAI-org/magi-skills/blob/b47bb56045b5883916eadb902b3f74066e563b4c/skills/magi2-prompt-guide-skill/SKILL.md#L10-L30)组织文字。本技能只交付提示词、参数记录与待核验项，不上传媒体、不调用生成服务。

## 先区分入口

| `meta.target_model` | 适用范围 |
|---|---|
| `MAGI-2` | 正式版。先继承用户指定入口与时长预算。入口不明时可写自然语言草案，保留时长、素材组合与绑定待核验项。官方示例中的时长只用于示范。 |
| `MAGI-2 Preview` | [官方开源推理版](https://github.com/SandAI-org/MAGI-2-preview/blob/f68a0f9bbccbea56e0177a9bd912abc3b18ffe61/README.md#L22-L29)固定 10 秒，文生视频或单张起始图加提示词，音画联合生成。需要其他时长时先说明剪辑或换入口的代价。 |
| `sandai/magi-2` 或 `MAGI-2` 配 `meta.model_entry=sandbase` | 采用 [SandBase 的 /v1/run 规格](https://github.com/sandbaseai/sandbase-docs/blob/d14b12145d0881f2a68197eb9448bd327b6b8f17/api-reference/magi-2.md#L55-L106)。整秒 4–30 秒，1080p，画幅 21:9、16:9、4:3、1:1、3:4、9:16，默认生成音频。提示词至多 15,000 字符。 |

## 模式与绑定

按 [输出契约](output-schema.md) 记录 `meta.generation_mode`。每项 `meta.media[]` 用 `type` 区分用途，`target_reference` 填实际入口已绑定的标识。没有真实绑定时单列上传顺序建议，不编造附件编号。

- `text` 只写文字。明确主体、环境、初态、变化与结果。
- `frames` 用 `first_frame` 指定起点。支持尾帧时可加 `last_frame`，写清如何从初态到达末态。Preview 仅用首帧。
- `reference` 分别标明 `reference_image`、`reference_video`、`reference_audio` 控制的身份、动作、声音及允许变化的部分。音视频填写实际 `duration_seconds`。SandBase 将首尾帧与参考组分开，参考图最多 10 张，参考视频与音频各最多 5 段，每段 2–30 秒，视频合计与音频合计各不超过 30 秒。
- `edit` 写源片、修改范围和保留项。`extend` 从源片实际末态续接动作和声音。仅在实际入口确认支持时按对应方式交接，不能将参考视频自动当成待编辑源片。

## 提示词写法

默认按用户语言写进阶稿，保留对白、歌词和画内文字的原文。每镜确定主要动作与观察任务，交代起始位置、相机路径、动作结果和声音时点。基础稿按事件组织，按需加入摄影指令。局部修改不强加新镜头或新时序。

逐镜 `generation_prompt` 只填正文。由导出器按 `time_range` 将起止时码单独成行，画面从零连续覆盖到组尾，声音可以跨切点。真实切镜在下一段开头交代新构图与承接状态。按[官方中文示例](https://github.com/SandAI-org/magi-skills/blob/b47bb56045b5883916eadb902b3f74066e563b4c/skills/magi2-prompt-guide-skill/references/examples.zh-CN.md#L13-L32)取舍段落，另核对入口实际参数。

下例为 10 秒纯文本生成稿的时间线。

```text
0—4秒
清晨的车站，侧面中景固定。穿灰衣的旅客把纸票推入检票机，滚轮轻响，纸票被卷入，手停在入口外。

4—10秒
切至出纸口近景。纸票从另一端滑出，提示音响起，旅客捏住露出的票角抽走纸票。出纸口空下来，脚步声渐远。
```
