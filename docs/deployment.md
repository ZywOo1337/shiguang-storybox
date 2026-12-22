# 部署指南

适用场景：Windows本地、单用户课程演示。代码基线Python 3.12，依赖锁定版本见`requirements.txt`。本指南不代表已在所有系统复现，实测结果见测试报告。

## 1. 快速启动

在项目目录双击`启动拾光故事匣.cmd`，或打开PowerShell运行：

```powershell
Set-Location -LiteralPath 'E:\26流星保AIGC创新实践\xingya-storybook'
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

脚本创建`.venv`，在依赖不足时安装`requirements.txt`，初始化示例书架，启动本地服务。首次安装需要网络。浏览器打开 <http://127.0.0.1:8765>，保持启动窗口打开。

已有虚拟环境时也可手动运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = Join-Path $PWD 'src'
.\.venv\Scripts\python.exe -m xingya.bootstrap
.\.venv\Scripts\python.exe -m uvicorn xingya.app:app --app-dir src --host 127.0.0.1 --port 8765
```

若移动项目，先在新位置打开终端；不要照抄其他计算机的绝对路径。

## 2. 无密钥与真实模型

无密钥时以演示模式运行：规则模板根据输入组装故事，插图复用预置AI素材。在Windows中默认使用System.Speech本地中文音色生成每页MP3，支持新书配音和局部重新配音；若本地能力不可用或关闭，则使用浏览器设备朗读。演示功能可检查界面与流程，不能作为真实云端模型效果证据。示例书还包含预先准备的本地音轨，需按页面来源标签区分。

复制项目`.env.example`为`.env`后编辑，或新建`.env`。以下仅示意，替换为自己实际可用的服务与模型：

```dotenv
XINGYA_MODE=auto
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=替换为自己的密钥
TEXT_MODEL=替换为支持结构化文本的模型
IMAGE_MODEL=替换为支持图像生成的模型
TTS_MODEL=替换为支持语音合成的模型
TTS_VOICE=coral
```

默认模型名是代码配置占位基线，是否可用、价格与权限由提供商决定，不代表已验证。`auto`检测到文本密钥后进入真实模式；`demo`强制演示；`live`强制真实模式。文本、图像、语音是独立能力，真实模式下缺少某一能力密钥不代表该能力可用。

| 变量 | 作用 |
| --- | --- |
| `TEXT_API_KEY` / `IMAGE_API_KEY` / `TTS_API_KEY` | 分能力密钥；未设置时继承`OPENAI_API_KEY`。要禁用继承可显式设为空。 |
| `TEXT_BASE_URL` / `IMAGE_BASE_URL` / `TTS_BASE_URL` | 分能力API根地址；未设置时继承`OPENAI_BASE_URL`。通常包含`/v1`，不要重复写具体接口路径。 |
| `TEXT_MODEL` / `IMAGE_MODEL` / `TTS_MODEL` | 各能力实际模型标识。 |
| `TTS_VOICE` | 提供商支持的音色标识。 |
| `API_TIMEOUT_SECONDS` | 上游请求超时，默认90秒。 |
| `XINGYA_DATA_DIR` | 数据目录，默认项目`data/`，建议绝对路径。 |
| `XINGYA_FONT` | 视频字幕中文字体文件路径，例如`C:/Windows/Fonts/simhei.ttf`。 |
| `XINGYA_LOCAL_TTS` | 演示模式Windows本地配音开关，默认`1`开启；`0`关闭并使用设备朗读。读取`.env`，系统变量优先。 |

`.env`和系统环境变量同时存在时，以系统环境变量为准。修改配置后重启服务。密钥保留在服务端，`.env`不提交Git，不将密钥写入截图或报告。若误提交，应撤销密钥再清理历史。

`API_CACHE_TTL_SECONDS`默认86400（24小时），0关闭缓存，最大604800（7天）。缓存按提供商、凭证作用域和完整请求隔离，只存校验成功结果。`API_TIMEOUT_SECONDS`允许1—600秒。`local_audio_available`只表示平台支持且启用开关，中文音色是否实际可用以生成结果为准。

## 3. 依赖与存储

- Python依赖包括FastAPI、Uvicorn、httpx、Pydantic 2、ReportLab、Pillow、imageio-ffmpeg、pytest；精确版本以依赖文件为准。
- SQLite保存绘本与任务相关元数据，`data/`保存运行数据、媒体和导出文件；`outputs/`用于课程产物样本，二者用途不同。
- 视频导出调用`imageio-ffmpeg`提供的FFmpeg；中文视频字幕需系统字体或`XINGYA_FONT`。
- JSON保存结构化内容，媒体字段为URL路径，并不是包含所有图片的独立离线包。迁移时一并备份媒体。
- 音频和视频导出需要每页实际音频文件。Windows本地配音或真实云端TTS均可提供音轨；浏览器设备朗读不能直接导出为文件。

关闭服务后备份整个`data/`目录及自建配置；恢复时使用相容代码版本。不要在运行中只复制一个正在写入的数据库文件来充当可靠备份。

## 4. 部署验证

1. 访问首页、创建页与书架，确认页面可见。
2. 无密钥创建一书，等待完成后翻页，再刷新打开。
3. 修改一页，保存并再次打开，检查持久化。
4. 导出JSON与PDF并打开；对带完整配音的示例检查音视频。
5. 若配真实API，另建一本小页数绘本，记录真实调用结果及费用；不要把演示结果代入。
6. 保存截图至`docs/deployment_screenshots/`，记录环境到测试报告。

可复用自动测试命令（以最终测试集为准）：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 5. 常见问题

| 现象 | 处理 |
| --- | --- |
| `python`不存在/版本太旧 | 安装Python 3.12或以上，并确保终端可执行`python --version`。 |
| 安装失败 | 检查网络和Python版本，重新运行依赖安装；保留具体错误定位。 |
| 8765端口占用 | 关闭以前的本项目窗口，或手动启动时换端口，同时更改浏览器地址。 |
| 配了密钥仍为演示 | 检查`XINGYA_MODE`、文本密钥是否为空、系统环境覆盖与是否重启。 |
| 401/403 | 核对密钥、服务地址、模型权限，不在报告中粘贴完整密钥。 |
| 429/超时 | 检查账户额度/限流和网络，等待后按页重试，避免反复创建整本。 |
| 设备朗读无声 | 检查浏览器语音支持、系统中文音色、音量与用户手势限制；可换浏览器或配置真实TTS。 |
| 音视频不能导出 | 先生成全部页音频；检查中文字体及FFmpeg运行条件。 |
| 改了文字仍看到旧媒体 | 按界面提示重新生成该页对应图像/配音，再导出最新版本。 |

本次在Windows/Python 3.12.7中已完成新建4页绘本、翻页、编辑保存、本地重配音与播放验收，40项自动测试通过；已生成`outputs/forest-story.{json,pdf,mp3,mp4}`。完整记录见`test_report.md`。新机器部署和真实云端模型仍需另行验证。

本地服务默认仅监听`127.0.0.1`。如需给多人远程使用，应另行补身份鉴权、访问限制、任务队列与存储策略；当前部署流程的验收范围为本机课程演示。
