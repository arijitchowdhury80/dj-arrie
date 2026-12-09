"""Build and install the local Finder Quick Action for playlist imports."""
from __future__ import annotations

import argparse
from pathlib import Path
import plistlib
import shlex
import subprocess
import os
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
SERVICE = 'Import to Traktor'
LEGACY_SERVICE = 'Import Playlists with aRRIe'
FINDER = '/System/Library/CoreServices/Finder.app'
FINDER_ID = 'com.apple.finder'
FOLDER_INPUT = 'com.apple.Automator.fileSystemObject.folder'
NO_OUTPUT = 'com.apple.Automator.nothing'
ACTION_NAME = 'Run Shell Script'
ACTION = f'/System/Library/Automator/{ACTION_NAME}.action'
DIALOG_APP = Path.home()/'Library/Application Support/aRRIe-import-playlist/aRRIe Import Dialog.app'


def install_icon(contents, scratch):
    resources=contents/'Resources'
    resources.mkdir(parents=True,exist_ok=True)
    executable=Path(scratch)/'draw-icon'
    master=Path(scratch)/'ImportIcon.png'
    subprocess.run(['/usr/bin/swiftc',str(ROOT/'scripts/arrie_import_icon.swift'),'-o',str(executable)],check=True)
    subprocess.run([str(executable),str(master)],check=True)
    iconset=Path(scratch)/'ImportIcon.iconset'
    iconset.mkdir()
    for size in (16,32,128,256,512):
        for scale in (1,2):
            suffix='' if scale==1 else '@2x'
            subprocess.run(['/usr/bin/sips','-z',str(size*scale),str(size*scale),str(master),
                            '--out',str(iconset/f'icon_{size}x{size}{suffix}.png')],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(['/usr/bin/iconutil','-c','icns',str(iconset),'-o',str(resources/'ImportIcon.icns')],check=True)


def install_dialog(app):
    contents = app/'Contents'
    executable = contents/'MacOS/aRRIeImportDialog'
    executable.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='arrie-dialog-build-') as scratch:
        path = Path(scratch)/executable.name
        subprocess.run(['/usr/bin/swiftc',str(ROOT/'scripts/arrie_import_dialog.swift'),'-o',str(path)],check=True)
        temporary = executable.with_suffix('.installing')
        temporary.write_bytes(path.read_bytes())
        temporary.chmod(0o755)
        install_icon(contents,scratch)
        os.replace(temporary,executable)
    info = dict(CFBundleIdentifier='com.arrie.import-playlists.dialog',
                CFBundleName='aRRIe Import Dialog', CFBundleDisplayName='aRRIe Import Dialog',
                CFBundleExecutable=executable.name, CFBundlePackageType='APPL', CFBundleVersion='2', CFBundleIconFile='ImportIcon')
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(app)],check=True)



