"""Grouped model comparison, training-only threshold tuning and untouched-student validation."""
import argparse
import csv
import hashlib
import io
import json
import math
import tempfile
from pathlib import Path
import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import VarianceThreshold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT=Path(__file__).resolve().parent
SCHEMA=json.loads((ROOT/'feature_schema.json').read_text())


def read_bytes(path):
    if path.startswith('gs://'):
        from google.cloud import storage
        bucket,key=path[5:].split('/',1)
        return storage.Client().bucket(bucket).blob(key).download_as_bytes()
    return Path(path).read_bytes()


def validate_rows(rows,contract=None):
    if not rows or len({r['record_id'] for r in rows})!=len(rows):raise ValueError('Empty or duplicate dataset records')
    if contract:
        if set(contract['records'])!={r['record_id'] for r in rows}:raise ValueError('Dataset differs from frozen record set')
        for r in rows:
            expected=contract['records'][r['record_id']]
            if any(r[k]!=expected[k] for k in expected):raise ValueError('Frozen student/split assignment changed')
            if r['student_id'] in contract['forbidden_final_test_students']:raise ValueError('Final test student entered training/validation')
    groups={s:{r['student_id'] for r in rows if r['split']==s} for s in ['train','validation']}
    if groups['train']&groups['validation']:raise ValueError('Student overlap between train and validation')
    if not groups['train'] or not groups['validation'] or any(r['split'] not in groups for r in rows):raise ValueError('Invalid split')
    for r in rows:
        if r['prompt_version']!='v5' or r['model_version']!='gpt-6.1-terra' or int(r['memory_retrieval_enabled'])!=0:raise ValueError('Incompatible inference profile')
        if any(not math.isfinite(float(r[k])) or float(r[k])<0 for k in SCHEMA['new_features']):raise ValueError('Invalid inference feature')
        error=float(r['reference_cer_no_spaces'])
        if not math.isfinite(error) or error<0 or int(r['priority_review_label'])!=int(error>=.15):raise ValueError('Label differs from frozen CER definition')
    audit={}
    for split in groups:
        part=[r for r in rows if r['split']==split]
        audit[split]={'compositions':len(part),'students':len(groups[split]),'positive':sum(int(r['priority_review_label']) for r in part),
                      'positive_student_groups':len({r['student_id'] for r in part if int(r['priority_review_label'])}),
                      'negative_student_groups':len({r['student_id'] for r in part if not int(r['priority_review_label'])})}
    audit['feature_variation']={k:len({float(r[k]) for r in rows if r['split']=='train'}) for k in SCHEMA['new_features']}
    return audit


def count_metrics(y,pred):
    y=np.asarray(y,dtype=int);pred=np.asarray(pred,dtype=bool)
    tp=int(np.sum((y==1)&pred));fp=int(np.sum((y==0)&pred));fn=int(np.sum((y==1)&~pred));tn=int(np.sum((y==0)&~pred))
    precision=tp/(tp+fp) if tp+fp else 0.0
    recall=tp/(tp+fn) if tp+fn else None
    return {'tp':tp,'fp':fp,'fn':fn,'tn':tn,'precision':precision,'recall':recall,
            'review_count':tp+fp,'review_fraction':float(np.mean(pred)),
            'f1':2*precision*recall/(precision+recall) if recall is not None and precision+recall else 0.0}


def cluster_intervals(y,pred,groups,repetitions=1000):
    rng=np.random.default_rng(216);unique=np.unique(groups)
    indices={g:np.flatnonzero(groups==g) for g in unique};values={'precision':[],'recall':[],'review_fraction':[]}
    for _ in range(repetitions):
        ix=np.concatenate([indices[g] for g in rng.choice(unique,size=len(unique),replace=True)])
        metric=count_metrics(y[ix],pred[ix])
        for key in values:
            if metric[key] is not None:values[key].append(metric[key])
    return {key:list(map(float,np.quantile(value,[.025,.975]))) if value else None for key,value in values.items()}


def sweep(y,scores):
    thresholds=sorted(set([0.,.05,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.000001]+list(map(float,scores))))
    return [{'threshold':t,**count_metrics(y,scores>=t)} for t in thresholds]


