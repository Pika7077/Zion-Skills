# Wan 3.0 与 HappyWan 视频提示词

核验日期为 2026-12-13。依据公开产品说明和各入口文档整理，仅供分镜与提示词交接。未调用生成服务。两者使用独立模型 ID，切换时重新核对预算、素材顺序与绑定。

## 选模型和入口

在 `meta.target_model` 写当前模型 ID。产品说明给出单次能力，入口可另有限制。

| 模型与依据 | 模型 ID | 普通单次上限 | 多模态参考上限 |
|---|---|---|---|
| [Wan 3.0](https://github.com/AlibabaCloud-Official/Wan3.0/blob/main/README.md#L11-L18) | `wan3.0-video`、`wan3.0-video-prime` | 30 秒 | 20 份 |
| [HappyWan](https://github.com/AlibabaCloud-Official/HappyWan/blob/main/README.md#L3-L15) | `happywan`、`happywan-prime` | 45 秒 | 70 份 |

已知入口时填 `meta.model_entry`。入口不明时先交内容草案，列出待核对的字段、时长和素材映射，不宣称可直接投喂。

- `comfy-router` 参照下表和 [Router 素材字段](https://github.com/Comfy-Org/docs/blob/6df826c85c5d6926ad3b9a107179690e119d37f5/development/comfy-router/models/wan/happywan-prime/code.mdx#L72-L94)。素材按 `input.media` 排列，分辨率另选 480P、720P 或 1080P。
- `vercel` 按 [Alibaba SDK 适配](https://github.com/vercel/ai/blob/2c6308e770ace7cbce9d83e953e123571b5119ba/content/providers/01-ai-sdk-providers/32-alibaba.mdx#L707-L741) 区分 `frameImages` 与 `inputReferences`。HappyWan 编辑和延长用 `referenceTaskType`，投喂前核对所用 SDK 版本与地区模型 ID。
- `aideepsign` 只按 [阿里云 CreateVideoTask](https://github.com/aliyun/alibabacloud-sdk/blob/715e09b9a17a3864d1b1c80c352d39425af12706/aideepsign-20260511/async/main.dara#L344-L360) 处理 Wan 3.0。核对 `Model`、`Prompt`、`Media[].Type/Url`、`Duration`、`Ratio` 和 `Resolution`。固定输出 2–30 秒。

### Comfy Router 时长与参考

| 模型 | 固定输出（整数秒） | 参考图 / 视频 / 音频 | 参考时长 | 有视频输入时 |
|---|---|---|---|---|
| [Wan 3.0](https://github.com/Comfy-Org/docs/blob/6df826c85c5d6926ad3b9a107179690e119d37f5/development/comfy-router/models/wan/wan3-0-video/code.mdx#L367-L380) | 2–30 | 10 / 5 / 5 | 视频合计 ≤15 秒，音频另计 ≤15 秒 | 输入视频与输出合计 ≤30 秒 |
| [HappyWan](https://github.com/Comfy-Org/docs/blob/6df826c85c5d6926ad3b9a107179690e119d37f5/development/comfy-router/models/wan/happywan-prime/code.mdx#L180-L222) | 2–45 | 50 / 10 / 10 | 每段 2–45 秒，视频、音频各合计 ≤45 秒 | 输入视频与输出合计 ≤90 秒 |

例如 Wan 3.0 已挂 8 秒参考视频，本组最多再生成 22 秒。把 22 秒或项目指定的更短预算写入 `meta.generation_limit_seconds`。超出时按事件落点拆组。入口的自动时长参数 `-1` 不填入分镜预算或镜头时长。

## 按任务交接

在 `meta.generation_mode` 区分以下任务。素材逐项写入 `meta.media[]`，用 `type` 标明用途，`target_reference` 对应实际绑定的入口标识。音视频用 `duration_seconds` 记录实测秒数，缺时长时列为待核验。已登记资产仍按[输出契约](output-schema.md)保留资产 ID、版本及上传状态。

| 模式 | 素材与写法 |
|---|---|
| `text` | 不挂素材。写清主体起点、可见过程、声音与末态。 |
| `frames` | `first_frame`、`last_frame` 各至多一项，至少有其一。写清两端间动作如何发生。与参考素材分开。 |
| `reference` | 按用途挂 `reference_image`、`reference_video`、`reference_audio`。Comfy Router 的 Wan 3.0 另可用 `file` 或 `link`，二选一，最多一项。 |
| `edit` | 指定 `reference_video`，写明要变的时段、对象和应保留的动作与构图。HappyWan 在 Router 用 `reference_task_type=edit`、`ratio=adaptive`、`duration=-1`。 |
| `extend` | 指定 `reference_video`，从实际接缝延续运动和声场。HappyWan 在 Router 用 `reference_task_type=extend` 与 `ratio=adaptive`，只返回新增片段，组长按新增部分计算。 |

Wan 3.0 的编辑与延长按实际入口另核对。不要沿用 HappyWan 的专用字段。Router 与 Vercel 按各类素材的输入顺序分别编号为 `Image 1`、`Video 1`、`Audio 1`，与 [ComfyUI 节点](https://github.com/Comfy-Org/docs/blob/6df826c85c5d6926ad3b9a107179690e119d37f5/tutorials/partner-nodes/wan/happywan.mdx#L126-L133) 的 `@Image1` 等写法分开。

## 单镜示例

假设 HappyWan 的 Router 参考模式已将修表师照片绑定到 `Image 1`、钟表声绑定到 `Audio 1`。以下仅为 `shots[].generation_prompt` 正文。镜号与时段由导出器加入。

> 侧面中近景，镜头固定。窗光照亮 Image 1 中修表师的指尖。修表师把怀表贴近右耳，Audio 1 的滴答声逐渐清晰。滴答声停住，修表师将怀表移到眼前，目光落在静止的秒针上。
