#!/usr/bin/env python3
"""Join residual identities to original ItemParam model name and ItemRemake IDs."""
import argparse,collections,hashlib,json,re,sqlite3,subprocess
from pathlib import Path
from acnh303_remake_model_binding import BCSV,SOURCE_HASHES,text,count
from acnh303_remake_codec import decode
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model';SUFFIX='.Nin_NX_NVN.zs'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 rows=read(a.residual/'ResidualRoomResourceCore.v1.json');assert len(rows)==107
 ids={r['item_id'] for r in rows};assert len(ids)==60
 item,remake=(BCSV(Path('.'),n) for n in ('ItemParam','ItemRemake'))
 assert sha(item.b)==SOURCE_HASHES['ItemParam'] and sha(remake.b)==SOURCE_HASHES['ItemRemake'] and item.n==11178 and remake.n==1306
 assert item.cols['3FEBC642']==425 and item.cols['48EF0398']==476
 ii={item.val(i,'54706054',w=2):i for i in range(item.n)};rr={remake.val(i,'54706054',w=2):i for i in range(remake.n)}
 assert len(ii)==item.n and len(rr)==remake.n and ids<=ii.keys()
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()=='ca01708ede6aa6f1b4aa9250d334732ad8a91d20'
 bystem=collections.defaultdict(list)
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not line:continue
  meta,path=line.decode().split('\t',1);_,kind,blob=meta.split()
  if kind=='blob' and path.endswith(SUFFIX):
   stem=Path(path).name[:-len(SUFFIX)];bystem[stem].append(dict(stem=stem,path=path,git_blob=blob))
 records=[]
 for id in sorted(ids):
  i=ii[id];placements=[r for r in rows if r['item_id']==id];names={r['model'] for r in placements};assert len(names)==1
  label=text(item,i,'3FEBC642',50);model=text(item,i,'48EF0398',64);rid=item.val(i,'CB5EB33F',w=2)
  definition=None
  if rid in rr:
   j=rr[rid];raw=remake.b[remake.start+j*remake.stride:remake.start+(j+1)*remake.stride]
   definition=dict(remake_row=j,remake_id=rid,reverse_item_id=remake.val(j,'FD9AF1E1',w=2),body_count=count(remake.val(j,'B0304B0D',True,w=1)),fabric_count=count(remake.val(j,'0CB402A3',True,w=1)),row_sha256=sha(raw),raw_hex=raw.hex(),field_values={h:remake.val(j,h) for h in remake.cols})
  keys=[]
  for fp,ap in sorted({(r['free_param'],r['additional_param']) for r in placements}):
   body,mode,fabric,high=decode(fp&65535)
   keys.append(dict(free_param=fp,additional_param=ap,body_raw=body,fabric_mode_raw=mode,fabric_index_raw=fabric,high_bits=high,conditional_body_in_range=body<definition['body_count'] if definition else None))
  records.append(dict(item_id=id,requested_model=next(iter(names)),label=label,native_model_field=model,itemparam_row=i,itemparam_sha256=sha(item.b[item.start+i*item.stride:item.start+(i+1)*item.stride]),remake_id=rid,definition=definition,keys=keys,placements=len(placements),native_model_exact_sources=bystem.get(model,[]),label_exact_sources=bystem.get(label,[]),runtime_mapping_verified=False))
 assert sum(r['placements'] for r in records)==107
 focus={1744,1804,13627,4738};ice={3497,3498,3499,3500,3501,3503}
 candidates=read(a.alias/'SpecialFurnitureAliasCandidates.v1.json');assert len(candidates['targets'])==4
 selected={p['path']:p for t in candidates['targets'] for p in t['candidates'] if p['role']!='layout_icon'}
 for r in records:
  if r['item_id'] not in focus:continue
  stem=r['native_model_field']
  if not stem:continue
  for n,sources in bystem.items():
   if n==stem or re.fullmatch(re.escape(stem)+r'(?:ReBody|ReFabric|RePattern|ReColor)[0-9]+(?:_[A-Za-z0-9]+)?',n):
    for p in sources:selected[p['path']]=dict(p,target=r['requested_model'],role='native_model_field_candidate')
 assert selected
 save(a.out/'alias_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda r:r['path']),runtime_verified=False))
 (a.out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
 report=dict(items=len(records),placements=107,remake_links=sum(r['definition'] is not None for r in records),native_model_differs=sum(r['native_model_field']!=r['requested_model'] for r in records),native_model_exact_sources=sum(bool(r['native_model_exact_sources']) for r in records),alias_paths=len(selected),runtime_mapping_verified=0,room_preview_keys=0)
 save(a.out/'ResidualNativeModelRemakeCore.v1.json',records);save(a.out/'report.json',report)
 db=sqlite3.connect(a.out/'ResidualNativeModelRemakeCore.v1.sqlite3');db.execute('CREATE TABLE item(item_id INTEGER PRIMARY KEY,label TEXT,native_model TEXT,remake_id INTEGER,record_json TEXT)');db.executemany('INSERT INTO item VALUES(?,?,?,?,?)',[(r['item_id'],r['label'],r['native_model_field'],r['remake_id'],json.dumps(r,ensure_ascii=False)) for r in records]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report));print('FOCUS_METADATA',json.dumps([{k:v for k,v in r.items() if k not in ('definition','native_model_exact_sources','label_exact_sources')}|{'definition':{k:v for k,v in r['definition'].items() if k not in ('raw_hex','field_values')} if r['definition'] else None,'exact_stems':[p['stem'] for p in r['native_model_exact_sources']]} for r in records if r['item_id'] in focus|ice],ensure_ascii=False));print('ALIAS_PATHS',json.dumps([p['stem'] for p in selected.values()]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('residual','alias','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
