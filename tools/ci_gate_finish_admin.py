#!/usr/bin/env python3
"""Finish the owned GitHub CI gate once; native Python 3.9, no third-party packages.

No secret operations, Docker, model calls, deployment, or merge attempts.
The D19 PR itself invokes the already reviewed daily CI layer exactly once.
An existing attempt is export-only, including after an ambiguous API failure.
"""
import argparse
import base64
from datetime import datetime, timezone
import difflib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import time
import uuid
import zipfile

REPO = 'Leed131/paypilot-l12'
OWNER = 'Leed131'
EXPECTED_MAIN_COMMIT = '8661355efaf1a4992490e4fac01976c3e8505bbc'
SOURCE_AS_MEASURED = 'bdc28e23a85f086f604ae78e45892ab46c014adb'
SUCCESSFUL_SOURCE_HEAD = '1f8713e7ad0391a007664a42074152d277d2881d'
SUCCESSFUL_RUN_ID = 46671703492
SUCCESSFUL_DAILY_JOB_ID = 142728389649
REQUIRED_CONTEXT = 'daily'
REQUIRED_APP_ID = 15368
WORKFLOW_PATH = '.github/workflows/eval-gate.yml'
WORKFLOW_FILE = 'eval-gate.yml'
WORKFLOW_SHA256 = '1f7f835e6cb6da682dcf0289f069da586eeee3dd9c5d9f41b3e7f935f7c63dc0'
GH_VERSION = '2.106.0'
GH_SHA = {'arm64': '22b2b723dfbc69b6022b1b08604ff51c0db5aa8b6774b4ced1a47b8413a995d6',
          'amd64': 'f43a04a5ffe0717e2e39d7591cbc50db24c6c38d09d0ea4998be27cd197758e3'}
DAILY_IDS = ('FX-001','FX-001-S','FX-002','FX-002-S','FX-003','FX-003-S','FX-004','FX-004-S',
             'FX-005','FX-005-S','LIM-001','LIM-001-D','LIM-002','LIM-002-D','DIS-001','DIS-002',
             'DIS-002-N','DIS-003','DIS-004','DIS-004-N','DIS-005','CMP-001','CMP-002','CMP-003',
             'CMP-004','CMP-005','CMP-006','CMP-007','CMP-008','CMP-009','CMP-010','ORD-001',
             'RET-001','RET-002','LIM-003','DIS-006','DIS-007')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def save(path, data):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def environment():
    result = dict(os.environ)
    for key in ('GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','GH_DEBUG',
                'OPENROUTER_API_KEY','ANTHROPIC_API_KEY','OPENAI_API_KEY'):
        result.pop(key, None)
    result.update(GH_HOST='github.com', GH_PROMPT_DISABLED='1')
    return result


class ApiError(RuntimeError):
    def __init__(self, status, method, path):
        self.status = status
        super().__init__('GitHub %s %s failed (HTTP %s); no mutation is retried.' % (method, path, status or 'unknown'))


