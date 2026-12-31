extends SceneTree

func _initialize() -> void:
    var dest := OS.get_cmdline_user_args()[0]
    var file := FileAccess.open(dest, FileAccess.WRITE)
    if file == null:
        quit(1)
        return
    file.store_line("Godot Engine 4.7.2 | https://godotengine.org/license/")
    file.store_line(Engine.get_license_text())
    for item in Engine.get_copyright_info():
        file.store_line("\n"+item.name)
        for part in item.parts:
            for author in part.copyright:
                file.store_line("Copyright "+author)
            file.store_line("License: "+part.license)
    var licenses := Engine.get_license_info()
    for key in licenses:
        file.store_line("\n"+key+"\n"+licenses[key])
    file.close()
    quit(0)
