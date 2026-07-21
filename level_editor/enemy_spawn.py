import bpy

# オペレータ 敵スポーンを追加する
class MYADDON_OT_add_enemy_spawn(bpy.types.Operator):
    bl_idname = "myaddon.myaddon_ot_add_enemy_spawn"
    bl_label = "EnemySpawn 追加"
    bl_description = "敵スポーンオプションを追加します"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        context.object["enemy_spawn"] = True
        return {"FINISHED"}

# パネル 敵スポーン
class OBJECT_PT_enemy_spawn(bpy.types.Panel):
    """オブジェクトの敵スポーンパネル"""
    bl_idname = "OBJECT_PT_enemy_spawn"
    bl_label = "EnemySpawn"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    def draw(self, context):
        # パネルに項目を追加
        if "enemy_spawn" in context.object:
            # 既にプロパティがあれば、プロパティを表示（チェックボックスになる）
            self.layout.prop(context.object, '["enemy_spawn"]', text="EnemySpawn")
        else:
            # プロパティがなければ、プロパティ追加ボタンを表示
            self.layout.operator(MYADDON_OT_add_enemy_spawn.bl_idname)
