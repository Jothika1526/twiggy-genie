"""Load local environment before importing the service, then launch."""
import os
from pathlib import Path

import uvicorn

env=Path(__file__).parent/'.env'
if env.exists():
    for line in env.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key,value=line.split('=',1)
            os.environ.setdefault(key.strip(),value.strip().strip('"').strip("'"))

if __name__=='__main__':
    uvicorn.run('twiggy.app:app',host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8000')))
