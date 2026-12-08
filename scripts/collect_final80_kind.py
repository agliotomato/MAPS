"""Archive original selected KIND filings and complete the prior disclosure inventory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from scripts.collect_remaining_vintages import retrieve
from scripts.prepare_historical_development import ROOT, read, save
from scripts.prepare_final80 import file_ref


def items(raw):
    soup=BeautifulSoup(raw,'html.parser')
    match=re.search(r'전체\s*([\d,]+)\s*건',soup.get_text(' ',strip=True))
    if not match:raise ValueError('Missing official result count')
    rows=[]
    for tr in soup.select('tbody tr'):
        a=tr.select_one('a[onclick*=openDisclsViewer]')
        if a:
            ident=re.search(r"openDisclsViewer\('([0-9]+)'",a['onclick'])[1]
            text=tr.get_text(' ',strip=True)
            stamp=re.search(r'20\d{2}-\d{2}-\d{2} \d{2}:\d{2}',text)[0]
            rows.append(dict(acptno=ident,title=a.get('title',a.get_text(' ',strip=True)),published_at=stamp))
    return int(match[1].replace(',','')),rows


def collect(output):
    output.mkdir(parents=True,exist_ok=False)
    prior=ROOT/'outputs/corporate_action_effective_audit_20261017_v1/all_company_searches.json'
    groups=[g for g in read(prior) if g['name'].endswith('2026')]
    all_rows=[];searches=[];reused=[]
    for group in groups:
        code=group['name'].split('_')[1]
        for receipt in group['receipts']:
            source=file_ref(receipt['path'])
            if source['sha256']!=receipt['sha256']:raise ValueError('Prior response hash changed')
            total,rows=items(Path(receipt['path']).read_bytes())
            if total!=receipt['total']:raise ValueError('Prior result count changed')
            reused.append(source)
            all_rows.extend(dict(row,company_code=code,search_source=source) for row in rows)
        seen={r['acptno'] for r in all_rows if r['company_code']==code}
        if len(seen)!=group['receipts'][0]['total']:raise ValueError('Incomplete prior pagination')
        query=dict(group['receipts'][0]['query'],fromDate='2026-10-18',toDate='2026-10-22')
        page=1;new=[]
        while True:
            query['pageIndex']=str(page)
            raw=output/f'{code}_tail_p{page}.html'
            url='https://kind.krx.co.kr/disclosure/details.do'
            request=Request(url,data=urlencode(query).encode(),headers={
                'User-Agent':'Mozilla/5.0 MAPS research', 'Content-Type':'application/x-www-form-urlencoded',
                'Referer':url})
            with urlopen(request,timeout=25) as response:
                raw.write_bytes(response.read())
                receipt=dict(file_ref(raw),url=url,status=response.status,
                    retrieved_at=datetime.now(timezone.utc).isoformat(),method='POST',bytes=raw.stat().st_size)
            save(output/f'{code}_tail_p{page}.receipt.json',dict(receipt,query=dict(query)))
            if receipt.get('status')!=200:raise ValueError('KIND search unavailable')
            total,rows=items(raw.read_bytes());new.extend(rows)
            searches.append(dict(receipt=receipt,query=dict(query),total=total))
            all_rows.extend(dict(row,company_code=code,search_source=file_ref(raw)) for row in rows)
            if len(new)>=total:break
            if not rows or page>=100:raise ValueError('Incomplete pagination')
            page+=1
        if len({r['acptno'] for r in new})!=total:raise ValueError('Duplicated search pagination')
    selected=[r for r in all_rows if '2026-06-01'<=r['published_at'][:10]<='2026-10-22'
        and re.search('거래정지|거래재개|권리락|배당락|분할|병합|변경상장|유상증자|무상증자|감자|합병',r['title'])]
    def filing(row):
        ident=row['acptno'];receipts=[]
        raw=output/(ident+'_viewer.html')
        receipts.append(retrieve('https://kind.krx.co.kr/common/disclsviewer.do?method=search&acptno='+ident+'&docno=',raw))
        soup=BeautifulSoup(raw.read_bytes(),'html.parser')
        selected=soup.select_one('#mainDoc option[selected]')
        if not selected:raise ValueError('Original document selection missing: '+ident)
        docno,latest=selected['value'].split('|')
        # Document IDs may be allocated before public receipt (e.g. July 14 -> July 15).
        # Check the viewer's displayed publication date, not the document-ID prefix.
        displayed_date=re.search(r'\((\d{4}\.\d{2}\.\d{2})\)',selected.get_text(' ',strip=True))
        if not displayed_date or displayed_date[1].replace('.','-')!=row['published_at'][:10]:
            raise ValueError('Viewer selected a different publication')
        mapping=output/(ident+'_mapping.html')
        receipts.append(retrieve('https://kind.krx.co.kr/common/disclsviewer.do?method=searchContents&docNo='+docno,mapping))
        url=re.search(r"parent\.setPath\('[^']*','([^']+)'",mapping.read_text(encoding='utf8'))[1]
        if not url.startswith('https://kind.krx.co.kr/external/'):raise ValueError('Unexpected body origin')
        body=output/(ident+'_body.html');receipts.append(retrieve(url,body))
        if any(r.get('status')!=200 for r in receipts):raise ValueError('Incomplete filing retrieval')
        text=BeautifulSoup(body.read_bytes(),'html.parser').get_text('\n',strip=True)
        text_path=output/(ident+'.txt')
        with text_path.open('x',encoding='utf8') as handle:handle.write(text+'\n')
        return dict(row,docno=docno,latest_flag=latest,body_text=file_ref(text_path),receipts=receipts,
            historical_vintage_verified=False)
    with ThreadPoolExecutor(max_workers=4) as pool:filings=list(pool.map(filing,selected))
    save(output/'inventory.json',dict(status='official_inventory_collected_semantic_review_pending',
        prior_inventory=file_ref(prior),reused_search_pages=reused,new_searches=searches,items=all_rows,
        selected_corporate_action_filings=filings,new_model_api_calls=0))
    print(dict(prior_search_pages=len(reused),new_search_pages=len(searches),total_notices=len(all_rows),selected_filings=len(filings)))
    for r in filings:print(r['company_code'],r['published_at'],r['acptno'],r['title'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    collect(p.parse_args().output)
