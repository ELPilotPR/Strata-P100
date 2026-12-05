"""A split binary must never receive layer-split, stock drafter or cache flags."""
import unittest
from serve.server import engine_args
from serve.server_parts.engines import layer_split_of


class TestPascalBackend(unittest.TestCase):
    def test_scream_keeps_split_protocol_flags(self):
        args = ['--native', 'model.gguf', '--mtp', 'nextn', '--batch', '1']
        config = {'_pascal_scream': True, 'exe': 'strata-split-2.exe', 'args': args, 'gpu': [0, 1], 'drafting': 'off'}
        self.assertEqual(engine_args(config, config['exe'], announce=False), args)
        self.assertFalse(layer_split_of(config))
