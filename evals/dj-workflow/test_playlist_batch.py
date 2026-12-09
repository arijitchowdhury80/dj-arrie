"""Regression coverage for the saved-collection and PN/MIK handoffs."""
import copy
import sys
import tempfile
import unittest
import unicodedata
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

from test_workflow import ROOT, audio, entry, nml

sys.path.insert(0, str(ROOT/'scripts'))
import dj_playlist_batch as batch
import dj_playlist_starter as starter
import dj_workflow as dj


class PlaylistBatchTests(unittest.TestCase):
    def setUp(self):
        base = ROOT/'output/skill-eval-sandboxes'
        base.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_in_place_pn_with_named_mik_exception(self):
        original = audio(self.root/'original.wav', mik=False)
        processed = audio(self.root/'processed.wav', gain=.8, mik=False)
        job = self.root/'job'
        dj.write(job/'manifest.json', {'tracks': [{'track_id': 5, 'source': str(original),
                 'staged': str(processed), 'source_sha256': dj.sha(original)}]})
        self.assertEqual(dj.finish_plan(job)['status'], 'blocked')
        plan = dj.finish_plan(job, allow_missing_mik=[5])
        self.assertEqual(plan['status'], 'ready_for_promotion')
        self.assertEqual(plan['rows'][0]['mode'], 'in_place')
        self.assertTrue(plan['rows'][0]['full_decode_ok'])
        manifest = dj.promote(job)
        self.assertEqual(manifest['status'], 'ready_for_duplicate_audit')
        self.assertTrue(manifest['tracks'][0]['missing_mik_approved'])
        self.assertTrue(original.exists())

    def test_tagging_only_does_not_establish_pn_processing(self):
        original = audio(self.root/'original.wav', mik=False)
        processed = audio(self.root/'processed.wav', mik=True)
        job = self.root/'job'
        dj.write(job/'manifest.json', {'tracks': [{'track_id': 5, 'source': str(original),
                 'staged': str(processed), 'source_sha256': dj.sha(original)}]})
        result = dj.finish_plan(job)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('PN processing is unconfirmed', result['problems'][0]['detail'])

    def setup_install(self):
        saved = self.root/'collection.nml'
        item = entry(audio(self.root/'a.wav'))
        e = nml([item], name='Before')
        playlists = e.find('PLAYLISTS')
        old = playlists.find('NODE')
        old.find('PLAYLIST').set('UUID', 'old-id')
        playlists.remove(old)
        folder = ET.SubElement(playlists, 'NODE', TYPE='FOLDER', NAME='01-2026')
        ET.SubElement(folder, 'SUBNODES', COUNT='1').append(old)
        ET.ElementTree(e).write(saved)
        playlist = self.root/'new.nml'
        new = entry(audio(self.root/'b.wav'), cue=888)
        ET.SubElement(new, 'CUE_V2', TYPE='5', HOTCUE='4', START='1200', LEN='1000')
        ET.ElementTree(nml([item, new], name='After')).write(playlist)
        return saved, playlist, self.root/'receipt.json'

    def test_install_is_idempotent_and_rollback_restores_original(self):
        saved, playlist, receipt = self.setup_install()
        original = saved.read_bytes()
        closed = lambda: True
        result = batch.install([playlist], saved, '01-2026', receipt, is_closed=closed)
        self.assertEqual(result['playlists'], {'After': 2})
        self.assertEqual(result['manual_check'], 'pending')
        installed = saved.read_bytes()
        self.assertEqual(batch.install([playlist], saved, '01-2026', receipt, is_closed=closed), result)
        self.assertEqual(saved.read_bytes(), installed)
        saved.write_bytes(installed + b'\n')
        with self.assertRaisesRegex(ValueError, 'later work'):
            batch.rollback(receipt, is_closed=closed)
        saved.write_bytes(installed)
        batch.rollback(receipt, is_closed=closed)
        self.assertEqual(saved.read_bytes(), original)
        self.assertTrue((self.root/'b.wav').is_file())

    def test_install_resumes_after_receipt_written_before_collection_replace(self):
        saved, playlist, _ = self.setup_install()
        receipt = self.root/'traktor-import.json'
        original = saved.read_bytes()
        with patch.object(batch, 'replace_collection', side_effect=OSError('interrupted')):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                batch.install([playlist], saved, '01-2026', receipt, is_closed=lambda: True)
        self.assertEqual(saved.read_bytes(), original)
        self.assertTrue(receipt.exists())
        self.assertFalse(starter.complete(self.root))
        self.assertEqual(batch.install([playlist], saved, '01-2026', receipt, is_closed=lambda: True)['playlists'], {'After':2})
        self.assertTrue(starter.complete(self.root))
        self.assertEqual(dj.load(receipt)['manual_check'], 'pending')

    def test_install_reuses_same_file_under_unicode_alias_with_saved_cues(self):
        saved, playlist, receipt = self.setup_install()
        composed = self.root/'Bombón.wav'
        incoming = self.root/unicodedata.normalize('NFD', composed.name)
        (self.root/'a.wav').rename(composed)
        if not incoming.exists():
            incoming.hardlink_to(composed) if hasattr(incoming,'hardlink_to') else composed.link_to(incoming)
        for file, media in ((saved,composed),(playlist,incoming)):
            tree = ET.parse(file)
            root = tree.getroot()
            track = root.find('./COLLECTION/ENTRY')
            track.find('LOCATION').set('FILE',media.name)
            root.find('.//PLAYLIST/ENTRY/PRIMARYKEY').set('KEY',batch.location_key(track))
            if file == playlist:
                track.find('CUE_V2').set('START','999')
            tree.write(file)
        previous = ET.parse(saved).find('./COLLECTION/ENTRY')
        result = batch.install([playlist],saved,'01-2026',receipt,is_closed=lambda: True)
        installed = ET.parse(saved)
        self.assertEqual(result['playlists'],{'After':2})
        self.assertEqual(len(installed.findall('./COLLECTION/ENTRY')),2)
        self.assertEqual(dj.entry_signature(installed.find('./COLLECTION/ENTRY')),dj.entry_signature(previous))
        self.assertEqual(dj.load(receipt)['reused_library_aliases'][0]['saved_key'],batch.location_key(previous))

    def test_recheck_filename_collision_requires_the_same_recording(self):
        prepared = audio(self.root/'staged.wav',seed=23)
        existing = audio(self.root/'existing.wav',seed=23,gain=.75)
        collection = self.root/'collection.nml'
        ET.ElementTree(nml([entry(existing)])).write(collection)
        track = {'staged':str(prepared),'prepared_sha256':dj.sha(prepared),'title':'Fixture'}
        match = dj.recheck_library_collision(track,existing,collection)
        self.assertTrue(match['verified_filename_collision'])
        self.assertEqual(match['sha256'],dj.sha(existing))
        audio(existing,seed=31)
        self.assertIsNone(dj.recheck_library_collision(track,existing,collection))

    def test_saved_verification_detects_cue_drift(self):
        saved, playlist, receipt = self.setup_install()
        batch.install([playlist], saved, '01-2026', receipt, is_closed=lambda: True)
        root = ET.parse(saved)
        root.find('./COLLECTION/ENTRY[2]/CUE_V2[@TYPE="5"]').set('LEN', '5')
        root.write(saved)
        with self.assertRaisesRegex(ValueError, 'metadata differs'):
            batch.verify_install(receipt)

    def test_existing_playlist_subsequence_and_revision(self):
        saved, playlist, _ = self.setup_install()
        original = dj.entry_path(ET.parse(saved).find('./COLLECTION/ENTRY'))
        a = [{'staged': original, 'intake': {'action': 'reuse'}}]
        tree = ET.parse(saved).getroot()
        self.assertEqual(batch.playlist_status('Before', a, tree), 'already_imported')
        self.assertEqual(batch.playlist_status('Before', a + a, tree), 'review_revision')
        node = tree.find('.//NODE[@TYPE="PLAYLIST"]')
        node.find('PLAYLIST').append(copy.deepcopy(node.find('PLAYLIST/ENTRY')))
        self.assertEqual(batch.playlist_status('Before', a, tree), 'covered_by_existing')

    def test_staging_reuses_one_copy_across_playlists(self):
        sources = [self.root/'Export 1', self.root/'Export 2']
        rows = {}
        for source in sources:
            (source/'PIONEER/rekordbox').mkdir(parents=True)
            (source/'PIONEER/rekordbox/export.pdb').write_bytes(b'fixture')
            path = audio(source/'Contents/song.wav')
            rows[source] = [{'track_id': 1, 'order': 1, 'title': 'Song',
                             'original_filename': path.name, 'source': str(path), 'analyze_path': ''}]
        library = self.root/'Library'
        library.mkdir()
        audio(library/'Another Song.wav', seed=8)
        collection = self.root/'collection.nml'
        ET.ElementTree(nml([])).write(collection)
        job = self.root/'job'
        work = self.root/'work'
        work.mkdir()
        with patch.object(dj, 'source_playlist', side_effect=lambda root: (root.name, rows[root])), patch.object(dj, 'read_source_analysis'):
            plan = batch.batch_stage(sources, job, work, library, collection)
        self.assertEqual(len(plan['files']), 1)
        self.assertEqual(len(plan['playlists']), 2)
        self.assertEqual(sorted(x.name for x in (work/'songs-list').iterdir()), ['song.wav'])
        self.assertEqual(batch.batch_stage(sources, job, work, library, collection), plan)

    def test_validate_prepare_install_and_verify_batch(self):
        saved, _, receipt = self.setup_install()
        workspace = self.root/'batch'
        child = workspace/'New Selections'
        library = self.root/'Library'
        library.mkdir()
        audio(library/'Not the same recording.wav', seed=11)
        original = audio(self.root/'original.wav', seed=22, mik=False)
        staged = audio(self.root/'New Selection.wav', seed=22, gain=.8)
        source_row = dict(track_id=1, order=1, title='New Selection', original_filename=original.name,
                          source=str(original), source_sha256=dj.sha(original), staged=str(staged),
                          intake={'action':'process'})
        dj.write(child/'manifest.json', {'tracks':[source_row], 'playlist_name':'New Selections',
                 'status':'awaiting_manual_pn_mik'})
        dj.write(workspace/'batch.json', {'playlists':[{'job':str(child), 'name':'New Selections',
                 'status':'awaiting_manual_pn_mik'}]})
        # This fixture supplies the converter's output, with real WAV and NML checks downstream.
        conversion=child/'source-conversion'
        conversion.mkdir()
        ET.ElementTree(nml([entry(staged)], name='New Selections')).write(conversion/'playlist.nml')
        updates = []
        def record(**update):
            updates.append(update)
        self.assertEqual(batch.batch_validate(workspace,progress=record)['playlists'][0]['status'], 'ready_for_promotion')
        report=batch.prepare_batch(workspace, library, saved, index=self.root/'index',progress=record)
        self.assertEqual(report['playlists'][0]['status'], 'audio_prepared')
        result=batch.install(batch.nmls_for_batch(workspace), saved, '01-2026', receipt, is_closed=lambda: True,
                             progress=record)
        self.assertEqual(result['playlists'], {'New Selections':1})
        self.assertEqual(result['manual_check'], 'pending')
        self.assertTrue((library/'New Selection.wav').is_file())
        showed_track = {u['title'] for u in updates if u.get('done') == 0 and u.get('total') == 1}
        self.assertEqual(showed_track,{'Verifying Platinum Notes and Mixed In Key','Checking tracks before import',
                                       'Adding verified audio to GIG_Music','Linking tracks in Traktor'})
