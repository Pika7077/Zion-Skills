"""Structural checks, separate from human assessment of narrative and physics."""
import math
import re

from video_models import model_issues

PROFILES = {'narrative', 'high_energy', 'legacy_quota'}
BASE = {'ordinary': 6, 'action_reversal': 8, 'fight': 10}
GAPS = {'ordinary': 3.0, 'action_reversal': 2.5, 'fight': 2.0}


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _prompts_requested(data):
    if (data.get('generation_block') is not None or data.get('frame_instruction') is not None
            or data.get('meta', {}).get('include_generation_prompts') is True):
        return True
    return any(
        isinstance(s, dict) and (s.get('generation_prompt') or s.get('seedance_prompt'))
        for s in data.get('shots', [])
    )


def _text(value):
    return value.strip() if isinstance(value, str) else ''


def _has_real_file(files):
    if not isinstance(files, list) or not files:
        return False
    for item in files:
        if isinstance(item, dict):
            item = item.get('path') or item.get('file') or item.get('uri')
        if not _text(item):
            return False
    return True


def _prompt_texts(value):
    """A group prompt may have nested fields, including lists of subjects."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _prompt_texts(item)


def _prompt_refs(data, syntax, aliases):
    # Prefer the longest registered name before adjacent Chinese action text.
    # An ASCII word immediately before @ typically belongs to an email address.
    prefixes = ('@',) if syntax == '@' else ('@', syntax)
    markers = '|'.join(re.escape(prefix) for prefix in prefixes)
    pattern = re.compile(r'(?<![A-Za-z0-9_])(' + markers + r')\s*([\w-]+)')
    names = sorted((name for name in aliases if name.startswith(prefixes)), key=len, reverse=True)
    prompts = [data.get(key) for key in ('generation_block', 'group_summary', 'environment',
                                        'constraints', 'ending_state')]
    for shot in data.get('shots', []):
        if isinstance(shot, dict):
            prompts.append(shot.get('generation_prompt') or shot.get('seedance_prompt'))
    for text in _prompt_texts(prompts):
        for match in pattern.finditer(text):
            marker, word = match.groups()
            token = marker + word
            if token not in aliases:
                tail = marker + text[match.start(2):]
                for name in names:
                    if tail.startswith(name) and not re.match(r'[A-Za-z0-9_-]', tail[len(name):]):
                        token = name
                        break
            yield token


def audit_assets(data):
    """Validate the lossless asset handoff used by formal storyboards."""
    meta = data.get('meta', {})
    issues, warnings = [], []
    mode = meta.get('asset_mode')
    if mode is not None and not isinstance(mode, dict):
        issues.append('meta.asset_mode 必须是对象')
        mode = {}
    mode = mode or {}
    enabled = mode.get('enabled', False)
    if not isinstance(enabled, bool):
        issues.append('meta.asset_mode.enabled 必须为布尔值')
        enabled = False
    syntax = _text(mode.get('reference_syntax', '@'))
    if not syntax:
        issues.append('meta.asset_mode.reference_syntax 必须为非空字符串')
    handoff = enabled or 'handoff_schema_version' in meta
    if handoff:
        for field in ('handoff_schema_version', 'project_id', 'source_script_version'):
            if not _text(meta.get(field)):
                issues.append(f'交接缺少 meta.{field}')
    # Older director drafts can omit the scene map entirely, never just one side.
    check_scenes = handoff or 'source_scene_ids' in meta or any(
        isinstance(s, dict) and 'source_scene_id' in s for s in data.get('shots', []))
    source_scene_ids = set()
    if check_scenes:
        scenes = meta.get('source_scene_ids')
        if not isinstance(scenes, list) or not scenes or not all(map(_text, scenes)):
            issues.append('交接需要非空字符串列表 meta.source_scene_ids')
        else:
            source_scene_ids = set(map(_text, scenes))
            if len(source_scene_ids) != len(scenes):
                issues.append('meta.source_scene_ids 有重复场次')

    entries = []
    for category in ('character_assets', 'scene_assets', 'prop_assets', 'other_assets'):
        values = mode.get(category, [])
        if not isinstance(values, list):
            issues.append(f'meta.asset_mode.{category} 必须是列表')
            continue
        for item in values:
            if not isinstance(item, dict):
                issues.append(f'meta.asset_mode.{category} 的每项必须是对象')
                continue
            entries.append((category, item))
    if enabled and not entries:
        issues.append('已启用资产模式，但没有资产交接项')

    by_token, targets, ambiguous_targets = {}, {}, set()
    for category, item in entries:
        asset_id = _text(item.get('asset_id'))
        ref = _text(item.get('ref'))
        version = _text(item.get('version'))
        status = item.get('status')
        label = asset_id or ref or category
        for field, token in (('asset_id', asset_id), ('ref', ref)):
            if not token:
                issues.append(f'资产 {label} 缺少 {field}')
            elif token in by_token and by_token[token][1] is not item:
                issues.append(f'资产 {field} 与其他资产的 ID 或引用重复：{token}')
            else:
                by_token[token] = (category, item)
        if not version:
            issues.append(f'资产 {label} 缺少 version')
        if status not in ('approved', 'uploaded'):
            issues.append(f'资产 {label} 状态 {status!r} 不可用于正式分镜')
        elif status == 'approved' and not _has_real_file(item.get('files')):
            issues.append(f'approved 资产 {label} 缺少真实文件')
        elif status == 'uploaded' and not _text(item.get('target_reference')):
            issues.append(f'uploaded 资产 {label} 缺少 target_reference')
        elif status == 'uploaded':
            target = _text(item['target_reference'])
            if target in targets:
                ambiguous_targets.add(target)
            targets[target] = (category, item)
    for target in targets.keys() & by_token.keys():
        if targets[target][1] is not by_token[target][1]:
            ambiguous_targets.add(target)

    used_tokens = set()
    for shot in data.get('shots', []):
        if not isinstance(shot, dict):
            continue
        shot_number = shot.get('shot_number', '?')
        scene_id = _text(shot.get('source_scene_id'))
        if check_scenes and not scene_id:
            issues.append(f'镜头 {shot_number} 缺少 source_scene_id')
        elif source_scene_ids and scene_id not in source_scene_ids:
            issues.append(f'镜头 {shot_number} 的 source_scene_id 未登记：{scene_id}')
        for field in ('asset_refs', 'character_refs', 'scene_refs', 'prop_refs'):
            values = shot.get(field, [])
            if isinstance(values, str):
                values = [values]
            if values is None:
                continue
            if not isinstance(values, list):
                issues.append(f'镜头 {shot_number} 的 {field} 必须是列表')
                continue
            for token in values:
                if not isinstance(token, str) or not token.strip():
                    issues.append(f'镜头 {shot_number} 的 {field} 含无效引用')
                    continue
                token = token.strip()
                used_tokens.add(token)
                if token not in by_token:
                    issues.append(f'镜头 {shot_number} 引用了未登记资产：{token}')
                elif field != 'asset_refs' and by_token[token][0] != field.replace('_refs', '_assets'):
                    issues.append(f'镜头 {shot_number} 的 {field} 引用类别不符：{token}')

    if _prompts_requested(data):
        aliases = {**targets, **by_token}
        for token in _prompt_refs(data, syntax or '@', aliases):
            used_tokens.add(token)
            if token not in aliases:
                issues.append(f'生成提示词引用了未登记资产：{token}')
            elif token in ambiguous_targets:
                issues.append(f'生成提示词的目标引用命中多个资产：{token}')
        for token in sorted(used_tokens):
            if token in aliases and aliases[token][1].get('status') != 'uploaded':
                issues.append(f'生成提示词引用 {token}，但资产尚未 uploaded 或缺少 target_reference')
        media = meta.get('media')
        if isinstance(media, list):
            attached = {_text(item.get('target_reference')) for item in media if isinstance(item, dict)}
            for token in used_tokens & aliases.keys():
                target = _text(aliases[token][1].get('target_reference'))
                if target and target not in attached:
                    issues.append(f'资产 {token} 的入口标识 {target} 未列入 meta.media')
            for item in media:
                if not isinstance(item, dict) or 'asset_id' not in item:
                    continue
                asset_id = _text(item['asset_id'])
                asset = by_token.get(asset_id)
                if (not asset or _text(asset[1].get('asset_id')) != asset_id
                        or asset[1].get('status') != 'uploaded' or not enabled
                        or _text(asset[1].get('target_reference')) != _text(item.get('target_reference'))):
                    issues.append(f'meta.media 的资产 {asset_id} 缺少匹配的已上传绑定')
    if used_tokens and not enabled:
        issues.append('引用资产时需要启用 meta.asset_mode.enabled 并登记交接项')

    return {
        'passed': not issues,
        'issues': issues,
        'warnings': warnings,
        'stats': {'asset_mode': enabled, 'declared_assets': len(entries), 'used_asset_refs': len(used_tokens)},
    }


def audit_content(data):
    shots = data.get('shots', [])
    profile = data.get('meta', {}).get('pacing_profile', 'narrative')
    issues, warnings = [], []
    if not isinstance(profile, str) or profile not in PROFILES:
        issues.append(f'未知 pacing_profile：{profile}')
    if not isinstance(shots, list) or not shots:
        return {'passed': False, 'issues': issues + ['没有可检查的镜头'], 'warnings': [], 'stats': {}}
    if any(not isinstance(s, dict) for s in shots):
        return {'passed': False, 'issues': issues + ['镜头必须是对象'], 'warnings': [], 'stats': {}}
    families = [s.get('pov_family') for s in shots if s.get('pov_family')]
    heights = [s.get('camera_height') for s in shots if s.get('camera_height')]
    angles = [s.get('camera_angle') for s in shots if s.get('camera_angle')]
    moves = [s.get('camera_movement') for s in shots if s.get('camera_movement')]
    stats = {
        'pacing_profile': profile,
        'pov_family_count': len(set(families)), 'pov_family_min_required': 0,
        'pov_families_used': sorted(set(families)),
        'camera_height_count': len(set(heights)), 'camera_height_levels': sorted(set(heights)),
        'camera_angle_count': len(set(angles)), 'camera_angles_used': sorted(set(angles)),
        'movement_count': len(set(moves)), 'movement_varieties': sorted(set(moves)),
        'composition_count': len({s.get('composition') for s in shots if s.get('composition')}),
        'v1_front_ratio': sum(1 for v in families if v in ('V1', '客观正面', '正面')) / len(families) if families else 0,
        'static_ratio': sum('固定' in m or '静止' in m for m in moves) / len(moves) if moves else 0,
        'scene_ref_angles': [s['scene_ref_angle'] for s in shots if s.get('scene_ref_angle')],
    }
    for s in shots:
        for field in ('framing', 'camera_movement', 'lighting', 'description', 'new_feedback'):
            if not isinstance(s.get(field), str) or not s[field].strip():
                issues.append(f"镜头 {s.get('shot_number', '?')} 缺少 {field}")
        if str(s.get('lighting') or '').strip() == '同上':
            issues.append(f"镜头 {s.get('shot_number', '?')} 的 lighting 不能只写同上")
    for a, b in zip(shots, shots[1:]):
        if a.get('description') and a.get('description') == b.get('description'):
            warnings.append(f"镜头 {a.get('shot_number')} 与 {b.get('shot_number')} 描述相同，人工核对是否重复事件")
    asset_report = audit_assets(data)
    issues.extend(asset_report['issues'])
    warnings.extend(asset_report['warnings'])
    stats.update(asset_report['stats'])
    warnings.append('需人工核对源文、补充权限、物理反馈、视线与动作承接；字段齐全不代表艺术质量合格。')
    return {'passed': not issues, 'issues': issues, 'warnings': warnings, 'stats': stats}


def _spoken_lines(shots):
    # Keep unlabeled dialogue intact. Strip only a leading speaker/tone label.
    label = re.compile(r'^[^\n：:「“"（）()]{1,32}(?:[（(][^）)\n]*[）)])?\s*[:：]\s*')
    for shot in shots:
        for line in _text(shot.get('dialogue')).splitlines():
            body = label.sub('', line.strip()).strip(' \t"“”「」')
            if body:
                yield body


def _dialogue_capacity(shots, gate, stats, issues):
    if any(s.get('dialogue') is not None and not isinstance(s['dialogue'], str) for s in shots):
        issues.append('dialogue 必须为字符串')
        return None
    lines = list(_spoken_lines(shots))
    if 'dialogue_capacity' not in gate:
        stats['dialogue_capacity_estimated'] = True
        spoken = sum(len(re.findall(r'[\u4e00-\u9fff]', line)) for line in lines)
        return spoken / 3.4 + 0.4 * len(lines) + (3 if spoken else 0)

    cap = gate['dialogue_capacity']
    if not isinstance(cap, dict):
        issues.append('dialogue_capacity 必须是对象')
        return None
    fields = ('lip_sync_min_seconds', 'visual_reading_min_seconds', 'action_reserve_seconds')
    parts = [cap[key] for key in fields if key in cap]
    if 'total_min_seconds' not in cap and not parts:
        issues.append('dialogue_capacity 缺少总时长或分项时长')
        return None
    if not all(number(v) and v >= 0 for v in parts):
        issues.append('声音/动作分项时长必须是非负有限数值')
        return None
    total = cap.get('total_min_seconds', sum(parts))
    if not number(total) or total < 0:
        issues.append('声音/动作容量必须是非负有限数值')
        return None
    if lines and total == 0:
        issues.append('有对白时 dialogue_capacity 不能为零')
    return total


def audit_timing(data):
    shots = data.get('shots', [])
    meta = data.get('meta', {})
    profile = meta.get('pacing_profile', 'narrative')
    duration = meta.get('total_duration_seconds')
    limit = meta.get('generation_limit_seconds')
    prompts_requested = _prompts_requested(data)
    gate = data.get('fidelity_gate', {})
    issues, stats = [], {'pacing_profile': profile, 'generation_limit_seconds': limit}
    if not isinstance(gate, dict):
        issues.append('fidelity_gate 必须是对象')
    if not isinstance(profile, str) or profile not in PROFILES:
        issues.append(f'未知 pacing_profile：{profile}')
    if not number(duration) or duration <= 0:
        issues.append('组时长必须是正数')
    if prompts_requested and (not number(limit) or limit <= 0):
        issues.append('包含生成提示词时，generation_limit_seconds 必须记录采用的正数预算（用户给定或模型默认上限）')
    elif limit is not None and (not number(limit) or limit <= 0):
        issues.append('生成时长预算必须是正数')
    if issues:
        return {'passed': False, 'issues': issues, 'stats': stats}
    if number(limit) and duration > limit + 1e-6:
        issues.append(f'组时长 {duration}s 超过本次生成预算 {limit}s')
    if not isinstance(shots, list) or not shots or any(not isinstance(s, dict) for s in shots):
        return {'passed': False, 'issues': issues + ['没有有效镜头列表'], 'stats': stats}

    if prompts_requested:
        issues.extend(model_issues(data))
    total = _dialogue_capacity(shots, gate, stats, issues)
    if total is not None:
        stats['dialogue_capacity_seconds'] = round(total, 2)
        if total > duration + 1e-6:
            issues.append(f'声音与动作容量 {total:.2f}s 超过实际组长 {duration}s')

    dg = gate.get('density_gate') or {}
    if not isinstance(dg, dict):
        issues.append('density_gate 必须是对象')
        dg = {}
    category = _text(dg.get('category', 'ordinary'))
    legacy = profile == 'legacy_quota'
    smin = math.ceil(duration * BASE.get(category, 6) / 15) if legacy else 0
    stats.update(density_category=category if legacy else profile, smin=smin, actual_shots=len(shots))
    if legacy:
        if category not in BASE:
            issues.append(f'未知旧密度档：{category}')
        if len(shots) < smin:
            issues.append(f'旧配额档镜头数 {len(shots)} 低于 Smin={smin}')
        gap = dg.get('max_gap_seconds')
        if number(gap) and gap > GAPS.get(category, 3):
            issues.append('旧配额档反馈空档超限')

    previous = 0.0
    seen = set()
    for s in shots:
        n = s.get('shot_number')
        if not isinstance(n, int) or isinstance(n, bool) or n < 1 or n in seen:
            issues.append(f'镜头编号无效或重复：{n}')
        if isinstance(n, int):
            seen.add(n)
        tr = s.get('time_range') or {}
        start, end = tr.get('start'), tr.get('end')
        if not number(start) or not number(end):
            issues.append(f'镜头 {n} 时间码缺失或非有限数值')
            continue
        if start < 0 or end <= start:
            issues.append(f'镜头 {n} 时间区间必须为正向且非负')
        if abs(start - previous) > 1e-6:
            issues.append(f'镜头 {n} 起始 {start}s 与前段结束 {previous}s 不连续')
        previous = end
        stated = s.get('duration_seconds')
        if stated is not None and (not number(stated) or abs(stated - (end - start)) > 1e-6):
            issues.append(f'镜头 {n} duration_seconds 与时间区间不符')
        if not isinstance(s.get('new_feedback'), str) or not s['new_feedback'].strip():
            issues.append(f'镜头 {n} 缺少 new_feedback，需写明变化或有意义的等待')
        body = f"{s.get('description', '')} {s.get('generation_prompt') or s.get('seedance_prompt', '')}"
        # A separately numbered reverse shot is legal. Only explicit extra cuts need review.
        if re.search(r'然后切至|再切到|随后切至|交替近景|连续跳切', body):
            issues.append(f'镜头 {n} 可能含未编号的内部切换，需拆镜或改为连续观察')
        move = s.get('camera_movement', '')
        active = re.search(r'推进|拉远|横移|升高|下降|下移|上移|环绕|跟随|摇镜|甩镜|推近', move)
        if active:
            triplet = s.get('camera_move_triplet') or {}
            if any(not triplet.get(k) for k in ('origin', 'direction', 'stop_result')):
                issues.append(f'镜头 {n} 主动运镜缺少起点/路径/落点')
    if abs(previous - duration) > 1e-6:
        issues.append(f'末镜结束 {previous}s 不等于组时长 {duration}s')
    if gate.get('handoff_equation_ok') is False:
        issues.append('跨组人物/道具状态承接未通过')
    if gate.get('group_tail_stable_state') is False:
        issues.append('组尾承接状态尚未落实')
    return {'passed': not issues, 'issues': issues, 'stats': stats}
