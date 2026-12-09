"""Exercise the local starter without production imports."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import dj_playlist_starter as starter
import dj_workflow as dj


class StarterTests(unittest.TestCase):
    def test_start_records_job_and_resume_uses_same_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            pdb=root/'source/export/PIONEER/rekordbox/export.pdb'
            pdb.parent.mkdir(parents=True)
            pdb.touch()
            collection=root/'collection.nml'
            collection.write_text('<NML><PLAYLISTS><NODE TYPE="FOLDER" NAME="01-2026"><SUBNODES COUNT="0" /></NODE></PLAYLISTS></NML>')
            args=SimpleNamespace(source=str(root/'source'),work=None,folder=None,collection=str(collection),library=str(root/'lib'))
            state=root/'jobs'
            with patch.object(starter,'run_intake') as intake:
                starter.start(args,state,ask=lambda _:'')
                job=starter.active_job(state)
                self.assertEqual(dj.load(job/'starter.json')['folder'],'01-2026')
                self.assertEqual(dj.load(job/'starter.json')['sources'],[str(pdb.parents[2].resolve())])
                starter.resume(job)
                self.assertEqual(intake.call_count,2)
                self.assertEqual(intake.call_args_list[0],intake.call_args_list[1])
                with self.assertRaisesRegex(ValueError,'unfinished'):
                    starter.start(args,state,ask=lambda _: '')

    def test_missing_mik_approval_records_exact_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)
            child=job/'playlist'
            dj.write(child/'manifest.json',{'tracks':[{'track_id':8,'title':'Song','source_sha256':'hash'}]})
            report={'playlists':[{'name':'Fixture','job':str(child),'problems':[
                {'track_id':8,'reason':'MIK comment missing; manual MIK or explicit exception required'}]}]}
            self.assertFalse(starter.offer_mik_exceptions(job,report,lambda _: ''))
            self.assertTrue(starter.offer_mik_exceptions(job,report,lambda _: 'y'))
            r,=dj.load(job/'mik-approvals.json')
            self.assertEqual((r['playlist'],r['track_id'],r['source_sha256'],r['action']),('Fixture',8,'hash','allow_missing_mik'))
