extends SceneTree

var base := ProjectSettings.globalize_path("res://../docs/showcase/wolf-fix4/")
var c := Control.new()
var tex := {}
var rig
var page := 0
const MINT := Color("71efcc")
const GOLD := Color("ffc276")
const MUTED := Color("afc3dd")
const CARD := Color("192638")
const INK := Color("0b1320")

func _initialize():
    root.size = Vector2i(1400,900)
    root.content_scale_size = Vector2i.ZERO
    root.add_child(c)
    c.draw.connect(paint)
    rig = JSON.parse_string(FileAccess.get_file_as_string(base+"rig.json"))
    for b in rig.bones:
        tex[b.name]=ImageTexture.create_from_image(Image.load_from_file(base+"layers/"+b.name+".png"))
    tex["whole"]=ImageTexture.create_from_image(Image.load_from_file(base+"A_rgba.png"))
    render.call_deferred()

func render():
    for i in 2:
        page=i
        c.queue_redraw()
        await RenderingServer.frame_post_draw
        var err=root.get_texture().get_image().save_png(base+["layers-board.png","rig-board.png"][i])
        assert(err==OK)
    quit()

func label(x,y,s,sz,color):
    c.draw_string(ThemeDB.fallback_font,Vector2(x,y),s,HORIZONTAL_ALIGNMENT_LEFT,-1,sz,color)

func fit(t,box):
    var r=Rect2(t.get_image().get_used_rect())
    var f=min(box.size.x/r.size.x,box.size.y/r.size.y)
    c.draw_texture_rect_region(t,Rect2(box.get_center()-r.size*f/2,r.size*f),r)


func vec(v):
    return Vector2(v[0],v[1])+Vector2(120,128)

func paint():
    c.draw_rect(Rect2(0,0,1400,900),INK)
    label(40,43,"WOLF LAB    /    FIX4                                      CHARACTER A     +     RED SCARF",18,MINT)
    if page==0:
        label(40,92,"17 visible layers   /   individual crops scaled to fit",32,Color.WHITE)
        for i in 18:
            var x=40+i%6*222
            var y=120+floor(i/6.0)*250
            var key=rig.bones[i].name if i<17 else "whole"
            c.draw_rect(Rect2(x,y,210,238),CARD)
            fit(tex[key],Rect2(x+14,y+12,182,180))
            label(x+14,y+220,"%02d    "%(i+1)+key if i<17 else "SOURCE",18,MINT if i<17 else GOLD)
    else:
        label(40,92,"22 bones   /   rest pose",32,Color.WHITE)
        c.draw_rect(Rect2(40,118,580,754),CARD)
        c.draw_texture_rect(tex.whole,Rect2(120,128,415,732),false)
        label(680,92,"BONE",18,MINT)
        label(1030,92,"PARENT",18,GOLD)
        var y=148
        for b in rig.rig_spec.bones:
            var a=vec(b.pivot)
            var z=vec(b.tip)
            c.draw_line(a,z,INK,7,true)
            c.draw_line(a,z,MINT,3,true)
            c.draw_circle(a,6,INK)
            c.draw_circle(a,4,GOLD)
            c.draw_rect(Rect2(665,y-22,690,30),CARD)
            label(680,y,b.name,18,Color.WHITE)
            label(1030,y,str(b.parent) if b.parent else "-",18,MUTED)
            y+=34

