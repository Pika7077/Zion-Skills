"""Integration tests using the published storyboard example. No network required."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from export_output import generate_markdown, validate_document, audit_fidelity
from video_models import MODELS, resolve

EXAMPLE, H3 = re.findall(r'```json\s*(.*?)\s*```',
                         (ROOT / 'references/output-schema.md').read_text(encoding='utf-8'), re.S)


def group(name, seconds, **meta):
    data = json.loads(EXAMPLE)
    data['meta'].update(target_model=name, total_duration_seconds=seconds,
                        generation_limit_seconds=seconds, **meta)
    shot = data['shots'][0]
    shot['duration_seconds'] = shot['time_range']['end'] = seconds
    return data


def media(kind, name, seconds=None):
    item = {'type': kind, 'target_reference': name}
    if seconds is not None:
        item['duration_seconds'] = seconds
    return item


class Models(unittest.TestCase):
    def ok(self, data):
        self.assertEqual(validate_document(data), [])
        report = audit_fidelity(data)
        self.assertTrue(report['passed'], report['issues'])
        out = generate_markdown(data)
        self.assertIn('```text', out)
        return out.rsplit('```text', 1)[1]

    def rejected(self, data):
        self.assertTrue(validate_document(data))
        self.assertFalse(audit_fidelity(data)['passed'])

    def test_default_and_all_aliases(self):
        self.ok(json.loads(EXAMPLE))
        for identifier, model in MODELS.items():
            for alias in [model['name'], *model['aliases']]:
                self.assertEqual(resolve({'target_model': alias.swapcase()})['id'], identifier)
        for alias in ('Seedance 2.5', 'dreamina-seedance-2.5', 'doubao-seedance-2-5-260628'):
            self.rejected(group(alias, 31))

    def test_cli_lists_families_and_keeps_explicit_profiles(self):
        def query(*args):
            return subprocess.check_output(
                [sys.executable, '-B', str(ROOT / 'scripts/video_models.py'), *args],
                encoding='utf-8')

        self.assertEqual(query('--list').splitlines(), [
            'Seedance 2.5（默认）', 'Wan 3.0', 'HappyWan', 'MAGI-2', 'MiniMax H3'])
        for alias, entry, seconds in [('sandai/magi-2', 'sandbase', 30),
                                     ('magi2-preview', 'preview', 10)]:
            direct = json.loads(query('--model', alias))
            named = json.loads(query('--model', 'MAGI-2', '--entry', entry))
            self.assertEqual(direct['id'], named['id'])
            self.assertEqual(direct['max_seconds'], seconds)
            self.assertEqual(direct['variant_of'], 'magi2')
        wan = json.loads(query('--model', 'wan3.0-video-prime'))
        self.assertIn('Wan3', wan['aliases'])

    def test_budget_does_not_carry_between_models(self):
        for name, seconds in (('Wan3', 30), ('HappyWan', 45), ('wan3.0-video-prime', 30),
                              ('happywan-prime-us', 45)):
            with self.subTest(model=name):
                text = self.ok(group(name, seconds))
                self.assertIn(f'0–{seconds}秒，', text)
                self.assertNotIn('镜头1（', text)
                self.rejected(group(name, seconds + 1))
        data = group('HappyWan', 35)
        data['meta']['generation_limit_seconds'] = 30
        self.assertFalse(audit_fidelity(data)['passed'])

    def test_profiles_respect_channels_and_do_not_mutate(self):
        self.rejected(group('Wan3', 1, model_entry='aideepsign'))
        self.rejected(group('Wan3', 2.5, model_entry='aideepsign'))
        self.rejected(group('HappyWan', 2, model_entry='aideepsign'))
        self.rejected(group('Wan3', 5, model_entry='aideepsign', aspect_ratio='21:9'))
        self.ok(group('Wan3', 5, model_entry='aideepsign', resolution='720P'))
        self.assertNotIn('clip_total', resolve({'target_model': 'Wan3'}))

    def test_wan_input_plus_output(self):
        assets = [media('reference_video', 'Video 1', 8)]
        self.rejected(group('Wan3', 25, model_entry='comfy-router', media=assets))
        self.ok(group('Wan3', 22, model_entry='comfy-router', media=assets))
        self.ok(group('HappyWan', 45, model_entry='comfy-router', media=assets))

    def test_per_type_and_total_media(self):
        for model, count in (('Wan3', 20), ('HappyWan', 70)):
            images = [media('reference_image', f'Image {i+1}') for i in range(count+1)]
            self.rejected(group(model, 8, media=images))
            self.rejected(group(model, 8, model_entry='comfy-router', media=images[:-1]))
        clips = [media('reference_video', 'Video 1', 15), media('reference_audio', 'Audio 1', 15)]
        self.ok(group('Wan3', 5, model_entry='comfy-router', media=clips))
        clips.append(media('reference_audio', 'Audio 2', 1))
        self.rejected(group('Wan3', 5, model_entry='comfy-router', media=clips))

    def test_reference_labels_are_typed_in_attachment_order(self):
        inputs = [media('reference_image', 'Image 1'), media('reference_audio', 'Audio 1', 3)]
        data = group('HappyWan', 5, model_entry='vercel', media=inputs)
        data['shots'][0]['generation_prompt'] = '依照Image 1的构图，响起Audio 1。'
        self.ok(data)
        data['shots'][0]['generation_prompt'] = '依照Image 2的构图。'
        self.rejected(data)
        inputs[0]['target_reference'] = 'Image 2'
        self.rejected(data)

    def test_reference_binding_must_match_registered_asset(self):
        data = group('Wan3', 5, model_entry='comfy-router',
                     media=[dict(media('reference_image', 'Image 1'), asset_id='char_lin')])
        shot = data['shots'][0]
        shot.update(character_refs='char_lin', generation_prompt='@林岚 收回手。')
        asset = dict(asset_id='char_lin', ref='@林岚', version='1', status='uploaded',
                     target_reference='Image 1')
        data['meta']['asset_mode'] = dict(enabled=True, character_assets=[asset])
        self.assertIn('Image 1 收回手。', self.ok(data))
        self.assertIn('**人物引用**：char_lin', generate_markdown(data))
        asset['target_reference'] = 'Image 2'
        self.assertTrue(validate_document(data))

    def test_frames_and_reference_modes(self):
        first, last = media('first_frame', 'start'), media('last_frame', 'end')
        for model in ('Wan3', 'HappyWan', 'sandai/magi-2'):
            self.ok(group(model, 5, media=[first, last]))
            self.rejected(group(model, 5, media=[first, media('reference_image', 'portrait')]))
            self.rejected(group(model, 5, generation_mode='reference'))
            self.rejected(group(model, 5, generation_mode='text', media=[first]))

    def test_edit_and_extend(self):
        self.rejected(group('HappyWan', 6, generation_mode='edit'))
        data = group('HappyWan', 6, generation_mode='edit', model_entry='comfy-router',
                     media=[media('reference_video', 'Video 1', 6)])
        self.ok(data)
        self.assertIn('duration=-1', generate_markdown(data))
        data['meta']['request_ratio'] = '16:9'
        self.rejected(data)
        data['meta'].update(request_ratio='adaptive', generation_mode='extend')
        self.assertIn('duration=6', generate_markdown(data))

    def test_magi_profiles(self):
        self.assertIn('0—12秒\n桌侧', self.ok(group('MAGI-2', 12)))
        self.ok(group('MAGI-2 Preview', 10, media=[media('first_frame', 'start')]))
        self.rejected(group('MAGI2', 12, model_entry='preview'))
        self.rejected(group('MAGI-2 Preview', 10, media=[media('last_frame', 'end')]))
        self.rejected(group('MAGI-2 Preview', 10, media=[media('first_frame', 'start'),
                                                      media('reference_image', 'A')]))
        self.rejected(group('MAGI-2', 31, model_entry='sandbase'))
        self.rejected(group('sandai/magi-2', 5.5))
        self.rejected(group('sandai/magi-2', 5, resolution='720p'))
        self.ok(group('sandai/magi-2', 30, resolution='1080P'))
        exported = generate_markdown(group('sandai/magi-2', 10))
        self.assertIn('入口 sandbase', exported)
        self.assertNotIn('未收录该入口', exported)

    def test_sandbase_media_and_character_limits(self):
        clips = [media('reference_audio', 'one', 22), media('reference_audio', 'two', 9)]
        self.rejected(group('sandai/magi-2', 10, media=clips))
        self.rejected(group('sandai/magi-2', 10, media=[media('last_frame', 'end')]))
        data = group('sandai/magi-2', 10)
        data['shots'][0]['generation_prompt'] = '字' * 15000
        self.rejected(data)

    def test_h3_requires_group_fields(self):
        data = group('MiniMax H3', 6)
        self.rejected(data)
        del data['shots'][0]['generation_prompt']
        data['frame_instruction'] = 'first'
        self.rejected(data)
        del data['frame_instruction']
        data.update(json.loads(H3))
        text = self.ok(data)
        self.assertIn('integrated_multimodal_description:', text)
        self.assertNotIn('镜头1', text)
        data['meta']['media'] = [media('first_frame', 'start')]
        self.rejected(data)
        data['frame_instruction'] = 'Reference the opening frame.'
        self.assertIn('Reference the opening frame.', self.ok(data))

    def test_h3_order_and_mixed_limit(self):
        data = group('H3', 10)
        del data['shots'][0]['generation_prompt']
        fields = MODELS['h3']['ref_fields']
        data['generation_block'] = {key: 'example' for key in reversed(fields)}
        inputs = [media('reference_image', str(i)) for i in range(9)]
        inputs.extend(media('reference_video', f'v{i}', 5) for i in range(3))
        data['meta']['media'] = inputs
        text = self.ok(data)
        offsets = [text.index(k) for k in fields]
        self.assertEqual(offsets, sorted(offsets))
        inputs.append(media('reference_audio', 'audio', 3))
        self.rejected(data)

    def test_reject_empty_fields_and_malformed_media(self):
        missing_meta = group('Wan3', 5)
        missing_meta.pop('meta')
        missing_meta['shots'][0].pop('source_scene_id', None)
        self.assertIn('target_model', ' '.join(validate_document(missing_meta)))
        for target in ('  ', 45, [], None):
            self.rejected(group(target, 5))
        for items in (None, {}, 1, [None], [{'type': []}], [media('reference_video', 'clip')],
                      [media('reference_image', ' ')], [media('reference_audio', 'A', True)]):
            self.rejected(group('Wan3', 5, media=items))
        data = group('Wan3', 5)
        data['shots'][0]['generation_prompt'] = '镜头1（0–5秒）：'
        self.assertTrue(validate_document(data))

    def test_legacy_headers_and_model_mismatch(self):
        data = group('Seedance 2.5', 6)
        shot = data['shots'][0]
        shot['seedance_prompt'] = '镜头1（0–6秒）：' + shot.pop('generation_prompt')
        self.assertEqual(self.ok(data).count('镜头1'), 1)
        self.assertNotIn('0–6秒', generate_markdown(data, show_shot_time=False))
        data['meta']['target_model'] = 'Wan3'
        self.rejected(data)

    def test_unrecognized_model_is_a_draft(self):
        data = group('Other Verified Model', 34)
        self.assertIn('未适配草案', generate_markdown(data))

    def test_unmapped_entry_declares_limits(self):
        data = group('Wan3', 8, model_entry='local-studio')
        self.assertIn('未收录该入口', generate_markdown(data))
        data['meta']['pacing_profile'] = []
        self.assertFalse(audit_fidelity(data)['passed'])

    def test_missing_reference_in_group_context(self):
        data = group('HappyWan', 8, model_entry='comfy-router')
        data['environment'] = '依据Image 1中窗光方向。'
        self.rejected(data)

    def test_cli_batch_stops_before_writing(self):
        with tempfile.TemporaryDirectory() as td:
            path, out = Path(td) / 'in.json', Path(td) / 'out.md'
            docs = [group('Wan3', 22), group('HappyWan', 40), group('MAGI-2 Preview', 12)]
            path.write_text(json.dumps(docs), encoding='utf-8')
            out.write_text('old', encoding='utf-8')
            p = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/export_output.py'),
                                str(path), '--validate', '--audit', '--output', str(out)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn('10', p.stderr)
            self.assertEqual(out.read_text(encoding='utf-8'), 'old')


if __name__ == '__main__':
    unittest.main()
