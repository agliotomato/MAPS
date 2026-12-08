"""Existing reservation ledger plus explicit native-agent formats and compact storage."""
from copy import deepcopy
import gzip
import json
import shutil
import threading

from benchmarks.request_runner import RequestRunner


class DBRunner(RequestRunner):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        # Native macro/geo nodes may run in parallel. One reentrant lock keeps
        # stage attribution, durable reservation and settlement indivisible.
        self.lock=threading.RLock()
        self.journal.close()
        (self.output/'requests.jsonl').rename(self.output/'startup.jsonl')
        self.journal=gzip.open(self.output/'requests.jsonl.gz','xt',encoding='utf8')

    def _preflight(self,request):
        if shutil.disk_usage(self.output).free < 800*1024**2:
            raise ValueError('disk_reserve_800MiB')
        fmt=request.get('response_format') if isinstance(request,dict) else None
        if fmt in ({'type':'json_object'},{'type':'text'}):
            if not self.protocol.get('native_agent_formats_enabled'):
                raise ValueError('Native formats not released')
            proxy=deepcopy(request)
            proxy['response_format']={'type':'json_schema','json_schema':{'name':'final','strict':True,'schema':{'type':'object'}}}
            amount=super()._preflight(proxy)
        else:
            amount=super()._preflight(request)
        import tiktoken
        enc=tiktoken.encoding_for_model(request['model'])
        count=sum(len(enc.encode(m['content'])) for m in request['messages'])
        count+=len(enc.encode(json.dumps(fmt,ensure_ascii=False)))+1024
        if count+request['max_tokens']>122000:
            raise ValueError('local_context_safety_bound')
        return amount
