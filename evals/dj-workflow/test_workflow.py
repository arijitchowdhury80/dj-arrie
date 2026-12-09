"""Isolated v0.1 regressions: no live music or production collection mutations."""
import copy, importlib.util, json, shutil, stat, subprocess, tempfile, unittest, wave, zipfile
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import xml.etree.ElementTree as E
import numpy as np
from mutagen.wave import WAVE
from mutagen.id3 import COMM, ID3, TIT2
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('dj', ROOT/'scripts/dj_workflow.py');dj=importlib.util.module_from_spec(spec);spec.loader.exec_module(dj)

def audio(path, seed=1, seconds=6, gain=1, delay=0, mik=True):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);rng=np.random.default_rng(seed);n=int(seconds*8000);t=np.arange(n)/8000
 noise=np.convolve(rng.normal(size=n),np.ones(4)/4,mode='same');signal=.2*noise*(.6+.3*np.sin(t*2))
 samples=np.concatenate([np.zeros(delay),signal*gain]);samples=(np.clip(samples,-.99,.99)*32767).astype('<i2')
 with wave.open(str(path),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(samples.tobytes())
 if mik:
  tags=WAVE(path);tags.add_tags();tags.tags.add(COMM(encoding=3,lang='eng',desc='',text=['9A - 7']));tags.save()
 return path

def entry(path, cue=100, slots=(0,), grid=20, bpm=120):
 e=E.Element('ENTRY',TITLE=Path(path).stem);parts=Path(path).parts
 E.SubElement(e,'LOCATION',DIR='/' + ''.join(':'+s+'/' for s in parts[3:-1])+':',FILE=Path(path).name,VOLUME=parts[2],VOLUMEID=parts[2]);E.SubElement(e,'INFO',COMMENT='9A - 7');E.SubElement(e,'TEMPO',BPM=str(bpm));E.SubElement(e,'CUE_V2',TYPE='4',HOTCUE='-1',NAME='Grid',START=str(grid),LEN='0')
 for slot in slots:E.SubElement(e,'CUE_V2',TYPE='0',HOTCUE=str(slot),NAME='',START=str(cue+slot*100),LEN='0')
 return e

def nml(entries,name='Fixture playlist'):
 root=E.Element('NML',VERSION='19');col=E.SubElement(root,'COLLECTION',ENTRIES=str(len(entries)))
 for e in entries:col.append(copy.deepcopy(e))
 node=E.SubElement(E.SubElement(root,'PLAYLISTS'),'NODE',TYPE='PLAYLIST',NAME=name);pl=E.SubElement(node,'PLAYLIST',ENTRIES=str(len(entries)))
 for e in entries:E.SubElement(E.SubElement(pl,'ENTRY'),'PRIMARYKEY',TYPE='TRACK',KEY=dj.file_key(dj.entry_path(e)))
 return root

class WorkflowEvals(unittest.TestCase):
 def setUp(self):
  sandbox=ROOT/'output/skill-eval-sandboxes';sandbox.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=sandbox);self.root=Path(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def test_mp3_encoder_header_failure_can_read_id3_and_decode(self):
  import imageio_ffmpeg
  source=audio(self.root/'fixture.wav')
  mp3=self.root/'fixture.mp3'
  subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-i',str(source),str(mp3)],check=True)
  tags=ID3(mp3)
  tags.add(TIT2(encoding=3,text=['Test track']))
  tags.add(COMM(encoding=3,lang='eng',desc='',text=['3B - 6']))
  tags.save()
  expected=dj.decoded_audio_hash(mp3)
  with patch('mutagen.File',side_effect=UnicodeDecodeError('ascii',b'\xcd',0,1,'invalid encoder identifier')):
   self.assertEqual(dj.audio_info(mp3)['mik'],'3B - 6')
   self.assertEqual(dj.audio_info(mp3)['title'],'Test track')
   self.assertEqual(dj.decoded_audio_hash(mp3),expected)
 def fixture_zip(self,names=('96.Test.wav',)):
  source=self.root/'payload'/'Export';(source/'PIONEER/rekordbox').mkdir(parents=True);(source/'PIONEER/rekordbox/export.pdb').write_bytes(b'fixture adapter; not a real PDB')
  for i,name in enumerate(names):audio(source/'Contents'/'Artist'/name,seed=i+1)
  scratch=self.root/'scratch';scratch.mkdir();archive=scratch/'input.zip'
  with zipfile.ZipFile(archive,'w') as z:
   for p in source.rglob('*'):
    if p.is_file():z.write(p,p.relative_to(source.parent))
  def reader(root,selection):
   rows=[dict(order=i+1,track_id=i+1,original_filename=n,title=Path(n).stem,source=str(root/'Contents/Artist'/n),analyze_path='') for i,n in enumerate(names)]
   return 'Fixture playlist',rows
  return archive,reader
 def test_working_folder_and_flattened_copies(self):
  archive,reader=self.fixture_zip();digest=dj.sha(archive);m=dj.stage(archive,self.root/'job',reader=reader)
  self.assertEqual(Path(m['staging_folder']),archive.parent/'songs-list');self.assertTrue((archive.parent/'Export/PIONEER/rekordbox/export.pdb').exists());self.assertEqual(dj.sha(archive),digest);self.assertEqual(dj.sha(m['tracks'][0]['staged']),m['tracks'][0]['source_sha256']);self.assertEqual(m['status'],'awaiting_manual_pn_mik');self.assertFalse((self.root/'job/playlist.nml').exists())
 def test_filename_map_preserves_two_colliding_source_tracks(self):
  archive,reader=self.fixture_zip(('101.Jhoom Barabar Jhoom.wav','Jhoom Barabar Jhoom.wav'))
  filename_map=self.root/'filename-map.json'
  dj.write(filename_map,{'1':'Jhoom Barabar Jhoom (101 BPM).wav','2':'Jhoom Barabar Jhoom (129 BPM).wav'})
  manifest=dj.stage(archive,self.root/'job',reader=reader,filename_map=filename_map)
  rows=manifest['tracks']
  self.assertEqual([r['track_id'] for r in rows],[1,2])
  self.assertEqual([Path(r['staged']).name for r in rows],['Jhoom Barabar Jhoom (101 BPM).wav','Jhoom Barabar Jhoom (129 BPM).wav'])
  self.assertEqual([dj.sha(r['staged']) for r in rows],[r['source_sha256'] for r in rows])
  self.assertNotEqual(rows[0]['source_sha256'],rows[1]['source_sha256'])
 def test_intake_delta_skips_ready_duplicates_and_preserves_order(self):
  archive,reader=self.fixture_zip(('Repeat.wav','New.wav'))
  library=self.root/'library';library.mkdir()
  reused=audio(library/'Different library name.wav',seed=1,gain=.8)
  same_title_wrong_tune=audio(library/'New.wav',seed=9)
  saved=self.root/'test-collection.nml';E.ElementTree(nml([entry(reused,cue=300)])).write(saved)
  saved_signature=dj.sha(saved)
  original_signature=dj.sha(reused)
  job=self.root/'job'
  m=dj.stage(archive,job,reader=reader,library=library,collection=saved)
  self.assertEqual(m['intake_counts'],{'reuse':1,'process':1,'review':0})
  self.assertEqual([r['track_id'] for r in m['tracks']],[1,2])
  self.assertEqual(Path(m['tracks'][0]['staged']),reused)
  self.assertEqual([p.name for p in Path(m['staging_folder']).iterdir()],['New.wav'])
  self.assertTrue(same_title_wrong_tune.exists())
  new=Path(m['tracks'][1]['staged']);audio(new.with_name('New_PN.wav'),seed=2,gain=.9)
  plan=dj.finish_plan(job)
  self.assertEqual(plan['status'],'ready_for_promotion')
  self.assertTrue(plan['rows'][0]['intake_reuse'])
  self.assertEqual(dj.promote(job)['status'],'ready_for_duplicate_audit')
  dj.clean_prepared(job)
  self.assertEqual(dj.sha(reused),original_signature)
  self.assertEqual([p.name for p in (job/'original-staged-backup').iterdir()],['New.wav'])
  (job/'source-conversion').mkdir()
  E.ElementTree(nml([entry(reused,cue=100),entry(new,cue=250)])).write(job/'source-conversion/playlist.nml')
  dj.audit_library(job,library,saved)
  decisions=job/'intake-decisions.json'
  dj.write(decisions,[dict(track_id=1,action='reuse',path=str(reused),metadata='preserve'),
                      dict(track_id=2,action='add',filename='New verified.wav',metadata='source')])
  dj.prepare_final(job,decisions)
  with patch.object(dj.os, 'link', side_effect=OSError('simulated stop before publishing audio')):
   with self.assertRaisesRegex(OSError, 'simulated stop'):
    dj.apply_plan(job)
  self.assertFalse((library/'New verified.wav').exists())
  self.assertEqual(dj.sha(saved),saved_signature)
  dj.apply_plan(job)
  result=dj.verify_final(job)
  self.assertEqual(result['tracks'],2)
  self.assertTrue(result['order_matches'])
  self.assertEqual([r['path'] for r in result['rows']],[str(reused),str(library/'New verified.wav')])
  self.assertEqual(dj.sha(saved),saved_signature)
  self.assertEqual(dj.sha(reused),original_signature)
 def test_intake_holds_verified_duplicate_without_mik_for_review(self):
  archive,reader=self.fixture_zip(('Repeat.wav',))
  library=self.root/'library';library.mkdir()
  audio(library/'Existing untagged.wav',seed=1,mik=False)
  job=self.root/'job';m=dj.stage(archive,job,reader=reader,library=library)
  self.assertEqual(m['status'],'awaiting_intake_review')
  self.assertEqual(m['intake_counts'],{'reuse':0,'process':0,'review':1})
  self.assertFalse(list(Path(m['staging_folder']).iterdir()))
  self.assertEqual(dj.finish_plan(job)['status'],'blocked')
 def test_intake_holds_matching_timing_variant_and_rejects_same_title_edit(self):
  archive,reader=self.fixture_zip(('Timing.wav','Other.wav'))
  library=self.root/'library';library.mkdir()
  shifted=audio(library/'Timing - (example.com).wav',seed=1,gain=.8,delay=4800)
  audio(library/'Other.wav',seed=9,delay=4800)
  m=dj.stage(archive,self.root/'job',reader=reader,library=library)
  self.assertEqual(m['intake_counts'],{'reuse':0,'process':1,'review':1})
  decision=m['tracks'][0]['intake']
  self.assertEqual(Path(decision['path']),shifted)
  self.assertEqual(decision['evidence']['offset_ms'],600)
  self.assertTrue(decision['evidence']['timing_review_required'])
  self.assertEqual([p.name for p in Path(m['staging_folder']).iterdir()],['Other.wav'])
 def test_meaningful_numbers_and_versions(self):
  for name in ['Song Part-1.mp3','12 Months.mp3','Naag 2.mp3','3 Shaukk.mp3','DJ Artist - Remix (Extended).mp3']:
   self.assertEqual(dj.clean_name(name),name)
  self.assertEqual(dj.clean_name('1 First Dance.mp3',preserve_order=True),'1 First Dance.mp3')
 def test_cleanup_prefixes_punctuation_unicode(self):
  self.assertEqual(dj.clean_name('96.Gasolina_PN.mp3'),'Gasolina.mp3');self.assertEqual(dj.clean_name('130 Stree 2.mp3'),'Stree 2.mp3');self.assertEqual(dj.clean_name('cg-Shaam Shaandaar-1-3.mp3'),'Shaam Shaandaar.mp3');self.assertEqual(dj.clean_name('A.R. Rahman, Beyoncé.mp3'),'A R Rahman Beyoncé.mp3')
 def test_confirmed_letter_codes_across_bundled_cleaners(self):
  cases={'ad-Gur Nalo Ishq Mitha.mp3':'Gur Nalo Ishq Mitha.mp3',
         'ai-Ude Dil Befikre.mp3':'Ude Dil Befikre.mp3',
         'aw-Ghungroo War.mp3':'Ghungroo War.mp3',
         'ax-Disco Deewane.mp3':'Disco Deewane.mp3',
         'bc-Gallan Goodiyaan.mp3':'Gallan Goodiyaan.mp3',
         'bz-I Hate Luv Storys -4.mp3':'I Hate Luv Storys.mp3',
         'cb-Lat Lag Gayee (Race 2)-1-1.mp3':'Lat Lag Gayee (Race 2).mp3',
         'cc-Subha Hone Na De 2.mp3':'Subha Hone Na De 2.mp3',
         'ck-Befikra -1.mp3':'Befikra.mp3',
         'cm-Laila Main Laila - Raees-12.mp3':'Laila Main Laila - Raees.mp3',
         'AP Dhillon - Bora Bora.mp3':'AP Dhillon - Bora Bora.mp3',
         'AP-Song.mp3':'AP-Song.mp3','DJ-Song.mp3':'DJ-Song.mp3',
         'AD-Song.mp3':'AD-Song.mp3','zz-Unknown Artist.mp3':'zz-Unknown Artist.mp3'}
  paths=[ROOT/'scripts/dj_workflow.py',*sorted((ROOT/'skills').glob('dj-*/scripts/dj_workflow.py'))]
  for path in paths:
   spec=importlib.util.spec_from_file_location('cleaner_under_test',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
   for original,expected in cases.items():
    with self.subTest(path=str(path),original=original):self.assertEqual(module.clean_name(original),expected)
  spec=importlib.util.spec_from_file_location('standalone_cleaner',ROOT/'scripts/clean_audio_filenames.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  for original,expected in cases.items():
   self.assertEqual(module.clean_stem(Path(original).stem)+'.mp3',expected)
 def test_letter_prefix_collision_prevents_flattening(self):
  archive,reader=self.fixture_zip(('aw-Ghungroo.wav','Ghungroo.wav'))
  with self.assertRaisesRegex(ValueError,'collision'):dj.stage(archive,self.root/'job',reader=reader)
  self.assertFalse((archive.parent/'songs-list').exists());self.assertTrue(archive.exists())
 def test_collision_prevents_flattening(self):
  archive,reader=self.fixture_zip(('96.Test.wav','130.Test.wav'))
  with self.assertRaisesRegex(ValueError,'collision'):dj.stage(archive,self.root/'job',reader=reader)
  self.assertFalse((archive.parent/'songs-list').exists());self.assertTrue(archive.exists())
 def test_zip_traversal_rejected_before_writes(self):
  for name in ['../escape','/absolute','C:/escape','a\\escape']:
   archive=self.root/'bad.zip'
   with zipfile.ZipFile(archive,'w') as z:z.writestr(name,b'x')
   with self.assertRaises(ValueError):dj.safe_extract(archive,self.root/'extract')
   self.assertFalse((self.root/'extract').exists())
 def test_zip_symlink_rejected(self):
  archive=self.root/'bad.zip';info=zipfile.ZipInfo('link');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
  with zipfile.ZipFile(archive,'w') as z:z.writestr(info,'/outside')
  with self.assertRaises(ValueError):dj.safe_extract(archive,self.root/'extract')
 def test_zip_case_collision_rejected(self):
  archive=self.root/'bad.zip'
  with zipfile.ZipFile(archive,'w') as z:z.writestr('A.mp3',b'a');z.writestr('a.mp3',b'b')
  with self.assertRaises(ValueError):dj.safe_extract(archive,self.root/'extract')
 def test_source_mutation_blocks_copy(self):
  src=self.root/'x';src.write_bytes(b'old');digest=dj.sha(src);src.write_bytes(b'new')
  with self.assertRaises(ValueError):dj.copy_exclusive(src,self.root/'out',digest)
  self.assertFalse((self.root/'out').exists())
 def test_copy_never_overwrites(self):
  src=self.root/'x';src.write_bytes(b'new');target=self.root/'out';target.write_bytes(b'old')
  with self.assertRaises(ValueError):dj.copy_exclusive(src,target,dj.sha(src))
  self.assertEqual(target.read_bytes(),b'old')
 def test_processed_audio_gain_and_measured_delay(self):
  a=audio(self.root/'a.wav');b=audio(self.root/'b.wav',gain=.7,delay=104)
  ev=dj.compare_audio(dj.features(a,self.root/'cache'),dj.features(b,self.root/'cache'))
  self.assertTrue(ev['supported']);self.assertAlmostEqual(ev['offset_ms'],13,places=2)
 def test_different_recording_not_reused(self):
  a=audio(self.root/'a.wav',seed=1);b=audio(self.root/'b.wav',seed=55)
  self.assertFalse(dj.compare_audio(dj.features(a,self.root/'cache'),dj.features(b,self.root/'cache'))['supported'])
 def pn_job(self,seconds=6,mik=True):
  original=audio(self.root/'songs/1 First Dance.wav');pn=audio(self.root/'songs/1 First Dance_PN.wav',seconds=seconds,mik=mik);job=self.root/'job';dj.adopt_folder(original.parent,job);return original,pn,job
 def test_damaged_pn_blocks_batch_without_mutation(self):
  original,pn,job=self.pn_job(seconds=.1);before=dj.sha(original);plan=dj.finish_plan(job)
  self.assertEqual(plan['status'],'blocked');self.assertEqual(dj.sha(original),before)
  with self.assertRaises(ValueError):dj.promote(job)
  self.assertTrue(pn.exists())
 def test_missing_mik_is_not_exclusion(self):
  original,pn,job=self.pn_job(mik=False);plan=dj.finish_plan(job);self.assertEqual(plan['status'],'blocked');self.assertEqual(len(plan['rows']),1);self.assertTrue(pn.exists());self.assertTrue(original.exists())
 def test_pn_only_cleanup_preserves_original_and_order(self):
  original,pn,job=self.pn_job(mik=False);old=dj.sha(original);processed=dj.sha(pn);self.assertEqual(dj.finish_plan(job,pn_only=True)['status'],'ready_for_promotion');m=dj.promote(job)
  self.assertEqual(dj.sha(original),processed);self.assertEqual(dj.sha(job/'original-staged-backup'/original.name),old);self.assertEqual(m['status'],'awaiting_manual_mik');self.assertFalse(pn.exists())
 def test_explicit_original_fallback_keeps_track(self):
  original,pn,job=self.pn_job(mik=False);pn.unlink();plan=dj.finish_plan(job,allow_original=[1]);self.assertEqual(plan['status'],'ready_for_promotion');m=dj.promote(job);self.assertEqual(len(m['tracks']),1)
 def test_close_vs_major_cues(self):
  p=self.root/'x.wav';a=entry(p,cue=100);b=entry(p,cue=125);c=entry(p,cue=20000)
  self.assertEqual(dj.cue_comparison(a,b)['severity'],'close');self.assertEqual(dj.cue_comparison(a,c)['severity'],'major')
 def test_grid_conflict_reported_with_matching_cues(self):
  p=self.root/'x.wav';a=entry(p,bpm=120);b=entry(p,bpm=60,grid=800);r=dj.cue_comparison(a,b)
  self.assertEqual(r['severity'],'close');self.assertNotEqual(r['existing_bpm'],r['incoming_bpm']);self.assertNotEqual(r['existing_grids'],r['incoming_grids'])
 def test_kaanta_merge_never_replaces_hotcue_one_or_grid(self):
  p=self.root/'x.wav';old=entry(p,cue=255);incoming=entry(p,cue=1000,slots=range(8));merged=dj.merge_entry(old,incoming,range(1,8),[0],25)
  self.assertTrue(all(dj.entry_signature(q) in [dj.entry_signature(x) for x in merged] for q in old));self.assertEqual(len(dj.cue_rows(merged)),9);self.assertEqual(len([q for q in merged if q.get('HOTCUE')=='0']),1)
  with self.assertRaises(ValueError):dj.merge_entry(old,incoming,[0],[],25)
 def full_fixture(self):
  job=self.root/'job';library=self.root/'library';library.mkdir();source=audio(self.root/'source/Track.wav');staged=audio(self.root/'songs-list/Track.wav');oldfile=audio(library/'Existing Different Name.wav');collection=self.root/'collection.nml';E.ElementTree(nml([entry(oldfile,cue=300)])).write(collection)
  row=dict(order=1,track_id=10,title='Track',original_filename='Track.wav',source=str(source),staged=str(staged),source_sha256=dj.sha(source),prepared_sha256=dj.sha(staged),missing_mik_approved=False)
  dj.write(job/'manifest.json',dict(version='0.1.0',status='ready_for_duplicate_audit',source_export=str(source.parent),playlist_name='Fixture playlist',staging_folder=str(staged.parent),tracks=[row]));(job/'source-conversion').mkdir();E.ElementTree(nml([entry(staged,cue=100)])).write(job/'source-conversion/playlist.nml');return job,library,collection,oldfile,staged
 def test_audit_is_read_only_and_preserved_entry_survives(self):
  job,lib,col,old,staged=self.full_fixture();hashes={str(p):dj.sha(p) for p in [col,old,staged]};audit=dj.audit_library(job,lib,col);self.assertTrue(audit['rows'][0]['candidates'][0]['evidence']['supported']);self.assertFalse((job/'playlist.nml').exists())
  for p,h in hashes.items():self.assertEqual(dj.sha(p),h)
  decisions=job/'user-decisions.json';dj.write(decisions,[dict(track_id=10,action='reuse',path=str(old),metadata='preserve')]);dj.prepare_final(job,decisions)
  self.assertTrue((job/'Fixture playlist.nml').is_file());self.assertEqual(dj.load(job/'manifest.json')['playlist_nml'],'Fixture playlist.nml')
  done=dj.apply_plan(job);self.assertEqual(done['reused'],1);self.assertEqual(dj.sha(col),hashes[str(col)]);self.assertTrue(staged.exists());self.assertEqual(dj.verify_final(job)['tracks'],1)
  (job/'Fixture playlist.nml').rename(job/'playlist.nml');m=dj.load(job/'manifest.json');m.pop('playlist_nml');dj.write(job/'manifest.json',m);self.assertEqual(dj.verify_final(job)['tracks'],1)
  with self.assertRaises(ValueError):dj.apply_plan(job)
 def test_playlist_filename_sanitizes_separators_and_rejects_unsafe_names(self):
  self.assertEqual(dj.playlist_nml_filename('Bengali / Bollywood: 2027'),'Bengali _ Bollywood_ 2027.nml')
  for name in ('..', '.hidden', 'x'*256):
   with self.assertRaises(ValueError):dj.playlist_nml_filename(name)
 def test_new_copy_keeps_staging_and_target_collision_blocks(self):
  job,lib,col,old,staged=self.full_fixture();dj.audit_library(job,lib,col);decision=job/'user-decisions.json';dj.write(decision,[dict(track_id=10,action='add',metadata='source')]);dj.prepare_final(job,decision);existing=dj.sha(old);dj.apply_plan(job);self.assertTrue(staged.exists());self.assertEqual(dj.sha(lib/'Track.wav'),dj.sha(staged));self.assertEqual(dj.sha(old),existing)
 def test_changed_collection_stops_before_copy(self):
  job,lib,col,old,staged=self.full_fixture();dj.audit_library(job,lib,col);decision=job/'user-decisions.json';dj.write(decision,[dict(track_id=10,action='add',metadata='source')]);dj.prepare_final(job,decision);col.write_bytes(col.read_bytes()+b'\n')
  with self.assertRaises(ValueError):dj.apply_plan(job)
  self.assertFalse((lib/'Track.wav').exists())
 def test_partial_journal_requires_reconciliation(self):
  job,lib,col,old,staged=self.full_fixture();dj.audit_library(job,lib,col);decision=job/'user-decisions.json';dj.write(decision,[dict(track_id=10,action='add',metadata='source')]);dj.prepare_final(job,decision);dj.write(job/'apply-journal.json',[{'status':'copy_started'}])
  with self.assertRaisesRegex(ValueError,'Partial'):dj.apply_plan(job)
  self.assertFalse((lib/'Track.wav').exists())

 def test_corrupted_zip_name_requires_unique_full_path_and_duration(self):
  root=self.root/'Export';(root/'PIONEER/rekordbox').mkdir(parents=True);(root/'PIONEER/rekordbox/export.pdb').write_bytes(b'fixture')
  canonical='¥$ – CARNIVAL-1.wav';actual=audio(root/'Contents/Artist'/'¥� – CARNIVAL-1.wav')
  track=SimpleNamespace(id=7,filename=canonical,file_path='/Contents/Artist/'+canonical,duration=6,title='CARNIVAL',analyze_path='')
  database=SimpleNamespace(playlist_tree=[SimpleNamespace(id=1,name='Fixture',is_folder=False)],playlist_entries=[SimpleNamespace(playlist_id=1,track_id=7,entry_index=0)],tracks=[track])
  fake=SimpleNamespace(Database=SimpleNamespace(from_file=lambda p:database))
  with patch.dict('sys.modules',{'rekordbox_pdb':fake}):
   name,rows=dj.source_playlist(root);self.assertEqual(rows[0]['source'],str(actual));self.assertIn('replacement',rows[0]['source_path_recovery'])
   audio(root/'Contents/Artist'/'�$ – CARNIVAL-1.wav')
   with self.assertRaisesRegex(ValueError,'ambiguous'):dj.source_playlist(root)
 def test_cleanup_keeps_event_order_and_updates_mapping(self):
  original,pn,job=self.pn_job();dj.finish_plan(job);dj.promote(job);result=dj.clean_prepared(job,preserve_order=True);self.assertEqual(result['tracks'],1);self.assertTrue(original.exists());self.assertEqual(dj.load(job/'manifest.json')['tracks'][0]['staged'],str(original))
 def test_prepared_target_collision_stops_before_mutation(self):
  job,lib,col,old,staged=self.full_fixture();dj.audit_library(job,lib,col);decision=job/'user-decisions.json';dj.write(decision,[dict(track_id=10,action='add',metadata='source')]);dj.prepare_final(job,decision);target=lib/'Track.wav';target.write_bytes(b'other recording')
  with self.assertRaises(ValueError):dj.apply_plan(job)
  self.assertEqual(target.read_bytes(),b'other recording');self.assertTrue(staged.exists())

 def test_explicit_original_overrides_damaged_pn_without_deleting_it(self):
  original,pn,job=self.pn_job(seconds=.1,mik=False);before=dj.sha(original);plan=dj.finish_plan(job,allow_original=[1]);self.assertEqual(plan['status'],'ready_for_promotion');dj.promote(job);self.assertEqual(dj.sha(original),before);self.assertTrue(pn.exists())

 def test_changed_reference_stops_pn_before_mutation(self):
  original,pn,job=self.pn_job();original.write_bytes(b'replaced externally')
  with self.assertRaisesRegex(ValueError,'Reference source changed'):dj.finish_plan(job)
  self.assertTrue(pn.exists())

 def test_expanded_review_checks_more_windows_instead_of_lowering_threshold(self):
  a=audio(self.root/'a.wav');b=audio(self.root/'b.wav',gain=.7,delay=104);real=dj.compare_audio;calls=[]
  def screened(x,y):
   result=real(x,y);calls.append(len(x['windows']))
   if len(x['windows'])==3:
    result['supported']=False;result['checks'][0]['correlation']=.69
   return result
  with patch.object(dj,'compare_audio',side_effect=screened):result=dj.compare_paths(a,b,self.root/'cache')
  self.assertTrue(result['supported']);self.assertEqual(calls,[3,11]);self.assertIn('screening_evidence',result)

 def test_legacy_cache_layout_is_normalized_once(self):
  path=audio(self.root/'long.wav',seconds=20);cache=self.root/'cache';first=dj.features(path,cache);target=cache/(dj.sha(path)+'.npz');data=dict(first);data['starts']=np.array([int(int(data['samples'])*f) for f in [.2,.5,.8]]);np.savez_compressed(target,**data);before=dj.sha(path);current=dj.features(path,cache)
  self.assertEqual(list(current['starts']),[int((int(current['samples'])-24000)*f) for f in [.2,.5,.8]]);self.assertTrue((cache/(dj.sha(path)+'-legacy.npz')).exists());self.assertEqual(dj.sha(path),before)
  with patch.object(dj.subprocess,'run',side_effect=AssertionError('must reuse canonical cache')):dj.features(path,cache)
 def test_index_hash_cannot_bypass_changed_file_stat(self):
  path=audio(self.root/'a.wav');st=path.stat();digest=dj.sha(path);path.write_bytes(path.read_bytes()+b'changed')
  with self.assertRaisesRegex(ValueError,'Indexed file changed'):dj.features(path,self.root/'cache',known_hash=digest,expected_stat=(st.st_size,st.st_mtime_ns))
 def index_fixture(self):
  spec=importlib.util.spec_from_file_location('indexer',ROOT/'scripts/index_gig_music.py');indexer=importlib.util.module_from_spec(spec);spec.loader.exec_module(indexer);indexer.PROJECT=self.root
  lib=self.root/'library';file=audio(lib/'track.wav');collection=self.root/'collection.nml';E.ElementTree(nml([entry(file)])).write(collection);return indexer,lib,collection,self.root/'index',file
 def test_index_refresh_reuses_unchanged_tags_and_cues(self):
  indexer,lib,col,index,file=self.index_fixture();before=dj.sha(file);first=indexer.refresh(lib,col,index);self.assertEqual(first['new_files_indexed'],1);self.assertEqual(first['collection_entries_indexed'],1)
  with patch.object(indexer,'read_metadata',side_effect=AssertionError('must reuse unchanged tags')):second=indexer.refresh(lib,col,index)
  self.assertEqual(second['unchanged_files_reused'],1);self.assertEqual(second['changed_files_refreshed'],0);self.assertFalse(second['collection_changed']);self.assertEqual(dj.sha(file),before)
 def test_index_refreshes_collection_without_rereading_audio_tags(self):
  indexer,lib,col,index,file=self.index_fixture();indexer.refresh(lib,col,index);E.ElementTree(nml([entry(file,cue=2500)])).write(col)
  self.assertFalse((index/'files.jsonl').exists())
  with patch.object(indexer,'read_metadata',side_effect=AssertionError('audio tags unchanged')):second=indexer.refresh(lib,col,index,export_jsonl=True)
  self.assertTrue(second['collection_changed']);self.assertEqual(second['unchanged_files_reused'],1)
  data=[json.loads(line) for line in (index/'files.jsonl').read_text().splitlines()];self.assertTrue(any(q['START']=='2500' for q in data[0]['traktor_entries'][0]['cues']))

 def test_audit_uses_incremental_index_and_shared_audio_cache(self):
  job,lib,col,old,staged=self.full_fixture();spec=importlib.util.spec_from_file_location('indexer',ROOT/'scripts/index_gig_music.py');indexer=importlib.util.module_from_spec(spec);spec.loader.exec_module(indexer);indexer.PROJECT=self.root;index=self.root/'index';indexer.refresh(lib,col,index);dj.features(staged,index/'audio-cache');dj.features(old,index/'audio-cache')
  def refresh_command(command,**kwargs):
   self.assertTrue(str(command[1]).endswith('index_gig_music.py'));indexer.refresh(lib,col,index);return SimpleNamespace(returncode=0)
  with patch.object(indexer,'read_metadata',side_effect=AssertionError('must reuse indexed unchanged library tags')),patch.object(dj.subprocess,'run',side_effect=refresh_command):result=dj.audit_library(job,lib,col,index=index)
  self.assertEqual(result['index'],str(index));self.assertTrue(result['rows'][0]['candidates'][0]['evidence']['supported'])
 def test_index_rejects_different_library_root(self):
  indexer,lib,col,index,file=self.index_fixture();indexer.refresh(lib,col,index);other=self.root/'other-library';other.mkdir()
  with self.assertRaisesRegex(ValueError,'different library root'):indexer.refresh(other,col,index)

 def test_opening_trim_preserves_grid_phase_and_clamps_only_point_cue(self):
  grid=E.Element('CUE_V2',TYPE='4',START='7',HOTCUE='-1');note=dj.shift_source_marker(grid,-13,120);self.assertAlmostEqual(float(grid.get('START')),1994);self.assertEqual(note['measured_start_ms'],-6)
  point=E.Element('CUE_V2',TYPE='0',START='7',HOTCUE='7');dj.shift_source_marker(point,-13,120);self.assertEqual(float(point.get('START')),0)
  loop=E.Element('CUE_V2',TYPE='5',START='7',HOTCUE='0',LEN='2000')
  with self.assertRaises(ValueError):dj.shift_source_marker(loop,-13,120)
  with self.assertRaises(ValueError):dj.shift_source_marker(E.Element('CUE_V2',TYPE='0',START='0'),-100,120)

 def test_reused_unregistered_file_can_use_verified_prepared_mik_comment(self):
  job,lib,col,old,staged=self.full_fixture();tags=WAVE(old);tags.tags.delall('COMM');tags.save();E.ElementTree(nml([])).write(col);before=dj.sha(old);dj.audit_library(job,lib,col);decisions=job/'user-decisions.json';dj.write(decisions,[dict(track_id=10,action='reuse',path=str(old),metadata='source')]);dj.prepare_final(job,decisions);report=dj.verify_final(job)
  self.assertEqual(report['status'],'passed');self.assertEqual(len(report['mik_comments_from_prepared_copies']),1);self.assertEqual(dj.sha(old),before)

if __name__=='__main__':unittest.main(verbosity=2)
