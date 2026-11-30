"""Assess original V5 OCR outputs only; teacher text and benchmark references are never inputs."""
from functools import lru_cache
import hashlib,json,math
from pathlib import Path
MODEL_SHA='d61fb30ba67f7462104efb591cd3eff07c9b260a1cbc69ccdf0ac981489f76f9'
V5_SHA='bdd78ef782ebf6a1b2d031726faa833f775beb887fa665a064cb3110b458f3d6'
USER_SHA='03441a18496d7ddb004334565edc308b989254379066c8ca78c819553078ee9b'
FEATURES=('page_count','ocr_character_count','uncertain_span_count','ocr_needs_review','ocr_word_count','uncertainty_per_100_characters','unclear_marker_count','adult_character_count','adult_to_verbatim_length_ratio')
DATA=Path(__file__).parent/'priority_data'

def text_hash(value):return hashlib.sha256(value.encode()).hexdigest()
@lru_cache(maxsize=1)
def load_model():
 raw=(DATA/'model.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!=MODEL_SHA:raise ValueError('Priority artifact changed')
 m=json.loads(raw)
 if tuple(m['features'])!=FEATURES or m['threshold']!=.5 or len(m['coefficients'])!=9:raise ValueError('Invalid priority schema')
 if not all(math.isfinite(float(v)) for v in [*m['coefficients'],m['intercept']]):raise ValueError('Nonfinite model')
 return m

def extract_features(page_count,result):
 if type(page_count) is not int or page_count<1:raise ValueError('Invalid page count')
 if not isinstance(result.get('verbatim'),str) or not isinstance(result.get('adult_readable'),str):raise ValueError('Missing original text')
 if not isinstance(result.get('uncertain_spans'),list) or not all(isinstance(s,dict) for s in result['uncertain_spans']):raise ValueError('Missing actual uncertainty spans')
 if type(result.get('needs_review')) is not bool:raise ValueError('Missing review indicator')
 literal=result['verbatim'];adult=result['adult_readable'];count=len(literal);n=len(result['uncertain_spans'])
 return {'page_count':page_count,'ocr_character_count':count,'uncertain_span_count':n,'ocr_needs_review':int(result['needs_review']),'ocr_word_count':len(literal.split()),'uncertainty_per_100_characters':100*n/max(count,1),'unclear_marker_count':literal.lower().count('[unclear]'),'adult_character_count':len(adult),'adult_to_verbatim_length_ratio':len(adult)/max(count,1)}

def score_features(features):
 m=load_model()
 if set(features)!=set(FEATURES):raise ValueError('Missing feature')
 x=[float(features[k]) for k in FEATURES]
 if not all(math.isfinite(v) and v>=0 for v in x) or x[0]<1 or x[3] not in [0,1]:raise ValueError('Invalid feature')
 z=float(m['intercept'])+sum(v*float(c) for v,c in zip(x,m['coefficients']))
 if z>=0:return 1/(1+math.exp(-z))
 e=math.exp(z);return e/(1+e)

def from_features(features,literal,adult,page_count,origin='live_ocr_response'):
 score=score_features(features)
 return {'status':'scored','reason':None,'score':score,'threshold':.5,'model_id':'ms4-v5-nine-feature-logistic','model_sha256':MODEL_SHA,'features':features,'page_count':page_count,'verbatim_sha256':text_hash(literal),'adult_readable_sha256':text_hash(adult),'origin':origin,'profile':{'prompt_version':'v5','system_prompt_sha256':V5_SHA,'user_prompt_sha256':USER_SHA,'model':'gpt-6.1-terra','cross_document_memory':False}}

def assess_result(page_count,result,*,enabled,memory_enabled):
 base={'status':'not_scored','reason':'priority_disabled','score':None,'page_count':page_count,'origin':'live_ocr_response'}
 if not enabled:return base
 if result.get('is_mock'):return {**base,'reason':'mock_output'}
 if memory_enabled or result.get('memory_context_received'):return {**base,'reason':'cross_document_feedback_enabled'}
 if (result.get('prompt_version')!='v5' or result.get('system_prompt_sha256')!=V5_SHA or result.get('user_prompt_sha256')!=USER_SHA or result.get('model')!='gpt-6.1-terra'):
  return {**base,'reason':'unsupported_or_missing_ocr_profile'}
 try:features=extract_features(page_count,result)
 except (ValueError,TypeError):return {**base,'reason':'incomplete_ocr_features'}
 try:return from_features(features,result['verbatim'],result['adult_readable'],page_count)
 except (OSError,ValueError,KeyError,TypeError):return {**base,'reason':'priority_model_unavailable'}

def for_submission(payload,saved,page_count):
 """Serve a score only for the current original AI text and current page count."""
 if not payload:return {'status':'not_scored','score':None,'reason':'no_saved_ocr_features'}
 if payload.get('status')!='scored':return payload
 if (saved.get('ai_status')!='completed' or saved.get('is_mock') or not isinstance(saved.get('ai_transcription'),str) or not isinstance(saved.get('ai_interpretation'),str)):
  return {'status':'not_scored','score':None,'reason':'current_ocr_unavailable'}
 if (payload.get('model_sha256')!=MODEL_SHA or payload.get('page_count')!=page_count or payload.get('verbatim_sha256')!=text_hash(saved['ai_transcription']) or payload.get('adult_readable_sha256')!=text_hash(saved['ai_interpretation'])):
  return {'status':'not_scored','score':None,'reason':'current_ocr_features_do_not_match'}
 return payload


def load_bootstrap():
 raw=(DATA/'bootstrap25.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!='1fe23a9c2ba6624733c36398cb33ce722f1a0337237638ea630cb7d172428a4f':raise ValueError('Bootstrap feature metadata changed')
 data=json.loads(raw)
 if data['profile']!=load_model()['input_profile']:raise ValueError('Bootstrap profile differs')
 return data['records']
