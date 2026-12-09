"""Incremental local file/tag + saved Traktor cue/playlist index. Never edits music.

SQLite is authoritative; CSV is a compact export and JSONL is opt-in. Audio features are
content-hash keyed and imported from prior verified comparisons, not recomputed here.
"""
import argparse,csv,datetime,hashlib,json,os,shutil,sqlite3,sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
import xml.etree.ElementTree as ET
from dj_workflow import DEFAULT_LIBRARY, configured_path, read_audio_metadata
import numpy as np
AUDIO={'.mp3','.m4a','.wav','.flac','.aif','.aiff','.aac','.ogg'}
PROJECT=Path(__file__).resolve().parents[1]

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def j(x):return json.dumps(x,ensure_ascii=False)
def identity(stem):
 for suffix,variant in [('-expanded','expanded'),('-legacy','legacy')]:
  if stem.endswith(suffix):return stem[:-len(suffix)],variant
 return stem,'standard'
def location(l):return '/Volumes/'+l.get('VOLUME','')+'/'+ '/'.join([x[1:] if x.startswith(':') else x for x in l.get('DIR','').split('/') if x and x!=':']+[l.get('FILE','')])
def key_path(key):return '/Volumes/'+'/'.join([x[1:] if x.startswith(':') else x for x in key.split('/') if x and x!=':'])
def inside(path,root):
 try:return Path(path).is_relative_to(root)
 except ValueError:return False

def read_metadata(path):
 info,tags,et=read_audio_metadata(path)
 text={}
 for k,v in tags.items():
  if k=='covr' or k.startswith(('APIC','GEOB')) or isinstance(v,bytes):continue
  text[k]=str(v)[:12000]
 return dict(title='; '.join(et.get('title',[])),artist='; '.join(et.get('artist',[])),album='; '.join(et.get('album',[])),genre='; '.join(et.get('genre',[])),duration=float(info.length),sample_rate=getattr(info,'sample_rate',None),channels=getattr(info,'channels',None),bitrate=getattr(info,'bitrate',None),tags=text)

def import_features(index,connection):
 cache=index/'audio-cache';cache.mkdir(exist_ok=True);added=0;errors=[]
 # New audits write straight into the shared cache. Register only new entries.
 known={r[0] for r in connection.execute('SELECT cache_path FROM features')}
 for target in cache.glob('*.npz'):
  if str(target) in known:continue
  try:
   with np.load(target) as data:samples=int(data['samples']);monohash=str(data['mono_hash'])
   digest,variant=identity(target.stem);connection.execute('INSERT OR REPLACE INTO features VALUES (?,?,?,?,?)',(digest,variant,str(target),samples,monohash));added+=1
  except Exception as e:errors.append({'path':str(target),'error':str(e)})
 # v0.1 job caches already use actual file SHA256 names and explicit sample starts.
 for folder in (PROJECT/'output').glob('*/audio-cache'):
  for source in folder.glob('*.npz'):
   target=cache/source.name
   if target.exists():continue
   try:
    with np.load(source) as data:
     required={'windows','starts','samples','envelope','mono_hash'}
     if not required.issubset(data.files):continue
     record={k:data[k] for k in required};samples=int(record['samples']);monohash=str(record['mono_hash'])
    temp=target.with_suffix('.partial');shutil.copyfile(source,temp);temp.replace(target)
    digest,variant=identity(source.stem);connection.execute('INSERT OR REPLACE INTO features VALUES (?,?,?,?,?)',(digest,variant,str(target),samples,monohash));added+=1
   except Exception as e:errors.append({'path':str(source),'error':str(e)})
 return added,errors

