"""Stepwise Cloud Shell rollout. Exact deployed bases; no production traffic move."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request

PROJECT = 'sturdy-sentry-513821-e4'
REGION = 'us-east1'
REGISTRY = f'us-east1-docker.pkg.dev/{PROJECT}/cloud-run-source-deploy'
ROOT = Path(__file__).resolve().parent
RUNTIME = Path.home() / 'ms5-ai-assistant-state'
STATE = RUNTIME / 'state.json'
BASES = {
    'ocr': ('ac215-ocr', 'v5-test', 'ac215-ocr-00004-gin', '03de410e611f86ed7001ec70af687a9e9f4fd5e4745ba366a12a9375c7bd230b'),
    'backend': ('ac215-backend', 'ms4-backend-test', 'ac215-backend-00012-qan', 'f4db7192c8df6e4334ae03f58190c8f0fb9633695c25986cc5441f4b159ac19d'),
    'frontend': ('ac215-frontend', 'landing', 'ac215-frontend-00021-voq', '71de1fa85871561bb3bb9418be42b7886294c61ba94b5202108f636bd9c6d794'),
}
TAGS = {'ocr': 'ms5-chat-ocr', 'backend': 'ms5-chat-backend', 'frontend': 'ms5-ai-test'}
COMMON = [f'--project={PROJECT}', f'--region={REGION}']


def source_fingerprint():
    names = ['Dockerfile', 'document_chat.py', 'viewer.js', 'patch_review.py', 'patch_viewer.py']
    content = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def command(args):
    return subprocess.check_output(['gcloud', *args], text=True)


def describe(kind, name):
    return json.loads(command(['run', kind, 'describe', name, *COMMON, '--format=json']))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as file:
        json.dump(value, file, indent=2)
    temporary.replace(path)


def env(revision):
    return {item['name']: item.get('value') for item in revision['spec']['containers'][0].get('env', [])}


def routes(service):
    traffic = service['status']['traffic']
    return {'percent': {t['revisionName']: sum(i.get('percent', 0) for i in traffic if i['revisionName'] == t['revisionName'])
                        for t in traffic if t.get('percent', 0)},
            'tags': {t['tag']: t['revisionName'] for t in traffic if t.get('tag')}}


def tag_url(service, tag):
    return next(t['url'] for t in service['status']['traffic'] if t.get('tag') == tag)


def get(base, path):
    token = command(['auth', 'print-identity-token']).strip()
    request = urllib.request.Request(base + path, headers={'Authorization': 'Bearer ' + token})
    # Do not forward the bearer token to a redirect destination.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
        return json.load(response)


def protected(revision, changed):
    spec = copy.deepcopy(revision['spec'])
    container = spec['containers'][0]
    container.pop('image', None)
    container['env'] = sorted([e for e in container.get('env', []) if e['name'] not in changed], key=lambda x: x['name'])
    keys = ['run.googleapis.com/cloudsql-instances', 'run.googleapis.com/vpc-access-connector',
            'run.googleapis.com/vpc-access-egress', 'run.googleapis.com/encryption-key']
    annotations = revision.get('metadata', {}).get('annotations', {})
    return {'spec': spec, 'connections': {key: annotations.get(key) for key in keys}}


def guard_routes(service, baseline, key, state, allow_landing=False):
    actual = routes(service)
    expected = copy.deepcopy(baseline)
    candidate = state.get('candidates', {}).get(key)
    if candidate and TAGS[key] in actual['tags']:
        expected['tags'][TAGS[key]] = candidate['revision']
        if allow_landing and key == 'frontend':
            expected['tags']['landing'] = candidate['revision']
    if actual != expected:
        raise ValueError(f'{key}: traffic/tags changed since inspection. Stop and inspect; no production traffic will be moved.')


def inspect():
    if STATE.exists():
        raise ValueError('Saved rollout already exists. Continue its next step; do not replace the baseline.')
    state = {'stamp': time.strftime('%m%d%H%M%S', time.gmtime()), 'baselines': {}, 'candidates': {}, 'source_sha256': source_fingerprint()}
    for key, (service, tag, revision, digest) in BASES.items():
        resource = describe('services', service)
        if routes(resource)['tags'].get(tag) != revision:
            raise ValueError(f'{key}: selected tag no longer matches the reviewed version.')
        if resource['status'].get('latestCreatedRevisionName') != revision or resource['status'].get('latestReadyRevisionName') != revision:
            raise ValueError(f'{key}: newer or unready revision exists; inspect before proceeding.')
        original = describe('revisions', revision)
        if original['spec']['containers'][0]['image'] != f'{REGISTRY}/{service}@sha256:{digest}':
            raise ValueError(f'{key}: image differs from the reviewed digest.')
        write(RUNTIME / f'{key}-service.json', resource)
        write(RUNTIME / f'{key}-revision.json', original)
        state['baselines'][key] = routes(resource)
        state[key + '_url'] = tag_url(resource, tag)
        state[key + '_audience'] = resource['status']['url']
        print(f'{key}: {revision}; chat memory currently {env(original).get("ENABLE_CHAT_MEMORY", "false")}')
    if env(describe('revisions', BASES['ocr'][2])).get('OCR_MODE') != 'live':
        raise ValueError('OCR must retain live mode.')
    for key, path in [('ocr', '/document-chat'), ('backend', '/submissions/{record_id}/chat/conversations')]:
        schema = get(state[key + '_url'], '/openapi.json')
        if path not in schema.get('paths', {}):
            raise ValueError(f'{key}: chat endpoint missing in deployed image; a service build is needed first.')
    state['image'] = f'{REGISTRY}/ac215-frontend:ms5-ai-{state["stamp"]}'
    write(STATE, state)
    print('Read-only inspection passed; chat routes exist. No model call or cloud change made.')
    print('Next: python3 deploy.py build')


def build(state):
    if state.get('built_image'):
        print('Build already recorded:', state['built_image'])
        return
    if not state.get('build_id'):
        result = command(['builds', 'submit', str(ROOT), '--project=' + PROJECT, '--region=' + REGION,
                          '--tag=' + state['image'], '--async', '--format=value(id)']).strip()
        state['build_id'] = result
        write(STATE, state)
    result = json.loads(command(['builds', 'describe', state['build_id'], '--project=' + PROJECT,
                                 '--region=' + REGION, '--format=json']))
    if result['status'] != 'SUCCESS':
        print('Build:', state['build_id'], result['status'])
        print('Run python3 deploy.py build again after the build completes; it will reuse the build.')
        return
    entry = next(i for i in result['results']['images'] if i['name'] == state['image'])
    state['built_image'] = f'{REGISTRY}/ac215-frontend@{entry["digest"]}'
    write(STATE, state)
    print('Overlay build succeeded. Landing homepage and brand styles retained.')
    print('Next: python3 deploy.py ocr')


def deploy(key, state):
    service, _, baseline, digest = BASES[key]
    resource = describe('services', service)
    guard_routes(resource, state['baselines'][key], key, state)
    if state['candidates'].get(key, {}).get('verified'):
        print(key, 'already deployed:', state['candidates'][key]['url'])
        return
    for dependency in {'ocr': [], 'backend': ['ocr'], 'frontend': ['backend']}[key]:
        if not state['candidates'].get(dependency, {}).get('verified'):
            raise ValueError(f'Finish {dependency} verification first.')
    if not state.get('built_image'):
        raise ValueError('Finish the overlay build first.')
    existing = state['candidates'].get(key)
    latest = resource['status'].get('latestCreatedRevisionName')
    if latest != baseline and (not existing or latest != existing['revision']):
        raise ValueError(f'{key}: latest template changed. Stop to avoid inheriting other changes.')
    changed = {'ENABLE_CHAT_MEMORY': 'true'}
    if key == 'backend':
        changed.update(ENABLE_OCR_RETRIEVAL='false', OCR_SERVICE_URL=state['candidates']['ocr']['url'])
        old_env = env(json.loads((RUNTIME / 'backend-revision.json').read_text()))
        changed['OCR_AUTH_AUDIENCE'] = old_env.get('OCR_AUTH_AUDIENCE') or state['ocr_audience']
    if key == 'frontend':
        changed['API_BASE_URL'] = state['candidates']['backend']['url']
        old_env = env(json.loads((RUNTIME / 'frontend-revision.json').read_text()))
        changed['API_AUTH_AUDIENCE'] = old_env.get('API_AUTH_AUDIENCE') or state['backend_audience']
    image = state['built_image'] if key == 'frontend' else f'{REGISTRY}/{service}@sha256:{digest}'
    # Pin the original canonical audiences: tagged hostnames must not become audiences.
    original = json.loads((RUNTIME / f'{key}-revision.json').read_text())
    suffix = f'ai-{state["stamp"]}'
    candidate = service + '-' + suffix
    if latest == baseline:
        state['candidates'][key] = {'revision': candidate, 'url': ''}
        write(STATE, state)  # Keep the identity if the CLI response is lost.
        command(['run', 'deploy', service, *COMMON, '--image=' + image, '--revision-suffix=' + suffix,
                 '--update-env-vars=' + ','.join(f'{k}={v}' for k, v in changed.items()),
                 '--no-traffic', '--tag=' + TAGS[key], '--quiet'])
    resource = describe('services', service)
    guard_routes(resource, state['baselines'][key], key, state)
    revision = describe('revisions', candidate)
    if not any(c.get('type') == 'Ready' and c.get('status') == 'True' for c in revision['status'].get('conditions', [])):
        raise ValueError('Candidate is not Ready; existing routes retained.')
    if (revision['spec']['containers'][0]['image'] != image
            or protected(revision, changed) != protected(original, changed)
            or any(env(revision).get(k) != v for k, v in changed.items())):
        raise ValueError('Candidate configuration differs from the intended flags/URL only. Existing routes retained.')
    state['candidates'][key]['url'] = tag_url(resource, TAGS[key])
    state['candidates'][key]['verified'] = True
    write(STATE, state)
    print(key, 'chat memory enabled:', state['candidates'][key]['url'])
    print('Existing tags and production traffic retained.')
    print('Next: python3 deploy.py ' + {'ocr': 'backend', 'backend': 'frontend', 'frontend': 'verify'}[key])


def verify(state):
    for key in BASES:
        if not state['candidates'].get(key, {}).get('verified'):
            raise ValueError(f'{key} has not completed deployment verification.')
        service = describe('services', BASES[key][0])
        guard_routes(service, state['baselines'][key], key, state, allow_landing=state.get('activated', False))
        revision = describe('revisions', state['candidates'][key]['revision'])
        if env(revision).get('ENABLE_CHAT_MEMORY') != 'true':
            raise ValueError(f'{key}: chat memory is not true')
        if key == 'backend' and env(revision).get('ENABLE_OCR_RETRIEVAL') != 'false':
            raise ValueError('Cross-document retrieval must remain off.')
        print(key, state['candidates'][key]['revision'], 'ENABLE_CHAT_MEMORY=true')
    # Read-only API check; never create a conversation or call the model here.
    backend = state['candidates']['backend']['url']
    rows = get(backend, '/submissions')
    if rows:
        from urllib.parse import quote
        get(backend, '/submissions/' + quote(rows[0]['record_id'], safe='') + '/chat/conversations')
    print('Three-service flags and saved-history API verified. No model requests made.')
    print('Test link:', state['candidates']['frontend']['url'])
    print('Check one saved essay with two follow-up questions, then reload its history.')
    print('To update the landing link: python3 deploy.py activate')


def activate(state):
    verify(state)
    resource = describe('services', BASES['frontend'][0])
    guard_routes(resource, state['baselines']['frontend'], 'frontend', state, allow_landing=state.get('activated', False))
    command(['run', 'services', 'update-traffic', BASES['frontend'][0], *COMMON,
             '--update-tags=landing=' + state['candidates']['frontend']['revision'], '--quiet'])
    state['activated'] = True
    write(STATE, state)
    verify(state)
    print('Landing updated:', tag_url(describe('services', BASES['frontend'][0]), 'landing'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['inspect', 'build', 'ocr', 'backend', 'frontend', 'verify', 'activate'])
    args = parser.parse_args()
    try:
        if args.step == 'inspect':
            inspect()
        else:
            data = json.loads(STATE.read_text())
            current_source = source_fingerprint()
            if not data.get('source_sha256') and not data.get('build_id') and not data.get('candidates'):
                data['source_sha256'] = current_source
                write(STATE, data)
            if data.get('source_sha256') != current_source:
                raise ValueError('Package changed after a build/rollout was started. Share this status before continuing.')
            if args.step == 'build':
                build(data)
            elif args.step in BASES:
                deploy(args.step, data)
            elif args.step == 'verify':
                verify(data)
            else:
                activate(data)
    except (ValueError, KeyError, StopIteration, FileNotFoundError) as error:
        raise SystemExit('Stopped: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__)) from None
    except (subprocess.CalledProcessError, urllib.error.URLError, TimeoutError):
        raise SystemExit('Cloud command/API check did not finish. Share the command status, without tokens or environment values.') from None
