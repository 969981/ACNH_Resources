"""Render a seven-fabric shard of the verified Babybed batch preview."""
import bpy,sys,json,argparse
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acnh303_parasol_blender_compare import setup,bounds,point,light,sha,require
def run(candidate,out,body):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads((candidate/"manifest.json").read_text())
    require(m["schema"]=="acnh303-babybed-batch-preview-v1","schema")
    require({(r["body"],r["fabric"],r["fabric_albedo_uv_candidate"]) for r in m["outputs"]}=={(b,f,1) for b in range(8) for f in range(7)} and len(m["outputs"])==56,"coverage")
    records=[]
    for r in sorted((x for x in m["outputs"] if x["body"]==body),key=lambda x:x["fabric"]):
        source=candidate/r["file"];require(sha(source)==r["sha256"],"source digest")
        scene=setup();scene.render.resolution_x=scene.render.resolution_y=1024;scene.cycles.samples=32
        bpy.ops.import_scene.gltf(filepath=str(source));bpy.context.view_layer.update()
        meshes=[o for o in scene.objects if o.type=="MESH"];require(len(meshes)==3,"mesh count")
        mats={m for o in meshes for m in o.data.materials if m}
        require({m.name for m in mats}=={"mBody","mReBody","mReFabric"},"material coverage")
        graphs={}
        for mat in sorted(mats,key=lambda m:m.name):
            tree=mat.node_tree
            graphs[mat.name]={"nodes":[{"name":n.name,"type":n.type,"group":n.node_tree.name if n.type=="GROUP" and n.node_tree else None} for n in tree.nodes],
                "links":[{"from":l.from_node.name,"output":l.from_socket.name,"to":l.to_node.name,"input":l.to_socket.name} for l in tree.links]}
        fabric=next(m for m in mats if m.name=="mReFabric")
        bsdf=next(n for n in fabric.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
        require(bsdf.inputs["Base Color"].is_linked,"fabric albedo missing")
        texture=bsdf.inputs["Base Color"].links[0].from_node
        require(texture.type=="TEX_IMAGE","fabric albedo node")
        uv_links=[{"node":l.from_node.name,"type":l.from_node.type,"uv_map":getattr(l.from_node,"uv_map",None)} for l in texture.inputs["Vector"].links]
        uv_layers={o.name:[v.name for v in o.data.uv_layers] for o in meshes}
        require(any(len(v)==2 for v in uv_layers.values()),"missing second UV layer")
        require(len(uv_links)==1 and uv_links[0]["type"]=="UVMAP" and uv_links[0]["uv_map"]=="UVMap.001","fabric UV1 import")
        bb=bounds(meshes);center=(Vector(bb[0])+Vector(bb[1]))/2;radius=(Vector(bb[1])-Vector(bb[0])).length/2
        vertices=[o.matrix_world@v.co for o in meshes for v in o.data.vertices];require(vertices,"empty vertices")
        light("Key",center,radius,(2,-3,4),1100,2.5)
        light("Fill",center,radius,(-3,-1,1.5),500,3.0)
        light("Rim",center,radius,(0,3,3),800,2.0)
        cam=bpy.data.objects.new("Orthographic camera",bpy.data.cameras.new("Orthographic"));bpy.context.collection.objects.link(cam);scene.camera=cam
        cam.data.type="ORTHO";cam.data.clip_end=100*radius
        for view,direction in (("front",(2,-3,1.4)),):
            cam.location=center+Vector(direction).normalized()*radius*4;point(cam,center)
            bpy.context.view_layer.update()
            rot=cam.rotation_euler.to_matrix();inv=rot.transposed()
            projected=[inv@(v-center) for v in vertices]
            lo=[min(v[i] for v in projected) for i in (0,1)];hi=[max(v[i] for v in projected) for i in (0,1)]
            span=max(hi[i]-lo[i] for i in (0,1));require(span>0,"degenerate projection")
            cam.location+=rot@Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,0))
            cam.data.ortho_scale=span/0.82
            f=out/f"FtrBabybed_b{r['body']}_f{r['fabric']}_uv{r['fabric_albedo_uv_candidate']}_{view}_1024.png"
            scene.render.filepath=str(f.resolve());bpy.ops.render.render(write_still=True);require(f.is_file(),"render missing")
            row={"body":r["body"],"fabric":r["fabric"],"uv":r["fabric_albedo_uv_candidate"],"view":view,"file":f.name,"file_sha256":sha(f),"source_glb_sha256":r["sha256"],
                 "bounds":bb,"camera_location":list(cam.location),"camera_rotation":list(cam.rotation_euler),
                 "ortho_scale":cam.data.ortho_scale,"projected_span":span,"target_geometry_fill":0.82,"material_graph_modified":False,"imported_material_graphs":graphs,"fabric_albedo_uv_links":uv_links,"mesh_uv_layers":uv_layers}
            records.append(row);print("BABYBED_BATCH_ICON "+json.dumps(row,separators=(",",":")),flush=True)
    require(len(records)==7,"shard coverage")
    (out/"render-manifest.json").write_text(json.dumps({"schema":"acnh303-babybed-batch-icon-shard-v1","resolution":[1024,1024],
        "blender":bpy.app.version_string,"samples":32,"body":body,"records":records,"native_render_verified":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--body",type=int,choices=range(8),required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);run(a.candidate,a.out,a.body)
