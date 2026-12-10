"""OpenPyro Studio Blender extension."""


def register():
    import bpy
    from . import ui, lifecycle, designer

    ui.register()
    designer.register()
    bpy.app.handlers.load_pre.append(lifecycle.before_load)
    bpy.app.timers.register(lifecycle.tick, first_interval=0.4, persistent=True)


def unregister():
    import bpy
    from . import ui, bridge, service, lifecycle, designer

    bridge.stop()
    if bpy.app.timers.is_registered(lifecycle.tick):
        bpy.app.timers.unregister(lifecycle.tick)
    if lifecycle.before_load in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(lifecycle.before_load)
    service.history.clear()
    designer.unregister()
    ui.unregister()
