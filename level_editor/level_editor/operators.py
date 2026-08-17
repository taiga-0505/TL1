import bpy
import math
import bpy_extras
import mathutils
import json

from .draw import DrawCollider


# 頂点移動オペレータ
class OBJECT_OT_move_vertex(bpy.types.Operator):
    bl_idname = "object.move_vertex"
    bl_label = "頂点移動"
    bl_description = "Cubeの頂点を移動します"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        def moveVertex():
            if "Cube" in bpy.data.objects:
                bpy.data.objects["Cube"].data.vertices[0].co.x += 1.0
                
        for i in range(10):
            moveVertex()
            
        self.report({'INFO'}, "頂点を移動しました")
        return {'FINISHED'}

# ICO球体追加オペレータ
class OBJECT_OT_add_ico_sphere(bpy.types.Operator):
    bl_idname = "object.add_ico_sphere"
    bl_label = "ICO球体追加"
    bl_description = "シーンにICO球体を追加します"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        bpy.ops.mesh.primitive_ico_sphere_add()
        self.report({'INFO'}, "ICO球体を追加しました")
        return {'FINISHED'}

# シーン出力オペレータ
class MYADDON_OT_export_scene(bpy.types.Operator, bpy_extras.io_utils.ExportHelper):
    bl_idname = "myaddon.myaddon_ot_export_scene"
    bl_label = "シーン出力"
    bl_description = "シーン情報をExportします"
    bl_options = {'REGISTER', 'UNDO'}
    
    filename_ext = ".json"

    def write_and_print(self, file, str):
        print(str)
        file.write(str)
        file.write('\n')

    def parse_scene_recursive(self, file, object, level):
        """シーン解析用再帰関数"""
        
        #深さ分インデントする（タブを挿入）
        indent = ''
        for i in range(level):
            indent += "\t"
            
        # オブジェクト名書き込み
        self.write_and_print(file, indent + object.type)
        
        # ローカルトランスフォーム行列から平行移動、回転、スケーリングを抽出
        trans, rot, scale = object.matrix_local.decompose()
        
        # 回転を Quaternion から Euler (3軸での回転角) に変換
        rot = rot.to_euler()
        
        # ラジアンから度数法に変換
        rot.x = math.degrees(rot.x)
        rot.y = math.degrees(rot.y)
        rot.z = math.degrees(rot.z)
        
        # トランスフォーム情報を表示
        self.write_and_print(file, indent + "T %f %f %f" % (trans.x, trans.y, trans.z))
        self.write_and_print(file, indent + "R %f %f %f" % (rot.x, rot.y, rot.z))
        self.write_and_print(file, indent + "S %f %f %f" % (scale.x, scale.y, scale.z))
        
        # カスタムプロパティ'file_name'
        if "file_name" in object:
            self.write_and_print(file, indent + "N %s" % object["file_name"])
            
        # カスタムプロパティ'collider'
        if "collider" in object:
            self.write_and_print(file, indent + "C %s" % object["collider"])
            temp_str = indent + "CC %f %f %f"
            temp_str %= (object["collider_center"][0],object["collider_center"][1],object["collider_center"][2])
            self.write_and_print(file, temp_str)
            temp_str = indent + "CS %f %f %f"
            temp_str %= (object["collider_size"][0],object["collider_size"][1],object["collider_size"][2])
            self.write_and_print(file, temp_str)
            
        self.write_and_print(file, indent + 'END')
        self.write_and_print(file, '')
        
        #子ノードへ進む(深さが1上がる)
        for child in object.children:
            self.parse_scene_recursive(file, child, level + 1)

    def export(self):
        """ファイルに出力"""
        print("シーン情報出力開始... %r" % self.filepath)
        
        # ファイルをテキスト形式で書き出し用にオープン
        # スコープを抜けると自動的にクローズされる
        with open(self.filepath, "wt") as file:
            # ファイルに文字列を書き込む
            file.write("SCENE\n")
            
            # シーン内の全オブジェクトについて
            for object in bpy.context.scene.objects:
                # 親オブジェクトがあるものはスキップ (代わりに親から呼び出すから)
                if (object.parent):
                    continue
                
                # シーン直下のオブジェクトをルートノード(深さ0)とし、再帰関数で走査
                self.parse_scene_recursive(file, object, 0)

    def parse_scene_recursive_json(self, data_parent, object, level):
        """シーン解析用再帰関数(JSON版)"""
        # シーンのオブジェクト1個分のjsonオブジェクト生成
        json_object = dict()
        # オブジェクト種類
        if "player_spawn" in object:
            json_object["type"] = "PlayerSpawn"
        elif "enemy_spawn" in object:
            json_object["type"] = "EnemySpawn"
        else:
            json_object["type"] = object.type
        # オブジェクト名
        json_object["name"] = object.name
        
        # オブジェクトのローカルトランスフォームから
        # 平行移動、回転、スケールを抽出
        trans, rot, scale = object.matrix_local.decompose()
        # 回転を Quaternion から Euler (3軸での回転角) に変換
        rot = rot.to_euler()
        # ラジアンから度数法に変換
        rot.x = math.degrees(rot.x)
        rot.y = math.degrees(rot.y)
        rot.z = math.degrees(rot.z)
        # トランスフォーム情報をディクショナリに登録 (Blender座標系からエンジン座標系への変換: YとZを入れ替え)
        transform = dict()
        transform["translation"] = (trans.x, trans.z, trans.y)
        transform["rotation"] = (rot.x, rot.z, rot.y)
        transform["scaling"] = (scale.x, scale.z, scale.y)
        # まとめて1個分のjsonオブジェクトに登録
        json_object["transform"] = transform
        
        # カスタムプロパティ 'file_name'
        if "file_name" in object:
            json_object["file_name"] = object["file_name"]
            
        # カスタムプロパティ 'collider'
        if "collider" in object:
            collider = dict()
            collider["type"] = object["collider"]
            center = object["collider_center"]
            size = object["collider_size"]
            collider["center"] = (center[0], center[2], center[1])
            collider["size"] = (size[0], size[2], size[1])
            json_object["collider"] = collider
            
        # カスタムプロパティ 'disabled'
        if "disabled" in object:
            json_object["disabled"] = bool(object["disabled"])
            
        # 1個分のjsonオブジェクトを親オブジェクトに登録
        data_parent.append(json_object)
        
        # 直接の子供リストを走査
        if len(object.children) > 0:
            json_object["children"] = list()
            for child in object.children:
                self.parse_scene_recursive_json(json_object["children"], child, level + 1)

    def export_json(self):
        """JSON形式でファイルに出力"""
        
        # 保存する情報をまとめるdict
        json_object_root = dict()
        
        # ノード名
        json_object_root["name"] = "scene"
        # オブジェクトリストを作成
        json_object_root["objects"] = list()
        
        # シーン内の全オブジェクトについて
        for object in bpy.context.scene.objects:
            # 親オブジェクトがあるものはスキップ (代わりに親から呼び出すから)
            if (object.parent):
                continue
            
            # シーン直下のオブジェクトをルートノード(深さ0)とし、再帰関数で走査
            self.parse_scene_recursive_json(json_object_root["objects"], object, 0)
            
        # オブジェクトをJSON文字列にエンコード
        json_text = json.dumps(json_object_root, ensure_ascii=False, cls=json.JSONEncoder, indent=4)
        
        # コンソールに表示してみる
        print(json_text)
        
        # ファイルをテキスト形式で書き出し用にオープン
        with open(self.filepath, "wt", encoding="utf-8") as file:
            # ファイルに文字列を書き込む
            file.write(json_text)

    def execute(self, context):
        print("シーン情報をExportします")
        
        # ファイルに出力
        self.export_json()
        
        self.report({'INFO'}, "シーン情報をExportしました")
        print("シーン情報をExportしました")
        return {'FINISHED'}

