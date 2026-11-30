"""Render two V5 AO policies at identical 1024px settings."""
import bpy,sys,json,argparse
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acnh303_parasol_blender_compare import setup,bounds,point,light,sha,require
def run(candidate,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads((candidate/"manifest.json").read_text())
    require(m["schema"]=="acnh303-furniture-material-v5-policy-preview","schema")
    require(len(m["outputs"])==4 and {(r["body"],r["mode"]) for r in m["outputs"]}=={(b,m) for b in (0,1) for m in ("legacy_orm","no_occlusion_candidate")},"body/mode coverage")
    records=[]
    for r in m["outputs"]:
        source=candidate/r["file"];require(sha(source)==r["sha256"],"source digest")
        scene=setup();scene.render.resolution_x=scene.render.resolution_y=1024;scene.cycles.samples=32
        bpy.ops.import_scene.gltf(filepath=str(source));bpy.context.view_layer.update()
        meshes=[o for o in scene.objects if o.type=="MESH"];require(len(meshes)==3,"mesh count")
        mats={m for o in meshes for m in o.data.materials if m}
        require({m.name for m in mats}=={"mLight","mReBody"},"material coverage")
        graphs={}
        for mat in sorted(mats,key=lambda m:m.name):
            tree=mat.node_tree
            graphs[mat.name]={"nodes":[{"name":n.name,"type":n.type,"group":n.node_tree.name if n.type=="GROUP" and n.node_tree else None} for n in tree.nodes],
                "links":[{"from":l.from_node.name,"output":l.from_socket.name,"to":l.to_node.name,"input":l.to_socket.name} for l in tree.links]}
        bb=bounds(meshes);center=(Vector(bb[0])+Vector(bb[1]))/2;radius=(Vector(bb[1])-Vector(bb[0])).length/2
        vertices=[o.matrix_world@v.co for o in meshes for v in o.data.vertices];require(vertices,"empty vertices")
        light("Key",center,radius,(2,-3,4),1100,2.5)
        light("Fill",center,radius,(-3,-1,1.5),500,3.0)
        light("Rim",center,radius,(0,3,3),800,2.0)
        cam=bpy.data.objects.new("Orthographic camera",bpy.data.cameras.new("Orthographic"));bpy.context.collection.objects.link(cam);scene.camera=cam
        cam.data.type="ORTHO";cam.data.clip_end=100*radius
        for view,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
            cam.location=center+Vector(direction).normalized()*radius*4;point(cam,center)
            bpy.context.view_layer.update()
            rot=cam.rotation_euler.to_matrix();inv=rot.transposed()
            projected=[inv@(v-center) for v in vertices]
            lo=[min(v[i] for v in projected) for i in (0,1)];hi=[max(v[i] for v in projected) for i in (0,1)]
            span=max(hi[i]-lo[i] for i in (0,1));require(span>0,"degenerate projection")
            cam.location+=rot@Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,0))
            cam.data.ortho_scale=span/0.82
            f=out/f"FtrWherearenParasol_body{r['body']}_{r['mode']}_{view}_1024.png"
            scene.render.filepath=str(f.resolve());bpy.ops.render.render(write_still=True);require(f.is_file(),"render missing")
            row={"body":r["body"],"mode":r["mode"],"view":view,"file":f.name,"file_sha256":sha(f),"source_glb_sha256":r["sha256"],
                 "bounds":bb,"camera_location":list(cam.location),"camera_rotation":list(cam.rotation_euler),
                 "ortho_scale":cam.data.ortho_scale,"projected_span":span,"target_geometry_fill":0.82,"material_graph_modified":False,"imported_material_graphs":graphs}
            records.append(row);print("PARASOL_V5_HD_ICON "+json.dumps(row,separators=(",",":")),flush=True)
    (out/"render-manifest.json").write_text(json.dumps({"schema":"acnh303-parasol-v5-hd-preview-v1","resolution":[1024,1024],
        "blender":bpy.app.version_string,"samples":32,"records":records,"native_render_verified":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);run(a.candidate,a.out)
