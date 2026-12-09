"""Read Pioneer export and processed file tags; generate NML plus a full audit. Never writes audio."""
import sys,pathlib,argparse,json,uuid,re,datetime
import xml.etree.ElementTree as E
from dataclasses import asdict
sys.path.insert(0,str(pathlib.Path(__file__).parent/'vendor'))
from rekordbox_pdb import Database
from dj_workflow import analysis_tag, audio_info
p=argparse.ArgumentParser();p.add_argument('--playlist',help='Exact embedded playlist name or numeric playlist ID');p.add_argument('--source',required=True);p.add_argument('--tracks',required=True);p.add_argument('--output',required=True);p.add_argument('--name',required=True);p.add_argument('--allow-missing-mik',action='store_true',help='Preserve available comment/key and report missing MIK separately');p.add_argument('--file-map',help='JSON object: original export filename to absolute final file path');p.add_argument('--source-slots',help='JSON source-ID and playable path rows, in source order');a=p.parse_args()
base=pathlib.Path(a.source);dest=pathlib.Path(a.tracks);out=pathlib.Path(a.output);out.mkdir(parents=True,exist_ok=True)
d=Database.from_file(base/'PIONEER/rekordbox/export.pdb');playlists=[n for n in d.playlist_tree if not n.is_folder];playlists=[n for n in playlists if n.name==a.playlist or str(n.id)==a.playlist] if a.playlist is not None else playlists;assert len(playlists)==1,'Select playlist explicitly for multi-playlist exports'
order=sorted([x for x in d.playlist_entries if x.playlist_id==playlists[0].id],key=lambda x:x.entry_index);ts={t.id:t for t in d.tracks}
selected_paths=None
if a.source_slots:
 assert not a.file_map,'Use one path mapping mode'
 from collections import defaultdict
 by_id=defaultdict(list)
 for entry in order:by_id[entry.track_id].append(entry)
 slots=json.loads(pathlib.Path(a.source_slots).read_text())
 selected=[];selected_paths=[];previous=-1
 for slot in slots:
  choices=by_id[slot['track_id']]
  assert choices,'Unknown or overused source track ID'
  entry=choices.pop(0)
  assert entry.entry_index>previous,'Mapped playlist positions changed order'
  previous=entry.entry_index;selected.append(entry);selected_paths.append(slot['path'])
 assert selected,'Empty source slot mapping'
 order=selected
look={name:{t.id:t.name for t in getattr(d,name)} for name in ['artists','albums','genres','keys','labels']}
r=E.Element('NML',VERSION='19');E.SubElement(r,'HEAD',COMPANY='Native Instruments',PROGRAM='Traktor');col=E.SubElement(r,'COLLECTION',ENTRIES=str(len(order)));root=E.SubElement(E.SubElement(r,'PLAYLISTS'),'NODE',TYPE='FOLDER',NAME='$ROOT');sub=E.SubElement(root,'SUBNODES',COUNT='1');node=E.SubElement(sub,'NODE',TYPE='PLAYLIST',NAME=a.name);pl=E.SubElement(node,'PLAYLIST',ENTRIES=str(len(order)),TYPE='LIST',UUID=uuid.uuid4().hex)
file_map=json.loads(pathlib.Path(a.file_map).read_text()) if a.file_map else {}
audit=[]
for idx,x in enumerate(order,1):
 t=ts[x.track_id];f=pathlib.Path(selected_paths[idx-1]) if selected_paths is not None else pathlib.Path(file_map[t.filename]) if a.file_map else dest/t.filename;assert f.is_file(),f
 comment=audio_info(f)['mik'];assert comment or a.allow_missing_mik,('MIK comment missing',f)
 key=(comment.split(' - ')[0].strip() if re.search(r'\b(?:1[0-2]|[1-9])[AB]\s*-\s*\d+',comment) else look['keys'].get(t.key_id,''));keymatch=re.match(r'(1[0-2]|[1-9])([AB])',key)
 e=E.SubElement(col,'ENTRY',TITLE=t.title,ARTIST=look['artists'].get(t.artist_id,''),MODIFIED_DATE=datetime.date.today().strftime('%Y/%m/%d'))
 parts=f.parts;dr='/' + ''.join(':'+z+'/' for z in parts[3:-1])+':'
 E.SubElement(e,'LOCATION',DIR=dr,FILE=f.name,VOLUME=parts[2],VOLUMEID=parts[2]);E.SubElement(e,'ALBUM',TITLE=look['albums'].get(t.album_id,''),TRACK=str(t.track_number));E.SubElement(e,'MODIFICATION_INFO',AUTHOR_TYPE='user')
 E.SubElement(e,'INFO',GENRE=look['genres'].get(t.genre_id,''),COMMENT=comment,KEY=key,LABEL=look['labels'].get(t.label_id,''),REMIXER=look['artists'].get(t.remixer_id,''),PRODUCER=look['artists'].get(t.composer_id,''),PLAYCOUNT=str(t.play_count),RANKING=str(t.rating*51),PLAYTIME=str(t.duration),IMPORT_DATE=t.date_added.replace('-','/'),RELEASE_DATE=t.release_date.replace('-','/'),BITRATE=str(t.bitrate*1000),FILESIZE=str(f.stat().st_size//1024))
 E.SubElement(e,'TEMPO',BPM=str(t.tempo/100),BPM_QUALITY='100.000000')
 if keymatch:
  vals=[20,15,22,17,12,19,14,21,16,23,18,13] if keymatch[2]=='A' else [11,6,1,8,3,10,5,0,7,2,9,4];E.SubElement(e,'MUSICAL_KEY',VALUE=str(vals[int(keymatch[1])-1]))
 ap=base/t.analyze_path.lstrip('/');bt=analysis_tag(ap,'PQTZ')[0].content.entries;assert len(set(b.tempo for b in bt))==1,('variable grid',t.title)
 grid=next(b for b in bt if b.beat==1);E.SubElement(e,'CUE_V2',NAME='AutoGrid',DISPL_ORDER='0',TYPE='4',START=str(grid.time),LEN='0',REPEATS='-1',HOTCUE='-1');cues=[]
 for tag in analysis_tag(ap.with_suffix('.EXT'),'PCO2'):
  for q in tag.content.entries:
   loop=q.type==2;hot=q.hot_cue-1 if q.hot_cue else -1;length=q.loop_time-q.time if loop else 0;assert -1<=hot<=7;assert not loop or length>0
   E.SubElement(e,'CUE_V2',NAME=q.comment or '',DISPL_ORDER='0',TYPE='5' if loop else '0',START=str(q.time),LEN=str(length),REPEATS='-1',HOTCUE=str(hot));cues.append(dict(start=q.time,length=length,hotcue=hot,type='loop' if loop else 'cue',name=q.comment or '',color=[q.color_red,q.color_green,q.color_blue]))
 E.SubElement(E.SubElement(pl,'ENTRY'),'PRIMARYKEY',TYPE='TRACK',KEY=parts[2]+dr+f.name)
 audit.append(dict(order=idx,title=t.title,path=str(f),grid=grid.time,bpm=t.tempo/100,cues=cues,comment=comment,source=asdict(t)))
E.indent(r);E.ElementTree(r).write(out/'playlist.nml',encoding='UTF-8',xml_declaration=True);(out/'conversion-audit.json').write_text(json.dumps(audit,indent=2));(out/'source-playlist.json').write_text(json.dumps(asdict(playlists[0]),indent=2))
print('Tracks',len(audit),'markers',sum(len(t['cues']) for t in audit),'loops',sum(q['type']=='loop' for t in audit for q in t['cues']))
