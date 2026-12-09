import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ScratchCleanupTests(unittest.TestCase):
    def test_waveform_purge_refuses_active_jobs_and_changed_plans(self):
        cleanup = load('review_dj_cleanup')
        with tempfile.TemporaryDirectory() as tmp, patch.object(cleanup, 'PROJECT', Path(tmp).resolve()):
            job = cleanup.PROJECT / 'output' / 'fixture'
            cache = job / 'audio-cache'
            cache.mkdir(parents=True)
            (cache / 'keep.mp3').write_bytes(b'fixture')
            wave = cache / ('a' * 64 + '.npz')
            with ZipFile(wave, 'w') as archive:
                for name in cleanup.WAVEFORM_MEMBERS:
                    archive.writestr(name, b'fixture')
            manifest = job / 'manifest.json'
            manifest.write_text(json.dumps({'status': 'awaiting_manual_pn_mik'}))
            with self.assertRaises(SystemExit):
                cleanup.waveforms_in_job('output/fixture')
            manifest.write_text(json.dumps({'status': 'complete'}))
            plan = cleanup.waveforms_in_job('output/fixture')
            self.assertEqual(len(plan['files']), 1)
            path = cleanup.PROJECT / 'plan.json'
            path.write_text(json.dumps(plan))
            with wave.open('ab') as stream:
                stream.write(b'changed')
            with self.assertRaises(SystemExit):
                cleanup.purge_waveform_plan(path)
            self.assertTrue(wave.exists())
            path.write_text(json.dumps(cleanup.waveforms_in_job('output/fixture')))
            cleanup.purge_waveform_plan(path)
            self.assertFalse(wave.exists())
            self.assertTrue((cache / 'keep.mp3').exists())

    def test_waveform_scratch_is_removed_when_a_command_fails(self):
        workflow = load('dj_workflow')
        created = []

        @workflow.with_job_waveform_scratch
        def command(*, scratch):
            created.append(scratch)
            (scratch / 'waveforms.npz').write_bytes(b'fixture')
            raise ValueError('fixture failure')

        with self.assertRaises(ValueError):
            command()
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists())
