# 图像引擎：选择与适配

2026-12-13 复查了 [OpenAI SDK 标识](https://github.com/openai/openai-python/blob/36545fd1769e316cf140b31551c54b6e4629743c/src/openai/types/image_model.py#L7-L26)与 [Wan 3.0 产品说明](https://github.com/AlibabaCloud-Official/Wan3.0/blob/4ff8ec7c43049d975f724feab26bdcbafb16d888/README.md)。以下是提示词适配依据；真正提交前仍须核对当前工具或入口是否开放相应能力。

## 选择与记录

<!-- model-catalog -->

**图像默认 GPT Image 2.5**。只用于未指定模型的任务。

| 图像模型 | 可选 ID | 核对重点 |
|---|---|---|
| [GPT Image 2.5](https://github.com/openai/openai-python/blob/36545fd1769e316cf140b31551c54b6e4629743c/src/openai/types/image_model.py#L11-L14) | `gpt-image-2.5-sunburst` / `gpt-image-2.5-flare` | Image2.5 指该系列。变体按实际入口记录，核对编辑、尺寸和透明输出。 |
| GPT Image 2.6 | `gpt-image-2.6-sunburst` / `gpt-image-2.6-flare` | SDK 已列出标识，先试基准图再决定是否迁移。 |
| Wan 3.0 图像 | 按入口 | 文生图或编辑单独核验，不能填视频 ID。 |
| [Midjourney](https://www.midjourney.com/updates/version-9/) | 按入口 | 指定该模型且项目和用户都未定版本时选 V9。分别确认生图和编辑版本，核对参考参数与放大步骤。 |

<!-- /model-catalog -->

按用户明确指定、项目已确认配置、表中默认值的顺序选择，在 `meta.image_engine` 记录名称和版本。已有项目的模型、变体和入口继续沿用，除非用户明确要求更换。只有指定 Midjourney 的任务才使用 MJ。

图像与视频模型分别确认；视频规格由 `zion-storyboard` 的模型适配档管理。对未列入常用表的旧模型，保留原名、完整 ID 和入口，按原配置复核。缺少现行规格时先交内容草案，标明待核项。

## GPT Image 2.5

用户写 Image2.5、Image 2.5 或 GPT Image 2.5 时，统一在 `meta.image_engine` 记为 `GPT Image 2.5`。根据用户或项目已选的 Sunburst、Flare 或日期快照填写 `meta.image_profile.model_id`。只有系列名时先交付提示词，具体 ID 留空待核。不要将系列名拼成未经确认的 API 标识。

先写用途、主体、构图和光色，再写参考图各自控制的特征。做编辑时标出允许变动的区域和需要保留的部位。画内文字用引号照录，并指定位置与层级。

> 道具参考图，浅灰无缝背景。一只深蓝色棉布文件夹平放，正上方俯拍，完整露出四角和左侧装订线。沿用参考图的布纹、磨损和扣件，只将右上角白色标签改为“档案 07”。标签外保留原图。

## GPT Image 2.5、2.6 与 Wan 3.0 的入口核对

核对实际入口是否开放参考图、透明背景、编辑蒙版和所需尺寸。只验证了名称时交付内容草案，旧版 API 参数需要逐项复核。

- 同一基准人物先验证正脸、侧脸、服装细节与局部改动，再决定是否迁移整批。对照原图逐字查中文，检查未指定区域有无变化。新旧版本各自保留，旧工程不自动升级。
- Wan 3.0 图像任务分开记录文生图或编辑。连续多图逐张写变量和共同外观锚点，按实际图像入口确认数量。生成视频所用的秒数、首尾帧和视频参考配额不能套给生图。
- 将引擎标识、入口、经核验参数与证据日期记入 `meta.image_profile`。风格骨架只保留可见结果。更换通道后按新入口重新绑定附件。

## Midjourney

截至 2026-12-13，[官方帮助中心公告存档](https://github.com/OpenTermsArchive/genai-contrib-snapshots/blob/00eb8b894514a0c063cbc61cae4909afe044ceca/Midjourney/Terms%20of%20Service.html#L1421-L1428)确认 **V9** 已在网页和 Discord 上线并成为 Midjourney 的默认图像模型。参见[发布公告](https://x.com/midjourney/status/2130759354194518145)和[版本兼容表](https://docs.midjourney.com/hc/en-us/articles/32199405667853-Version)。用户选择了旧版时保留指定版本。

### V9 生图与编辑

- 先写主体、位置和相互关系，再写材质、光线及必要文字。复杂画面可分句描述。网页实时预览可用来筛构图，成品仍要逐字核对文字。
- 多人物、复杂空间关系和长文字可按需启用 Thinking。若实际入口接受命令参数，可用 `--v 9` 选版本、`--thinking` 开启推理，见[参数示例](https://github.com/remorses/egaki/blob/cf9c84b3f2cc164b7c6beca7154d0f54e9dc7d7b/midjourney/AGENTS.md#L63-L92)。普通场景无需默认追加。织物或边饰只需沿一个方向重复时可选单轴平铺。
- 生图与编辑分别记录版本。修改、扩图和重新构图时核对实际 Edit Model 及其参考图限制，保留原图和修改区域。检查脸型、服装纹样及未指定区域。不沿用旧版主体参考参数。
- 4K 放大是单独的后处理步骤。交付时核对文件实际像素和放大后的边缘、文字与皮肤细节。

> 老城区修表铺，窗边工作台占画面下半部。左边的修表师用镊子夹起一颗齿轮，右边顾客的双手平放桌沿。后墙木牌只有“修表”两字。窗光落在铜制工具和蓝色绒布上，木牌清晰可读。 --v 9 --thinking

使用 [Style Reference](https://docs.midjourney.com/hc/en-us/articles/32180011136653-Style-Reference) 时只指定风格，角色身份另行核对。编辑或扩图时查看当前 [Edit Model](https://docs.midjourney.com/hc/en-us/articles/48495453462797-Edit-Model) 的参考限制。

## 项目级覆盖与文字通道

以下是本项目的制作约定，不是对所有模型文字能力的断言；用户要求优先。

| 通道 | 可见中文与项目指定品牌字 |
|---|---|
| GPT Image 2.5 / 2.6 | 默认直接渲染，用引号照录，生成后逐字检查 |
| Midjourney | 默认预留后期贴字位置。若要求 V9 直接渲染，写清原文、位置和字形，放大后逐字验收 |

切换通道时同步说明文字生成与合成安排，更新元数据；不覆盖已交付资产。

## 扩展或复核能力

只核验当前任务涉及的项目：官方来源与日期、模型版本和入口、参考图方式、文字要求、尺寸与格式、编辑能力、实际可用参数。未知字段明确标注，不能据默认值宣称“已验证可生成”。价格、延迟和平台上架情况不作为长期提示词规则存放。
