"""New OCR -> actual features -> durable priority; all external inference is mocked."""
import copy,json,os,subprocess,sys
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import IntegrityError
from app import database as db,main,review_priority as p

def result():
 return {'verbatim':'I lik my dog [unclear]','adult_readable':'I like my dog','needs_review':True,'uncertain_spans':[{'text':'[unclear]','reason':'faint'}],'is_mock':False,'model':'gpt-6.1-terra','prompt_version':'v5','system_prompt_sha256':p.V5_SHA,'user_prompt_sha256':p.USER_SHA}
@pytest.fixture
def app(tmp_path,monkeypatch):
 for name in ['DATABASE_URL','INSTANCE_UNIX_SOCKET','DB_SCHEMA','BOOTSTRAP_KNOWN_PRIORITIES','ENABLE_OCR_RETRIEVAL']:monkeypatch.delenv(name,raising=False)
 monkeypatch.setenv('ENABLE_REVIEW_PRIORITY','true');monkeypatch.setenv('ENABLE_CHAT_MEMORY','true');monkeypatch.setattr(db,'DB_PATH',tmp_path/'priority.sqlite')
 Image.new('RGB',(16,16),'white').save(tmp_path/'page.png')
 records={rid:{'record_id':rid,'student_id':rid,'instrument':'PETS','cohort':'test','rendered_page_paths':'["page.png"]','student_data_match_status':'matched','verbatim_text':'REFERENCE_NOT_AN_INPUT'} for rid in ['new-student','other']}
 monkeypatch.setattr(main,'DATA_OUTPUT_DIR',tmp_path);monkeypatch.setattr(main,'get_record',lambda rid:records[rid]);monkeypatch.setattr(main,'load_manifest',lambda:list(records.values()))
 with TestClient(main.app) as client:yield client,tmp_path

def test_new_unknown_record_scores_and_survives_process_restart(app,monkeypatch):
 client,tmp=app;monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(return_value=result()))
 response=client.post('/documents/new-student/transcribe');assert response.status_code==200,response.text
 receipt=response.json()['priority_assessment'];assert receipt['status']=='scored'
 assert set(receipt['features'])==set(p.FEATURES) and receipt['features']['uncertain_span_count']==1 and receipt['features']['unclear_marker_count']==1
 assert receipt['run_id']==response.json()['run_id']
 assert client.get('/submissions/new-student').json()['priority_assessment']==receipt
 env={k:v for k,v in os.environ.items() if k not in ['DATABASE_URL','INSTANCE_UNIX_SOCKET','DB_SCHEMA']};env['DATABASE_PATH']=str(tmp/'priority.sqlite');env['PYTHONPATH']=str(Path(__file__).resolve().parents[1])
 output=subprocess.check_output([sys.executable,'-c',"import json;from app.database import get_submission_priority;print(json.dumps(get_submission_priority('new-student')))"],text=True,env=env)
 assert json.loads(output)==receipt
 assert 'REFERENCE_NOT_AN_INPUT' not in json.dumps(receipt)
 assert main.call_composition_ocr.await_args.kwargs['retrieved_context'] is None

def test_teacher_review_preserved_and_new_incomplete_run_invalidates_old_score(app,monkeypatch):
 client,_=app;raw=result();monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(return_value=raw));client.post('/documents/new-student/transcribe')
 before=db.get_submission_priority('new-student')
 assert client.post('/submissions/new-student/review',json={'transcription':'Edited by teacher','interpretation':'Teacher interpretation','notes':'Teacher note','flagged':True}).status_code==200
 assert db.get_submission_priority('new-student')==before
 new=copy.deepcopy(raw);new.pop('uncertain_spans');monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(return_value=new))
 assert client.post('/documents/new-student/transcribe').status_code==200
 current=client.get('/submissions/new-student').json()
 assert current['priority_assessment']['status']=='not_scored' and current['priority_assessment']['reason']=='incomplete_ocr_features'
 assert current['priority_assessment']['run_id']!=before['run_id']
 assert current['teacher_transcription']=='Edited by teacher' and current['teacher_notes']=='Teacher note'

def test_failed_new_ocr_keeps_old_assessment(app,monkeypatch):
 client,_=app;monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(return_value=result()));client.post('/documents/new-student/transcribe');before=db.get_submission_priority('new-student')
 monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(side_effect=HTTPException(502,'test failure')))
 assert client.post('/documents/new-student/transcribe').status_code==502
 assert db.get_submission_priority('new-student')==before

