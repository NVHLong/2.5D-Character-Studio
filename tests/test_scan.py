import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import scan
from scripts.scan_score import compare


@unittest.skipUnless(os.name=='nt','Windows file lock')
class ResumeTests(unittest.TestCase):
    def test_interruption_and_corruption(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            src = folder/'a.png'
            src.write_bytes(b'input')
            calls = []
            def child(cmd,**kw):
                out = Path(cmd[-1])
                out.mkdir()
                (out/'summary.txt').write_text('ok')
                calls.append(cmd[3])
                if len(calls)==2:
                    raise KeyboardInterrupt
            steps = [('base','one',''),('score','two','base')]
            with patch.object(scan,'AUTO',folder),patch.object(scan,'STEPS',steps), \
                    patch.object(scan.subprocess,'run',side_effect=child), \
                    patch.object(scan,'index',side_effect=self.index_small):
                with self.assertRaises(KeyboardInterrupt):
                    scan.run([src],False)
                path = folder/scan.read(folder/'latest.json')/'state.json'
                state = scan.read(path)
                self.assertEqual(state['status'],'interrupted')
                self.assertEqual(list(state['steps']),['base'])
                scan.run([src],False)
                scan.run([src],False)
                self.assertEqual(calls,['one','two','two'])
                out = Path(state['steps']['base']['out'])
                (out/'summary.txt').write_text('corrupt')
                scan.run([src],False)
                self.assertEqual(calls[-2:],['one','two'])
                self.assertEqual(len(calls),5)
                self.assertEqual((out/'summary.txt').read_text(),'corrupt')
                self.assertEqual(scan.read(path)['status'],'complete')

    @staticmethod
    def index_small(path):
        return {} if path==Path('models') else {p.name:scan.sha(p) for p in path.glob('*.txt')}

    def test_delta(self):
        result = compare(dict(pending=40,arm=[.4,.7]),dict(pending=20,arm=[.5,.6]))
        self.assertEqual(result['pending']['delta'],-20)
        self.assertAlmostEqual(result['arm']['delta'],-.1)
