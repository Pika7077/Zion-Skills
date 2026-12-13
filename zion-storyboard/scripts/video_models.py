"""Offline video profile lookup, input checks and text rendering. No provider calls."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

CATALOG = json.loads((Path(__file__).resolve().parents[1] / "references" /
                      "video-models.json").read_text(encoding="utf-8"))
MODELS = CATALOG["models"]
FRAMES = {"first_frame", "last_frame"}
CLIPS = {"reference_video", "reference_audio"}
MEDIA = FRAMES | CLIPS | {"reference_image", "file", "link"}
MODES = ("text", "frames", "reference", "edit", "extend")
LABELS = {"reference_image": "Image", "reference_video": "Video", "reference_audio": "Audio"}


def key(value):
    return re.sub(r"[\s_-]+", "", value.casefold()) if isinstance(value, str) else ""


ALIASES = {}
for model_id, record in MODELS.items():
    for alias in [record["name"], *record["aliases"]]:
        if ALIASES.setdefault(key(alias), model_id) != model_id:
            raise ValueError(f"模型别名冲突 {alias}")


def resolve(meta):
    """Keep the caller's target ID. Apply provider limits only to a matching entry."""
    name = ALIASES.get(key(meta.get("target_model")))
    entry = meta.get("model_entry") or ""
    entry = entry.strip().lower() if isinstance(entry, str) else ""
    if name == "magi2" and entry in ("sandbase", "preview"):
        name = "magi2_" + entry
    model = MODELS.get(name, {})
    entry = entry or model.get("entry", "")
    profile = dict(model, id=name, model_entry=entry)
    profile.update(model.get("entries", {}).get(entry, {}))
    profile["entry_matched"] = bool(entry and (entry in model.get("entries", {}) or
                                               entry == model.get("entry") or
                                               (entry == "preview" and name == "magi2_preview")))
    return profile


def positive(n):
    return type(n) in (int, float) and math.isfinite(n) and n > 0


def mode_for(meta):
    if "generation_mode" in meta:
        return meta["generation_mode"]
    media = meta.get("media")
    if not isinstance(media, list) or not media:
        return "text"
    if any(isinstance(m, dict) and m.get("type") in tuple(FRAMES) for m in media):
        return "frames"
    return "reference"


def media_issues(data, model, mode):
    meta = data["meta"]
    media = meta.get("media", [])
    if not isinstance(media, list):
        return ["meta.media 必须是列表"]
    issues, counts, seconds, bindings = [], Counter(), Counter(), set()
    entry = model["model_entry"]
    wan = model.get("renderer") in ("wan", "happywan")
    numbered = wan and entry in ("comfy-router", "vercel")
    for n, item in enumerate(media, 1):
        kind = item.get("type") if isinstance(item, dict) else None
        if not isinstance(kind, str) or kind not in MEDIA:
            issues.append(f"meta.media 第 {n} 项素材类型无效")
            continue
        counts[kind] += 1
        target = item.get("target_reference")
        if not isinstance(target, str) or not target.strip() or target.strip() in bindings:
            issues.append(f"meta.media 第 {n} 项需唯一、非空的 target_reference")
        else:
            bindings.add(target.strip())
        if kind in ("file", "link") and model["id"] != "wan3":
            issues.append(f"当前适配未确认 {kind} 类型")
        if numbered and kind in LABELS:
            expected = f"{LABELS[kind]} {counts[kind]}"
            if not isinstance(target, str) or target.strip() != expected:
                issues.append(f"meta.media 第 {n} 项入口标识应为 {expected}")
        if kind in CLIPS:
            duration = item.get("duration_seconds")
            if not positive(duration):
                issues.append(f"{kind} 需要正数 duration_seconds")
            else:
                seconds[kind] += duration
                if duration < model.get("clip_min", 0):
                    issues.append(f"{kind} 单段低于 {model['clip_min']} 秒")

    frames = sum(counts[k] for k in FRAMES)
    if mode == "text" and media:
        issues.append("text 模式不能包含素材")
    if mode == "frames" and not frames:
        issues.append("frames 模式需要指定首帧或尾帧")
    if frames and model.get("first_required") and not counts["first_frame"]:
        issues.append("此入口需要首帧")
    if mode == "reference" and not (len(media) - frames):
        issues.append("reference 模式缺少参考素材")
    if mode in ("edit", "extend") and not counts["reference_video"]:
        issues.append("编辑或续接需要 reference_video")
    if frames and (model.get("exclusive_frames") or wan or model.get("renderer") == "magi"):
        if frames != len(media) or mode != "frames":
            issues.append("首尾帧与参考、编辑或续接素材不能混用")
    if model["id"] == "happywan" and entry in ("comfy-router", "vercel") and mode in ("edit", "extend"):
        if meta.get("request_ratio", "adaptive") != "adaptive":
            issues.append("HappyWan 编辑或延长的 request_ratio 必须为 adaptive")
        if mode == "edit" and meta.get("request_duration", -1) != -1:
            issues.append("HappyWan 编辑的 request_duration 必须为 -1")
    if counts["file"] and counts["link"]:
        issues.append("file 与 link 不能同时使用")
    if len(media) > model.get("max_media", math.inf):
        issues.append(f"素材总数超过 {model['max_media']}")
    limits = {"first_frame": 1, "last_frame": 1, **model.get("limits", {})}
    for kind, limit in limits.items():
        if counts[kind] > limit:
            issues.append(f"{kind} 数量超过 {limit}")
    for kind, total in seconds.items():
        if total > model.get("clip_total", math.inf) + 1e-6:
            issues.append(f"{kind} 累计时长超过 {model['clip_total']} 秒")
    actual = meta.get("total_duration_seconds")
    if positive(actual) and seconds["reference_video"] + actual > model.get("combined_seconds", math.inf) + 1e-6:
        issues.append(f"输入视频与输出合计超过 {model['combined_seconds']} 秒")
    if numbered:
        # Numbered labels may appear in group context as well as in individual shots.
        body = render_prompt(data, model, True)
        for label in re.findall(r"(?<![a-zA-Z0-9_])(?:Image|Video|Audio) [0-9]+(?!\d)", body):
            if label not in bindings:
                issues.append(f"提示词没有对应的入口素材 {label}")
    if model.get("renderer") == "h3" and media and counts["reference_audio"] == len(media):
        issues.append("H3 参考音频需搭配图像或视频")
    return issues


