import bpy

# オペレータ プレイヤースポーンを追加する
class MYADDON_OT_add_player_spawn(bpy.types.Operator):
    bl_idname = "myaddon.myaddon_ot_add_player_spawn"
    bl_label = "PlayerSpawn 追加"
    bl_description = "プレイヤースポーンオプションを追加します"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.object["player_spawn"] = True
        return {"FINISHED"}

# パネル プレイヤースポーン
class OBJECT_PT_player_spawn(bpy.types.Panel):
    """オブジェクトのプレイヤースポーンパネル"""
    bl_idname = "OBJECT_PT_player_spawn"
    bl_label = "PlayerSpawn"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    def draw(self, context):
        # パネルに項目を追加
        if "player_spawn" in context.object:
            # 既にプロパティがあれば、プロパティを表示（チェックボックスになる）
            self.layout.prop(context.object, '["player_spawn"]', text="PlayerSpawn")
        else:
            # プロパティがなければ、プロパティ追加ボタンを表示
            self.layout.operator(MYADDON_OT_add_player_spawn.bl_idname)
