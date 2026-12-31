extends SceneTree

func _initialize():
    for path in ["Chibi/godot/Chibi","Front/godot/Front","Chibi/godot-sprite3d/Chibi"]:
        var folder = "res://"+path.get_slice("/",0)
        var meta = JSON.parse_string(FileAccess.get_file_as_string(folder+"/studio.json"))
        var scene = load("res://"+path+".tscn")
        assert(scene != null)
        var node = scene.instantiate()
        root.add_child(node)
        var sf = node.sprite_frames
        assert(sf.get_animation_names().size()==meta.clips.size())
        var expected = -Vector2(meta.anchor[0],meta.anchor[1])
        if node is AnimatedSprite3D:
            expected = (expected + Vector2(meta.frame_size[0],meta.frame_size[1])/2)*Vector2(1,-1)
        assert(node.offset == expected)
        var total = 0
        for key in meta.clips:
            var clip = meta.clips[key]
            assert(sf.get_frame_count(key)==clip.frames.size() and sf.get_animation_loop(key))
            node.play(key)
            for i in clip.frames.size():
                node.frame=i
                assert(node.frame==i)
                var tex = sf.get_frame_texture(key,i)
                assert(tex!=null and tex.get_size()==Vector2(meta.frame_size[0],meta.frame_size[1]))
                assert(abs(sf.get_frame_duration(key,i)*1000/sf.get_animation_speed(key)-clip.duration_ms[i])<0.01)
                total+=1
        print("ASF_OK ",path," ",total)
        node.free()
    quit()