def workflow(root):
    launcher = shlex.quote(str(root/'scripts/dj_python.sh'))
    app = shlex.quote(str(root/'scripts/dj_finder_quick_action.py'))
    command = 'export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"\n'
    command += f'exec {launcher} {app} "$@"'
    action = {
        'ActionBundlePath':ACTION,
        'ActionName':ACTION_NAME,
        'BundleIdentifier':'com.apple.RunShellScript',
        'Class Name':'RunShellScriptAction',
        'AMApplication':['Automator'],
        'AMActionVersion':'2.0.3',
        'CFBundleVersion':'2.0.3',
        'AMAccepts':{'Container':'List','Optional':True,'Types':['com.apple.cocoa.string']},
        'AMProvides':{'Container':'List','Types':['com.apple.cocoa.string']},
        'ActionParameters':{'CheckedForUserDefaultShell':True,'COMMAND_STRING':command,
                            'inputMethod':1,'shell':'/bin/bash','source':''},
        'AMParameterProperties':{k:{} for k in ('CheckedForUserDefaultShell','COMMAND_STRING','inputMethod','shell','source')},
        'arguments':{str(i):{'default value':value,'name':name,'required':'0','type':'0','uuid':str(i)}
                     for i,(name,value) in enumerate([('inputMethod',0),('CheckedForUserDefaultShell',False),
                                                     ('source',''),('COMMAND_STRING',''),('shell','/bin/sh')])},
        'CanShowSelectedItemsWhenRun':False,
        'CanShowWhenRun':True,
        'Category':['AMCategoryUtilities'],
        'UnlocalizedApplications':['Automator'],
        'conversionLabel':0,
        'isViewVisible':1,
        'location':'309.000000:305.000000',
        'nibPath':f'{ACTION}/Contents/Resources/Base.lproj/main.nib',
        'InputUUID':str(uuid.uuid4()).upper(),
        'OutputUUID':str(uuid.uuid4()).upper(),
        'UUID':str(uuid.uuid4()).upper(),
    }
    meta = {
        'applicationBundleID':FINDER_ID,'applicationBundleIDsByPath':{FINDER:FINDER_ID},
        'applicationPath':FINDER,'applicationPaths':[FINDER],
        'inputTypeIdentifier':FOLDER_INPUT,'outputTypeIdentifier':NO_OUTPUT,'presentationMode':15,
        'processesInput':False,'serviceApplicationBundleID':FINDER_ID,'serviceApplicationPath':FINDER,
        'serviceInputTypeIdentifier':FOLDER_INPUT,'serviceOutputTypeIdentifier':NO_OUTPUT,
        'serviceProcessesInput':False,'systemImageName':'NSActionTemplate','useAutomaticInputType':False,
        'workflowTypeIdentifier':'com.apple.Automator.servicesMenu',
    }
    doc = {'AMApplicationBuild':'534','AMApplicationVersion':'2.10','AMDocumentVersion':'2',
           'actions':[{'action':action,'isViewVisible':1}],'connectors':{},'workflowMetaData':meta}
    info = {
        'CFBundleIdentifier':'com.arrie.import-playlists.finder',
        'NSServices':[{'NSBackgroundColorName':'background','NSIconName':'NSActionTemplate',
                       'NSMenuItem':{'default':SERVICE},'NSMessage':'runWorkflowAsService',
                       'NSRequiredContext':{'NSApplicationIdentifier':FINDER_ID},
                       'NSSendFileTypes':['public.folder']}],
    }
    return info,doc


def install(services):
    bundle=services/(SERVICE+'.workflow')
    info,doc=workflow(ROOT)
    previous_bundle=services/(LEGACY_SERVICE+'.workflow')
    if previous_bundle.exists():
        previous=plistlib.loads((previous_bundle/'Contents/Info.plist').read_bytes())
        if previous.get('CFBundleIdentifier')!=info['CFBundleIdentifier'] or bundle.exists():
            raise ValueError(f'Cannot rename the old Quick Action safely: {previous_bundle}')
        previous_bundle.rename(bundle)
    if bundle.exists():
        previous=plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
        if previous.get('CFBundleIdentifier')!=info['CFBundleIdentifier']:
            raise ValueError(f'Existing Quick Action belongs to another workflow: {bundle}')
    for name,value in [('Info.plist',info),('document.wflow',doc)]:
        path=bundle/'Contents'/name
        path.parent.mkdir(parents=True,exist_ok=True)
        temporary=path.with_suffix('.pending')
        temporary.write_bytes(plistlib.dumps(value,sort_keys=False))
        temporary.replace(path)
        assert plistlib.loads(path.read_bytes())==value
        subprocess.run(['/usr/bin/plutil','-lint',str(path)],check=True)
    return bundle


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--services',type=Path,default=Path.home()/'Library/Services')
    p.add_argument('--no-refresh',action='store_true',help='Write a fixture without refreshing Finder’s services')
    args=p.parse_args()
    bundle=install(args.services.expanduser().resolve())
    if not args.no_refresh:
        install_dialog(DIALOG_APP)
        subprocess.run(['/System/Library/CoreServices/pbs','-update'],check=True)
    print(bundle)


if __name__=='__main__':
    main()
