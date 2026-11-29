from pathlib import Path
import copy,json,shutil,sys,tempfile
sys.path.insert(0,str(Path.cwd()))
import run_eval
before_files={p.name:p.read_bytes() for p in run_eval.SETS_DIR.glob('*.jsonl')}
with tempfile.TemporaryDirectory(prefix='l12-hash-') as folder:
 original=run_eval.SETS_DIR
 copied=Path(folder)/'sets';shutil.copytree(original,copied);run_eval.SETS_DIR=copied
 def selected_hash():return run_eval.load_cases(['l03'],'daily',set())[1]
 before=selected_hash()
 path=copied/'l03.jsonl';initial=path.read_bytes()
 first=next(json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip() and not line.lstrip().startswith('//'))
 added=copy.deepcopy(first);added['id']='TMP-999'
 with path.open('a',encoding='utf-8',newline='\n') as f:f.write(json.dumps(added,ensure_ascii=False)+'\n')
 after_added=selected_hash()
 path.write_bytes(initial);after_removed=selected_hash()
 path.write_bytes(initial.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'));after_crlf=selected_hash()
 assert after_added!=before and after_removed==before and after_crlf==before
 run_eval.SETS_DIR=original
 assert before_files=={p.name:p.read_bytes() for p in original.glob('*.jsonl')}
 plans={}
 for name,gate in [('daily','daily'),('all','')]:
  cases,h=run_eval.load_cases(run_eval.AGENT_SETS,gate,set())
  calls=[run_eval.calls_planned(c) for c in cases]
  plans[name]={'cases':len(cases),'set_hash':h,'agent_calls':sum(c[0] for c in calls),'judge_calls':sum(c[1] for c in calls)}
 result={'status':'passed','before':before,'after_added':after_added,'after_removed':after_removed,'after_crlf':after_crlf,'original_sets_unchanged':True,'model_calls':0,'plans':plans}
 Path(sys.argv[1]).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,ensure_ascii=False))
