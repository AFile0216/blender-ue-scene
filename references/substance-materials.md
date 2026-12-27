# 材质制作与用户素材

先看用户给了什么、指定用在哪里、哪些部分可改，再按缺口选择制作工具。只处理这次需要的环节。SD 指 Adobe Substance 3D Designer，SP 指 Adobe Substance 3D Painter。

## 先使用用户素材

| 输入 | 处理与验收 |
| --- | --- |
| 指定模型、扫描件、.blend、FBX、OBJ | 核对对象、版本、比例、材质槽、UV、切线、目标面及观看距离。保留原件和修改器，用工作副本适配。已有 UV 与贴图匹配时不要重新展开。 |
| 成套或部分 PBR、平铺图、扫描纹理 | 逐项确认通道、色彩空间、法线方向、物理覆盖尺寸、位深、透明度和拼接。直接复用合格项，只补缺项。ORM 等打包图按实测或随附说明分通道。 |
| Logo、编号、图案、贴花、遮罩 | 优先使用原文件和透明度。保留形状、文字、色值、朝向和比例。定色印刷可用灰度蒙版加独立填充层，多色图保留原色和独立透明度。按 UV 或目标面定位，检查镜像、裁切与跨缝。 |
| .sbs、.sbsar、.spp、.spsm | 按格式在对应软件使用。记录依赖、预设和参数。已有工程从副本续做，原有图层和蒙版保持可编辑。 |
| 原画、照片、样例截图、操作标注 | 区分“仅供参考”和“作为贴图使用”。参考只用于判断材质、颜色、尺度与风格。操作截图不进入材质。 |

- 用户指定的“必须用、只参考、可修改、保持不变”分别执行。先读附件或指定目录，检查内容再分配用途。记录来源文件、版本或哈希、目标对象与槽位、通道、允许改动和结果。数量少时直接写在交付说明里。
- 不改原件。仅限本地的素材留在本机。不默认把用户文件上传外部服务。指定素材缺失、打不开或与锁定目标冲突时，说明影响，先完成独立部分。只有无法判断的关键取舍才询问。不要悄悄替换必用素材。
- 仅需 Blender 时用本地节点、已有贴图、UV 与原生烘焙。只说“不走 UE”可按需用下表各项。仅交贴图时不强制开三维工程。

## 按缺口选用，可组合

| 路径 | 用途 | 保留的内容 |
| --- | --- | --- |
| **用户提供素材** | 可直接上材质，也可进入 SD 暴露的输入、SP 填充层或独立蒙版 | 原件、指定映射与改动记录 |
| **SD** | 程序化平铺底材、材质变化、参数化批次 | 新建或修改节点图时保留 .sbs 与依赖。渲染现成 .sbsar 时保留来源、参数和输出清单 |
| **SP** | 特定模型的烘焙、分区、边缘磨损、印刷、局部污渍 | .spp 分层工程、烘焙结果、按目标端导出的 PBR |
| **Codex Image** | 经允许补充特殊纹样、贴花、局部底色细节 | 保留原始生成图和版本。检查光照残留、透视和边界。独立制作并验证物理通道 |

可用授权素材库补缺。先在代表性资产上完成小样，检查外观与物理尺度再扩大批量。修改时锁住已认可的部分，例如“只减弱反光”先调粗糙度，保留原色、标识和法线。

## 从使用方式推导表面变化

先确认材质、年代、维护状态和环境。只在参考或用途支持时加入磨损。按实际可用工具分层，SD 或 Blender 节点控制可平铺底材，SP 或对象局部遮罩控制接触、雨痕和标记。统一物理尺度，保留可单独关闭的变化层。

| 看哪里 | 怎样做 | 如何验证 |
| --- | --- | --- |
| 扶手、台阶、涂漆棱角 | 用曲率找候选边，再按手脚可达范围筛选。区分抛光、露底与锈蚀，按露出的材质调整反射 | 移动掠射光，确认高光沿磨光区变化，凹槽和背面没有同样的亮边 |
| 砖缝、墙脚、窗台下沿 | 将遮蔽、朝向和排水路径结合，沿重力方向组织积垢与流挂。避免把固定投影画进底色 | 转动照明，检查缝隙是否重复压黑，雨痕是否从合理位置开始 |
| 雨后路面、岸边石块 | 用低洼与排水范围区分干面、潮湿边缘和积水。用同一空间遮罩分别控制底色、粗糙度与细涟漪，按材质调整强度 | 从低角度和主镜头复查倒影边界，积水不爬上凸起，干区仍能读出骨料 |

先在中性光下单独查看通道，再在目标环境核对反射与明暗。发现塑料感时，依次隔离粗糙度、法线强度和环境反射，避免全局增加噪点。贴图精度以最近观看距离、实际覆盖面积和目标端采样表现为准。下列脚本只执行各自列明的步骤，局部效果需要实际制作并验证。

## 本地执行

以下是单材质示例。PowerShell 中 `$skill` 为本 Skill 根目录，`$src` 为只读输入目录，`$work` 为本轮工作目录。按实际项目替换名称、路径和参数。外部脚本用 Python 3.11+ 标准库，Blender 脚本用软件内置 Python。每步检查退出码和真实文件，使用新输出路径，不复用失败目录。

### 1. SD 输出

[sd_render.py](../scripts/sd_render.py) 通过 Designer 的 `sbsrender` 渲染已发布的 .sbsar。先用 `info` 确认图、输入、输出和预设。把 `$renderer` 指向本机可执行文件，`$archive` 指向材质包。支持环境变量 `SBSRENDER` 或 PATH。

