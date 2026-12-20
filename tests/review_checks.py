"""Run create and reopen in two separate Blender profiles with a common exchange."""
import bpy
import json,os,sys,math,wave,zipfile,importlib
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
if os.environ.get("OPENPYRO_PACKAGE"):
    import addon_utils
    bpy.ops.extensions.package_install_files(filepath=os.environ["OPENPYRO_PACKAGE"],repo="user_default",enable_on_install=True)
    package=next(m.__name__ for m in addon_utils.modules() if m.__name__.endswith(".openpyro_studio"))
else:
    import openpyro
    openpyro.register()
    package="openpyro"
service,designer,ui,compat,review=[importlib.import_module(package+"."+name) for name in ("service","designer","ui","compat","review")]
folder=service.exchange()
def edit(op,key=""):
    assert bpy.ops.openpyro.edit(op=op,key=key)=={"FINISHED"},op

if sys.argv[-1]=="create":
    service.execute("create_project",dict(name="Aurora",fps=12))
    scene=bpy.context.scene
    e=scene.openpyro_editor
    edit("trio")
    edit("save")
    assert len(ui.effect_items)==len(ui.model.KINDS)+1
    u=bpy.context.window_manager.openpyro_ui
    assert u.kind=="Aurora",u.kind
    u.duration=25
    u.pos=(-2,0,6)
    assert bpy.ops.openpyro.action(op="add_visual_effect")=={"FINISHED"}
    effect_id=service.read(scene)["cues"][0]["id"]
    data=bpy.data.curves.new("Artist curve","CURVE")
    data.dimensions="3D"
    spline=data.splines.new("BEZIER")
    spline.bezier_points.add(3)
    for point,co in zip(spline.bezier_points,[(-1,0,0),(0,0,1),(1,0,0),(0,0,-1)]):
        point.co=co
        point.handle_left_type=point.handle_right_type="AUTO"
    spline.use_cyclic_u=True
    obj=bpy.data.objects.new("Sketch",data)
    scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    e.curve=obj
    edit("new")
    edit("capture")
    e.name_input="Ribbon"
    edit("layer")
    e.layers[1].shape="Fan"
    e.layers[1].delay=.21
    edit("save")
    bpy.data.objects.remove(obj,do_unlink=True)
    edit("new")
    e.motion=str(folder/"swirl.json")
    paths=[]
    for i in range(28):
        a=math.tau*i/28
        paths.append([[round(t*math.cos(a+t*.65),5),.18*t,round(t*math.sin(a+t*.65),5)] for t in [j/12 for j in range(13)]])
    Path(e.motion).write_text(json.dumps({"format":"openpyro.xyz/1","paths":paths}))
    edit("motion")
    e.name_input="Swirl"
    edit("save")
    Path(e.motion).unlink()
    assert len(ui.effect_items)==len(ui.model.KINDS)+3
    assert max(ui.icons["custom0"].image_pixels_float[:][0::4])>.1
    doc={"format":"openpyro.visual/1","fps":24,"cues":[{"frame":13,"duration":42,"effect":"Ribbon"},{"frame":31,"duration":36,"effect":"Swirl"},{"frame":35,"duration":14,"effect":"Unlisted"}]}
    e.timeline=str(folder/"visual.json")
    Path(e.timeline).write_text(json.dumps(doc))
    edit("preview")
    assert json.loads(e.proposal)["preview"]["unknown"]==[[18,"Unlisted"]]
    assert len(service.read(scene)["cues"])==1
    edit("apply")
    assert json.loads(Path(e.timeline).read_text())==doc
    Path(e.timeline).unlink()
    assert len(service.read(scene)["cues"])==3
    with wave.open(str(folder/"Beat.wav"),"wb") as w:
        w.setparams((1,2,24000,0,"NONE","NONE"))
        t=np.arange(3*24000)/24000
        w.writeframes((np.sin(2*np.pi*220*t)*np.exp(-10*(t%.5))*18000).astype("<i2").tobytes())
    service.execute("import_audio",dict(filename="Beat.wav"))
    analyzed=service.execute("analyze_music")
    assert analyzed["analysis"]["beats"]
    first=analyzed["analysis"]["beats"][0]
    edit("mark_select",f"beats/{first}")
    scene.frame_set(5)
    e.marker="Lead"
    edit("mark_move")
    scene.frame_set(9)
    e.marker="Drop"
    edit("mark_add")
    p=service.read(scene)
    key=p["markers"][-1]["id"]
    edit("mark_select",key)
    scene.sequence_editor.active_strip=service.strips(scene)[effect_id]
    edit("snap")
    assert service.read(scene)["cues"][0]["start"]==9
    scene.frame_set(6)
    e.marker="Discard"
    edit("mark_add")
    edit("mark_select",service.read(scene)["markers"][-1]["id"])
    edit("mark_delete")
    sound=next(s for s in scene.sequence_editor.strips if s.get("openpyro_audio"))
    setattr(sound,compat.LEFT_TRIM,2)
    setattr(sound,compat.RIGHT_TRIM,3)
    setattr(sound,compat.CONTENT_START,getattr(sound,compat.CONTENT_START)+1)
    p=service.read(scene)
    assert (10,"Drop",key) in designer.design.marker_rows(p,service.audio_end(scene))
    service.write_archive(p,folder/"Prior.opyro")
    service.execute("modify_visual_effect",dict(cue_id=effect_id,changes={"start":10,"size":4.65}))
    service.write_archive(service.read(scene),folder/"Aurora.opyro")
    print("CREATE_OK")
else:
    p=service.execute("load_project",{"filename":"Aurora.opyro"})
    scene=bpy.context.scene
    e=scene.openpyro_editor
    assert len(p["effects"])==3 and len(p["markers"])==2
    designer.update_icons(scene,ui.icons,ui.effect_items)
    assert len(ui.effect_items)==len(ui.model.KINDS)+3
    edit("load","Aurora")
    assert len(e.layers)==3
    scene.frame_set(19)
    graph=bpy.context.evaluated_depsgraph_get()
    bodies=[o for o in scene.objects if o.get("openpyro_id") or o.get("openpyro_layer")]
    counts=[len(o.evaluated_get(graph).data.vertices) for o in bodies]
    assert len(bodies)==6 and all(counts),counts
    e.earlier=str(folder/"Prior.opyro")
    e.later=str(folder/"Aurora.opyro")
    e.revision="Aurora-R02"
    edit("compare")
    changes=(folder/e.notice).read_text("utf8")
    assert "Moved" in changes and "Edited" in changes
    scene.render.resolution_x=320
    scene.render.resolution_y=180
    scene.cycles.samples=3
    scene.cycles.max_bounces=1
    scene.render.use_persistent_data=True
    e.cleared=bpy.app.version>=(5,0,0)
    edit("review")
    with zipfile.ZipFile(folder/e.notice) as z:
        assert len(z.namelist())==4
        assert '00:00.750</td><td>10</td>' in z.read("Aurora-R02-Cues.html").decode()
        assert "Moved" in z.read("Aurora-R02-Changes.html").decode()
        (folder/"Bundled.opyro").write_bytes(z.read("Aurora-R02.opyro"))
    copy=service.execute("load_project",{"filename":"Bundled.opyro"})
    assert copy["effects"]==p["effects"] and copy["revision"]==e.revision
    assert bool(copy["audio"])==(bpy.app.version>=(5,0,0))
    assert bpy.context.scene.frame_end==36
    print("REVIEW_OK",folder/e.notice)