def h3_issues(data, model, mode):
    block = data.get("generation_block")
    fields = model["base_fields"] if mode in ("text", "frames") else model["ref_fields"]
    if not isinstance(block, dict) or set(block) != set(fields) or not all(
            isinstance(block[f], str) and block[f].strip() for f in fields):
        return ["H3 需要完整组级 generation_block：" + " / ".join(fields)]
    issues = []
    line = data.get("frame_instruction")
    if mode == "frames":
        if not isinstance(line, str) or not line.strip():
            issues.append("H3 首尾帧模式需要 frame_instruction")
    elif line is not None:
        issues.append("仅 H3 首尾帧模式填写 frame_instruction")
    if any(s.get("generation_prompt") or s.get("seedance_prompt") for s in data["shots"]):
        issues.append("H3 组级提示词不能混入逐镜提示词")
    return issues


def model_issues(data):
    meta = data.get("meta", {})
    target = meta.get("target_model")
    if not isinstance(target, str) or not target.strip():
        return ["包含生成提示词时必须记录非空 target_model"]
    model = resolve(meta)
    entry = meta.get("model_entry")
    issues = []
    if entry is not None and (not isinstance(entry, str) or not entry.strip()):
        issues.append("model_entry 必须为非空字符串")
    if model["id"] == "magi2_preview" and model["model_entry"] == "sandbase":
        issues.append("MAGI-2 版本与入口不匹配")
    if model.get("entry") and model["model_entry"] != model["entry"]:
        issues.append("模型 ID 与 model_entry 不匹配")
    if model["id"] and model["model_entry"] == "aideepsign" and model["id"] != "wan3":
        issues.append("aideepsign 适配仅覆盖 Wan 3.0")
    mode = mode_for(meta)
    for field, options in (("aspect_ratio", "ratios"), ("resolution", "resolutions")):
        value = meta.get(field)
        if value is not None and options in model and str(value).lower() not in model[options]:
            issues.append(f"{field} 不符合 {model['name']} 当前入口规格")
    if mode not in model.get("modes", MODES):
        return issues + ["当前模型不支持所填 generation_mode"]
    duration, budget = meta.get("total_duration_seconds"), meta.get("generation_limit_seconds")
    maximum = model.get("max_seconds")
    if maximum and any(positive(v) and v > maximum for v in (budget, duration)):
        issues.append(f"{model['name']} 普通单次预算及组长不能超过 {maximum} 秒")
    if positive(duration) and duration < model.get("min_seconds", 0):
        issues.append(f"{model['name']} 组长至少 {model['min_seconds']} 秒")
    if model.get("integer") and positive(duration) and duration != int(duration):
        issues.append("此入口要求组长为整数秒")
    issues.extend(media_issues(data, model, mode))
    if model.get("renderer") == "h3":
        issues.extend(h3_issues(data, model, mode))
    elif data.get("generation_block") is not None or data.get("frame_instruction") is not None:
        issues.append("此模型不使用 H3 组级字段")
    elif model.get("renderer") not in (None, "seedance") and any(
            s.get("seedance_prompt") for s in data["shots"]):
        issues.append("请按当前模型重写 generation_prompt，不能复用 seedance_prompt")
    if not issues and model.get("prompt_chars") and positive(duration):
        if len(render_prompt(data, model, True)) > model["prompt_chars"]:
            issues.append(f"提示词超过 {model['prompt_chars']} 字符")
    return issues


