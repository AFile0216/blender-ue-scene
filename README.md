# Blender UE Scene

一个面向环境美术的中文 Codex Skill。可以只在 Blender 里制作模型、材质或成图，也可以按项目需要接入 Substance 3D Designer、Substance 3D Painter 和 Unreal Engine 5。

## 安装

在 PowerShell 中运行以下命令，将 Skill 安装到当前用户的 Codex 技能目录。

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$target = Join-Path $codexHome 'skills/blender-ue-scene'
git clone https://github.com/AFile0216/blender-ue-scene.git $target
```

也可以[下载 ZIP](https://github.com/AFile0216/blender-ue-scene/archive/refs/heads/main.zip)，解压后把含有 `SKILL.md` 的目录改名为 `blender-ue-scene`，放入同一技能目录。如果本地已有同名 Skill，先核对版本并保留自己的修改。

打开新的 Codex 会话，输入 `$blender-ue-scene` 并说明需要的交付物。首次试用可以先做一次只读评审。

> $blender-ue-scene 只分析这张参考图。按构图、资产、材质和灯光列出制作顺序与验收重点，先不修改工程。

## 制作示例

| 目标 | 示例请求 |
| --- | --- |
| [Blender 独立制作](references/blender-only.md) | 只用 Blender，按参考搭建街角。保留可编辑的倒角和材质节点，交付 .blend 与 Cycles 成图。 |
| [材质与用户素材](references/substance-materials.md) | 使用我提供的钢板模型和标识蒙版，用 SD 导出底材，在 SP 中把标识放入独立图层，再交付贴图与 .spp。 |
| [色彩气氛稿与布光](references/lighting-ck.md) | 保持机位、几何和主体颜色，另存一个雨后黄昏方案，只调整天空、路面反射和窗光。 |
| [同机位对照](references/ck-compare.md) | 对比参考图和两版实渲，标出亮度差异，并检查蒙版外的变化。 |
| [UE 场景交付](references/scene-delivery-naming.md) | 将已确认的模型导入指定 UE 工程，检查比例、法线、材质槽与源文件对应关系。 |

## 可选的 Fab 个人库

安装 Skill 不需要 Epic 账号。UE 制作需要选材时，若未指定来源，助手会先询问本次是否使用 Fab。默认关闭，不会自动连接、登录或下载。可以在请求中直接选择。

| 选择 | 示例请求 |
| --- | --- |
| 不用 Fab | 只用我提供的模型和工程内素材搭建街角，不用 Fab。 |
| 只查候选 | 从我的 Fab 个人库找三种适合近景的岩石，只给我候选，不下载。 |
| 允许导入 | 从我的 Fab 个人库选一块已拥有的岩石，允许下载 High 版到当前指定的 UE 工程，做一次近景验证。 |

选择使用时，请在自己的 Unreal 编辑器中确认当前 Epic 账号属于本人。若未登录，可以自行登录、让助手打开 Epic 官方登录页，或跳过。密码和验证码只在官方页面输入。仓库不提供账号或授权素材，选择不会沿用到其他任务。详见 [Fab 使用与验收说明](references/fab-library.md)。

## 工具和依赖

按任务选择所需工具。仓库提供[工作流指令](SKILL.md)、脚本与离线审阅模板。使用者需自行准备相应软件、项目授权和素材。

| 脚本 | 用途 | 运行条件 |
| --- | --- | --- |
| [fab_search.py](scripts/fab_search.py) | 只读检索当前使用者的 Fab 个人库，需明确传入 `--use-fab` | Python 3、本机运行中的 Unreal MCP、Fab 工具集及本人的登录会话 |
| [sd_render.py](scripts/sd_render.py) | 从已发布的 `.sbsar` 按图、预设与参数导出贴图 | Python 3.11+ 和 Designer 的 `sbsrender` |
| [sp_texture.py](scripts/sp_texture.py) | 新建单材质集、非 UDIM 的 Painter 工程，烘焙网格贴图并分层导出 | Python 3.11+、带 UV 的网格和专用的空闲 Painter 本机会话 |
| [blender_pbr.py](scripts/blender_pbr.py) | 读取贴图清单，组装可编辑材质并打包到新的 `.blend` | Blender 后台进程及其内置 Python，法线使用 OpenGL 约定 |
| [ck_compare.py](scripts/ck_compare.py) | 从同尺寸审阅图生成可离线打开的 HTML 与 JSON 指标 | Python 3、Pillow 和 NumPy |

运行 Painter 脚本前按[本机执行说明](references/substance-materials.md)检查空闲会话和端口归属，完成后关闭本次启用的脚本接口。离线审阅报告内嵌输入图，分享前请确认素材的公开范围。
