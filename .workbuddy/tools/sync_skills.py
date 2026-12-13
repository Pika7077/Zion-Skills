"""把工作区技能镜像到安装目录。

用法：
    python .workbuddy/tools/sync_skills.py                      # 同步 Codex 和 Antigravity 已装副本
    python .workbuddy/tools/sync_skills.py --target codex       # 只同步 ~/.agents/skills
    python .workbuddy/tools/sync_skills.py --target antigravity  # 只同步 ~/.gemini/config/skills
    python .workbuddy/tools/sync_skills.py --target antigravity-cli  # 仅限使用独立目录的 CLI
    python .workbuddy/tools/sync_skills.py --dry                # 只报告差异
    python .workbuddy/tools/sync_skills.py --target codex --dry --require-all  # 缺装时报错

镜像规则：安装目录内的技能文件与工作区保持一致——缺失文件补齐，
内容不同的覆盖，工作区已删除的文件一并移除。本机 _user_meta.json 与 Python 缓存不参与同步。

多会话协作时用 --target 只写自己那份：codex 写 ~/.agents/skills，
Antigravity 写 ~/.gemini/config/skills。独立 CLI 目录仅显式选择时同步。
先在工作区修改并跑完 skill_lint.py，再执行本脚本。
未知参数或缺失参数立即退出；全部源技能及非空入口通过检查后才开始镜像。
"""

import argparse
import filecmp
import os
import re
import shutil
import sys
from urllib.parse import unquote, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = ["zion-assets", "zion-novel", "zion-qa", "zion-script", "zion-storyboard"]
USER_META = "_user_meta.json"
DEFAULT_TARGETS = ("codex", "antigravity")


def target_paths(home):
    """Shared by installation and sync. The separate CLI location is opt-in."""
    return {
        "codex": os.path.join(home, ".agents", "skills"),
        "antigravity": os.path.join(home, ".gemini", "config", "skills"),
        "antigravity-cli": os.path.join(home, ".gemini", "antigravity-cli", "skills"),
    }


TARGETS = target_paths(os.path.expanduser("~"))


def check_directory(path):
    """A linked skill may be owned by another host. Never mirror through it."""
    if os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path)):
        raise OSError(f"技能目录是链接，请在原目录管理：{path}")
    if os.path.lexists(path) and not os.path.isdir(path):
        raise OSError(f"需要技能目录：{path}")


def walk(base):
    check_directory(base)
    out = {}
    def fail(error):
        raise error

    for dp, dn, fn in os.walk(base, onerror=fail):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for name in dn:
            check_directory(os.path.join(dp, name))
        for f in fn:
            if f == USER_META or f.endswith((".pyc", ".pyo")):
                continue
            p = os.path.join(dp, f)
            if os.path.islink(p) or not os.path.isfile(p):
                raise OSError(f"需要普通技能文件：{p}")
            out[os.path.relpath(p, base)] = p
    return out


def validate_source_files(base, files):
    """Read all source files and resolve skill-local links before any writes."""
    base = os.path.realpath(base)
    for relative, path in files.items():
        with open(path, 'rb') as fh:
            content = fh.read()
        if not relative.endswith('.md'):
            continue
        text = content.decode('utf-8')
        links = re.findall(r'\]\(([^)]+)\)', text)
        if relative == 'SKILL.md':
            links += re.findall(r'\b(?:scripts|tests)/[\w./-]+\.(?:py|md)', text)
        for raw in links:
            raw = raw.strip()
            # Markdown link titles are not part of the target path.
            if raw.startswith('<') and '>' in raw:
                raw = raw[1:raw.index('>')]
            else:
                raw = re.split(r'\s+[\'\"]', raw, maxsplit=1)[0]
            url = urlsplit(raw)
            if url.scheme in ('http', 'https', 'mailto') or not url.path:
                continue
            target = os.path.realpath(os.path.join(os.path.dirname(path), unquote(url.path)))
            if os.path.commonpath([base, target]) != base or not os.path.isfile(target):
                raise OSError('技能源引用缺失或越界：%s -> %s' % (path, raw))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", choices=sorted(TARGETS))
    parser.add_argument("--dry", action="store_true", help="只报告差异，不写入")
    parser.add_argument("--require-all", action="store_true", help="所选目标缺少任一技能入口时，写入前停止")
    args = parser.parse_args(argv)
    dry = args.dry
    which = [args.target] if args.target else DEFAULT_TARGETS

    # Validate every source before touching any installation, including later skills.
    sources = {}
    try:
        for skill in SKILLS:
            src = os.path.join(ROOT, skill)
            entry = os.path.join(src, "SKILL.md")
            if not os.path.isdir(src) or not os.path.isfile(entry):
                raise OSError("技能源缺失或不完整：%s（需要 SKILL.md）" % src)
            with open(entry, "rb") as fh:
                if not fh.read().strip():
                    raise OSError("技能入口为空：%s" % entry)
            sources[skill] = walk(src)
            validate_source_files(src, sources[skill])

        # Check every destination before modifying even the first installation.
        installed = {}
        for name in which:
            check_directory(TARGETS[name])
            for skill in SKILLS:
                dst = os.path.join(TARGETS[name], skill)
                if os.path.lexists(dst):
                    installed[dst] = walk(dst)
    except (OSError, UnicodeError, ValueError) as error:
        print("同步已停止：%s" % error, file=sys.stderr)
        return 1

    if args.require_all:
        missing = [os.path.join(TARGETS[name], skill) for name in which for skill in SKILLS
                   if not os.path.isfile(os.path.join(TARGETS[name], skill, "SKILL.md"))]
        if missing:
            for path in missing:
                print("缺少已安装的技能入口：%s/SKILL.md" % path, file=sys.stderr)
            print("同步已停止，请先用 install_skills.py 补装。", file=sys.stderr)
            return 1

    added = updated = removed = 0
    for name in which:
        target = TARGETS[name]
        print("== %s (%s) ==" % (name, target))
        for skill in SKILLS:
            dst = os.path.join(target, skill)
            if dst not in installed:
                print("  跳过（目标不存在）：%s" % dst)
                continue
            s, d = sources[skill], installed[dst]

            for rel, sp in sorted(s.items()):
                dp = os.path.join(dst, rel)
                if rel not in d:
                    print("  + %s/%s" % (skill, rel))
                    added += 1
                elif not filecmp.cmp(sp, dp, shallow=False):
                    print("  ~ %s/%s" % (skill, rel))
                    updated += 1
                else:
                    continue
                if not dry:
                    os.makedirs(os.path.dirname(dp), exist_ok=True)
                    shutil.copy2(sp, dp)

            for rel in sorted(set(d) - set(s)):
                print("  - %s/%s" % (skill, rel))
                removed += 1
                if not dry:
                    os.remove(os.path.join(dst, rel))

    print()
    print("added=%d updated=%d removed=%d%s" % (added, updated, removed, " (dry)" if dry else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