# オペレータ カスタムプロパティ['file_name']追加
class MYADDON_OT_add_filename(bpy.types.Operator):
    bl_idname = "myaddon.myaddon_ot_add_filename"
    bl_label = "FileName 追加"
    bl_description = "['file_name']カスタムプロパティを追加します"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        # ['file_name']カスタムプロパティを追加
        context.object["file_name"] = ""
        return {"FINISHED"}

# オペレータ カスタムプロパティ['collider']追加
class MYADDON_OT_add_collider(bpy.types.Operator):
    bl_idname = "myaddon.myaddon_ot_add_collider"
    bl_label = "コライダー 追加"
    bl_description = "['collider']カスタムプロパティを追加します"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        # ['collider']カスタムプロパティを追加
        context.object["collider"] = "BOX"
        context.object["collider_center"] = mathutils.Vector((0,0,0))
        context.object["collider_size"] = mathutils.Vector((2,2,2))
        return {"FINISHED"}

# コライダー表示切替オペレータ
class MYADDON_OT_toggle_collider(bpy.types.Operator):
    bl_idname = "myaddon.myaddon_ot_toggle_collider"
    bl_label = "コライダー表示切替"
    bl_description = "コライダーの描画をオン/オフ切り替えます"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if DrawCollider.handle is None:
            DrawCollider.handle = bpy.types.SpaceView3D.draw_handler_add(DrawCollider.draw_collider, (), "WINDOW", "POST_VIEW")
            self.report({'INFO'}, "コライダー表示をオンにしました")
        else:
            bpy.types.SpaceView3D.draw_handler_remove(DrawCollider.handle, "WINDOW")
            DrawCollider.handle = None
            self.report({'INFO'}, "コライダー表示をオフにしました")
        
        # 3Dビューポートの再描画を促す
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
                
        return {'FINISHED'}
