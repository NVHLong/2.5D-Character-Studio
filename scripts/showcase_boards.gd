extends SceneTree

var base := ProjectSettings.globalize_path("res://../docs/showcase/chibi/")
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
    render.call_deferred()

func render():
    for i in 3:
        page=i
        c.queue_redraw()
        await RenderingServer.frame_post_draw
        var err=root.get_texture().get_image().save_png(base+["layers-board.png","rig-board.png","gallery/characters.png"][i])
        assert(err==OK)
    quit()

func label(x,y,s,sz,color):
    c.draw_string(ThemeDB.fallback_font,Vector2(x,y),s,HORIZONTAL_ALIGNMENT_LEFT,-1,sz,color)

func fit(t,box):
    var r=Rect2(t.get_image().get_used_rect())
    var f=min(box.size.x/r.size.x,box.size.y/r.size.y)
    c.draw_texture_rect_region(t,Rect2(box.get_center()-r.size*f/2,r.size*f),r)

func vec(v):
    return Vector2(v[0],v[1])+Vector2(65,199)

func paint():
    c.draw_rect(Rect2(0,0,1400,900),INK)
    label(40,46,"2.5D   /   CHARACTER STUDIO",20,MINT)
    label(1150,46,["CHIBI LAB     /     01","CHIBI LAB     /     02","STUDIO     /     03"][page],19,MUTED)
    label(40,104,["14 extracted layers","Idle rig   /   Rest pose","Character test set"][page],40,Color.WHITE)
    if page==0:
        for i in 14:
            var b=rig.bones[i]
            var x=40+190*(i%7)
            var y=142+339*int(i/7)
            c.draw_rect(Rect2(x,y,178,326),CARD)
            label(x+14,y+32,"%02d"%(i+1),18,MINT)
            fit(tex[b.name],Rect2(x+14,y+47,150,186))
            label(x+14,y+272,b.name,22,Color.WHITE)
            label(x+14,y+303,str(int(b.pixels))+" px",17,MUTED)
        label(40,862,"Each layer is enlarged to fit its tile.  Original PNGs share one coordinate system.",21,MUTED)
    elif page==1:
        c.draw_rect(Rect2(40,143,650,707),CARD)
        var sorted=rig.bones.duplicate()
        sorted.sort_custom(func(a,b):return a.z<b.z)
        var anchors={}
        for b in sorted:
            c.draw_texture(tex[b.name],Vector2(65,199))
            anchors[b.name]=vec(b.pivot)
        for b in rig.bones:
            if b.parent!=null:
                c.draw_dashed_line(anchors[b.parent],vec(b.pivot),Color("dfedf8aa"),2,6)
        for b in rig.bones:
            c.draw_line(vec(b.pivot),vec(b.tip),INK,8,true)
            c.draw_line(vec(b.pivot),vec(b.tip),MINT,4,true)
        for b in rig.bones:
            c.draw_circle(vec(b.pivot),8,INK)
            c.draw_circle(vec(b.pivot),5,GOLD)
        label(744,173,"LAYER",18,MUTED)
        label(1040,173,"PARENT",18,MUTED)
        for i in 14:
            var b=rig.bones[i]
            var y=211+40*i
            if i%2==0:c.draw_rect(Rect2(730,y-28,620,38),CARD)
            label(744,y,b.name,21,Color.WHITE)
            label(1040,y,b.parent if b.parent else "root",21,MINT if b.parent else GOLD)
        label(743,796,"Orange dots   /   Pivots",20,GOLD)
        label(743,831,"Mint lines   /   Bones      ·      Dashes   /   Parent links",20,MINT)
    else:
        var names=["front","armor","cape","crossed","spear"]
        for i in 5:
            var x=40+266*i
            var t=ImageTexture.create_from_image(Image.load_from_file(base+"gallery/"+names[i]+".png"))
            tex[names[i]]=t
            c.draw_rect(Rect2(x,148,254,604),Color.WHITE)
            fit(t,Rect2(x+3,160,248,580))
            label(x,798,names[i].capitalize(),24,MINT)
        label(40,859,"Earlier Studio benchmarks   /   Separate from the single PNG used for Chibi Lab",21,MUTED)


