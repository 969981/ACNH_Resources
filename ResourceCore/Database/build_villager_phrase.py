import argparse,collections,csv,gzip,hashlib,json,zipfile
from pathlib import Path
SHA='98874de045b29a4f937ee2c89b2264f47605d6bb5adac1496098ee0e02c38f1e'
LOCALES='CNzh TWzh JPja USen EUen KRko EUde EUfr EUes EUit EUnl EUru USes USfr'.split()
def build(source,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    with zipfile.ZipFile(source) as z:
        assert z.testzip() is None
        villagers=json.loads(z.read('villager_db_multi_v2.json'))
        people={v['Label']:v for v in villagers}
        assert len(people)==len(villagers)==417 and len({v['unique_id'] for v in villagers})==417
        records=[];seen=set()
        with gzip.GzipFile(fileobj=z.open('all_original_14locale_msbt_v2.jsonl.gz')) as f:
            for line in f:
                r=json.loads(line)
                if r['member']!='Npc/STR_NNpcPhrase.msbt':continue
                label,locale=r['label'],r['locale']
                assert label in people and locale in LOCALES and (label,locale) not in seen
                assert r['text_plain'] and r['control_count']==r['malformed_control_count']==0
                seen.add((label,locale));v=people[label]
                records.append(dict(villager_id=v['unique_id'],label=label,resource_name=v['ResName'],locale=locale,default_phrase=r['text_plain'],raw_text=r['text_raw'],source_id=r['source_id'],member=r['member'],text_index=r['text_index']))
    assert seen=={(l,loc) for l in people for loc in LOCALES}
    out.mkdir(parents=True,exist_ok=True)
    records.sort(key=lambda r:(r['villager_id'],LOCALES.index(r['locale'])))
    p=out/'villager_default_phrases.csv'
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    p2=out/'villager_default_phrases_wide.csv'
    grouped=collections.defaultdict(dict)
    for r in records:grouped[r['label']][r['locale']]=r['default_phrase']
    with p2.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['villager_id','label','resource_name','name_cn',*LOCALES]);w.writerows([v['unique_id'],v['Label'],v['ResName'],v['nameCN'],*(grouped[v['Label']][loc] for loc in LOCALES)] for v in sorted(villagers,key=lambda v:v['unique_id']))
    proof={'source_sha256':SHA,'villagers':417,'locales':14,'phrase_rows':len(records),'missing':0,'duplicates':0,'control_errors':0,'runtime_verified':False,'files_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (p,p2)}}
    (out/'phrase_summary.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();build(a.source,a.out)
