"""Local booth server. Run from the repository with python -m exhibition.server --open."""
import argparse
import asyncio
import json
import os
import socket
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from exhibition.cases import AS_OF, CASES, replay

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUNS = ROOT / 'outputs' / 'exhibition_runs'
ACTIVE = threading.Lock()
ASSETS = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
          '/app.js': ('app.js', 'text/javascript')}


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode()


def configured_key():
    if key := os.environ.get('OPENAI_API_KEY'):
        return key
    try:
        from dotenv import dotenv_values
    except ImportError:
        return None
    for path in (ROOT / '.env', ROOT.parent / 'All_Agent' / '.env'):
        if path.is_file() and (key := dotenv_values(path, interpolate=False).get('OPENAI_API_KEY')):
            return key
    return None


def failure_message(exc):
    from openai import APIConnectionError, APIStatusError, APITimeoutError

    if isinstance(exc, APITimeoutError):
        return 'API 응답 시간이 초과됐습니다. 다시 시도하거나 저장 사례를 열어 주세요.'
    if isinstance(exc, APIConnectionError):
        return 'API에 연결할 수 없습니다. 인터넷 연결을 확인하거나 저장 사례를 열어 주세요.'
    if isinstance(exc, APIStatusError):
        if exc.status_code in (401, 403):
            return 'API 인증 또는 모델 접근 권한을 확인해 주세요. 저장 사례를 이용할 수 있습니다.'
        if exc.status_code == 429:
            return 'API 사용 한도에 도달했습니다. 잠시 뒤 다시 시도하거나 저장 사례를 열어 주세요.'
        return f'API 요청에 실패했습니다 (HTTP {exc.status_code}). 저장 사례를 이용할 수 있습니다.'
    return '분석 결과를 완성하지 못했습니다. 다시 시도하거나 저장 사례를 열어 주세요.'


class BoothHandler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind='application/json'):
        data = body if isinstance(body, bytes) else encoded(body)
        self.send_response(status)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def local_request(self):
        port = self.server.server_port
        hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        if host not in hosts or (origin and origin != 'http://' + host):
            self.reply(403, {'error': '전시 노트북의 로컬 화면에서 열어 주세요.'})
            return False
        return True

    def do_GET(self):
        if not self.local_request():
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, kind = ASSETS[path]
            return self.reply(200, (HERE / name).read_bytes(), kind)
        if path == '/api/status':
            return self.reply(200, {'app': 'maps-exhibition', 'as_of': AS_OF,
                                    'configured': bool(configured_key())})
        if path.startswith('/api/replay/'):
            code = path.removeprefix('/api/replay/')
            if code in CASES:
                return self.reply(200, replay(code))
        if path.startswith('/api/report/'):
            run_id = path.removeprefix('/api/report/')
            if len(run_id) == 32 and all(c in '0123456789abcdef' for c in run_id):
                file = RUNS / f'{run_id}.json'
                if file.is_file():
                    return self.reply(200, file.read_bytes())
        self.reply(404, {'error': '요청한 자료를 찾을 수 없습니다.'})

    def do_POST(self):
        if not self.local_request():
            return
        if self.path != '/api/analyze':
            return self.reply(404, {'error': '요청 경로를 확인해 주세요.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 8192 or self.headers.get_content_type() != 'application/json':
                raise ValueError
            data = json.loads(self.rfile.read(length))
            code, question = data['code'], data['question'].strip()
            if code not in CASES or not 1 <= len(question) <= 500:
                raise ValueError
        except (ValueError, KeyError, AttributeError, TypeError):
            return self.reply(400, {'error': '종목을 선택하고 질문을 1~500자로 입력해 주세요.'})
        other = ['하이닉스', 'hynix', '000660'] if code == '005930' else ['삼성전자', 'samsung', '005930']
        if any(alias in question.casefold() for alias in other):
            return self.reply(400, {'error': '한 번에 한 종목을 분석합니다. 선택한 회사와 질문을 확인해 주세요.'})
        key = configured_key()
        if not key:
            return self.reply(503, {'error': 'API 키가 설정되지 않았습니다. 저장 사례를 이용할 수 있습니다.'})
        try:
            from exhibition.live import analyze
            import httpx
            from openai import AsyncOpenAI
        except ImportError:
            return self.reply(503, {'error': '라이브 분석 패키지를 설치해 주세요. 저장 사례는 바로 이용할 수 있습니다.'})
        if not ACTIVE.acquire(blocking=False):
            return self.reply(409, {'error': '다른 분석이 진행 중입니다. 완료 후 다시 시도해 주세요.'})
        try:
            async def execute(emit, receipts):
                async with AsyncOpenAI(api_key=key, base_url='https://api.openai.com/v1', max_retries=0,
                                       timeout=httpx.Timeout(90.0, connect=8.0)) as client:
                    return await analyze(code, question, client, emit, receipts)
            self.stream_run(code, execute)
        finally:
            ACTIVE.release()

    def stream_run(self, code, execute):
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-ndjson; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True

        def emit(event):
            self.wfile.write(encoded(event) + b'\n')
            self.wfile.flush()

        receipts = []
        run_id = uuid.uuid4().hex
        audit = dict(run_id=run_id, code=code, started=datetime.now().astimezone().isoformat(),
                     calls=receipts, model='gpt-4o-2024-08-06')
        started = time.monotonic()

        try:
            RUNS.mkdir(parents=True, exist_ok=True)
            emit({'type': 'run', 'id': run_id})
            report = asyncio.run(execute(emit, receipts))
            report['run_id'] = run_id
            (RUNS / f'{run_id}.json').write_bytes(encoded(report))
            audit['status'] = 'complete'
            emit({'type': 'report', 'report': report})
        except (ConnectionError, socket.timeout):
            audit['status'] = 'disconnected'
        except Exception as exc:
            audit.update(status='error', error=type(exc).__name__)
            emit({'type': 'error', 'message': failure_message(exc)})
        finally:
            audit['elapsed_seconds'] = round(time.monotonic() - started, 2)
            (RUNS / f'{run_id}.usage.json').write_bytes(encoded(audit))


def main():
    parser = argparse.ArgumentParser(description='MAPS 전시 노트북용 웹 서버')
    parser.add_argument('--open', action='store_true', help='기본 브라우저 열기')
    parser.add_argument('--bind', default='127.0.0.1', help='서버가 요청을 받을 주소')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    url = f'http://127.0.0.1:{args.port}/'
    try:
        server = ThreadingHTTPServer((args.bind, args.port), BoothHandler)
    except OSError:
        try:
            with urlopen(url + 'api/status', timeout=2) as response:
                existing = json.load(response).get('app') == 'maps-exhibition'
        except (OSError, ValueError):
            existing = False
        if existing and args.open:
            webbrowser.open(url)
            return
        raise SystemExit(f'포트 {args.port}가 사용 중입니다. --port로 다른 포트를 지정하세요.')
    print('MAPS 전시 웹  ' + url, flush=True)
    if args.open:
        webbrowser.open(url)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