```powershell
$maps = Join-Path $work 'Designer'
& $renderer info $archive
py -X utf8 "$skill\scripts\sd_render.py" $archive --exe $renderer --out $maps --name Panel --size 1024 --preset 'Cracked Cast Concrete' --set '$randomseed@42' --outputs basecolor normal roughness metallic height ambientocclusion
```

多图包指定 `--graph`。仅在图暴露对应图像输入时用 `--image "输入ID@文件路径"`。检查 `SD_Maps.json` 和真实分辨率。需要创作节点或修改 .sbs 时使用 Designer 并另存源图，单独发布供渲染。此脚本不创作 .sbs。

### 2. SP 烘焙、分层和导出

[sp_texture.py](../scripts/sp_texture.py) 仅新建**单 Texture Set、非 UDIM** 工程。先确认网格有有效 UV。已有 .spp、多材质集、UDIM、高低模匹配烘焙、彩色贴花或智能材质用 Painter 原生流程另做，不把它们降级成此示例。

1. 使用专用空闲 Painter 会话。按需以 `--enable-remote-scripting` 启动本次进程，仅本机访问 `127.0.0.1:60041`。启动前检查端口，启动后核实监听进程与本次 Painter 的 PID 一致。不要占用其他会话或长期开启接口。脚本不会启动、重置或关闭 Painter。
2. 传入原始法线的实际约定。以下示例用 SD 底材叠加一张用户灰度蒙版，白区印刷，黑区露底。没有蒙版时同时省略 `--mask` 和 `--color`。单独的用户贴图也能直接传入各通道，不依赖 SD。
3. 核对输出清单、文件和图层。仅在确认属于本次的工程已保存且无新改动后，关闭本次专用会话并确认接口释放。出现异常先检查状态，保留未保存工作。

```powershell
$paint = Join-Path $work 'Painter'
py -X utf8 "$skill\scripts\sp_texture.py" "$src\Panel.obj" --name Panel --size 1024 --basecolor "$maps\Panel_basecolor.png" --roughness "$maps\Panel_roughness.png" --metallic "$maps\Panel_metallic.png" --normal "$maps\Panel_normal.png" --normal-in DirectX --normal-out OpenGL --ao "$maps\Panel_ambientocclusion.png" --mask "$src\ExternalMask07.png" --color 1.0 0.47 0.11 --out $paint
```

脚本用低模自身烘焙 AO、Curvature、World Space Normal、Position。底材在 `Surface_*`，可选标记在 `ExternalMask_*`，用 `--roughness-paint` 控制印刷粗糙度。导出 .spp、`SP_Maps.json` 和 8 位 PNG。输入 `--height` 才额外输出 H。精细位移或高精度法线需另配合适的高位深输出，不用 8 位样图替代。导出法线通过 `--normal-out` 选择 OpenGL 或 DirectX。

### 3. Blender 或 UE 接收

[blender_pbr.py](../scripts/blender_pbr.py) 在后台副本中读取 `SP_Maps.json` 或自定义清单，新建并打包材质。仅覆盖指定对象的材质槽绑定，槽位从 0 开始。省略 `--object` 与 `--slot` 可单独保留材质数据块。需要保留用户未保存修改时，先从当前会话生成工作副本。

```powershell
& $env:BLENDER_EXE -b --factory-startup --disable-autoexec "$src\Panel_Model_v001.blend" --python-exit-code 1 --python "$skill\scripts\blender_pbr.py" -- --manifest "$paint\SP_Maps.json" --name M_Panel_CastConcrete --object WayfindingPanel --slot 0 --out "$work\Panel_Material_v001.blend"
```

直接使用用户贴图时可跳过 SD 和 SP。将以下示例写成 UTF-8 JSON，路径相对于清单。BC 必填，其他键按实物填写。SD 清单使用原图的输出名，先确认通道对应关系再映射。

```json
{"files":{"BC":"Surface_BC.png","R":"Surface_R.png","N":"Surface_N.png"},"normalOut":"OpenGL"}
```

- Blender 标准配置下 BC 用 sRGB，R、Metallic、N 为 Non-Color。N 经切线空间 Normal Map 接入，脚本要求已确认的 OpenGL 法线。AO、Curvature、H 保留为未接线的辅助节点，按物理尺度决定凹凸或位移，避免重复加深遮蔽。自定义色彩管理、透明材质及打包通道需按项目适配。
- 仅在有 UE 要求时按[交付命名与依赖检查](scene-delivery-naming.md)处理。核对 DirectX 法线、法线压缩、线性数据、遮蔽和粗糙度。按项目约定打包，例如 ORM 的 R/G/B 对应 AO/粗糙度/金属度。避免重复翻转绿通道。实际进引擎时在目标材质实例复查。

## 交付前检查

1. 解码每张图，核对尺寸、通道、位深、色彩空间与有效内容。纯常数通道按材质判断。平铺看 2×2 拼接和远距离重复，特殊标识对照原文件检查轮廓、方向、颜色和区域外变化。
2. SP 工程重开查网格、烘焙、底材、独立蒙版及资源。Blender 重开查贴图可用性和节点连接。需要画面时在中性光与掠射光下看接缝、凹凸正反、反射和最近观看距离，再看目标光照。用户禁止渲染时按结构验证并说明视觉未测。
3. 保留源版本和可复验参数。说明输入实际去向、生成内容、依赖、终验软件和未验证范围。工具不可用时先尝试其他已允许的路径，明确要求的原生工程仍须标明是否交付。

Adobe 文档可查 [Painter 本机脚本接口](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/tutorials/remote-control) 和 [贴图导出](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/export)。
