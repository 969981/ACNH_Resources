"""Blender CPU Cycles comparison, identical scene and camera for all preview inputs."""
import bpy, sys, math, hashlib, json
from mathutils import Vector
from pathlib import Path

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text("utf-8"))
def require(ok,message):
    if not ok:raise RuntimeError(message)
def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine="CYCLES";scene.cycles.device="CPU"
    scene.cycles.samples=24;scene.cycles.use_adaptive_sampling=False
    scene.cycles.use_denoising=False;scene.cycles.seed=14735
    scene.render.threads_mode="FIXED";scene.render.threads=4
    scene.render.resolution_x=512;scene.render.resolution_y=512
    scene.render.resolution_percentage=100;scene.render.film_transparent=True
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA";scene.render.image_settings.color_depth="8"
    scene.view_settings.view_transform="Standard";scene.view_settings.exposure=0
    scene.view_settings.gamma=1
    world=bpy.data.worlds.new("Reference neutral world");world.use_nodes=True
    world.node_tree.nodes.get("Background").inputs["Color"].default_value=(0.55,0.55,0.55,1)
    world.node_tree.nodes.get("Background").inputs["Strength"].default_value=0.45
    scene.world=world
    return scene
def bounds(meshes):
    pts=[o.matrix_world@Vector(p) for o in meshes for p in o.bound_box]
    return [tuple(min(v[i] for v in pts) for i in range(3)),tuple(max(v[i] for v in pts) for i in range(3))]