def refresh(library,collection,index, *, export_jsonl=False):
 library,collection,index=map(lambda x:Path(x).resolve(),[library,collection,index]);index.mkdir(parents=True,exist_ok=True)
 database=index/'gig-music.sqlite';db=sqlite3.connect(database);db.row_factory=sqlite3.Row
 db.executescript('''
 CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,relative_path TEXT,size INTEGER,mtime_ns INTEGER,sha256 TEXT,extension TEXT,metadata_json TEXT,error TEXT,present INTEGER);
 CREATE INDEX IF NOT EXISTS file_hash ON files(sha256);
 CREATE TABLE IF NOT EXISTS collection_entries(entry_id INTEGER PRIMARY KEY,path TEXT,attributes_json TEXT,info_json TEXT,tempo_json TEXT,cues_json TEXT,entry_xml TEXT);
 CREATE INDEX IF NOT EXISTS cue_path ON collection_entries(path);
 CREATE TABLE IF NOT EXISTS playlist_refs(node_id INTEGER,playlist TEXT,folder_path TEXT,position INTEGER,path TEXT,track_key TEXT);
 CREATE INDEX IF NOT EXISTS reference_path ON playlist_refs(path);
 CREATE TABLE IF NOT EXISTS features(sha256 TEXT,variant TEXT,cache_path TEXT,sample_count INTEGER,decoded_mono_hash TEXT,PRIMARY KEY(sha256,variant));
 CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,value TEXT);
 ''')
 state={r['key']:r['value'] for r in db.execute('SELECT * FROM state')};require_root=state.get('library')
 if require_root and require_root!=str(library):raise ValueError('This index belongs to a different library root')
 existing={r['path']:dict(r) for r in db.execute('SELECT * FROM files')};db.execute('UPDATE files SET present=0');new=changed=unchanged=hashed=seeded=0;breakdown=Counter();paths=[]
 for p in sorted(library.rglob('*')):
  if not p.is_file() or p.suffix.lower() not in AUDIO:continue
  if p.is_symlink():raise ValueError('Library symlink needs explicit review: '+str(p))
  paths.append(p);st=p.stat();previous=existing.get(str(p));relative=str(p.relative_to(library));breakdown['(root)' if p.parent==library else p.relative_to(library).parts[0]]+=1
  if previous and not previous['error'] and previous['size']==st.st_size and previous['mtime_ns']==st.st_mtime_ns:
   db.execute('UPDATE files SET present=1 WHERE path=?',(str(p),));unchanged+=1;continue
  try:metadata=read_metadata(p);error=None
  except Exception as e:metadata={};error=str(e)
  if previous and previous['size']==st.st_size and previous['mtime_ns']==st.st_mtime_ns:
   digest=previous['sha256'];seeded+=1
  else:digest=sha(p);hashed+=1
  after=p.stat()
  if (st.st_size,st.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('File changed while indexing: '+str(p))
  db.execute('INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,1)',(str(p),relative,st.st_size,st.st_mtime_ns,digest,p.suffix.lower(),j(metadata),error))
  changed+=bool(previous);new+=not bool(previous)
  if (new+changed)%500==0:print('Indexed metadata',new+changed,'files',flush=True)
 collection_hash=sha(collection);collection_changed=state.get('collection_sha256')!=collection_hash
 if collection_changed:
  snapshots=index/'collection-snapshots';snapshots.mkdir(exist_ok=True);snapshot=snapshots/(collection_hash+'.nml')
  if not snapshot.exists():shutil.copyfile(collection,snapshot)
  if sha(snapshot)!=collection_hash:raise ValueError('Collection changed during snapshot')
  root=ET.parse(snapshot).getroot();db.execute('DELETE FROM collection_entries');db.execute('DELETE FROM playlist_refs')
  for number,e in enumerate(root.findall('./COLLECTION/ENTRY')):
   l=e.find('LOCATION')
   if l is None:continue
   path=location(l)
   if not inside(path,library):continue
   info=e.find('INFO');tempo=e.find('TEMPO');db.execute('INSERT INTO collection_entries VALUES (?,?,?,?,?,?,?)',(number,path,j(e.attrib),j(info.attrib if info is not None else {}),j(tempo.attrib if tempo is not None else {}),j([q.attrib for q in e.findall('CUE_V2')]),ET.tostring(e,encoding='unicode')))
  node_id=[0]
  def walk(node,parents):
   for child in node:
    if child.tag!='NODE':walk(child,parents);continue
    node_id[0]+=1;number=node_id[0];name=child.get('NAME','');playlist=child.find('PLAYLIST')
    if playlist is not None:
     for pos,member in enumerate(playlist,1):
      key=member.find('PRIMARYKEY')
      if key is None:continue
      raw=key.get('KEY','');path=key_path(raw)
      if inside(path,library):db.execute('INSERT INTO playlist_refs VALUES (?,?,?,?,?,?)',(number,name,' / '.join(parents),pos,path,raw))
    else:walk(child,parents+[name])
  walk(root.find('PLAYLISTS'),[]) if root.find('PLAYLISTS') is not None else None
 added,feature_errors=import_features(index,db)
 for key,value in {'library':str(library),'collection':str(collection),'collection_sha256':collection_hash,'updated_at':datetime.datetime.now().astimezone().isoformat(),'schema_version':'0.1.0'}.items():db.execute('INSERT OR REPLACE INTO state VALUES (?,?)',(key,value))
 if sha(collection)!=collection_hash:raise ValueError('Collection changed while indexing; rerun refresh')
 db.commit()
 cue_by_path={};refs={}
 for row in db.execute('SELECT * FROM collection_entries'):cue_by_path.setdefault(row['path'],[]).append({'attributes':json.loads(row['attributes_json']),'info':json.loads(row['info_json']),'tempo':json.loads(row['tempo_json']),'cues':json.loads(row['cues_json'])})
 for row in db.execute('SELECT * FROM playlist_refs'):refs.setdefault(row['path'],[]).append({'name':row['playlist'],'folder':row['folder_path'],'node_id':row['node_id'],'position':row['position']})
 export=(index/'files.jsonl').open('w') if export_jsonl else nullcontext()
 with export as out,(index/'files.csv').open('w') as tab:
  writer=csv.DictWriter(tab,fieldnames=['path','title','artist','album','duration_seconds','bytes','sha256','collection_entries','playlist_references','error']);writer.writeheader()
  for row in db.execute('SELECT * FROM files WHERE present=1 ORDER BY path'):
   metadata=json.loads(row['metadata_json']);record=dict(path=row['path'],relative_path=row['relative_path'],bytes=row['size'],mtime_ns=row['mtime_ns'],sha256=row['sha256'],metadata=metadata,error=row['error'],traktor_entries=cue_by_path.get(row['path'],[]),playlist_references=refs.get(row['path'],[]))
   if out is not None:out.write(j(record)+'\n')
   writer.writerow({'path':row['path'],'title':metadata.get('title',''),'artist':metadata.get('artist',''),'album':metadata.get('album',''),'duration_seconds':metadata.get('duration'),'bytes':row['size'],'sha256':row['sha256'],'collection_entries':len(record['traktor_entries']),'playlist_references':len(record['playlist_references']),'error':row['error']})
 count=lambda sql:db.execute(sql).fetchone()[0]
 summary=dict(library=str(library),database=str(database),total_audio_files=len(paths),root_audio_files=breakdown['(root)'],subfolder_audio_files=len(paths)-breakdown['(root)'],folder_counts=dict(breakdown.most_common()),new_files_indexed=new,changed_files_refreshed=changed,unchanged_files_reused=unchanged,hashes_reused_from_verified_manifest=seeded,files_newly_hashed=hashed,metadata_read_errors=count('SELECT count(*) FROM files WHERE present=1 AND error IS NOT NULL'),collection_changed=collection_changed,collection_entries_indexed=count('SELECT count(*) FROM collection_entries'),playlist_references_indexed=count('SELECT count(*) FROM playlist_refs'),existing_files_with_collection_metadata=count('SELECT count(*) FROM files f WHERE present=1 AND EXISTS(SELECT 1 FROM collection_entries c WHERE c.path=f.path)'),cached_audio_feature_sets=count('SELECT count(*) FROM features'),feature_sets_imported_this_run=added,cache_import_errors=feature_errors,byte_identical_extra_files=count('SELECT coalesce(sum(n-1),0) FROM (SELECT count(*) n FROM files WHERE present=1 GROUP BY sha256 HAVING count(*)>1)'),stale_or_missing_indexed_files=count('SELECT count(*) FROM files WHERE present=0'),unique_recordings='not established; byte-identical files do not identify all alternate encodings/masters')
 (index/'summary.json').write_text(json.dumps(summary,indent=2));db.close();print(json.dumps(summary,indent=2));return summary

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--library',default=str(DEFAULT_LIBRARY));p.add_argument('--collection',default=str(configured_path('collection','/Volumes/DJ Music/Traktor/collection.nml')));p.add_argument('--index',default=str(PROJECT/'data/gig-music-index'));p.add_argument('--project-root');p.add_argument('--export-jsonl',action='store_true',help='Also write the full files.jsonl export');a=p.parse_args()
 if a.project_root:PROJECT=Path(a.project_root).resolve()
 refresh(a.library,a.collection,a.index,export_jsonl=a.export_jsonl)
