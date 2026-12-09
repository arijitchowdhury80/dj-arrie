"""Exercise Finder checkpoints without opening apps or writing production files."""
import sys
from contextlib import contextmanager
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import dj_finder_quick_action as finder
import install_dj_finder_action as installer


class DialogFixture:
    def __init__(self, *choices):
        self.choices=iter(choices)
        self.dialogs=[]
        self.opened=[]
    def ask(self, message, buttons, answer=None, **kwargs):
        self.dialogs.append((message,buttons,answer))
        return {'buttonReturned':next(self.choices)}
    def open(self,path):
        self.opened.append(path)
    @contextmanager
    def progress(self,message):
        yield


class FinderQuickActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name).resolve()
        self.job=self.state/'job'
        self.plan={'status':'intake_verified','files':[{'name':'fixture'}],
                   'staging':str(self.state/'source/songs-list'),
                   'playlists':[{'name':'Fixture','status':'awaiting_manual_pn_mik'}]}
        finder.dj.write(self.job/'batch.json',self.plan)
        finder.dj.write(self.job/'starter.json',{'folder':['01-2026']})

    def test_later_and_open_folder_do_not_resume(self):
        ui=DialogFixture('Later','Open songs-list','Later')
        with patch.object(finder.starter,'resume') as run:
            finder.continue_selected(self.job,ui)
            finder.continue_selected(self.job,ui)
        run.assert_not_called()
        self.assertFalse((self.job/'finder-pn-mik-confirmation.json').exists())
        self.assertEqual(ui.opened,[Path(self.plan['staging'])])
        self.assertTrue(all('Waiting for Platinum Notes and Mixed In Key' in x[0] for x in ui.dialogs))

    def test_resume_does_not_reask_for_the_same_verified_library_copy(self):
        child = self.job/'Fixture'
        candidate = dict(path='/music/exact.mp3',sha256='verified-hash',
                         evidence={'supported':True},cue_comparisons=[dict(
                             incoming_only=[],existing_only=[],pairs=[],
                             incoming_bpm='130',existing_bpm='130.0',
                             incoming_grids=[{'START':'147','LEN':'0'}],
                             existing_grids=[{'START':'147.0','LEN':'0.0'}])])
        finder.dj.write(child/'manifest.json',{'tracks':[{'track_id':66,'prepared_sha256':'verified-hash'}]})
        finder.dj.write(child/'required-duplicate-decisions.json',[
            {'track_id':66,'order':66,'title':'Fixture track','candidates':[candidate]}])
        report = {'playlists':[{'name':'Fixture','job':str(child),'status':'pending_duplicate_decisions'}]}
        decision = dict(track_id=66,action='reuse',metadata='preserve',path=candidate['path'],
                        expected_sha256=candidate['sha256'])
        finder.dj.write(self.job/'consolidation-decisions.json',{'Fixture':[decision]})
        ui = DialogFixture()
        self.assertTrue(finder.show_review(self.job,report,ui,resuming=True))
        self.assertEqual(ui.dialogs,[])

    def test_confirmation_survives_until_traktor_can_be_closed(self):
        ui=DialogFixture('PN and MIK are done','Done','Later')
        def prepared(*args,**kwargs):
            finder.dj.write(self.job/'preparation.json',{'playlists':[{'name':'Fixture','status':'audio_prepared'}]})
        with patch.object(finder.batch,'app_closed',return_value=False), \
             patch.object(finder.starter,'resume',side_effect=prepared) as run:
            finder.continue_selected(self.job,ui)
            finder.continue_selected(self.job,ui)
        self.assertTrue(finder.dj.load(self.job/'finder-pn-mik-confirmation.json')['confirmed_by_user'])
        run.assert_called_once()
        self.assertIn('Ready to install in Traktor',ui.dialogs[-1][0])

    def test_completed_folder_can_start_another_batch(self):
        selected=self.state/'source'
        selected.mkdir()
        finder.dj.write(self.job/'starter.json',{'work':str(selected),'sources':[str(selected)]})
        finder.dj.write(self.state/'active.json',{'job':str(self.job)})
        finder.dj.write(self.job/'nothing-to-import.json',{'status':'already_covered'})
        ui=DialogFixture('Start next batch')
        with patch.object(finder,'start_selected') as run:
            finder.dispatch(selected,self.state,ui)
        run.assert_called_once_with(selected,self.state,ui)

    def test_generated_service_passes_finder_folder_arguments_without_terminal(self):
        info,workflow=installer.workflow(self.state/'project with spaces')
        service,=info['NSServices']
        self.assertEqual(service['NSRequiredContext']['NSApplicationIdentifier'],'com.apple.finder')
        self.assertEqual(service['NSSendFileTypes'],['public.folder'])
        self.assertEqual(service['NSMenuItem']['default'],finder.TITLE)
        params=workflow['actions'][0]['action']['ActionParameters']
        self.assertEqual(params['inputMethod'],1)
        self.assertIn('dj_finder_quick_action.py\' "$@"',params['COMMAND_STRING'])
        self.assertNotIn('Terminal',params['COMMAND_STRING'])

    def test_folder_choice_saves_the_full_branch(self):
        import xml.etree.ElementTree as ET
        collection = self.state/'collection.nml'
        collection.write_text('''<NML><PLAYLISTS><NODE TYPE="FOLDER" NAME="$ROOT"><SUBNODES>
        <NODE TYPE="FOLDER" NAME="01-2026"><SUBNODES>
          <NODE TYPE="FOLDER" NAME="Retro"><SUBNODES/></NODE>
        </SUBNODES></NODE>
        <NODE TYPE="FOLDER" NAME="00-2027"><SUBNODES>
          <NODE TYPE="FOLDER" NAME="Retro"><SUBNODES/></NODE>
        </SUBNODES></NODE>
        </SUBNODES></NODE></PLAYLISTS></NML>''')
        expected=['00-2027','Retro']
        class PickerFixture(DialogFixture):
            def ask(self, message, buttons, answer=None, *, folders=None, selection=None):
                self.folders=folders
                return {'buttonReturned':'Stage tracks','folderReturned':expected}
        ui=PickerFixture()
        with patch.object(finder.starter,'DEFAULT_COLLECTION',collection), \
             patch.object(finder.starter,'start') as start, patch.object(finder,'after_intake'):
            finder.start_selected(self.state,self.state,ui)
        self.assertIn(expected,ui.folders)
        self.assertIn(['01-2026','Retro'],ui.folders)
        self.assertEqual(start.call_args.args[0].folder,expected)
        root=ET.parse(collection).getroot()
        self.assertIsNot(finder.batch.folder_for(root,expected),finder.batch.folder_for(root,['01-2026','Retro']))
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            finder.batch.folder_for(root,'Retro')

    def test_review_groups_a_shared_file_and_records_only_explicit_approval(self):
        summary={'playlists':[]}
        for name,track_id in [('AfterParty',36),('Peak time',66)]:
            child=self.job/name
            finder.dj.write(child/'manifest.json',{'tracks':[{
                'track_id':track_id,'title':'Shared mashup','staged':'/tmp/shared.m4a','source_sha256':'source-hash',
            }]})
            summary['playlists'].append({'name':name,'job':str(child),'status':'blocked',
                                         'problems':[{'track_id':track_id,'detail':finder.dj.PN_UNCHANGED_MESSAGE,
                                                      'reason':'Processed audio validation failed'}]})
        issues=finder.review_issues(summary)
        self.assertEqual(len(issues),1)
        self.assertEqual(len(issues[0]['slots']),2)

        class ReviewFixture(DialogFixture):
            def ask(self,message,buttons,**kwargs):
                self.sections=kwargs['sections']
                return super().ask(message,buttons)
        ui=ReviewFixture('Later','Use audio as-is')
        self.assertFalse(finder.show_review(self.job,summary,ui))
        p=self.job/'mik-approvals.json'
        self.assertFalse(p.exists())
        self.assertTrue(finder.show_review(self.job,summary,ui))
        self.assertEqual(ui.sections[0]['heading'],'Shared mashup')
        self.assertEqual({r['track_id'] for r in finder.dj.load(p)},{36,66})
        self.assertTrue(all(r['action']=='allow_unchanged_audio' for r in finder.dj.load(p)))
