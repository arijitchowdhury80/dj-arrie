"""Refresh self-contained DJ skill runtimes from the maintained project scripts."""
from pathlib import Path
import hashlib
import json
import shutil
root=Path(__file__).resolve().parents[1]
names=['dj-prepare-export','dj-finish-pn-mik','dj-consolidate-playlist']
for name in names:
 target=root/'skills'/name/'scripts';target.mkdir(exist_ok=True)
 for filename in ['dj_workflow.py','dj_playlist_batch.py','convert_pioneer_pdb_to_traktor.py','index_gig_music.py','render_dj_audit.py']:
  shutil.copyfile(root/'scripts'/filename,target/filename)
 shutil.copyfile(root/'scripts/dj-workflow-requirements.txt',target/'requirements.txt')
 vendor=target/'vendor/rekordbox_pdb';vendor.mkdir(parents=True,exist_ok=True)
 for filename in ['__init__.py','pdb.py','LICENSE']:shutil.copyfile(root/'scripts/vendor/rekordbox_pdb'/filename,vendor/filename)
 plugin_target = root/'plugins/arrie-import-playlist/skills'/name
 shutil.copytree(target.parent, plugin_target, dirs_exist_ok=True,
                 ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store'))
 print('Bundled',name)

package = root/'plugins/arrie-import-playlist'
files = sorted(path for path in (package/'skills').rglob('*')
               if path.is_file() and '__pycache__' not in path.parts
               and path.suffix != '.pyc' and path.name != '.DS_Store')
checksums = {str(path.relative_to(package)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in files}
(package/'skill-checksums.json').write_text(json.dumps(checksums, indent=2) + '\n')
