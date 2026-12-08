"""Preserve the public WordPress metadata explicitly linked by official article HTML."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from bs4 import BeautifulSoup
from scripts.collect_remaining_vintages import retrieve
from scripts.prepare_historical_development import ROOT,read,save
from scripts.prepare_final80 import file_ref


def collect(output):
    output.mkdir(parents=True,exist_ok=False)
    candidates=[]
    for version in (1,2,3,6):
        root=ROOT/f'outputs/final80_official_sources_20261022_v{version}'
        for row in read(root/'collection.json')['sources']:
            ident=row['source']['id']
            if not ident.startswith('hynix_'):continue
            raw=root/(ident+'.html');soup=BeautifulSoup(raw.read_bytes(),'html.parser')
            link=soup.select_one('link[rel=alternate][type="application/json"]')
            if link and link['href'].startswith('https://news.skhynix.com/en/wp-json/wp/v2/posts/'):
                candidates.append(dict(id=ident,url=link['href'],article=file_ref(raw)))
    def one(row):
        raw=output/(row['id']+'.json');receipt=retrieve(row['url'],raw)
        fields={}
        if receipt.get('status')==200:
            value=read(raw)
            fields={k:value.get(k) for k in ('id','date','date_gmt','modified','modified_gmt','link','status')}
        return dict(row,receipt=receipt,metadata=fields,historical_vintage_verified=False)
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(one,candidates))
    save(output/'publication_metadata.json',dict(status='current_official_metadata_not_historical_vintage_proof',documents=rows))
    for row in rows:print(row['id'],row['receipt'].get('status'),row['metadata'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    collect(p.parse_args().output)