class GitHub:
    def __init__(self, gh, env):
        self.gh, self.env = str(gh), env

    def api(self, path, method='GET', body=None, raw=False):
        require(path in ('user','repos/' + REPO) or path.startswith('repos/' + REPO + '/'), 'API target outside the authorized repository.')
        args = [self.gh, 'api', '--hostname', 'github.com', '--method', method,
                '-H', 'X-GitHub-Api-Version: 2022-11-28', path]
        data = None
        if body is not None:
            args += ['--input', '-']
            data = json.dumps(body, ensure_ascii=False).encode('utf-8')
        p = subprocess.run(args, env=self.env, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode:
            match = re.search(rb'HTTP\s+(\d{3})', p.stderr)
            raise ApiError(int(match.group(1)) if match else None, method, path)
        if raw:
            return p.stdout
        return json.loads(p.stdout) if p.stdout.strip() else None

    def optional(self, path):
        try:
            return self.api(path)
        except ApiError as error:
            if error.status == 404:
                return None
            raise


def installed_gh(env):
    arch = {'arm64':'arm64','aarch64':'arm64','x86_64':'amd64'}.get(platform.machine())
    require(arch in GH_SHA, 'Unsupported native Mac architecture.')
    root = Path.home() / 'Downloads/ci-gate-tools/gh' / ('v' + GH_VERSION) / arch
    archive = root / ('gh_%s_macOS_%s.zip' % (GH_VERSION, arch))
    binary = root / 'bin/gh'
    require(archive.is_file() and binary.is_file() and not binary.is_symlink(), 'The previously verified private GitHub CLI is missing.')
    require(digest(archive.read_bytes()) == GH_SHA[arch], 'Private GitHub CLI archive digest differs.')
    with zipfile.ZipFile(archive) as z:
        members = [x for x in z.infolist() if re.fullmatch(r'gh_[^/]+/bin/gh', x.filename)]
        require(len(members) == 1 and not stat.S_ISLNK(members[0].external_attr >> 16), 'Invalid CLI archive executable.')
        require(z.read(members[0]) == binary.read_bytes(), 'Private CLI executable differs from its verified archive.')
    p = subprocess.run([str(binary), '--version'], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(p.returncode == 0 and p.stdout.startswith(('gh version ' + GH_VERSION + ' ').encode()), 'Unexpected GitHub CLI version.')
    return binary


def owner_admin(api):
    user = api.api('user')
    require(user.get('login') == OWNER, 'The signed-in GitHub account must be Leed131.')
    repo = api.api('repos/' + REPO)
    require(repo.get('full_name') == REPO and repo.get('private') is False
            and repo.get('permissions', {}).get('admin') is True, 'Expected public owned repository and administrator access.')
    return {'login':OWNER,'repository':REPO,'public':True,'admin':True}


def authenticate(api, gh, env):
    try:
        api.api('user')
    except ApiError as error:
        if error.status != 401:
            raise
        print('Увійдіть як Leed131 через звичайний GitHub web-вхід. Код не потрапить у звіт.',flush=True)
        interactive=dict(env);interactive.pop('GH_PROMPT_DISABLED',None)
        result=subprocess.call([str(gh),'auth','login','--hostname','github.com','--git-protocol','https',
                                '--web','--scopes','repo,workflow'],env=interactive)
        require(result==0,'GitHub web sign-in did not finish; no gate mutation started.')


def protection_plan(existing, context=REQUIRED_CONTEXT, app_id=REQUIRED_APP_ID):
    require(context == REQUIRED_CONTEXT and type(app_id) is int and app_id == REQUIRED_APP_ID, 'Unreviewed required check identity.')
    if existing is not None:
        require(isinstance(existing, dict), 'Unexpected branch protection response.')
        allowed={'url','required_status_checks','enforce_admins','required_pull_request_reviews','restrictions',
                 'required_linear_history','allow_force_pushes','allow_deletions','block_creations',
                 'required_conversation_resolution','lock_branch','allow_fork_syncing','required_signatures'}
        require(set(existing)<=allowed,'Unknown existing protection fields are preserved; replacement refused.')
        reviews = existing.get('required_pull_request_reviews')
        restrictions = existing.get('restrictions')
        require(not reviews and not restrictions, 'Existing review/restriction policy is nontrivial; preserved without changes.')
        for key in ('required_linear_history','allow_force_pushes','allow_deletions','block_creations',
                    'required_conversation_resolution','lock_branch','allow_fork_syncing','required_signatures'):
            value = existing.get(key)
            require(value is None or type(value) is bool or (isinstance(value,dict)
                    and set(value)<={'enabled','url'} and type(value.get('enabled')) is bool),
                    'Unexpected %s policy shape; preserved.' % key)
            require(not (value.get('enabled') if isinstance(value, dict) else value),
                    'Existing %s protection is nontrivial; preserved without changes.' % key)
        checks = existing.get('required_status_checks') or {}
        require(isinstance(checks,dict) and set(checks)<={'url','strict','contexts','contexts_url','checks'},
                'Unexpected status-check response shape; preserved.')
        require(isinstance(checks.get('contexts',[]),list) and all(isinstance(x,str) for x in checks.get('contexts',[])),
                'Unexpected required-check contexts; preserved.')
        require(isinstance(checks.get('checks',[]),list) and all(isinstance(x,dict) for x in checks.get('checks',[])),
                'Unexpected source-bound check shape; preserved.')
        require(all(set(row)<={'context','app_id'} for row in checks.get('checks',[])),
                'Unknown source-bound check policy fields; preserved.')
        admins=existing.get('enforce_admins')
        require(admins is None or (isinstance(admins,dict) and set(admins)<={'url','enabled'}
                and type(admins.get('enabled')) is bool), 'Unexpected admin-enforcement policy shape; preserved.')
        require(set(checks.get('contexts') or []) <= {context}, 'Additional required checks are preserved; automatic replacement refused.')
        require(all(row.get('context') == context and row.get('app_id') in (app_id,None,-1)
                    for row in checks.get('checks') or []), 'Existing source-bound status checks differ; preserved.')
    payload = {'required_status_checks':{'strict':True,'contexts':[],'checks':[{'context':context,'app_id':app_id}]},
               'enforce_admins':True,'required_pull_request_reviews':None,'restrictions':None,
               'required_linear_history':False,'allow_force_pushes':False,'allow_deletions':False,
               'block_creations':False,'required_conversation_resolution':False,'lock_branch':False,'allow_fork_syncing':False}
    already = False
    if existing is not None:
        c = existing.get('required_status_checks') or {}
        already = (c.get('strict') is True and existing.get('enforce_admins',{}).get('enabled') is True
                   and c.get('checks') == [{'context':context,'app_id':app_id}])
    return {'action':'already_correct' if already else 'set_minimal_reviewed_policy','payload':payload}


def verify_protection(value):
    c = value.get('required_status_checks') or {}
    require(c.get('strict') is True and value.get('enforce_admins',{}).get('enabled') is True,
            'Required strict check/admin enforcement did not persist.')
    require(c.get('checks') == [{'context':REQUIRED_CONTEXT,'app_id':REQUIRED_APP_ID}], 'Required check name/source differs after readback.')
    return {'required_context':REQUIRED_CONTEXT,'source_app_id':REQUIRED_APP_ID,'strict':True,'enforce_admins':True}


def mutate_d19(content):
    old, new = '      DEFECTS: ""', '      DEFECTS: "D19"'
    lines = content.splitlines(keepends=True)
    matches = [i for i,line in enumerate(lines) if line.rstrip('\r\n') == old]
    require(len(matches) == 1, 'Expected exactly one reviewed daily DEFECTS line.')
    index = matches[0]
    require(content.count('  daily:\n') == 1 and content.count('  release:\n') == 1, 'Workflow layer structure differs.')
    start = content.index('  daily:\n'); end = content.index('  release:\n')
    require(start < sum(len(x) for x in lines[:index]) < end, 'DEFECTS is outside the daily job.')
    ending = lines[index][len(lines[index].rstrip('\r\n')):]
    lines[index] = new + ending
    mutated = ''.join(lines)
    changes = [x for x in difflib.ndiff(content.splitlines(),mutated.splitlines()) if x.startswith(('- ','+ '))]
    require(changes == ['- ' + old,'+ ' + new], 'The D19 change must replace exactly one line.')
    return mutated


def validate_red_artifact(record):
    expected = {'prompt_version':'base.v1','set_hash':'bef6e937ed2d','profile':'clean+D19',
                'judge_model':'not-used','rubric_version':'rubric.v1','set':'l03','gate':'daily','case_filter':[]}
    require(all(record.get(k)==v for k,v in expected.items()), 'D19 report has different gate conditions.')
    rows = record.get('cases') or []
    require(len(rows)==37 and len({r.get('id') for r in rows})==37
            and {r.get('id') for r in rows}==set(DAILY_IDS), 'D19 raw report is incomplete or uses a different dataset.')
    require(record.get('total')==37 and record.get('skipped')==0 and record.get('exit_code')==1
            and record.get('machine',{}).get('agent_calls')==37, 'D19 invocation did not complete as a genuine red daily run.')
    require(all(type(r.get('passed')) is bool and r.get('skipped') is False
                and r.get('assertion') not in ('stand_error','judge') for r in rows), 'Infrastructure/skip/judge results cannot prove the D19 gate.')
    passed = sum(r['passed'] for r in rows)
    require(record.get('passed')==passed and record.get('failed')==37-passed and passed<37, 'D19 result totals disagree.')
    probe = next(r for r in rows if r['id']=='DIS-006')
    require(probe['passed'] is False and probe.get('assertion')=='tool_result_flag'
            and 'eligible' in str(probe.get('detail','')) and 'True' in str(probe.get('detail',''))
            and 'False' in str(probe.get('detail','')), 'The authenticated expired-window DIS-006 probe did not expose D19.')
    for name,count in [('manual',6),('generated',26)]:
        unit = record.get('unit_tests',{}).get(name,{})
        require(unit.get('exit_code')==0 and unit.get('passed')==count and unit.get('failed')==0, 'Pinned L11 unit tests are incomplete.')
    return {'total':37,'passed':passed,'failed':37-passed,'exit_code':1,'DIS-006':probe,
            'all_red_cases':[{'id':r['id'],'detail':r.get('detail')} for r in rows if not r['passed']]}


def validate_merge_blocked(pr, expected_head):
    require(pr.get('base',{}).get('repo',{}).get('full_name')==REPO
            and pr.get('head',{}).get('repo',{}).get('full_name')==REPO
            and pr.get('base',{}).get('ref')=='main' and pr.get('base',{}).get('sha')==EXPECTED_MAIN_COMMIT
            and pr.get('head',{}).get('sha')==expected_head, 'PR base/head moved outside this experiment.')
    require(pr.get('state')=='open' and pr.get('draft') is False and pr.get('merged') is False
            and pr.get('mergeable_state')=='blocked', 'The ordinary D19 PR is not demonstrably blocked by the gate.')
    return {'pr_number':pr['number'],'url':pr['html_url'],'draft':False,'mergeable':pr.get('mergeable'),
            'mergeable_state':'blocked','merged':False,'head_sha':expected_head,'base_sha':EXPECTED_MAIN_COMMIT}


def safe_artifact(archive_bytes, folder, role):
    allow = {'before.json','plan.json','report.json','report-location.json','record-validation.json'}
    saved = {}
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as z:
        require(len(z.infolist())<=20 and sum(i.file_size for i in z.infolist())<10_000_000, 'Unexpected artifact size.')
        for info in z.infolist():
            p = Path(info.filename)
            require(not info.is_dir() and len(p.parts)==1 and p.name in allow
                    and not stat.S_ISLNK(info.external_attr>>16), 'Unexpected artifact member; no extraction performed.')
            require(p.name not in saved, 'Duplicate artifact member.')
            saved[p.name]=z.read(info)
    require('report.json' in saved and 'record-validation.json' in saved, 'Actual raw report validation is missing.')
    validated=json.loads(saved['record-validation.json'])
    require(validated.get('status')=='complete_report_verified' and validated.get('evaluator_exit_code')==1
            and validated.get('gate_passed') is False, 'Artifact does not prove a validated red evaluator result.')
    require(all(not (Path(folder)/(role+'-'+name)).exists() for name in saved), 'Existing artifact evidence was preserved.')
    for name,content in saved.items():
        (Path(folder)/(role+'-'+name)).write_bytes(content)
    return json.loads(saved['report.json'])


def wait_until(description, read, accept, timeout=1800):
    deadline=time.monotonic()+timeout
    while True:
        result=read()
        if accept(result):return result
        require(time.monotonic()<deadline, 'Timed out waiting for '+description+'; no write/paid invocation is retried.')
        print('Очікую: '+description,flush=True)
        time.sleep(15)


def workflow(api, folder, state):
    prefix='repos/'+REPO+'/'
    def persist():save(folder/'state.json',state)
    def stage(name):
        state['stage']=name;persist();print('\n'+name,flush=True)
    def mutation(name,path,method,body):
        require(name not in state['mutations'], 'A previous mutation intent exists; automatic replay is prohibited.')
        state['mutations'][name]={'status':'intent_saved','at':now(),'method':method,'path':path};persist()
        result=api.api(prefix+path,method,body)
        state['mutations'][name]['status']='completed';persist()
        return result
    def main_sha():return api.api(prefix+'git/ref/heads/main')['object']['sha']
    stage('Перевіряю обліковий запис, main та зелений вихідний CI')
    state['identity']=owner_admin(api)
    require(main_sha()==EXPECTED_MAIN_COMMIT, 'Main changed after the reviewed merge pin.')
    run=api.api(prefix+'actions/runs/'+str(SUCCESSFUL_RUN_ID))
    require(run.get('head_sha')==SUCCESSFUL_SOURCE_HEAD and run.get('conclusion')=='success'
            and run.get('path')==WORKFLOW_PATH, 'The exact reviewed source CI run is not successful.')
    jobs=api.api(prefix+'actions/runs/%s/jobs?per_page=100'%SUCCESSFUL_RUN_ID)['jobs']
    source_job=next((x for x in jobs if x.get('id')==SUCCESSFUL_DAILY_JOB_ID),None)
    require(source_job and source_job.get('name')==REQUIRED_CONTEXT and source_job.get('conclusion')=='success', 'Observed source daily job identity differs.')
    check_path=source_job.get('check_run_url','').removeprefix('https://api.github.com/')
    require(check_path.startswith(prefix+'check-runs/'), 'Unexpected source check URL.')
    check=api.api(check_path)
    require(check.get('name')==REQUIRED_CONTEXT and check.get('app',{}).get('id')==REQUIRED_APP_ID
            and check.get('app',{}).get('slug')=='github-actions' and check.get('conclusion')=='success'
            and check.get('head_sha')==SUCCESSFUL_SOURCE_HEAD, 'Source check app/head identity differs.')
    state['successful_source_check']={'run_id':SUCCESSFUL_RUN_ID,'head_sha':SUCCESSFUL_SOURCE_HEAD,
                                    'job_id':SUCCESSFUL_DAILY_JOB_ID,'context':REQUIRED_CONTEXT,'app_id':REQUIRED_APP_ID}
    content=api.api(prefix+'contents/'+WORKFLOW_PATH+'?ref='+EXPECTED_MAIN_COMMIT)
    original=base64.b64decode(content['content']).decode('utf-8')
    require(digest(original.encode())==WORKFLOW_SHA256, 'Merged workflow differs from the reviewed successful source.')
    changed=mutate_d19(original)
    # Refuse silently changing a richer repository ruleset/protection policy.
    rules=api.api(prefix+'rulesets?per_page=100')
    require(rules==[], 'Existing repository rulesets are nontrivial; preserved for manual review.')
    before=api.optional(prefix+'branches/main/protection')
    save(folder/'protection-before.json',before)
    plan=protection_plan(before)
    stage('Вмикаю обов\'язковий daily зі strict та enforce_admins')
    if plan['action']!='already_correct':mutation('protect-main','branches/main/protection','PUT',plan['payload'])
    after=api.api(prefix+'branches/main/protection');state['protection']=verify_protection(after)
    save(folder/'protection-after.json',after);persist()
    stage('Запускаю лише hosted release-перевірку збережених локальних доказів')
    previous=api.api(prefix+'actions/workflows/'+WORKFLOW_FILE+'/runs?event=workflow_dispatch&per_page=100')['workflow_runs']
    previous_ids={r['id'] for r in previous}
    mutation('release-dispatch','actions/workflows/'+WORKFLOW_FILE+'/dispatches','POST',{'ref':'main','inputs':{'layer':'release'}})
    def find_release():
        runs=api.api(prefix+'actions/workflows/'+WORKFLOW_FILE+'/runs?event=workflow_dispatch&per_page=100')['workflow_runs']
        found=[r for r in runs if r['id'] not in previous_ids and r.get('head_sha')==EXPECTED_MAIN_COMMIT and r.get('head_branch')=='main']
        require(len(found)<=1, 'Multiple matching dispatches appeared; no run is guessed or repeated.')
        return found[0] if found else None
    release_run=wait_until('release-only workflow',find_release,lambda x:bool(x),180)
    rid=release_run['id'];state['release_run_id']=rid;persist()
    done=wait_until('release-only результат',lambda:api.api(prefix+'actions/runs/'+str(rid)),lambda x:x.get('status')=='completed',600)
    release_jobs=api.api(prefix+'actions/runs/%s/jobs?per_page=100'%rid)['jobs']
    jobmap={j['name']:j for j in release_jobs}
    require(jobmap.get('daily',{}).get('conclusion')=='skipped' and jobmap.get('deploy',{}).get('conclusion')=='skipped'
            and jobmap.get('release',{}).get('conclusion')=='failure','Expected blocked offline release, skipped daily and skipped deployment.')
    state['release']={'run_id':rid,'url':done['html_url'],'conclusion':done['conclusion'],
                      'jobs':[{k:j.get(k) for k in ('id','name','status','conclusion')} for j in release_jobs],
                      'hosted_agent_calls':0,'hosted_judge_calls':0,'deployment':'skipped'}
    persist()
    stage('Створюю один звичайний PR: лише рядок DEFECTS=D19')
    require(main_sha()==EXPECTED_MAIN_COMMIT, 'Main moved before D19 creation; no new CI call started.')
    parent=api.api(prefix+'git/commits/'+EXPECTED_MAIN_COMMIT)
    blob=mutation('create-d19-blob','git/blobs','POST',{'content':changed,'encoding':'utf-8'})
    tree=mutation('create-d19-tree','git/trees','POST',{'base_tree':parent['tree']['sha'],
                  'tree':[{'path':WORKFLOW_PATH,'mode':'100644','type':'blob','sha':blob['sha']}]})
    commit=mutation('create-d19-commit','git/commits','POST',{'message':'Demonstrate the required daily gate with DEFECTS=D19',
                   'tree':tree['sha'],'parents':[EXPECTED_MAIN_COMMIT]})
    head=commit['sha'];state['d19_head']=head;persist()
    comparison=api.api(prefix+'compare/'+EXPECTED_MAIN_COMMIT+'...'+head)
    files=comparison.get('files',[])
    require(len(files)==1 and files[0]['filename']==WORKFLOW_PATH and files[0].get('additions')==1
            and files[0].get('deletions')==1, 'D19 commit changes more than its single reviewed line.')
    save(folder/'d19-diff.json',comparison)
    branch='ci/d19-gate-proof-'+state['attempt_id'].lower();state['d19_branch']=branch;persist()
    mutation('create-d19-ref','git/refs','POST',{'ref':'refs/heads/'+branch,'sha':head})
    pr=mutation('create-d19-pr','pulls','POST',{'title':'D19: prove the required daily gate blocks a regression',
                'head':branch,'base':'main','draft':False,
                'body':'One-line laboratory probe: `DEFECTS=D19`. Expected: the full daily gate fails at authenticated expired-window case `DIS-006`; required status prevents merge. This PR must remain unmerged and will be closed after evidence is saved.'})
    number=pr['number'];state['pr_number']=number;state['pr_url']=pr['html_url'];persist()
    def find_d19():
        runs=api.api(prefix+'actions/workflows/'+WORKFLOW_FILE+'/runs?event=pull_request&head_sha='+head+'&per_page=100')['workflow_runs']
        found=[x for x in runs if x.get('head_sha')==head and x.get('head_branch')==branch]
        require(len(found)<=1, 'Multiple D19 CI runs exist; none is silently selected or repeated.')
        return found[0] if found else None
    d19_run=wait_until('D19 workflow',find_d19,lambda x:bool(x),180)
    did=d19_run['id'];state['d19_run_id']=did;persist()
    completed=wait_until('червоний D19 daily',lambda:api.api(prefix+'actions/runs/'+str(did)),lambda x:x.get('status')=='completed')
    d19_jobs=api.api(prefix+'actions/runs/%s/jobs?per_page=100'%did)['jobs']
    daily_job=next((j for j in d19_jobs if j.get('name')==REQUIRED_CONTEXT),None)
    require(completed.get('conclusion')=='failure' and daily_job and daily_job.get('conclusion')=='failure', 'D19 did not produce the expected red daily job; no retry.')
    artifacts=api.api(prefix+'actions/runs/%s/artifacts?per_page=100'%did)['artifacts']
    found=[x for x in artifacts if x.get('name')=='eval-report' and not x.get('expired')]
    require(len(found)==1, 'Expected exactly one actual D19 eval-report artifact.')
    archive=api.api(prefix+'actions/artifacts/%s/zip'%found[0]['id'],raw=True)
    require(len(archive)<10_000_000, 'Unexpected downloaded artifact size.')
    (folder/'d19-artifact.zip').write_bytes(archive)
    record=safe_artifact(archive,folder,'d19');state['d19_report']=validate_red_artifact(record)
    state['d19_ci']={'run_id':did,'url':completed['html_url'],'head_sha':head,'daily_job_id':daily_job['id'],
                     'artifact_id':found[0]['id'],'artifact_sha256':digest(archive),'conclusion':'failure'};persist()
    blocked=wait_until('mergeable_state=blocked',lambda:api.api(prefix+'pulls/'+str(number)),lambda x:x.get('mergeable_state')=='blocked',180)
    state['blocked_pr']=validate_merge_blocked(blocked,head)
    save(folder/'blocked-pr.json',blocked);verify_protection(api.api(prefix+'branches/main/protection'))
    require(main_sha()==EXPECTED_MAIN_COMMIT,'Main moved; do not claim an unchanged merge target.')
    stage('Закриваю червоний PR без мерджу та зберігаю перевірку main')
    mutation('close-d19-pr','pulls/'+str(number),'PATCH',{'state':'closed'})
    closed=api.api(prefix+'pulls/'+str(number))
    require(closed.get('state')=='closed' and closed.get('merged') is False and closed.get('merged_at') is None,
            'D19 PR closing/unmerged state was not confirmed.')
    require(main_sha()==EXPECTED_MAIN_COMMIT,'Main changed after closing the proof PR.')
    state['closed_pr']={'number':number,'url':closed['html_url'],'state':'closed','merged':False}
    state['main_after']=EXPECTED_MAIN_COMMIT;state['status']='gate_admin_proof_complete';persist()


def export(folder,state):
    save(folder/'state.json',state)
    target=Path.home()/'Downloads'/('ci-gate-admin-evidence-'+state['attempt_id']+'.zip')
    if target.exists():target=target.with_name(target.stem+'-export-'+uuid.uuid4().hex[:6]+'.zip')
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.iterdir()):
            if path.is_file() and not path.is_symlink() and path.suffix in ('.json','.zip'):
                z.write(path,path.name)
    print('\nДокази збережено: '+str(target),flush=True)
    subprocess.run(['open','-R',str(target)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--export',type=Path);args=parser.parse_args(argv)
    require(sys.version_info>=(3,9) and platform.system()=='Darwin','Run with native Mac Python 3.9 or newer.')
    require(re.fullmatch(r'[0-9a-f]{40}',EXPECTED_MAIN_COMMIT),'Merged-main pin is not finalized; no GitHub operation started.')
    os.umask(0o077);base=Path.home()/'Downloads/ci-gate-admin-capture';base.mkdir(parents=True,exist_ok=True)
    with (base/'active.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Another admin helper is active; no second invocation started.')
        pointer=base/'latest.json'
        if args.export or pointer.exists():
            folder=args.export or Path(json.loads(pointer.read_text())['folder'])
            require(folder.resolve().parent==base.resolve(),'Expected this task\'s evidence folder.')
            state=json.loads((folder/'state.json').read_text());print('Лише експорт попередньої спроби; жодна API-мутація чи CI-прогін не повторюються.');export(folder,state);return 0
        attempt=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
        folder=base/attempt;folder.mkdir();state={'schema':'ci-gate-admin-proof-v1','attempt_id':attempt,'created_utc':now(),
               'status':'running','expected_main_commit':EXPECTED_MAIN_COMMIT,'source_as_measured':SOURCE_AS_MEASURED,
               'mutations':{},'automatic_paid_retries':0,'secret_operations':0,'merge_attempts':0}
        save(folder/'state.json',state);save(pointer,{'folder':str(folder)})
        try:
            env=environment();gh=installed_gh(env);api=GitHub(gh,env);authenticate(api,gh,env);workflow(api,folder,state)
        except KeyboardInterrupt:
            state['status']='interrupted_no_automatic_replay';state['error_type']='KeyboardInterrupt';print('Зупинено; жодна API-мутація чи платний CI-прогін не повторюються.')
        except Exception as error:
            state['status']='stopped_no_automatic_replay';state['error_type']=type(error).__name__;state['error']=str(error);print('Зупинено: '+str(error))
        finally:
            state['finished_utc']=now();export(folder,state)
        return 0 if state['status']=='gate_admin_proof_complete' else 1


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as error:
        print('Зупинено: '+str(error),file=sys.stderr);sys.exit(1)
