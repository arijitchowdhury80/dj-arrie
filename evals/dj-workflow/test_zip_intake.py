"""ZIP intake and cleanup ownership checks."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_workflow import ROOT
import dj_playlist_starter as starter
import dj_workflow as dj
import dj_zip_intake as intake


class ZipIntakeTests(unittest.TestCase):
    def setUp(self):
        sandbox = ROOT/'output/skill-eval-sandboxes'
        sandbox.mkdir(parents=True,exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=sandbox)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.job = self.root/'batch'
        self.job.mkdir()
        self.zip = self.root/'Original.ZIP'
        with zipfile.ZipFile(self.zip,'w') as archive:
            archive.writestr('Test/PIONEER/rekordbox/export.pdb',b'source database')
            archive.writestr('Test/Contents/song.mp3',b'source audio')

    def extract(self):
        return intake.prepare(self.job,[self.zip],starter.find_exports,work=self.root)

    def test_resume_checks_extracted_files_and_keeps_original_zip(self):
        roots = self.extract()
        self.assertEqual(roots,[str(self.root/'Test')])
        self.assertEqual(intake.discover(self.root),[self.zip])
        self.assertEqual(self.extract(),roots)
        (Path(roots[0])/'Contents/song.mp3').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Extracted files changed'):
            self.extract()
        self.assertTrue(self.zip.is_file())

    def test_distinct_zips_with_the_same_root_do_not_collide(self):
        second = self.root/'Second.zip'
        with zipfile.ZipFile(second,'w') as archive:
            archive.writestr('Test/PIONEER/rekordbox/export.pdb',b'other database')
            archive.writestr('Test/Contents/song.mp3',b'other audio')
        with self.assertRaisesRegex(ValueError,'Multiple ZIPs extract to'):
            intake.prepare(self.job,[self.zip,second],starter.find_exports,work=self.root)
        self.assertFalse((self.root/'Test').exists())

    def test_matching_manual_extract_is_reused_and_never_selected_for_trash(self):
        target = self.root/'Test'
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            unpacked = Path(temp)/'payload'
            dj.safe_extract(self.zip,unpacked)
            (unpacked/'Test').rename(target)
        (target/'.DS_Store').write_bytes(b'Finder metadata')
        self.assertEqual(self.extract(),[str(target)])
        records = dj.load(self.job/'zip-inputs.json')
        self.assertTrue(records[0]['preexisting'])
        self.assertTrue(target.is_dir())

    def test_cleanup_moves_verified_work_and_leaves_original_zip_in_place(self):
        self.extract()
        collection = self.root/'collection.nml'
        collection.write_text('<NML><COLLECTION/><PLAYLISTS/></NML>')
        (self.job/'traktor-import.json').touch()
        staging = self.root/'songs-list'
        staging.mkdir()
        music = staging/'song.mp3'
        music.write_bytes(b'source audio')
        config = {'collection':str(collection),'library':str(self.root/'Library'),'work':str(self.root)}
        batch = {'staging':str(staging),'files':[{'staged':str(music),'sha256':dj.sha(music)}],
                 'playlists':[]}
        zip_digest = dj.sha(self.zip)
        moves = []
        def trash(path):
            moves.append(path)
            path.rename(self.root/('trash-'+path.name))
        with patch.object(intake.batch,'verify_current_install'):
            review = intake.cleanup_plan(self.job,config,batch)
            extra = staging/'extra.mp3'
            extra.write_bytes(b'unrelated')
            with self.assertRaisesRegex(ValueError,'evidence changed'):
                intake.apply_cleanup(self.job,config,batch,review,trash)
            self.assertEqual(moves,[])
            self.assertTrue(extra.exists())
            extra.unlink()
            receipt = intake.apply_cleanup(self.job,config,batch,review,trash)
            self.assertEqual(intake.apply_cleanup(self.job,config,batch,review,trash),receipt)
        self.assertEqual(len(moves),2)
        self.assertEqual(len(receipt['originals']),1)
        self.assertEqual(dj.sha(receipt['originals'][0]),zip_digest)
        self.assertEqual(Path(receipt['originals'][0]),self.zip)
        self.assertTrue(self.zip.is_file())

    def test_cleanup_only_removes_new_platinum_notes_backups_for_this_batch(self):
        self.extract()
        collection = self.root/'collection.nml'
        backups = self.root/'PN backups'
        backups.mkdir()
        old = backups/'song.mp3'
        old.write_bytes(b'source audio')
        intake.remember_pn_backups(self.job,backups)
        folder = backups/'new'
        folder.mkdir()
        verified = folder/'song.mp3'
        verified.write_bytes(b'source audio')
        unrelated = folder/'other.mp3'
        unrelated.write_bytes(b'source audio')
        different = backups/'different'
        different.mkdir()
        (different/'song.mp3').write_bytes(b'unrelated audio')
        referenced = backups/'in-use'
        referenced.mkdir()
        linked = referenced/'song.mp3'
        linked.write_bytes(b'source audio')
        relative = linked.relative_to('/Volumes').parts
        dir_key = '/:' + '/:'.join(relative[1:-1]) + '/:'
        collection.write_text(f'<NML><COLLECTION><ENTRY><LOCATION VOLUME="{relative[0]}" '
                              f'DIR="{dir_key}" FILE="{linked.name}"/></ENTRY></COLLECTION><PLAYLISTS/></NML>')
        (self.job/'traktor-import.json').touch()
        staging = self.root/'songs-list'
        config = {'collection':str(collection),'library':str(self.root/'Library'),'work':str(self.root)}
        plan = {'staging':str(staging),'files':[{'staged':str(staging/'song.mp3'),'sha256':dj.sha(old)}],
                'playlists':[]}
        def trash(path):
            path.rename(self.root/('trash-'+path.name))
        with patch.object(intake.batch,'verify_current_install'):
            review = intake.cleanup_plan(self.job,config,plan)
            self.assertEqual([p['path'] for p in review['pn_backups']],[str(verified)])
            receipt = intake.apply_cleanup(self.job,config,plan,review,trash)
        self.assertEqual(receipt['pn_backups_trashed'],[str(verified)])
        self.assertFalse(verified.exists())
        self.assertTrue(all(p.exists() for p in (old,unrelated,linked,different/'song.mp3',self.zip)))
