"""Archive explicit official source URLs; no prices, labels, model calls or approvals."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from scripts.collect_remaining_vintages import retrieve
from scripts.prepare_historical_development import read, save, sha_file

ALLOWED = {'news.samsung.com','news.skhynix.com','news.skhynix.co.kr',
           'www.federalreserve.gov','www.bok.or.kr','kind.krx.co.kr','www.samsung.com',
           'semiconductor.samsung.com','www.skhynix.com','global.krx.co.kr'}


def collect(catalog_path, output):
    catalog=read(catalog_path)
    if len({s['id'] for s in catalog['sources']})!=len(catalog['sources']):
        raise ValueError('Duplicate source IDs')
    output.mkdir(parents=True,exist_ok=False)
    save(output/'catalog.json',catalog)
    def one(source):
        ident=source['id'];url=source['url']
        if not re.fullmatch(r'[a-z0-9_]+',ident) or urlsplit(url).hostname not in ALLOWED:
            raise ValueError('Expected unique safe ID and explicit official domain')
        raw=output/(ident+'.html')
        receipt=retrieve(url,raw)
        record=dict(source=source,receipt=receipt)
        if receipt.get('status')==200:
            soup=BeautifulSoup(raw.read_bytes(),'html.parser')
            record['title']=soup.title.get_text(' ',strip=True) if soup.title else None
            record['dates']=[dict(property=m.get('property',m.get('name')),content=m.get('content'))
                for m in soup.find_all('meta') if any(x in (m.get('property','')+' '+m.get('name','')).lower()
                                                  for x in ('published','modified','date'))]
            record['links']=[dict(text=a.get_text(' ',strip=True),href=a['href']) for a in soup.select('a[href]')
                if a.get_text(' ',strip=True) and not a['href'].startswith(('#','javascript:'))]
            for tag in soup(['script','style','nav','footer','header','noscript']):tag.decompose()
            article=soup.select_one(source['selector']) if source.get('selector') else (
                soup.find('main') if source.get('role')=='source_index' else soup.find('article'))
            if article is None:article=soup.find('main') or soup.body or soup
            text=article.get_text('\n',strip=True)
            target=output/(ident+'.txt')
            with target.open('x',encoding='utf8') as handle:handle.write(text+'\n')
            record.update(text_path=str(target),text_sha256=sha_file(target),text_chars=len(text),
                          historical_vintage_verified=False)
        save(output/(ident+'.receipt.json'),record)
        return record
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(one,catalog['sources']))
    save(output/'collection.json',dict(status='raw_collection_not_input_approval',catalog_sha256=sha_file(catalog_path),
        sources=results,new_model_api_calls=0,requested=len(results),
        succeeded=sum(r['receipt'].get('status')==200 for r in results)))
    for r in results:print(r['source']['id'],r['receipt'].get('status',r['receipt'].get('error')),r.get('text_chars',0),r.get('dates',[]))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--catalog',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();collect(a.catalog,a.output)