# Older samples embedded the shot label in the prompt itself. Preserve time cues
# inside the action, stripping only a leading, already-rendered shot heading.
HEADING = re.compile(r"^\s*镜头\s*\d+\s*(?:[（(]\s*[\d.]+\s*[-—–~至]\s*[\d.]+\s*秒[）)])?\s*[:：]\s*")


def prompt_body(shot):
    value = shot.get("generation_prompt") or shot.get("seedance_prompt") or ""
    return HEADING.sub("", value).strip() if isinstance(value, str) else ""


def bind_prompt(data, text):
    """Map registered display refs once, longest first. Never synthesize attachments."""
    mode = data.get("meta", {}).get("asset_mode") or {}
    if not isinstance(mode, dict) or not mode.get("enabled"):
        return text
    bindings = {}
    for category in ("character_assets", "scene_assets", "prop_assets", "other_assets"):
        items = mode.get(category)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or item.get("status") != "uploaded":
                continue
            ref, target = item.get("ref"), item.get("target_reference")
            if isinstance(ref, str) and ref.strip() and isinstance(target, str) and target.strip():
                bindings[ref.strip()] = target.strip()
    if not bindings:
        return text
    names = "|".join(re.escape(token) for token in sorted(bindings, key=len, reverse=True))
    return re.sub(r"(?<![a-zA-Z0-9_])(" + names + r")(?![a-zA-Z0-9_-])",
                  lambda match: bindings[match[1]], text)


def render_prompt(data, model, show_time):
    """Return the copyable text only. Keep provider settings outside the text."""
    renderer = model.get("renderer")
    if renderer == "h3":
        fields = model["base_fields"] if mode_for(data["meta"]) in ("text", "frames") else model["ref_fields"]
        lines = [data["frame_instruction"]] if data.get("frame_instruction") else []
        lines.extend(f"{key}: {data['generation_block'][key]}" for key in fields)
        return "\n\n".join(lines)

    lines = []
    for field, title in (("group_summary", "本组剧情"), ("environment", "环境")):
        if data.get(field):
            lines.append(f"{title}：{data[field]}")
    for shot in data["shots"]:
        body = prompt_body(shot)
        if not body:
            continue
        n = shot.get("shot_number", "?")
        tr = shot.get("time_range") or {}
        start, end = tr.get("start", 0), tr.get("end", 0)
        if renderer == "magi":
            if show_time:
                lines.append(f"{start}—{end}秒")
            lines.append(body)
            lines.append("")
        elif renderer in ("wan", "happywan"):
            # Wan accepts natural-language instructions. Video edits state the
            # change and what is preserved, with timing kept on the same line.
            when = f"{start}–{end}秒，" if show_time else ""
            lines.append(f"{when}{body}")
        elif renderer == "seedance":
            when = f"（{start}-{end}秒）" if show_time else ""
            lines.append(f"镜头{n}{when}：{body}")
        else:
            lines.append(body)
    if data.get("constraints"):
        lines.append(f"约束：{data['constraints']}")
    if data.get("ending_state"):
        lines.append(f"本组末尾空间状态：{data['ending_state']}")
    if renderer == "seedance":
        lines.append(f"视频时长：{data['meta'].get('total_duration_seconds', 0)}秒")
    return bind_prompt(data, "\n".join(lines).strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--list", action="store_true", help="按系列列出常用模型，入口和别名用 --model 查询")
    choice.add_argument("--model", help="显示目标模型的本地规格")
    parser.add_argument("--entry", help="入口，例如 comfy-router")
    args = parser.parse_args()
    if args.list:
        for name, profile in MODELS.items():
            if profile.get("variant_of"):
                continue
            tag = "（默认）" if name == CATALOG["default"] else ""
            print(f"{profile['name']}{tag}")
    else:
        profile = resolve({"target_model": args.model, "model_entry": args.entry})
        if not profile["id"]:
            parser.error("未收录该模型，仅可提供未核验草案")
        print(json.dumps(profile, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