@pytest.mark.parametrize('change,reason',[({'is_mock':True},'mock_output'),({'prompt_version':'other'},'unsupported_or_missing_ocr_profile'),({'model':'other'},'unsupported_or_missing_ocr_profile'),({'user_prompt_sha256':'other'},'unsupported_or_missing_ocr_profile'),({'uncertain_spans':None},'incomplete_ocr_features')])
def test_incomplete_or_incompatible_results_not_scored(change,reason):
 raw=result();raw.update(change);assessment=p.assess_result(1,raw,enabled=True,memory_enabled=False)
 assert assessment['status']=='not_scored' and assessment['score'] is None and assessment['reason']==reason

def test_memory_or_bad_model_does_not_fabricate_score(monkeypatch):
 assert p.assess_result(1,result(),enabled=True,memory_enabled=True)['reason']=='cross_document_feedback_enabled'
 def broken():raise ValueError('bad model')
 monkeypatch.setattr(p,'load_model',broken)
 assert p.assess_result(1,result(),enabled=True,memory_enabled=False)['reason']=='priority_model_unavailable'

def test_ocr_and_priority_are_atomic(app):
 client,_=app;run=db.create_ocr_run('new-student')
 with pytest.raises(IntegrityError):db.finalize_ocr_run(run,'new-student','a','a',False,priority_assessment={'status':'invalid','score':.9})
 assert db.get_saved_submission('new-student') is None and db.get_submission_priority('new-student') is None
 assert db.get_ocr_history('new-student')[0]['status']=='pending'

def test_legacy_runless_writes_remove_stale_priority(app,monkeypatch):
 client,_=app;raw=result();monkeypatch.setattr(main,'call_composition_ocr',AsyncMock(return_value=raw));client.post('/documents/new-student/transcribe')
 assert db.get_submission_priority('new-student')['status']=='scored'
 db.save_ocr_result('new-student',raw['verbatim'],raw['adult_readable'],True)
 assert client.get('/submissions/new-student').json()['priority_assessment']['status']=='not_scored'

def test_model_matches_synthetic_vectors():
 path=Path(__file__).resolve().parents[2]/'frontend/tests/priority_synthetic_vectors.json'
 for fixture in json.loads(path.read_text()):assert abs(p.score_features(fixture['features'])-fixture['expected_score'])<1e-10


def test_bootstrap_is_idempotent_and_never_overwrites_a_later_run(app,monkeypatch):
 from sqlalchemy import text
 client,_=app;raw=result();run=db.create_ocr_run('new-student')
 db.finalize_ocr_run(run,'new-student',raw['verbatim'],raw['adult_readable'],True,model_version='gpt-6.1-terra')
 assert client.post('/submissions/new-student/review',json={'transcription':'teacher text','interpretation':'teacher readable','notes':'preserve','flagged':True}).status_code==200
 before=db.get_saved_submission('new-student')
 engine=db.get_sqlalchemy_engine()
 with engine.begin() as conn:conn.execute(text('DELETE FROM submission_priorities'))
 engine.dispose()
 entry={'expected_run_id':run,'features':p.extract_features(1,raw),'verbatim_sha256':p.text_hash(raw['verbatim']),'adult_readable_sha256':p.text_hash(raw['adult_readable'])}
 monkeypatch.setattr(p,'load_bootstrap',lambda:{'new-student':entry})
 assert db.bootstrap_known_priorities()==1
 assert db.bootstrap_known_priorities()==0
 assert db.get_saved_submission('new-student')==before
 assert db.get_submission_priority('new-student')['origin']=='audited_v5_checkpoint'
 later=db.create_ocr_run('new-student');db.finalize_ocr_run(later,'new-student',raw['verbatim'],raw['adult_readable'],True,model_version='gpt-6.1-terra')
 assert db.bootstrap_known_priorities()==0
 assert db.get_submission_priority('new-student')['run_id']==later
 assert db.get_submission_priority('new-student')['status']=='not_scored'


def test_bootstrap_does_not_guess_features_after_multiple_identical_runs(app,monkeypatch):
 from sqlalchemy import text
 client,_=app;raw=result();runs=[]
 for _ in range(2):
  run=db.create_ocr_run('new-student');runs.append(run)
  db.finalize_ocr_run(run,'new-student',raw['verbatim'],raw['adult_readable'],True,model_version='gpt-6.1-terra')
 engine=db.get_sqlalchemy_engine()
 with engine.begin() as conn:conn.execute(text('DELETE FROM submission_priorities'))
 engine.dispose()
 monkeypatch.setattr(p,'load_bootstrap',lambda:{'new-student':{'expected_run_id':runs[0],'features':p.extract_features(1,raw)}})
 assert db.bootstrap_known_priorities()==0
 assert db.get_submission_priority('new-student') is None
