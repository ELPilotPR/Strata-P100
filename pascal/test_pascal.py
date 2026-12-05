import http.client
import json
import os
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING:
    from . import pascal
    from .run_dflash_ab import review_rounds
else:
    import pascal  # unittest discover -s pascal prepends the script directory
    from run_dflash_ab import review_rounds

gpu_ids, request_cases = pascal.gpu_ids, pascal.request_cases


class TestPascal(unittest.TestCase):
    def test_dflash_stats_separate_mixed_first_draft_and_later_acceptances(self):
        stats = review_rounds('mtp 50 rounds; dflash2 4 rounds; dflash2 by position: 1/4 2/3 1/2;')
        self.assertEqual(stats, dict(dflash_rounds=4, dflash_proposed=9,
                                     dflash_accepted=4, dflash_accepted_after_first=3))
        self.assertTrue(all(v == 0 for v in review_rounds('mtp 20 rounds;').values()))

    def test_dflash_suite_contains_balanced_fixed_length_prompts(self):
        cases = pascal.dflash_cases()
        self.assertEqual([g for g, _ in cases], ['warmup', 'code', 'code', 'code', 'prose', 'prose', 'prose'])
        self.assertTrue(all(q['temperature'] == 0 and q['max_tokens'] == 384 for g, q in cases if g != 'warmup'))
        self.assertEqual(len({q['messages'][0]['content'] for _, q in cases}), len(cases))

    def test_dflash_settings_require_local_scream_draft_and_mtp(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'draft.gguf'
            ns = Namespace(dflash2=path, backend='scream', mtp=True)
            with self.assertRaises(ValueError):
                pascal.dflash_settings(ns)
            path.write_bytes(b'GGUF')
            self.assertEqual(pascal.dflash_settings(ns), {'FNX_DFLASH2': str(path), 'FNX_DFLASH2_STATS': '1'})
            ns.mtp = False
            with self.assertRaises(ValueError):
                pascal.dflash_settings(ns)
            ns.backend = 'stock'
            ns.mtp = True
            with self.assertRaises(ValueError):
                pascal.dflash_settings(ns)

    def test_gpu_order_and_reject_duplicates(self):
        self.assertEqual(gpu_ids('2,0,1'), [2, 0, 1])
        for bad in ('1,1', '', 'abc', '-1', '1,', '01', ' 1'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gpu_ids(bad)

    def test_bench_uses_distinct_prefixes_for_cold_requests(self):
        cases = request_cases()
        self.assertEqual(len(cases), 7)
        self.assertEqual(len({c[1]['messages'][0]['content'] for c in cases}), 7)
        self.assertEqual(cases[0][1]['max_tokens'], 16)
        self.assertEqual(sum(c[0] == 'long' for c in cases), 3)
        self.assertTrue(all(c[1]['temperature'] == 0 for c in cases))

    def test_edits_expect_exact_text_after_one_change(self):
        cases = pascal.edit_cases()
        self.assertEqual(len(cases), 2)
        for payload, expected in cases:
            original = payload['messages'][0]['content'].split('\n---\n')[1]
            self.assertNotEqual(original, expected)
            self.assertEqual(sum(a != b for a, b in zip(original.splitlines(), expected.splitlines())), 1)
            self.assertGreater(len(original.splitlines()), 32)

    def test_bench_refuses_selected_gpu_already_in_use(self):
        samples = b'0, 9\n1, 12000\n2, 7\n'
        self.assertEqual(pascal.gpu_usage(samples, [0, 2]), {0: 9, 2: 7})
        with self.assertRaisesRegex(ValueError, 'GPU 1'):
            pascal.gpu_usage(samples, [0, 1])
        with self.assertRaisesRegex(ValueError, 'GPU 3'):
            pascal.gpu_usage(samples, [3])

    def test_long_records_control_only_the_long_prompts(self):
        small, large = pascal.request_cases(64), pascal.request_cases(640)
        self.assertEqual(small[:4], large[:4])
        for (group, request), (_, big) in zip(small[4:], large[4:]):
            self.assertEqual(group, 'long')
            self.assertEqual(request['messages'][0]['content'].count('Log entry '), 64)
            self.assertEqual(big['messages'][0]['content'].count('Log entry '), 640)

    def test_scream_plan_does_not_open_stock_install_json(self):
        with TemporaryDirectory() as d:
            tmp = Path(d)
            exe = tmp / 'strata-split-2.exe'
            model = tmp / 'test.gguf'
            exe.touch()
            model.touch()
            (tmp / 'tokenizer.json').touch()
            ns = Namespace(config=tmp / 'nonexistent-stock.json', exe=exe, model=model, tokenizer=tmp,
                           gpu='0,1', context=32768, port=18777, mtp=True, backend='scream', env=[])
            cuda_bin = tmp / 'NVIDIA GPU Computing Toolkit/CUDA/v12.9/bin'
            cuda_bin.mkdir(parents=True)
            for name in ('cublas64_12.dll', 'cublasLt64_12.dll', 'cudart64_12.dll'):
                (cuda_bin / name).touch()
            with patch.dict(os.environ, {'ProgramFiles': str(tmp)}, clear=True):
                config = pascal.config_for(ns, tmp)
                ns.mtp = False
                minimal = pascal.config_for(ns, tmp)
            self.assertEqual(config['tokenizer'], str(tmp))
            self.assertIn(str(cuda_bin), config['lib_dirs'])
            self.assertTrue(config['_pascal_scream'])
            self.assertNotIn('--pack', config['args'])
            self.assertIn('--draft-vocab', minimal['args'])
            self.assertEqual(minimal['args'][minimal['args'].index('--spec') + 1], '1')

    def test_rejects_gpu_overrides_case_insensitively(self):
        for name in ('cuda_visible_devices', 'CUDA_DEVICE_ORDER', 'SystemRoot', 'STRATA_API_KEY'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pascal.engine_overrides([name + '=2'])
        self.assertEqual(pascal.engine_overrides(['STRATA_Q8_SM60=1']), {'STRATA_Q8_SM60': '1'})

    def test_benchmark_ready_file_belongs_to_exact_child(self):
        with TemporaryDirectory() as d:
            ready = Path(d) / 'ready.json'
            record = {'pid': 100, 'bound_host': '127.0.0.1', 'bound_port': 18777, 'schema_version': 1,
                      'instance_id': 'instance-a', 'model_id': 'qwen4', 'api_state': 'ready', 'model_state': 'ready'}
            ready.write_text(json.dumps(record), encoding='utf-8')
            self.assertEqual(pascal.bench_identity(ready, 100, 18777, 'qwen4'), 'instance-a')
            for pid, port, model in ((99, 18777, 'qwen4'), (100, 18778, 'qwen4'), (100, 18777, 'foreign')):
                with self.assertRaises(RuntimeError):
                    pascal.bench_identity(ready, pid, port, model)

    def test_api_rejects_foreign_instance_before_reading_response_body(self):
        with patch.object(http.client, 'HTTPConnection') as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.getheader.return_value = 'foreign-instance'
            response.status = 200
            with self.assertRaisesRegex(RuntimeError, 'identidad'):
                pascal.api(18777, '/v1/models', 'our-instance', 'test-key')
            response.read.assert_not_called()
            conn.close.assert_called_once()

    def test_sample_excludes_early_stop_reused_prompt_and_bad_timings(self):
        _, payload = request_cases()[1]
        def response(output=256, reused=0, model=None, timed=None):
            return {'model': model or payload['model'], 'id': 'completion',
                    'usage': {'prompt_tokens': 48, 'completion_tokens': output},
                    'timings': {'prompt_n': 48-reused, 'cache_n': reused, 'predicted_n': timed or output,
                                'prompt_ms': 200, 'prompt_per_second': 240, 'predicted_per_second': 100},
                    'choices': [{'message': {'content': 'text'}, 'finish_reason': 'length' if output == 256 else 'stop'}]}
        self.assertTrue(pascal.bench_sample('short', payload, None, response(), 3)['valid'])
        for item in (response(output=1), response(reused=1), response(model='foreign'), response(timed=123)):
            self.assertFalse(pascal.bench_sample('short', payload, None, item, 3)['valid'])
        self.assertFalse(pascal.bench_sample('edit', payload, 'different', response(), 3)['valid'])


if __name__ == '__main__':
    unittest.main()
