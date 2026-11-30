"""Render candidate with unmodified Blender imported material graph."""
import bpy,sys,json,hashlib,argparse
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acnh303_parasol_blender_compare import setup,bounds,point,light,sha,require
def run(candidate,out):
    out.mkdir(parents=True,exist_ok=False);m=json.loads((candidate/"manifest.json").read_text());records=[]
    for r in m["outputs"]:
        p=candidate/r["file"];require(sha(p)==r["sha256"],"candidate digest")
        scene=setup();bpy.ops.import_scene.gltf(filepath=str(p));bpy.context.view_layer.update()
        meshes=[o for o in scene.objects if o.type=="MESH"];require(len(meshes)==3,"meshes")
        bb=bounds(meshes);center=(Vector(bb[0])+Vector(bb[1]))/2;radius=(Vector(bb[1])-Vector(bb[0])).length/2
        light("Key",center,radius,(2,-3,4),1100,2.5);light("Fill",center,radius,(-3,-1,1.5),500,3.0);light("Rim",center,radius,(0,3,3),800,2.0)
        cam=bpy.data.objects.new("Orthographic camera",bpy.data.cameras.new("Orthographic"));bpy.context.collection.objects.link(cam);scene.camera=cam
        cam.data.type="ORTHO";cam.data.ortho_scale=2.35*radius;cam.data.clip_end=100*radius
        for name,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
            cam.location=center+Vector(direction).normalized()*radius*4;point(cam,center)
            f=out/f"body{r['body']}_{name}.png";scene.render.filepath=str(f.resolve());bpy.ops.render.render(write_still=True)
            require(f.is_file(),"render missing")
            records.append({"body":r["body"],"view":name,"file":f.name,"file_sha256":sha(f),"bounds":bb,
                "camera_location":list(cam.location),"ortho_scale":cam.data.ortho_scale,"material_graph_modified":False})
    (out/"manifest.json").write_text(json.dumps({"records":records,"native_render_verified":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);run(a.candidate,a.out)