def policies(y,scores):
    rows=sweep(y,scores)
    recall=[r for r in rows if r['recall'] is not None and r['recall']>=.90]
    budget=[r for r in rows if r['review_fraction']<=.30]
    return {'default_0_5':.5,
      'oof_target_recall_90':min(recall,key=lambda r:(r['review_fraction'],-r['threshold']))['threshold'],
      'oof_review_budget_30':max(budget,key=lambda r:((r['recall'] or 0),r['precision'],r['threshold']))['threshold']}


def estimator(recipe):
    if recipe=='new_random_forest':
        return make_pipeline(VarianceThreshold(),RandomForestClassifier(n_estimators=200,max_depth=8,min_samples_leaf=3,class_weight='balanced_subsample',random_state=216,n_jobs=1))
    return make_pipeline(VarianceThreshold(),StandardScaler(),LogisticRegression(solver='liblinear',class_weight='balanced',random_state=216))


def fit_compare(rows,out,*,contract=None,minimum_positive_groups=10,bootstrap_repetitions=1000,model_callback=None,estimator_factory=estimator):
    audit=validate_rows(rows,contract)
    if audit['train']['positive_student_groups']<minimum_positive_groups or audit['train']['negative_student_groups']<2:
        raise ValueError('Too few positive training student groups; collect more data before fitting (minimum 10 by default).')
    tr=[r for r in rows if r['split']=='train'];va=[r for r in rows if r['split']=='validation']
    y=np.array([int(r['priority_review_label']) for r in tr]);yv=np.array([int(r['priority_review_label']) for r in va])
    groups=np.array([r['student_id'] for r in tr]);gv=np.array([r['student_id'] for r in va])
    splits=None
    for folds in range(min(5,len(np.unique(groups))),1,-1):
        candidate=list(StratifiedGroupKFold(n_splits=folds,shuffle=True,random_state=216).split(np.zeros((len(tr),1)),y,groups))
        if all(len(set(y[a]))==len(set(y[b]))==2 for a,b in candidate):splits=candidate;break
    if splits is None:raise ValueError('Cannot form grouped out-of-fold predictions with both labels')
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    result={'dataset':audit,'sklearn_version':sklearn.__version__,'folds':len(splits),'model_selection':'maximum training OOF average precision; validation not used to select model or thresholds',
       'validation_status':'limited_positive_student_evidence' if audit['validation']['positive_student_groups']<10 else 'development_validation_only_not_final_test',
       'deployment_ready':False,'models':{},'baselines':{},'label_caveat':'Reference CER>=.15 is an error proxy, not a human priority decision; final holdout untouched.'}
    best=None;best_ap=-1.;predictions=[];threshold_rows=[]
    for recipe in ['old_four_feature_logistic','new_nine_feature_logistic','new_random_forest']:
        names=SCHEMA['old_features'] if recipe=='old_four_feature_logistic' else SCHEMA['new_features']
        x=np.array([[float(r[k]) for k in names] for r in tr]);xv=np.array([[float(r[k]) for k in names] for r in va]);oof=np.full(len(tr),np.nan)
        for a,b in splits:
            assert not set(groups[a])&set(groups[b])
            model=estimator_factory(recipe);model.fit(x[a],y[a]);oof[b]=model.predict_proba(x[b])[:,1]
        assert np.isfinite(oof).all()
        model=estimator_factory(recipe);model.fit(x,y);scores=model.predict_proba(xv)[:,1]
        policy=policies(y,oof);ap=float(average_precision_score(y,oof))
        metrics={'features':names,'training_oof_average_precision':ap,'threshold_source':'training grouped OOF only','policies':{},
          'validation_average_precision':float(average_precision_score(yv,scores)) if yv.sum() else None,
          'validation_roc_auc':float(roc_auc_score(yv,scores)) if len(set(yv))==2 else None,'top_k':{}}
        for name,threshold in policy.items():
            flagged=scores>=threshold
            metrics['policies'][name]={'threshold':threshold,**count_metrics(yv,flagged),
               'student_cluster_bootstrap_95pct':cluster_intervals(yv,flagged,gv,bootstrap_repetitions)}
        for fraction in [.1,.2,.3,.5]:
            flagged=np.zeros(len(va),dtype=bool);flagged[np.argsort(-scores,kind='stable')[:math.ceil(len(va)*fraction)]]=True
            metrics['top_k'][str(fraction)]=count_metrics(yv,flagged)
        for field in ['cohort','instrument']:
            if all(field in r for r in va):
                metrics['validation_by_'+field]={}
                for value in sorted({r[field] for r in va}):
                    ix=np.array([i for i,r in enumerate(va) if r[field]==value])
                    metrics['validation_by_'+field][value]=count_metrics(yv[ix],scores[ix]>=.5)
        result['models'][recipe]=metrics
        for cutoff in [.10,.15,.20]:
            alternative=np.array([int(float(r['reference_cer_no_spaces'])>=cutoff) for r in va])
            metrics.setdefault('label_sensitivity_default_0_5',{})[str(cutoff)]=count_metrics(alternative,scores>=.5)
        for row in sweep(yv,scores):threshold_rows.append({'model':recipe,**row,'usage':'descriptive validation sweep; not an independent final-test result'})
        for r,score in zip(va,scores):predictions.append({'model':recipe,'record_id':r['record_id'],'student_id':r['student_id'],'label':r['priority_review_label'],'score':float(score)})
        artifact={'model':model,'feature_names':names,'prompt_version':'v5','label_cutoff':.15,'memory_profile':'off during data collection','decision_threshold':None,'candidate_thresholds':policy,'deployment_ready':False}
        joblib.dump(artifact,out/(recipe+'.joblib'))
        if model_callback is not None:
            model_callback(recipe,model,names)
        if ap>best_ap:best_ap=ap;best=recipe
    result['selected_by_training_oof']=best
    (out/'model.joblib').write_bytes((out/(best+'.joblib')).read_bytes())
    result['baselines']['review_all']=count_metrics(yv,np.ones(len(va),dtype=bool))
    result['baselines']['gpt_needs_review']=count_metrics(yv,np.array([float(r['ocr_needs_review']) for r in va])>=.5)
    density=np.array([float(r['uncertainty_per_100_characters']) for r in va]);flagged=np.zeros(len(va),dtype=bool)
    flagged[np.argsort(-density,kind='stable')[:math.ceil(.3*len(va))]]=True
    result['baselines']['uncertainty_density_top30pct']=count_metrics(yv,flagged)
    for name,data in [('validation_predictions.csv',predictions),('validation_threshold_sweep.csv',threshold_rows)]:
        with (out/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    (out/'metrics.json').write_text(json.dumps(result,indent=2))
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',required=True);parser.add_argument('--output',required=True);parser.add_argument('--audit-only',action='store_true')
    args=parser.parse_args();raw=read_bytes(args.data)
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    contract=json.loads((ROOT/'dataset_contract.json').read_text());audit=validate_rows(rows,contract)
    print(json.dumps(audit,indent=2),flush=True)
    if audit['train']['positive_student_groups']<10 or audit['train']['negative_student_groups']<2:raise SystemExit('Too few positive student groups. No training job should be submitted yet.')
    if args.audit_only:return
    with tempfile.TemporaryDirectory() as tmp:
        result=fit_compare(rows,tmp,contract=contract)
        (Path(tmp)/'run_config.json').write_text(json.dumps({'data_sha256':hashlib.sha256(raw).hexdigest(),'contract_sha256':hashlib.sha256((ROOT/'dataset_contract.json').read_bytes()).hexdigest(),'feature_schema':SCHEMA},indent=2))
        if args.output.startswith('gs://'):
            from google.cloud import storage
            bucket,prefix=args.output[5:].split('/',1);client=storage.Client()
            for path in Path(tmp).iterdir():client.bucket(bucket).blob(prefix.rstrip('/')+'/'+path.name).upload_from_filename(str(path))
        else:
            import shutil
            shutil.copytree(tmp,args.output,dirs_exist_ok=True)
    print(json.dumps({'status':'trained_candidate_only','selected_model':result['selected_by_training_oof'],'validation_status':result['validation_status'],'deployment_ready':False},indent=2))

if __name__=='__main__':main()