def point(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
def light(name,center,radius,offset,energy,size):
    data=bpy.data.lights.new(name,"AREA");data.energy=energy*radius**2;data.shape="DISK";data.size=size*radius
    obj=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(obj)
    obj.location=center+Vector(offset)*radius;point(obj,center)
def material_info(material):
    p=next((n for n in material.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None)
    require(p is not None,"missing Principled BSDF "+material.name)
    keys=("Base Color","Normal","Metallic","Roughness","Alpha","Emission Color","Emission Strength")
    return {k:{"linked":p.inputs[k].is_linked,"sources":[l.from_node.type for l in p.inputs[k].links]} for k in keys if k in p.inputs}
def run(v3,v4,out):
    out.mkdir(parents=True,exist_ok=False)
    sources=[]
    for version,folder in ((3,v3),(4,v4)):
        manifest=read(folder/"manifest.json")
        require(manifest["schema"]==("acnh303-parasol-material-v3-alpha-candidate" if version==3 else "acnh303-parasol-material-v4-pbr-candidate"),"input schema")
        for row in manifest["outputs"]:
            path=folder/row["file"];require(sha(path)==row["sha256"],"input digest")
            sources.append((version,row["body"],path,row["sha256"]))
    require({(v,b) for v,b,_,_ in sources}=={(3,0),(3,1),(4,0),(4,1)},"source coverage")
    expected_bounds=None;records=[];diagnostics=[];alpha_candidates=[];alpha_graphs=[];import_probes=[]
    for version,body,path,digest in sources:
        scene=setup();bpy.ops.import_scene.gltf(filepath=str(path))
        bpy.context.view_layer.update()
        meshes=[o for o in scene.objects if o.type=="MESH"]
        require(len(meshes)==3,"mesh count")
        bb=bounds(meshes)
        if expected_bounds is None:expected_bounds=bb
        require(all(abs(a-b)<1e-5 for x,y in zip(bb,expected_bounds) for a,b in zip(x,y)),"bounds changed")
        center=(Vector(bb[0])+Vector(bb[1]))/2
        radius=(Vector(bb[1])-Vector(bb[0])).length/2
        require(radius>0,"empty geometry")
        mats={m.name:material_info(m) for m in {m for o in meshes for m in o.data.materials if m}}
        require(set(mats)=={"mLight","mReBody"},"material identities")
        if version==4:
            for m in mats.values():
                require(all(m.get(k,{}).get("linked") for k in ("Normal","Metallic","Roughness")),"PBR import missing")
        light("Key",center,radius,(2,-3,4),1100,2.5)
        light("Fill",center,radius,(-3,-1,1.5),500,3.0)
        light("Rim",center,radius,(0,3,3),800,2.0)
        cam=bpy.data.objects.new("Orthographic camera",bpy.data.cameras.new("Orthographic"))
        bpy.context.collection.objects.link(cam);scene.camera=cam
        cam.data.type="ORTHO";cam.data.ortho_scale=2.35*radius
        cam.data.clip_end=100*radius
        for name,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
            cam.location=center+Vector(direction).normalized()*radius*4
            point(cam,center)
            file=out/f"body{body}_v{version}_{name}.png"
            scene.render.filepath=str(file.resolve());bpy.ops.render.render(write_still=True)
            require(file.is_file(),"render missing")
            records.append({"version":version,"body":body,"view":name,"file":file.name,
                            "source_sha256":digest,"file_sha256":sha(file),"bounds":bb,
                            "camera_location":list(cam.location),"ortho_scale":cam.data.ortho_scale,
                            "material_import":mats})
            print("PARASOL_RENDER "+json.dumps(records[-1],separators=(",",":")),flush=True)
        if version==4:
            # Factorial diagnostic: vary each render control independently.
            materials={m for o in meshes for m in o.data.materials if m}
            saved=[]
            for material in materials:
                p=next(n for n in material.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
                alpha=p.inputs["Alpha"]
                saved.append((material,alpha,alpha.default_value,[link.from_socket for link in alpha.links],material.use_backface_culling))
            for mode,bypass,uncull in (("alpha_only",True,False),("culling_only",False,True),("both",True,True)):
                for material,alpha,default,links,culling in saved:
                    for link in list(alpha.links):material.node_tree.links.remove(link)
                    alpha.default_value=1.0 if bypass else default
                    if not bypass:
                        for source in links:material.node_tree.links.new(source,alpha)
                    material.use_backface_culling=False if uncull else culling
                for name,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
                    cam.location=center+Vector(direction).normalized()*radius*4
                    point(cam,center)
                    file=out/f"body{body}_v4_{name}_{mode}.png"
                    scene.render.filepath=str(file.resolve());bpy.ops.render.render(write_still=True)
                    require(file.is_file(),"factorial diagnostic missing")
                    diagnostics.append({"body":body,"view":name,"mode":mode,"file":file.name,"file_sha256":sha(file),
                                        "alpha_bypassed":bypass,"backface_culling_disabled":uncull,
                                        "camera_location":list(cam.location),"ortho_scale":cam.data.ortho_scale})
            # Probe only the body alpha graph; keep base color and PBR inputs intact.
            material,alpha,default,links,culling=next(x for x in saved if x[0].name=="mReBody")
            tree=material.node_tree
            def upstream(socket,seen):
                found=[]
                for link in socket.links:
                    node=link.from_node
                    if node.type=="TEX_IMAGE" and link.from_socket.name=="Alpha":
                        found.append(node)
                    elif node.name not in seen:
                        seen.add(node.name)
                        for inp in node.inputs:found.extend(upstream(inp,seen))
                return found
            # Restore imported alpha graph before tracing (last factorial mode bypassed it).
            for m,socket,value,original_links,old_culling in saved:
                for link in list(socket.links):m.node_tree.links.remove(link)
                socket.default_value=value
                for source in original_links:m.node_tree.links.new(source,socket)
                m.use_backface_culling=old_culling
            candidates={n.name:n for n in upstream(alpha,set())}
            require(len(candidates)==1,"expected exactly one upstream alpha image: "+str(list(candidates)))
            source=next(iter(candidates.values()))
            print("PARASOL_ALPHA_GRAPH "+json.dumps({"body":body,"image":source.image.name,
                "image_size":list(source.image.size),"alpha_source_nodes":[l.from_node.type for l in alpha.links],
                "vector_sources":[l.from_node.type for l in source.inputs["Vector"].links]}),flush=True)
            def describe(socket,seen):
                result=[]
                for link in socket.links:
                    node=link.from_node
                    if node.name in seen:continue
                    seen.add(node.name)
                    inputs=[]
                    for inp in node.inputs:
                        value=getattr(inp,"default_value",None)
                        if value is not None and not isinstance(value,(str,int,float,bool)):
                            try:value=list(value)
                            except TypeError:value=str(value)
                        inputs.append({"name":inp.name,"default":value,"linked":inp.is_linked,
                            "sources":[{"node":l.from_node.name,"socket":l.from_socket.name} for l in inp.links]})
                    row={"name":node.name,"type":node.type,"output":link.from_socket.name,
                         "operation":getattr(node,"operation",None),"clamp":getattr(node,"use_clamp",None),"inputs":inputs}
                    if node.type=="TEX_IMAGE":
                        row.update(image=node.image.name,alpha_mode=node.image.alpha_mode,
                                   colorspace=node.image.colorspace_settings.name,interpolation=node.interpolation,extension=node.extension)
                    result.append(row)
                    for inp in node.inputs:result.extend(describe(inp,seen))
                return result
            graph={"body":body,"nodes":describe(alpha,set())}
            alpha_graphs.append(graph)
            print("PARASOL_ALPHA_GRAPH_DETAIL "+json.dumps(graph,separators=(",",":")),flush=True)
            # Separate image node so flipping opacity UV cannot change albedo.
            probe=tree.nodes.new("ShaderNodeTexImage");probe.image=source.image
            probe.extension=source.extension;probe.interpolation=source.interpolation
            vec=source.inputs["Vector"]
            if vec.is_linked:uv=vec.links[0].from_socket
            else:uv=tree.nodes.new("ShaderNodeTexCoord").outputs["UV"]
            sep=tree.nodes.new("ShaderNodeSeparateXYZ");tree.links.new(uv,sep.inputs[0])
            flip=tree.nodes.new("ShaderNodeMath");flip.operation="SUBTRACT";flip.inputs[0].default_value=1
            tree.links.new(sep.outputs["Y"],flip.inputs[1])
            combine=tree.nodes.new("ShaderNodeCombineXYZ")
            tree.links.new(sep.outputs["X"],combine.inputs["X"]);tree.links.new(flip.outputs[0],combine.inputs["Y"])
            tree.links.new(sep.outputs["Z"],combine.inputs["Z"])
            test=tree.nodes.new("ShaderNodeMath")
            tree.links.new(probe.outputs["Alpha"],test.inputs[0]);test.inputs[1].default_value=0.5
            for link in list(alpha.links):tree.links.remove(link)
            tree.links.new(test.outputs[0],alpha)
            for mode,inverse,flip_v in (("op_ge",False,False),("op_lt",True,False),
                                        ("op_ge_flip_v",False,True),("op_lt_flip_v",True,True)):
                test.operation="LESS_THAN" if inverse else "GREATER_THAN"
                # In 8-bit source no texel is exactly 0.5; filtered equality is not modeled here.
                for link in list(probe.inputs["Vector"].links):tree.links.remove(link)
                tree.links.new(combine.outputs[0] if flip_v else uv,probe.inputs["Vector"])
                for name,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
                    cam.location=center+Vector(direction).normalized()*radius*4;point(cam,center)
                    file=out/f"body{body}_v4_{name}_{mode}.png"
                    scene.render.filepath=str(file.resolve());bpy.ops.render.render(write_still=True)
                    require(file.is_file(),"alpha candidate missing")
                    alpha_candidates.append({"body":body,"view":name,"mode":mode,"file":file.name,
                        "file_sha256":sha(file),"inverse":inverse,"flip_v":flip_v,
                        "camera_location":list(cam.location),"ortho_scale":cam.data.ortho_scale})
            # Distinguish original image sampling from the imported math graph.
            # Reuse the very same texture output, without cloning or changing UV.
            exact_lt=tree.nodes.new("ShaderNodeMath");exact_lt.operation="LESS_THAN"
            tree.links.new(source.outputs["Alpha"],exact_lt.inputs[0]);exact_lt.inputs[1].default_value=0.5
            exact_ge=tree.nodes.new("ShaderNodeMath");exact_ge.operation="SUBTRACT"
            exact_ge.inputs[0].default_value=1.0;tree.links.new(exact_lt.outputs[0],exact_ge.inputs[1])
            for mode,output in (("original_image_ge",exact_ge.outputs[0]),("original_image_raw",source.outputs["Alpha"])):
                for link in list(alpha.links):tree.links.remove(link)
                tree.links.new(output,alpha)
                for name,direction in (("front",(2,-3,1.4)),("rear",(-2,3,1.8))):
                    cam.location=center+Vector(direction).normalized()*radius*4;point(cam,center)
                    file=out/f"body{body}_v4_{name}_{mode}.png"
                    scene.render.filepath=str(file.resolve());bpy.ops.render.render(write_still=True)
                    require(file.is_file(),"import alpha probe missing")
                    import_probes.append({"body":body,"view":name,"mode":mode,"file":file.name,"file_sha256":sha(file),
                         "camera_location":list(cam.location),"ortho_scale":cam.data.ortho_scale})
    (out/"render-manifest.json").write_text(json.dumps({"schema":"acnh303-parasol-v3-v4-render-v4",
      "blender":bpy.app.version_string,"engine":"CYCLES CPU","samples":24,"resolution":[512,512],
      "native_game_render_verified":False,"records":records,"opaque_diagnostics":diagnostics,"alpha_candidates":alpha_candidates,"alpha_graphs":alpha_graphs,"import_probes":import_probes},indent=2)+"\n")
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    for k in ("v3","v4","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);run(a.v3,a.v4,a.out)
