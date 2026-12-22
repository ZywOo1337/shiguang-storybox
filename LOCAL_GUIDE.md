# 拾光故事匣 · Shiguang Storybox

**基于大模型多模态编排的个性化儿童有声绘本生成系统**

面向家长与儿童的单用户本地应用：输入昵称、年龄、兴趣和成长主题，创作4或6页绘本；逐页阅读、聆听、修改、保存，并导出PDF、JSON、MP3和MP4。

图示 `docs/deployment_screenshots/home.jpg`（本地工作区）

产品名称与相关交付材料已于2026年11月2日统一更新，主报告与答辩PPT位于上级目录。内部包名及已有配置继续兼容，详见[名称与材料说明](docs/rename_notes_20261102.md)。

## 立即运行（Windows）

双击 **`启动拾光故事匣.cmd`**，保持终端窗口开启，再访问 **http://127.0.0.1:8765**。

或在项目根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

需要Python 3.12或更高版本。脚本会建立`.venv`、按需安装依赖、导入三本示例书并启动服务。首次安装依赖需要网络，后续示例模式可离线使用。关闭终端即可停止服务。

手动启动：

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:PYTHONPATH="src"
.venv/Scripts/python.exe -m xingya.bootstrap
.venv/Scripts/python.exe -m uvicorn xingya.app:app --app-dir src --host 127.0.0.1 --port 8765
```

macOS/Linux可使用`.venv/bin/python`及`PYTHONPATH=src`启动同一应用。Windows离线语音仅在Windows生效；其他平台仍可使用已有示例音轨、浏览器朗读或配置TTS。跨平台部署尚未实际验证。

## 两种模式

| 模式 | 故事 | 插图 | 配音 |
| --- | --- | --- | --- |
| 示例模式（默认，无需密钥） | 根据输入组合人工编排模板 | 预置AI插画；自建书共用主题参考图，森林示例有4个不同场景 | Windows可用时自动生成本地中文MP3，否则设备朗读 |
| 模型模式 | 百炼或OpenAI兼容JSON文本接口 | 百炼万相或兼容图像接口，可按配置使用角色参考图 | 百炼原生或兼容TTS接口 |

预置示例不是实时大模型生成，图像提示词和来源见[素材记录](docs/asset_prompts.md)。2026-10-24另完成一份4页真实百炼绘本，文字、角色参考、逐页图音及四类导出均通过技术验收；这份单样本与原演示结果分开记录，详见[真实API验收](docs/live_acceptance_20261024.md)。

## 配置百炼API框架

当前框架已完成一份4页在线小样验收。分发模板不含密钥，未配置时继续使用本地演示；初始化、离线检查与启动服务均不会自动调用付费模型。正式人工质量评估、跨输入稳定性及实际账单不因单样本通过而自动完成。

环境安装完成后执行：

```powershell
.venv/Scripts/python.exe tools/configure_bailian.py init
.venv/Scripts/python.exe tools/configure_bailian.py check
```

`init`只在`.env`不存在时复制`.env.bailian.example`，已有配置绝不覆盖；`check`只显示供应商、模型、能力和缺少项，不显示Key，也不联网。没有Key时会说明演示可用但尚未在线验收。

离线检查也校验超时、缓存、语速和参考图参数；占位密钥会返回错误。百炼角色参考开启时`IMAGE_SIZE`只能用`1K`或`2K`，选择`4K`会在启动前被拒绝。

在本机编辑`.env`，填写与所选地域一致的`DASHSCOPE_API_KEY`和`BAILIAN_WORKSPACE_ID`，重启服务。默认地域`cn-beijing`，供应商为`bailian`，模型为`qwen3.7-plus`、`wan2.7-image-pro`和`qwen-audio-3.1-tts-plus`，音色`longanlingxin_v3.1`。地址由workspace与region推导，也可独立配置各模态的`*_BASE_URL`。

**密钥继承有区别：**不填写`TEXT_API_KEY`、`IMAGE_API_KEY`、`TTS_API_KEY`这三个变量时继承`DASHSCOPE_API_KEY`；显式写成空值会停用对应模态。因此模板中这三行保持注释，不要全部取消注释。系统环境变量优先于`.env`。已有旧`.env`可根据[API接入说明](docs/api_setup.md)手动添加百炼字段。

默认`IMAGE_CHARACTER_REFERENCE=1`开启角色参考流程，`IMAGE_SIZE=1K`；`TTS_RATE=0.92`并提供温柔儿童旁白指令。无缓存、不计重试时，基础流程为`1+2N`次主POST；启用参考图额外增加1次，即`1+1+2N`，4页10次、6页14次。不包含下载GET、重试或局部重绘，也不是费用实测。角色效果与一致性仍需真实样本检查。

旧OpenAI兼容路径保留：对应`*_PROVIDER=openai`时使用`OPENAI_API_KEY`及`OPENAI_BASE_URL`，并把模型、音色、尺寸换成该提供商实际支持的值。不同模态可以独立选择供应商；兼容文本不等于支持图片或配音。

`XINGYA_MODE=demo`强制示例模式。`XINGYA_LOCAL_TTS=0`关闭Windows离线配音。图像或语音能力未配置时会显示降级来源；真实接口调用失败时明确报错，不把模板冒充成功结果。

## 功能与工程实现

- 三主题：森林冒险、星际旅行、海洋探索；3—12岁，4/6页。
- 结构化故事、统一主角外观、逐页图像与声音，原生中文响应式界面。
- 实际任务进度、后台队列、本地SQLite书架、生成日志。
- 单页改字、规则/模型重写、图像重生成、离线/云端重配音；改字后清除旧音频，版本冲突拒绝覆盖。
- JSON/PDF/MP3/MP4版本化导出；PDF长文续页；缺配音或视频字体时明确提示。
- 服务端校验、请求大小限制、本机来源验证、重试、有效响应缓存、密钥错误脱敏。

视频是逐页插画配音合成，960×720/15fps、整页字幕，无背景音乐。它是作品产物，不替代需要本人讲解的答辩录屏。

## 成果与文档

| 入口 | 用途 |
| --- | --- |
| [绘本PDF](outputs/forest-story.pdf) | 已生成、渲染检查的四页森林故事 |
| [有声书](outputs/forest-story.mp3) / [故事视频](outputs/forest-story.mp4) | 实际Windows中文音轨及合成作品 |
| [结构化故事](outputs/forest-story.json) | 输入参数、逐页文本、媒体路径 |
| [真实绘本PDF](outputs/live-acceptance-20261024/book.pdf) / [音频](outputs/live-acceptance-20261024/book.mp3) / [视频](outputs/live-acceptance-20261024/book.mp4) | 4页百炼真实小样，原图与音轨一并保存在同目录media中 |
| [课程设计提案](docs/proposal.md) / [综合报告](docs/project_report.md) | 需求、方案、架构与实现 |
| [运行与部署](docs/deployment.md) / [用户手册](docs/user_manual.md) | 配置和操作 |
| [百炼与兼容API接入](docs/api_setup.md) | 配置模板、离线检查、密钥继承及4页在线验收步骤 |
| [架构](docs/architecture_final.md) / [API](docs/api.md) | 技术细节 |
| [测试报告](docs/test_report.md) / [技术验证](docs/tech_validation.md) | 已执行检查与限制 |
| [答辩脚本](docs/defense_script.md) / [提交核对表](docs/submission_checklist.md) | 按老师要求准备提交 |
| [AI协作日志](ai_log.md) / [本人反思提纲](reflection.md) | 真实开发记录及待本人补充项 |

作者姓名、学号、班级：**待本人填写**。初版于2026-10-23集中开发，API框架于2026-10-24补充；不伪造多周提交、交互记录、本人配音或用户调研。

## 测试与重现

历史工程基线：**71项Python回归＋11项前端状态回归通过**，六组年龄/主题模板检查6/6。已修复后台任务同步、来源混用、坏媒体缓存、媒体失败丢书和导出边界。新API框架另有离线/模拟回归，不能将其解释为真实模型验收。完整结论与尚缺的课程任务见[质量复审](docs/quality_audit.md)，量化样例见[评测记录](docs/evaluation_results.md)。

2026-10-24的1.2.0框架验收：**179项Python测试及16项前端回归通过**，含百炼原生模拟链路、角色参考生命周期、无密钥演示与离线配置助手；详见[API框架验证记录](docs/test_api_framework.md)。真实在线模型尚未验收。

同日1.2.1修复额度错误分类及视频合成时序，补充真实配置隔离，最终**230项Python回归通过**。首次请求曾被免费额度用完即停阻止，用户处理账号设置后已完成真实生成与导出；音画轨时长差约0.006秒，详见[真实联调记录](docs/live_acceptance_20261024.md)。

```powershell
.venv/Scripts/python.exe -m pytest -q --basetemp=tmp/pytest-local
node --check web/app.js
node --check web/motion.js
node --test tests/frontend_checks.mjs tests/motion_checks.mjs
```

Node仅用于可选JS语法检查，运行应用不需要Node。自动测试包括参数边界、持久化、旧音频失效、并发版本冲突、重试/缓存/错误脱敏、模拟真实多模态流程与导出路径安全。测试通过范围和浏览器操作结果以测试报告为准。

`tools/package_delivery.py`打包源码、文档和样本；`tools/verify_delivery.py`会把压缩包解压至全新临时目录，验证独立初始化、素材读取和PDF导出。运行记录见测试报告。

重新生成示例导出：

```powershell
$env:PYTHONPATH="src"
.venv/Scripts/python.exe tools/build_outputs.py
```

`src/prototype/demo_pipeline.py`提供最小离线技术原型。`tools/prepare_samples.py`可在有中文音色的Windows重新制作预置音轨；无需重新制作即可播放已附样本。

真实样例的论文四页图可用`tools/plot_live_sample.py`从已有图片重新排版，不调用模型；可选绘图依赖见`requirements-figures.txt`。`tools/verify_live_assets.py`仅读取本地文件，检查图片、音轨、PDF和视频时间戳，使用`source-book.json`与导出`book.json`独立比对。

## 目录与数据

```text
src/xingya/     API、配置、模板、模型适配、编排、存储、配音与导出
src/prototype/ 最小端到端原型
web/           无构建前端与预置插画、样例音轨
tests/         自动化行为测试
docs/          课程文档、架构、验收截图
outputs/       可交付作品样本
tools/         样本生成脚本
data/          运行时数据库、生成媒体及导出缓存（不入Git）
```

本项目只监听本机，适合单人课程演示。JSON中的媒体是路径引用，迁移书架需要同时备份`data/`和`web/assets/`；删除书架记录不会自动清理所有缓存媒体。实际样例的PDF、MP3、MP4可直接打开，随附`media/`保存对应原媒体；源码包不包含私人`.env`和运行数据库。角色一致性由共享描述及可选参考图辅助，不保证完全一致，仍需核对。模型对年龄与安全的遵循不等于自动审核保证，给儿童阅读前应检查内容。

Dockerfile为可选部署材料，尚未实测；Windows语音在容器中不可用，视频导出需安装中文字体或设置`XINGYA_FONT`。不要把本地服务直接暴露到公网。


2026-11-02完成童书编辑部风格的界面优化：首页、创作、书架、阅读与指南同步更新，详见[界面说明与截图](docs/ui_revision_20261102.md)。


同日新增首页封面、滚动卡片、主题预览和绘本翻页动效，18项前端状态与12项动效逻辑检查通过；实际动画画面验收受浏览器URL识别限制未完成。参考来源、实现与验证边界见[动效更新说明](docs/motion_revision_20261102.md)。


2026-11-03将电脑版导航移至顶部，手机保留底部导航；说明和检查范围见[顶部导航更新](docs/top_navigation_20261103.md)。
