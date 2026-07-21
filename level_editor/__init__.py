import bpy

from .operators import (
    OBJECT_OT_move_vertex,
    OBJECT_OT_add_ico_sphere,
    MYADDON_OT_export_scene,
    MYADDON_OT_add_filename,
    MYADDON_OT_add_collider,
    MYADDON_OT_toggle_collider,
)
from .ui import (
    TOPBAR_MT_my_menu,
    OBJECT_PT_file_name,
    OBJECT_PT_collider,
)
from .disabled import (
    MYADDON_OT_add_disabled,
    OBJECT_PT_disabled,
)
from .player_spawn import (
    MYADDON_OT_add_player_spawn,
    OBJECT_PT_player_spawn,
)
from .enemy_spawn import (
    MYADDON_OT_add_enemy_spawn,
    OBJECT_PT_enemy_spawn,
)
from .draw import DrawCollider


bl_info = {
    "name": "レベルエディタ",
    "author": "reachaso",
    "version": (1, 0),
    "blender": (3, 3, 1),
    "location": "",
    "description": "レベルエディタ",
    "warning": "",
    "wiki_url": "",
    "tracker_url": "",
    "category": "Object"
}

# サブメニューを追加するための関数（クラス外に出して参照を安定させる）
def draw_my_submenu(self, context):
    # ID指定でサブメニューを追加
    self.layout.menu(TOPBAR_MT_my_menu.bl_idname)

# Blenderに登録するクラスリスト
classes = (
    TOPBAR_MT_my_menu,
    OBJECT_OT_move_vertex,
    OBJECT_OT_add_ico_sphere,
    MYADDON_OT_export_scene,
    MYADDON_OT_add_filename,
    OBJECT_PT_file_name,
    MYADDON_OT_add_collider,
    OBJECT_PT_collider,
    MYADDON_OT_toggle_collider,
    MYADDON_OT_add_disabled,
    OBJECT_PT_disabled,
    MYADDON_OT_add_player_spawn,
    OBJECT_PT_player_spawn,
    MYADDON_OT_add_enemy_spawn,
    OBJECT_PT_enemy_spawn,
)

# アドオン有効化時コールバック
def register():
    # --- 過去の増殖分もすべて消し去る強制クリーンアップ処理 ---
    try:
        funcs = getattr(bpy.types.TOPBAR_MT_editor_menus, "_dyn_ui_initialize", [])
        if callable(funcs):
            funcs = funcs()
        for f in list(funcs):
            if getattr(f, "__name__", "") in ("draw_my_submenu", "submenu"):
                try:
                    bpy.types.TOPBAR_MT_editor_menus.remove(f)
                except Exception:
                    pass
    except Exception:
        pass

    # --- 増殖防止処理 ---
    # 前回の実行時に保存した関数が残っていれば削除する
    if hasattr(bpy, "_my_custom_submenu_func"):
        try:
            bpy.types.TOPBAR_MT_editor_menus.remove(bpy._my_custom_submenu_func)
        except Exception:
            pass

    # Blenderにクラスを登録
    for cls in classes:
        # すでに登録されていれば一度解除する
        if hasattr(bpy.types, cls.bl_idname):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
        bpy.utils.register_class(cls)

    # メニューに項目を追加
    bpy.types.TOPBAR_MT_editor_menus.append(draw_my_submenu)
    # 登録した関数をbpyに保存して、次回確実に削除できるようにする
    bpy._my_custom_submenu_func = draw_my_submenu

    print("レベルエディタが有効化されました。")

# アドオン無効化時コールバック
def unregister():
    # メニューから項目を削除
    if hasattr(bpy, "_my_custom_submenu_func"):
        try:
            bpy.types.TOPBAR_MT_editor_menus.remove(bpy._my_custom_submenu_func)
            del bpy._my_custom_submenu_func
        except Exception:
            pass

    # Blenderからクラスを削除
    for cls in classes:
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass

    # 描画ハンドラの解除
    if DrawCollider.handle:
        bpy.types.SpaceView3D.draw_handler_remove(DrawCollider.handle, "WINDOW")
        DrawCollider.handle = None

    print("レベルエディタが無効化されました。")

if __name__ == "__main__":
    register()
