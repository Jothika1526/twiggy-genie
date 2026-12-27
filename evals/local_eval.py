"""Start an isolated local server, run all 40 intents, then stop it."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from run_evals import run

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(); parser.add_argument('--mode',choices=['offline','auto','llm'],default='offline'); parser.add_argument('--port',type=int,default=8091); parser.add_argument('--output',default=str(root/'evals/results.json')); args=parser.parse_args()
base=f'http://127.0.0.1:{args.port}'
with tempfile.TemporaryDirectory() as tmp:
    server=subprocess.Popen([sys.executable,'run.py'],cwd=root,env={**os.environ,'TWIGGY_DB':str(Path(tmp)/'eval.db'),'HOST':'127.0.0.1','PORT':str(args.port),'AGENT_MODE':args.mode,'ENABLE_EVAL_TOKENS':'true'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                if httpx.get(base+'/api/health',trust_env=False,timeout=1).status_code==200: break
            except httpx.HTTPError: pass
            time.sleep(.1)
        else: raise RuntimeError('Local server did not start; check port and installation')
        report=run(base); Path(args.output).write_text(json.dumps(report,indent=2,ensure_ascii=False)); print(json.dumps(report['summary'],indent=2))
    finally:
        server.terminate(); server.wait(timeout=10)
