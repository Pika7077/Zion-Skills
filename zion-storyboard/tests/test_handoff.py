"""Offline checks for source scenes, asset references and spoken duration."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from storyboard_audit import audit_assets, audit_timing


def group():
    return {
        'meta': {'total_duration_seconds': 6, 'source_scene_ids': ['SC001']},
        'shots': [{'shot_number': 1, 'source_scene_id': 'SC001',
                   'time_range': {'start': 0, 'end': 6}, 'new_feedback': '文件停止滑动'}],
    }


def registered(status='uploaded'):
    data = group()
    data['meta'].update(
        handoff_schema_version='1.0', project_id='desk', source_script_version='v1',
        asset_mode={'enabled': True, 'character_assets': [{
            'asset_id': 'char_lin', 'ref': '@林岚', 'version': '1', 'status': status,
            'files': [{'path': 'lin.png'}],
            'target_reference': '@图片1' if status == 'uploaded' else None,
        }]})
    return data


class Handoff(unittest.TestCase):
    def test_scene_map_is_checked_independently(self):
        data = group()
        self.assertTrue(audit_assets(data)['passed'])
        data['shots'][0]['source_scene_id'] = 'SC999'
        self.assertFalse(audit_assets(data)['passed'])
        del data['meta']['source_scene_ids']
        self.assertFalse(audit_assets(data)['passed'])
        del data['shots'][0]['source_scene_id']
        self.assertTrue(audit_assets(data)['passed'])

    def test_scene_ids_are_normalized_and_unique(self):
        data = group()
        data['shots'][0]['source_scene_id'] = ' SC001 '
        self.assertTrue(audit_assets(data)['passed'])
        for invalid in ([], [' '], ['SC001', ' SC001 '], ['SC001', 1], 'SC001'):
            with self.subTest(ids=invalid):
                data['meta']['source_scene_ids'] = invalid
                self.assertFalse(audit_assets(data)['passed'])

    def test_references_require_registration_even_without_mode(self):
        for field, value in [('character_refs', ['@林岚']), ('asset_refs', 'char_lin'),
                             ('generation_prompt', '请让@林岚 收回手。')]:
            with self.subTest(field=field):
                data = group()
                data['shots'][0][field] = value
                self.assertFalse(audit_assets(data)['passed'])

    def test_references_match_category_and_trim_whitespace(self):
        data = registered()
        shot = data['shots'][0]
        shot.update(character_refs=[' @林岚 '], asset_refs=' char_lin ')
        self.assertTrue(audit_assets(data)['passed'])
        shot['prop_refs'] = ['char_lin']
        self.assertFalse(audit_assets(data)['passed'])

    def test_id_ref_collisions_are_rejected(self):
        data = registered()
        entries = data['meta']['asset_mode']['character_assets']
        entries.append(dict(entries[0], asset_id='char_b', ref=' char_lin ', target_reference='@图片2'))
        self.assertFalse(audit_assets(data)['passed'])

    def test_ambiguous_prompt_target_is_rejected(self):
        data = registered()
        entries = data['meta']['asset_mode']['character_assets']
        entries.append(dict(entries[0], asset_id='char_b', ref='@周衡', target_reference=' @林岚 '))
        data['shots'][0]['generation_prompt'] = '@林岚 收回手。'
        self.assertFalse(audit_assets(data)['passed'])

    def test_binding_strings_must_be_real_text(self):
        for key in ('asset_id', 'ref', 'version', 'target_reference'):
            for bad in (' ', True, 2, ['bad'], {'path': 'bad'}):
                with self.subTest(key=key, bad=bad):
                    data = registered()
                    data['meta']['asset_mode']['character_assets'][0][key] = bad
                    self.assertFalse(audit_assets(data)['passed'])
        data = registered('approved')
        data['meta']['asset_mode']['character_assets'][0]['files'] = [{'path': ' '}]
        self.assertFalse(audit_assets(data)['passed'])

    def test_prompts_check_uploads_without_structured_refs(self):
        data = registered('approved')
        self.assertTrue(audit_assets(data)['passed'])
        for key in ('generation_prompt', 'seedance_prompt'):
            data['shots'][0][key] = '画面中@林岚收回手。'
            self.assertFalse(audit_assets(data)['passed'])
            del data['shots'][0][key]
        data['generation_block'] = {'subjects': [{'alias': '@林岚'}]}
        self.assertFalse(audit_assets(data)['passed'])

    def test_longest_match_target_alias_and_email(self):
        data = registered()
        entries = data['meta']['asset_mode']['character_assets']
        entries.append(dict(entries[0], asset_id='char_b', ref='@林岚妹妹', status='approved',
                            target_reference=None))
        shot = data['shots'][0]
        shot['generation_prompt'] = '@图片1，@林岚收回手。信上写着 user@example.com。'
        self.assertTrue(audit_assets(data)['passed'])
        for bad in ('@图片10', '@林岚妹妹收回手。', '@未登记'):
            shot['generation_prompt'] = bad
            self.assertFalse(audit_assets(data)['passed'])

    def test_custom_marker(self):
        data = registered()
        mode = data['meta']['asset_mode']
        mode['reference_syntax'] = '#'
        mode['character_assets'][0]['ref'] = '#Lin'
        data['shots'][0]['generation_prompt'] = '#Lin 微笑'
        self.assertTrue(audit_assets(data)['passed'])
        data['shots'][0]['generation_prompt'] = '#Linda 微笑'
        self.assertFalse(audit_assets(data)['passed'])


class DialogueCapacity(unittest.TestCase):
    def test_qualifiers_do_not_change_spoken_duration(self):
        data = group()
        for dialogue in ('你好', '林岚（克制，迟疑，声音压低）："你好"', '林岚(低声):“你好”'):
            data['shots'][0]['dialogue'] = dialogue
            report = audit_timing(data)
            self.assertTrue(report['passed'], report)
            self.assertEqual(report['stats']['dialogue_capacity_seconds'], 3.99)

    def test_long_dialogue_and_invalid_capacity_do_not_pass(self):
        data = group()
        data['shots'][0]['dialogue'] = '好' * 60
        self.assertFalse(audit_timing(data)['passed'])
        for invalid in ({}, [], None, {'unknown': 1}, {'total_min_seconds': 0},
                        {'lip_sync_min_seconds': 0}, {'total_min_seconds': False},
                        {'total_min_seconds': 3, 'action_reserve_seconds': -1}):
            with self.subTest(invalid=invalid):
                data['fidelity_gate'] = {'dialogue_capacity': invalid}
                self.assertFalse(audit_timing(data)['passed'])

    def test_real_planning_and_silent_group_compatibility(self):
        data = group()
        data['fidelity_gate'] = {'dialogue_capacity': {'total_min_seconds': 0}}
        self.assertTrue(audit_timing(data)['passed'])
        data['shots'][0]['dialogue'] = '请你先把这份文件带回去。'
        data['fidelity_gate']['dialogue_capacity'] = {'lip_sync_min_seconds': 4, 'action_reserve_seconds': 1}
        self.assertTrue(audit_timing(data)['passed'])
        data['shots'][0]['dialogue'] = ['bad']
        self.assertFalse(audit_timing(data)['passed'])


if __name__ == '__main__':
    unittest.main()
