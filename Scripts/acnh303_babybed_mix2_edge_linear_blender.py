"""Render isolated Babybed Mix2 G edge-factor diagnostic maps."""
import bpy,sys,json,argparse
import numpy as np
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acnh303_parasol_blender_compare import setup,bounds,point,light,sha,require
def edge_nodes(tree,bsdf,raw,params,mode):
    """Visualize a view-direction candidate only, not a native lighting model."""
    nodes=tree.nodes;links=tree.links
    img=bpy.data.images.new("Mix2 native RG32F",width=128,height=128,alpha=True,float_buffer=True)
    img.colorspace_settings.name="Non-Color"
    rg=np.frombuffer(raw,dtype="<f4").reshape(128,128,2)
    rgba=np.ones((128,128,4),dtype=np.float32);rgba[:,:,:2]=rg[::-1];rgba[:,:,2]=0
    img.pixels.foreach_set(rgba.ravel());img.update()
    actual=np.empty(rgba.size,dtype=np.float32);img.pixels.foreach_get(actual)
    require(np.array_equal(actual,rgba.ravel()),"float image roundtrip")
    uv=nodes.new("ShaderNodeUVMap");uv.uv_map="UVMap"
    t=nodes.new("ShaderNodeTexImage");t.image=img;t.interpolation="Linear";t.extension="REPEAT";links.new(uv.outputs["UV"],t.inputs["Vector"])
    sep=nodes.new("ShaderNodeSeparateColor");sep.mode="RGB";links.new(t.outputs["Color"],sep.inputs["Color"])
    require(bsdf.inputs["Normal"].is_linked,"normal map link")
    normal=bsdf.inputs["Normal"].links[0].from_socket
    geo=nodes.new("ShaderNodeNewGeometry")
    dot=nodes.new("ShaderNodeVectorMath");dot.operation="DOT_PRODUCT"
    links.new(normal,dot.inputs[0]);links.new(geo.outputs["Incoming"],dot.inputs[1])
    def math(op,a,b,clamp=False):
        n=nodes.new("ShaderNodeMath");n.operation=op;n.use_clamp=clamp
        for i,v in enumerate((a,b)):
            if isinstance(v,(float,int)):n.inputs[i].default_value=v
            else:links.new(v,n.inputs[i])
        return n.outputs[0]
    d=math("ADD",dot.outputs["Value"],0.0,True)
    g=sep.outputs["Green"];twog=math("MULTIPLY",g,2.0)
    power=math("POWER",math("SUBTRACT",1.0,d),float(params["144"]))
    full=math("ADD",power,math("SUBTRACT",twog,1.0),True)
    simple=math("SUBTRACT",twog,d,True)
    e=nodes.new("ShaderNodeEmission");e.inputs["Strength"].default_value=1.0
    target=next(n for n in nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output)
    if mode=="mask":e.inputs["Color"].default_value=(1,1,1,1)
    else:links.new({"dot":d,"g":g,"edge_full":full,"edge_simple":simple}[mode],e.inputs["Color"])
    links.new(e.outputs[0],target.inputs["Surface"])
    return {"mode":mode,"mix2_uv":uv.uv_map,"float_roundtrip":True,"normal_node":normal.node.type,
            "incoming_source":"Geometry.Incoming (view-direction hypothesis)","edge_width":params["144"],
            "formula":"sat((1-D)^w+2*G-1)","native_vector_semantics_verified":False}
def black_material(mat):
    tree=mat.node_tree;out=next(n for n in tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output)
    e=tree.nodes.new("ShaderNodeEmission");e.inputs["Color"].default_value=(0,0,0,1);e.inputs["Strength"].default_value=1
    tree.links.new(e.outputs[0],out.inputs["Surface"])
def run(candidate,out,floatdir):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads((candidate/"manifest.json").read_text())
    require(m["schema"]=="acnh303-babybed-batch-preview-v1","schema")
    require(len(m["outputs"])==56,"coverage")
    fm=json.loads((floatdir/"manifest.json").read_text());raw=(floatdir/"mix2.rg32f").read_bytes()
    require(fm["schema"]=="acnh303-babybed-mix2-float-v1" and sha(floatdir/"mix2.rg32f")==fm["sha256"] and len(raw)==128*128*8,"float payload identity")
    samples=[r for r in m["outputs"] if (r["body"],r["fabric"])==(0,0)]
    require(len(samples)==1 and fm["parameters"]["144"]==1.0,"samples and width")
    records=[]
    for r,mode in [(r,mode) for r in samples for mode in ("mask","dot","g","edge_full","edge_simple")]:
        source=candidate/r["file"];require(sha(source)==r["sha256"],"source digest")
        scene=setup();scene.render.resolution_x=scene.render.resolution_y=1024;scene.cycles.samples=32
        scene.render.image_settings.file_format="OPEN_EXR"
        scene.render.image_settings.color_mode="RGBA";scene.render.image_settings.color_depth="32"
        scene.render.image_settings.exr_codec="ZIP";scene.render.dither_intensity=0.0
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
        require(uv_links==[{"node":"UV Map","type":"UVMAP","uv_map":"UVMap.001"}],"Albedo UV1")
        uv_layers={o.name:[v.name for v in o.data.uv_layers] for o in meshes}
        normal_links=[l.from_node.name for l in bsdf.inputs["Normal"].links]
        require(normal_links,"normal link")
        diagnostic=edge_nodes(fabric.node_tree,bsdf,raw,fm["parameters"],mode)
        for mat in mats:
            if mat!=fabric:black_material(mat)
        require(normal_links==[l.from_node.name for l in bsdf.inputs["Normal"].links],"normal changed")
        require(any(len(v)==2 for v in uv_layers.values()),"missing second UV layer")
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
            f=out/f"FtrBabybed_b{r['body']}_f{r['fabric']}_edge_{mode}_{view}_1024.exr"
            scene.render.filepath=str(f.resolve());bpy.ops.render.render(write_still=True);require(f.is_file(),"render missing")
            row={"body":r["body"],"fabric":r["fabric"],"uv":1,"mode":mode,"view":view,"file":f.name,"file_sha256":sha(f),"source_glb_sha256":r["sha256"],
                 "bounds":bb,"camera_location":list(cam.location),"camera_rotation":list(cam.rotation_euler),
                 "ortho_scale":cam.data.ortho_scale,"projected_span":span,"target_geometry_fill":0.82,"material_graph_modified":True,"mix2_candidate":diagnostic,"float_sha256":fm["sha256"],"imported_material_graphs":graphs,"fabric_albedo_uv_links":uv_links,"mesh_uv_layers":uv_layers}
            records.append(row);print("BABYBED_EDGE_LINEAR_RENDER "+json.dumps(row,separators=(",",":")),flush=True)
    (out/"render-manifest.json").write_text(json.dumps({"schema":"acnh303-babybed-mix2-edge-linear-render-v1","resolution":[1024,1024],
        "blender":bpy.app.version_string,"samples":32,"records":records,"native_render_verified":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out","floatdir"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);run(a.candidate,a.out,a.floatdir)
