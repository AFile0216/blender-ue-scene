# Blender → Unreal Engine 可编辑场景交付命名规范

适用于三维参考场景的新交付物。先遵守接收团队、目标工程和导入器的明确约定，未规定的部分使用下列默认值。每次交付都要能从 UE 中的资产找到实际可编辑的源文件。

## 从同一个资产名开始

资产拆分时定名，首次导出前核对，最终交付时复查。新建工程内的目录和资产使用英文 PascalCase、数字和分隔字段的下划线。文件扩展名保持原格式。中文说明写在交付文档里。

- 资产标识用 `<项目或资产库>_<物件>[_<特征>][_<变体>]`。例如 `Outpost_PowerPole_A`、`Outpost_PowerPole_Damaged_B`。方括号表示可省略，单一款式可省略变体。
- 资产类型放在前面，贴图用途放在最后。共享材质或纹理使用自身的资产库标识，在清单中列出使用关系，避免按物件重复拷贝。
- 区分设计变体 `A`、场景放置编号 `001` 和制作修订 `v003`。同款电杆放置十次只需一份网格。修订号仅用于工作源文件或交付包，保持重导入路径、UE 包名与工程入口稳定。使用版本控制的工作源文件也可采用固定名。

## 一根电杆的交付示例

下表以虚构项目 `Outpost` 为例。实际制作时替换为当前项目或资产库的标识。

| 环节 | 示例 | 核对重点 |
| --- | --- | --- |
| 交付包、工程入口 | `Outpost_Delivery_v003/`、`Outpost.uproject` | 新建独立工程才自定入口，接入已有工程保留原名 |
| Blender 场景、单体源文件 | `Outpost_SaltFlat_Layout_v003.blend`、`Outpost_PowerPole_A_Model_v003.blend` | 记录实际编辑入口，合并制作时列出对应集合或对象 |
| Blender 导出对象、网格数据、FBX | `SM_Outpost_PowerPole_A`、`SM_Outpost_PowerPole_A.fbx` | 单网格导出时三者同名，UE 导入后核对实际结果 |
| 自定义凸碰撞 | `UCX_SM_Outpost_PowerPole_A_00` | 中间部分逐字匹配导出的渲染网格名 |
| UE 静态网格 | `/Game/Outpost/Environment/PowerPole/SM_Outpost_PowerPole_A` | 记录内容浏览器中的包路径 |
| 共享母材质、物件材质实例 | `M_Shared_PaintedMetal`、`MI_Outpost_PowerPole_A_PaintedMetal` | 材质槽用稳定的部件名，如 `PaintedMetal` |
| 贴图源文件、UE 纹理 | `T_Outpost_PowerPole_A_BC.png`、`T_Outpost_PowerPole_A_BC` | 导入用贴图与 UE 纹理同名，不含扩展名 |
| 关卡、序列、渲染输出 | `L_Outpost_SaltFlat`、`LS_Outpost_SaltFlat_Shot010`、`Outpost_SaltFlat_Shot010_Beauty.png` | 交付说明列出起始地图、机位与对应渲染 |
| 场景中可读的标签 | `PowerPole_A_001`、`KeyLight_Sunset`、`Camera_Shot010` | 区分可编辑的 Actor 标签和引擎生成的内部名称 |

## UE5 类型和贴图

| 分类 | 默认写法 |
| --- | --- |
| 静态网格、骨骼网格、蓝图 | `SM_`、`SK_`、`BP_` |
| 母材质、材质实例、材质函数、材质参数集合 | `M_`、`MI_`、`MF_`、`MPC_` |
| Niagara 系统、发射器、关卡序列 | `FXS_`、`FXE_`、`LS_` |
| 关卡、纹理 | `L_`、`T_` |
| 基础色、法线、自发光、高度 | `_BC`、`_N`、`_E`、`_H` |
| 独立遮罩、金属度、粗糙度、环境遮蔽、不透明度 | `_Mask`、`_Metallic`、`_R`、`_AO`、`_Opacity` |
| 通道打包 | `_ORM` 仅用于 R 环境遮蔽、G 粗糙度、B 金属度。其他排列按实际通道命名并写明映射 |

贴图无论来自素材库、烘焙还是 Codex Image，正式导入版本均按实际用途命名。保留原始素材名和来源记录。对来自其他软件的法线记录方向，检查 UE 中的解码、凹凸方向及数据贴图的色彩空间。

## 交付前逐项验收

1. **核名**　检查本次新增的文件、导出对象、UE 资产和关键场景标签。排除默认占位名、意外的 `.001`、`Copy`、`final_final`、同目录仅大小写不同的重名及错误通道后缀。按用途划分源文件、导出目录、UE 内容和渲染输出，避免把工作源文件混入 UE 的 Content 目录。
2. **追溯**　在现有交付说明或清单中列出工程入口、起始地图和源文件相对路径。按资产或共享组记录 Blender 文件及对象、交换文件、UE 包路径、材质与贴图来源。标明依赖的外部资产库、插件及任何命名例外。
3. **重开**　从交付目录重开 Blender 源文件和 UE 地图，检查丢失链接、材质槽和贴图引用。对有交换文件的代表资产在隔离副本验证重导入，确认没有新建重复资产或错绑材质。记录实测结果与未验证项。未通过的项目修正后再验收。

保护已有工程、供应商包、插件及 UE 自动生成的 World Partition 外部文件。需要迁移已有资产时另行确认范围，在 UE 内容浏览器或资产工具内处理引用与重定向器，禁止在资源管理器直接改名或移动 UE 资产包。

## 规范来源

类型前缀、语义名称和变体分开书写。类型前缀参考 [Epic 推荐命名](https://dev.epicgames.com/documentation/en-us/unreal-engine/recommended-asset-naming-conventions-in-unreal-engine-projects)。项目标识、版本号、关卡前缀和纹理后缀是本流程的默认约定。导入及引用处理参见 [FBX 静态网格](https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine)、[每个 Actor 一个文件](https://dev.epicgames.com/documentation/en-us/unreal-engine/one-file-per-actor-in-unreal-engine) 和 [资产重定向器](https://dev.epicgames.com/documentation/en-us/unreal-engine/asset-redirectors-in-unreal-engine)。
