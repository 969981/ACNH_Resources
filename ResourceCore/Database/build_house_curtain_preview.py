#!/usr/bin/env python3
"""Build source-backed scale animation preview. No native timing or runtime parity."""
import argparse,bisect,collections,hashlib,json,math,zipfile
from pathlib import Path
def load(p,digest,member):
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  return z.read(member)
def evaluate(c,f):
 frames=c['frames'];keys=c['keys']
 if f<=frames[0]:v=keys[0][0]
 elif f>=frames[-1]:v=keys[-1][0]
 else:
  i=bisect.bisect_right(frames,f)-1;t=(f-frames[i])/(frames[i+1]-frames[i]);a,b,cc,d=keys[i];v=a+t*(b+t*(cc+t*d))
 return v*c['scale']+c['offset']
JS="""function evaluateCurtainCurve(c,f){
 const fs=c.frames,ks=c.keys;let v;
 if(f<=fs[0])v=ks[0][0];
 else if(f>=fs[fs.length-1])v=ks[ks.length-1][0];
 else {let i=0;while(i+1<fs.length&&fs[i+1]<=f)i++;const t=(f-fs[i])/(fs[i+1]-fs[i]),[a,b,cc,d]=ks[i];v=a+t*(b+t*(cc+t*d))}
 return v*c.scale+c.offset;
}"""
def build(inputs,out):
 report=json.loads(load(inputs/'fska.zip','39e0d03c68bf3380b4b854eb98c5ec48747a0ef4f4da963f72f373b2ccc25dc0','house_curtain_fska_report.json'))
 sk=json.loads(load(inputs/'skeleton.zip','1027a2a3d48b2a5e5d5f025dbc6c4756f064720805191a256ba1215580e69982','house_skeleton_full_report.json'))
 html=load(inputs/'browser.zip','e1c138267866e9f89c9f80e82d43fd6b0c372c5ce7c8256199df69ffd78bb308','house_browser.html').decode()
 assert report['clips']==202 and report['errors']==0
 rests={r['name']:{b['name']:b for b in r['models'][0]['skeleton']['bones']} for r in sk['rows']}
 walls={};missing=collections.Counter();curve_count=0;checked=0;maxerr=0;cases=[]
 for r in report['rows']:
  wall=r['name'];assert wall not in walls;clips={};walls[wall]=clips
  for c in r['clips']:
   tracks=[]
   for b in c['bones']:
    if b['matched_model_bone_index'] is None:
     missing['unmatched_bone_records']+=1;missing['unmatched_dynamic_curves']+=len(b['curves'])
     assert not b['curves'],(wall,c['name'],b['name'])
    if not b['curves']:continue
    assert b['name'] in ('CurtainR','CurtainR2') and b['name'] in rests[wall]
    assert b['matched_model_bone_index']==rests[wall][b['name']]['index']
    base=b['base_pose'].get('scale',rests[wall][b['name']]['scale'])
    assert len(base)==3 and all(math.isfinite(x) for x in base)
    curves={}
    for src in b['curves']:
     assert src['mode']=='cubic' and src['target'] in ('scale.x','scale.z')
     co={k:src[k] for k in ('frames','keys','scale','offset','flags_raw')}
     assert all(co['frames'][i]<co['frames'][i+1] for i in range(len(co['frames'])-1))
     assert len(co['frames'])==len(co['keys']) and all(len(v)==4 for v in co['keys'])
     for f,v in zip(co['frames'],co['keys']):
      err=abs(evaluate(co,f)-(v[0]*co['scale']+co['offset']));maxerr=max(maxerr,err);assert err<1e-8;checked+=1
     samples=[]
     for i in range(4*c['frame_count']+1):
      v=evaluate(co,i/4);assert math.isfinite(v);checked+=1;samples.append(v)
     cases.append({'curve':co,'samples':samples})
     curves[src['target'][-1]]=co;curve_count+=1
    assert set(curves)=={'x','z'}
    tracks.append({'bone':b['name'],'bone_index':b['matched_model_bone_index'],'base_scale':base,'curves':curves})
   assert len(tracks)==2 and c['name'] not in clips
   clips[c['name']]={'frame_count':c['frame_count'],'tracks':tracks}
  assert set(clips)=={'CurtainOpen','CurtainClose'}
 assert len(walls)==101 and curve_count==808
 data={'preview_fps':30,'runtime_verified':False,'walls':walls}
 out.mkdir(parents=True,exist_ok=True)
 (out/'curtain_tracks.json').write_text(json.dumps(data,separators=(',',':'))+'\n')
 (out/'curve_cases.json').write_text(json.dumps(cases,separators=(',',':'))+'\n')
 (out/'curve_test.cjs').write_text(JS+"""
const cases=require('./curve_cases.json');let n=0,max=0;
for(const c of cases)for(let i=0;i<c.samples.length;i++){const e=Math.abs(evaluateCurtainCurve(c.curve,i/4)-c.samples[i]);if(!Number.isFinite(e)||e>1e-8)throw Error('curve mismatch');n++;max=Math.max(max,e)}
console.log(JSON.stringify({js_samples:n,max_python_js_error:max}));
""")
 def sub(a,b):
  nonlocal html
  assert html.count(a)==1,a
  html=html.replace(a,b)
 sub('<script>\n\'use strict\';','<script id="curtains" type="application/json">'+json.dumps(data,separators=(',',':'))+'</script>\n<script>\n\'use strict\';\n'+JS+'\nconst curtainData=JSON.parse(document.getElementById("curtains").textContent);')
 sub('<button id="reset" disabled>重置视角</button>','<button id="reset" disabled>重置视角</button> <button id="open" disabled>打开窗帘</button> <button id="close" disabled>关闭窗帘</button>')
 sub("let group=null;","let group=null,wallScene=null,wallName=null,playback=null;")
 sub("function clear(){if(group)","function clear(){playback=null;wallScene=null;wallName=null;$('open').disabled=$('close').disabled=true;if(group)")
 sub("renderer.setAnimationLoop(()=>{orbit.update();renderer.render(scene,cam)});","renderer.setAnimationLoop(()=>{if(playback){const f=Math.min(playback.clip.frame_count,(performance.now()-playback.start)*curtainData.preview_fps/1000);for(const [node,t] of playback.bound)node.scale.set(evaluateCurtainCurve(t.curves.x,f),t.base_scale[1],evaluateCurtainCurve(t.curves.z,f));if(f>=playback.clip.frame_count)playback=null;}orbit.update();renderer.render(scene,cam)});")
 sub("const next=new T.Group(),loader=new L.GLTFLoader();","const next=new T.Group(),loader=new L.GLTFLoader();let nextWall=null;")
 sub("if(role==='door')g.scene.position.add","if(role==='wall')nextWall=g.scene;if(role==='door')g.scene.position.add")
 sub("clear();group=next;scene.add(group);fit()","clear();group=next;wallScene=nextWall;wallName=h.parts.wall.resource;scene.add(group);$('open').disabled=$('close').disabled=false;fit()")
 sub("return {show,clear,fit}","""function play(name){const clip=curtainData.walls[wallName]?.[name];if(!clip||!wallScene)return;const bound=clip.tracks.map(t=>{const matches=[];wallScene.traverse(o=>{if(o.name===t.bone&&o.isBone)matches.push(o)});if(matches.length!==1)throw Error('窗帘骨骼不唯一: '+t.bone);return [matches[0],t]});playback={clip,bound,start:performance.now()}}
 return {show,clear,fit,play}""")
 sub("$('reset').addEventListener('click',()=>engine?.fit());","$('reset').addEventListener('click',()=>engine?.fit());for(const [id,name] of [['open','CurtainOpen'],['close','CurtainClose']])$(id).addEventListener('click',()=>{try{engine?.play(name)}catch(e){$('status').textContent=e.message}});")
 sub("没有宣称完整Actor矩阵、窗帘动画或Park_UBER效果。","窗帘采用原版缩放曲线，30fps为预览假设；未验证原版运行时姿态、完整Actor矩阵或Park_UBER效果。")
 (out/'house_browser_animated.html').write_text(html)
 summary={'walls':len(walls),'clips':202,'curves':curve_count,'python_checks':checked,'max_key_error':maxerr,**missing,'preview_fps':30,'native_runtime_verified':False}
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(summary)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.inputs,a.out)
