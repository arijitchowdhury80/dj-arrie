"""Render a job's read-only audit, using the persistent index for playlist references."""
import argparse,json,sqlite3,math
from collections import Counter
from pathlib import Path

def render(job,index):
 job=Path(job);audit=json.loads((job/'audit.json').read_text());manifest=json.loads((job/'manifest.json').read_text());pn={r['track_id']:r for r in json.loads((job/'pn-completed.json').read_text())['rows']};refs={}
 if Path(index).exists():
  with sqlite3.connect(index) as db:
   for path,name,folder,pos in db.execute('SELECT path,playlist,folder_path,position FROM playlist_refs'):refs.setdefault(path,[]).append(dict(playlist=name,folder=folder,position=pos))
 categories=Counter();results=[];rank={'close_existing_option':0,'grid_decision':1,'marker_differences':2,'moderate_timing':3,'major_cue_differences':4}
 for row in audit['rows']:
  supported=[c for c in row['candidates'] if c['evidence']['supported']];options=[]
  for candidate in supported:
   for cc in candidate['cue_comparisons']:
    bpm0=float(cc['incoming_bpm']);bpm1=float(cc['existing_bpm']);source_offset=pn[row['track_id']]['evidence']['offset_ms'];total_offset=source_offset+candidate['evidence']['offset_ms'];ig=cc['incoming_grids'];eg=cc['existing_grids'];phase=None
    if len(ig)==len(eg)==1:
     delta=float(eg[0]['START'])-float(ig[0]['START'])-total_offset;period=240000/bpm0;phase=abs((delta+period/2)%period-period/2)
    grid_ok=abs(bpm0-bpm1)<.01 and phase is not None and phase<=50
    severity=cc['severity'];category={'major':'major_cue_differences','moderate':'moderate_timing','missing_extra_or_reassigned':'marker_differences','close':'close_existing_option' if grid_ok else 'grid_decision'}[severity]
    options.append(dict(path=candidate['path'],category=category,cues=cc,grid_compatible=grid_ok,grid_phase_delta_ms=phase,measured_audio_offset_ms=total_offset,existing_playlists=refs.get(candidate['path'],[])))
  if not supported:category='no_verified_match';best=None
  elif not options:category='existing_audio_no_collection_entry';best=None
  else:
   best=min(options,key=lambda o:(rank[o['category']],len(o['cues']['incoming_only'])+len(o['cues']['existing_only']),o['cues']['max_start_delta_ms'],not o['grid_compatible']));category=best['category']
  categories[category]+=1;results.append(dict(order=row['order'],track_id=row['track_id'],title=row['title'],category=category,best_option=best,options=options,matching_paths=[c['path'] for c in supported]))
 summary=dict(playlist=manifest['playlist_name'],tracks=len(results),recording_match_tracks=sum(bool(x['matching_paths']) for x in results),categories=dict(categories),library=audit['library'],read_errors=len(audit['read_errors']),library_changes=False,scope='read-only; no final consolidation or Traktor import performed')
 lines=['# '+manifest['playlist_name'].strip()+': duplicate and cue/grid audit','',f"Source playlist: `{manifest['playlist_name']}`. {len(results)} prepared tracks, each with a verified PN output and MIK comment.",'',f"Compared against `{audit['library']}` recursively. Found {summary['recording_match_tracks']} supported existing-recording matches; {categories['no_verified_match']} have no verified match. A no-match result is not proof of global uniqueness. Matching uses aligned waveform windows, stable timing, duration and full-track envelope evidence; it does not imply byte identity.",'','No files have been copied or moved into GIG_Music, and the saved Traktor collection is untouched.','', '| Finding | Tracks |','|---|---:|']
 for category,n in categories.items():lines.append(f'| {category.replace("_"," ")} | {n} |')
 lines+=['','## Major differences','']
 for row in results:
  if row['category']!='major_cue_differences':continue
  b=row['best_option'];cc=b['cues'];lines+=['### '+row['title'],f"Existing path: `{b['path']}`.",f"Maximum same-button position difference: {cc['max_start_delta_ms']/1000:.3f} seconds; maximum loop-length difference: {cc['max_loop_length_delta_ms']/1000:.3f} seconds. Incoming-only markers: {len(cc['incoming_only'])}; existing-only markers: {len(cc['existing_only'])}.",'Recommendation: preserve the existing routine by default. Retain incoming cues as a separately approved merge or version only if their different button assignments are wanted.','']
 lines+=['## All source entries','']
 for row in results:
  lines.append(f"**{row['order']}. {row['title']} — {row['category'].replace('_',' ')}**")
  if row['best_option']:
   b=row['best_option'];cc=b['cues'];lines.append(f"- Closest existing option: `{b['path']}`. Maximum common-slot difference {cc['max_start_delta_ms']:.3f} ms; incoming-only {len(cc['incoming_only'])}, existing-only {len(cc['existing_only'])}; BPM incoming/existing {cc['incoming_bpm']}/{cc['existing_bpm']}; grid compatible: {b['grid_compatible']}.")
   lines.append('- Existing playlist references: '+(', '.join(sorted({p['playlist'] for p in b['existing_playlists']})) or 'none at this exact path')+'.')
  elif row['matching_paths']:
   lines.extend(f'- Matching file, no saved collection entry at this exact path: `{p}`.' for p in row['matching_paths'])
  else:lines.append('- No supported existing recording match; treat as a provisional new/version candidate, not a proven unique recording.')
  lines.append('')
 lines+=['## Limitations','',f"{len(audit['read_errors'])} library read/metadata errors were excluded from definitive matching. Cues and grids come from the saved collection snapshot, not unsaved Traktor state. All close/minor recommendations still require the user's consolidation decision. New approved files will be copied directly into GIG_Music; existing library paths stay unchanged."]
 for e in audit['read_errors']:lines.append(f"- `{e['path']}`: {e['error']}")
 (job/'duplicate-cue-audit.md').write_text('\n'.join(lines)+'\n');(job/'audit-summary.json').write_text(json.dumps(summary,indent=2));(job/'cue-conflict-review.json').write_text(json.dumps(results,indent=2));print(json.dumps(summary,indent=2));return summary
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--index',default=str(Path(__file__).resolve().parents[1]/'data/gig-music-index'));a=p.parse_args();render(a.job,a.index)
