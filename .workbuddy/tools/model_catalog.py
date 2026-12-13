"""Build or verify self-contained skill tables from model_catalog.json."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
FILES = {"zion-assets": "18-image-engines.md", "zion-qa": "qa-feedability.md",
         "zion-storyboard": "10-engine-constraints.md"}
START, END = "<!-- model-catalog -->", "<!-- /model-catalog -->"


def table(catalog, skill):
    rows = [START, ""]
    for kind, title in (("video", "视频"), ("image", "图像")):
        if (kind == "image" and skill == "zion-storyboard") or (
                kind == "video" and skill == "zion-assets"):
            continue
        models = catalog[kind]
        default = models[catalog["defaults"][kind]]["name"]
        rows.extend([f"**{title}默认 {default}**。只用于未指定模型的任务。", "",
                     f"| {title}模型 | " + ("普通单次时长" if kind == "video" else "可选 ID") + " | 核对重点 |",
                     "|---|---|---|"])
        entry_notes = []
        for m in models.values():
            label = m["name"]
            if m.get("source"):
                label = f"[{label}]({m['source']})"
            if kind == "video":
                low, high = m.get("min_seconds"), m.get("max_seconds")
                if low == high and low:
                    spec = f"固定 {high} 秒"
                elif low:
                    spec = f"{low}–{high} 秒"
                else:
                    spec = f"≤{high} 秒" if high else "按入口"
            else:
                # Pinned IDs stay valid for existing projects without duplicating the choices.
                ids = [v for v in m["ids"] if not re.search(r"-\d{4}-\d{2}-\d{2}$", v)]
                spec = " / ".join(f"`{v}`" for v in (ids or m["ids"])) or "按入口"
            note = m["note"]
            if m.get("preferred_version"):
                note = f"指定该模型且项目和用户都未定版本时选 {m['preferred_version']}。{note}"
            if m.get("variant_of"):
                # Standalone QA has no separate provider reference guides.
                if skill == "zion-qa":
                    entry_notes.append(f"- {label}（{spec}）{note}")
            else:
                rows.append(f"| {label} | {spec} | {note} |")
        rows.append("")
        if entry_notes:
            rows.extend(["仅当项目或用户明确指定对应入口时检查以下限制。", "", *entry_notes, ""])
    return "\n".join(rows + [END])


def outputs(catalog, skill):
    folder = ROOT / skill / "references"
    file = folder / FILES[skill]
    current = file.read_text(encoding="utf-8")
    if current.count(START) != 1 or current.count(END) != 1:
        raise ValueError(f"Missing model table markers in {file}")
    head, tail = current.split(START)
    yield file, head + table(catalog, skill) + tail.split(END)[1]
    if skill == "zion-storyboard":
        video = {"checked": catalog["checked"], "default": catalog["defaults"]["video"],
                 "models": catalog["video"]}
        yield folder / "video-models.json", json.dumps(video, ensure_ascii=False, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", choices=FILES, help="只更新已领取租约的技能")
    args = parser.parse_args()
    catalog = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    errors = []
    for skill in [args.write] if args.write else FILES:
        for path, content in outputs(catalog, skill):
            if args.write:
                path.write_bytes(content.encode("utf-8"))
            elif not path.is_file() or path.read_bytes() != content.encode("utf-8"):
                errors.append(f"模型表与来源不一致 {path.relative_to(ROOT)}")
    print("\n".join(errors) or ("已生成 " + args.write if args.write else "模型表一致"))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
