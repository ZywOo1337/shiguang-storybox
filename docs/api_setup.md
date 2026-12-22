# 百炼与OpenAI兼容API接入

本页描述API配置框架。默认配置没有密钥，可运行本地演示；2026-10-24已用真实百炼接口完成一份4页森林绘本及四类导出，详见[单样本验收记录](live_acceptance_20261024.md)。一份样本不能证明跨主题稳定性、完整适龄质量或费用水平，正式人工评审与账单仍待完成。历史演示结果保留原口径，Word与PPT另存API实测版。

## 1. 初始化与离线检查

先按README安装运行环境，再在项目根目录执行：

```powershell
.venv/Scripts/python.exe tools/configure_bailian.py init
.venv/Scripts/python.exe tools/configure_bailian.py check
```

工具只依赖Python标准库，也可用已安装的Python直接运行。

- `init`仅在`.env`不存在时复制`.env.bailian.example`；采用独占创建，已有文件和内容绝不覆盖。已有旧配置需按下表手工添加字段。
- `check`只检查配置字段，输出供应商、模型、能力及缺少项；不会显示密钥、密钥前缀或配置地址，不发送网络请求，不创建绘本。
- `check --json`输出同样不含密钥的结构化结果。`configured`是该能力的静态字段条件满足；仅在全局配置无错误时，`active`才表示当前模式将使用该能力。二者均不表示鉴权、余额或实际生成已通过。
- 无Key且其他参数合法时`auto`保持demo，检查可正常退出；错误或强制live但没有文本能力时返回非零状态。错误只列变量名，不回显错误值。超时、缓存、语速、参考开关与尺寸也会预检。
- `auto`按文本Key是否非空选择模式。`your-api-key`等占位文字虽非空，却不是有效配置：助手会报错、关闭全部`active`标记，不会以“demo可用”掩盖启动后可能进入模型路径的问题。离线检查无法判断任意非占位字符串是否是真实Key。
- 开发测试可用`--project-dir`指定临时项目。工具导入时不读取配置，测试均使用临时文件和合成环境，不需要读取真实`.env`。

## 2. 百炼配置

模板预设如下模型和参数，**密钥与workspace留空**。请在自己的机器填写真实值，然后重启服务。

| 变量 | 默认值或用途 |
| --- | --- |
| `XINGYA_MODE` | `auto`按非空文本Key选择模型路径，启动仍须通过配置校验；`demo`强制本地演示；`live`强制模型路径。 |
| `TEXT_PROVIDER` / `IMAGE_PROVIDER` / `TTS_PROVIDER` | 百炼模板均为`bailian`；旧配置未写或显式为空时使用`openai`。 |
| `DASHSCOPE_API_KEY` | 百炼共享密钥，模板为空，需自己填写。不要将占位文字当作真实密钥。 |
| `BAILIAN_WORKSPACE_ID` | 百炼业务空间ID，模板为空；用于推导业务空间专属域名。 |
| `BAILIAN_REGION` | 未写或为空时为`cn-beijing`；框架也支持`ap-southeast-1`。Key、workspace、模型能力须与所选地域一致。 |
| `TEXT_MODEL` | `qwen3.7-plus`，生成结构化故事。 |
| `IMAGE_MODEL` | `wan2.7-image-pro`，万相图像生成与编辑适配。 |
| `TTS_MODEL` | `qwen-audio-3.1-tts-plus`。 |
| `TTS_VOICE` | `longanlingxin_v3.1`；音色必须属于所选语音模型支持的列表。 |
| `IMAGE_SIZE` | 默认`1K`；百炼只允许`1K`、`2K`、`4K`，开启角色参考时最高`2K`；切换供应商后需同步改格式。 |
| `IMAGE_CHARACTER_REFERENCE` | 默认`1`；允许`true/false`、`1/0`、`yes/no`、`on/off`。先生成角色参考图再用于逐页插画，不能保证角色完全一致。主字段优先于旧别名`CHARACTER_REFERENCE_ENABLED`。 |
| `TTS_RATE` | 默认`0.92`，有限数值，范围0.5至2.0，包含边界。 |
| `TTS_INSTRUCTION` | 温柔、清晰、自然的中文儿童旁白，适当停顿，避免夸张或惊吓。 |
| `API_TIMEOUT_SECONDS` | 默认90秒，有限数值，范围1至600秒，包含边界。 |
| `API_CACHE_TTL_SECONDS` | 默认86400秒，有限数值，范围0至604800秒，包含边界；0关闭。 |
| `XINGYA_LOCAL_TTS` | 默认1，本地演示可选Windows语音；它不是云端百炼配音。 |

填写Key和workspace只代表已提供连接条件，是否拥有目标模型权限及该地域是否支持模型，以本人控制台和实际请求为准。

## 3. 密钥继承与停用

百炼模态的规则：

1. 未声明某个`*_API_KEY`变量时，继承`DASHSCOPE_API_KEY`。
2. 显式声明且有值时，使用该模态独立密钥。
3. 显式声明为空时，停用对应模态，不继承共享密钥。

因此不要将模板里注释的`TEXT_API_KEY=`、`IMAGE_API_KEY=`、`TTS_API_KEY=`全部取消注释。如果只想先验证文本，可保留文本继承，并显式停用图像/语音。所有服务配置都在后端，系统环境变量优先于`.env`；旧系统环境中的空值也可能覆盖文件设置。

`openai`模态仅继承`OPENAI_API_KEY`，不会悄悄使用`DASHSCOPE_API_KEY`；`bailian`同样不会继承OpenAI密钥。不同模态可以混用供应商，但各自需要匹配的模型、参数与地址。

## 4. 端点推导与覆盖

当相应独立BASE没有填入非空地址时，百炼按以下规则推导：

| 能力 | 自动BASE | 适配器追加路径 |
| --- | --- | --- |
| 文本 | `https://{workspace}.{region}.maas.aliyuncs.com/compatible-mode/v1` | `/chat/completions` |
| 图像 | `https://{workspace}.{region}.maas.aliyuncs.com/api/v1` | `/services/aigc/multimodal-generation/generation` |
| 语音 | 同上 | `/services/audio/tts/SpeechSynthesizer` |

可用`TEXT_BASE_URL`、`IMAGE_BASE_URL`、`TTS_BASE_URL`独立覆盖。只填表中的BASE部分，不重复写追加路径；非空有效的独立BASE可代替workspace推导，空BASE视为未指定。百炼不使用`OPENAI_BASE_URL`作隐含覆盖。

框架采用百炼文本兼容接口、万相原生多模态图像接口和Qwen-Audio原生TTS接口；不能把三种服务统一当作`/images/generations`或`/audio/speech`调用。文本JSON仍经Pydantic及业务页数校验。

## 5. 保留旧OpenAI兼容路径

已有旧`.env`不必覆盖。未声明provider时仍使用openai；若从百炼模板切换，则将对应provider改为`openai`，填写`OPENAI_API_KEY`和`OPENAI_BASE_URL`，并修改相应模型、音色与参数。例如OpenAI兼容图像通常使用`1024x1024`尺寸字符串，而非百炼的`1K`；语音模型也不能沿用不匹配的百炼音色。

旧路径为文本`/chat/completions`、图像`/images/generations`、语音`/audio/speech`。`*_BASE_URL`仍可分模态覆盖。不同兼容服务的参数和返回体可能存在差别，应按小样本验证，不能仅凭“兼容”判断三能力全部可用。

## 6. 本人实际验收步骤

以下用于复现与继续验收，不会由配置助手自动开始。已有一份AI协助执行的真实小样记录，其他输入及本人独立操作仍需据实验证。

1. 在控制台确认对应地域、业务空间、模型权限与可承受预算；填写真实Key和workspace。
2. 运行离线`check`处理缺少项，然后重启服务。确认首页/health能力状态与预期相符，不在截图中展示密钥。
3. 选择4页、一个主题和固定角色设定，手工触发一次模型生成；这一步可能产生费用。
4. 检查实际来源、角色参考图和逐页插画是否有效，确认文字页数、故事连贯、图文匹配；真实媒体失败应看见逐页原因，不当作全成功。
5. 逐页试听：文字是否对应，语速和发音是否合适；只重生成一页验证局部更新，检查其他页保留、修订号变化及来源标记。
6. 导出PDF、JSON和带完整音轨的MP3/MP4，实际打开；记录模型、日期、Prompt版本、耗时、成功/失败结果及实际账单。

“离线配置已填”不等于“在线验收通过”；角色参考也不保证跨页身份稳定。原有模板素材和Windows音轨不能作为本次在线结果的替代证据。

如果已充值但仍出现免费额度不足或“免费额度用完即停”错误，先检查账号是否完成实名认证，再在北京地域的免费额度页面检查对应模型的用完即停状态。余额充值不会解除该限制；未实名认证时该限制由平台强制启用，无法关闭。已实名用户自行决定是否关闭并转为按量付费，变更可能存在同步延迟。参考[百炼官方免费额度说明](https://help.aliyun.com/zh/model-studio/new-free-quota)。服务端不会自动修改账号的费用保护设置。

作品元数据与`data/media`应一同备份。已有作品的角色参考图遗失或损坏时，单页重绘会明确失败并保留旧作品；请恢复原图或新建作品。系统不会悄悄替换全书参考图，以免其他页面已使用的角色设计与新参考发生漂移。

## 7. 请求与费用口径

全部在线能力启用、无缓存、不计重试、文本成功且所有页均处理时：

- 基础流水线（未启用参考模式，包括旧书原创建流程）：`Q = 1+2N`，4页9次，6页13次主POST。
- 启用角色参考：额外生成一张角色参考图，`Q = 1+1+2N`，4页10次，6页14次主POST。
- 局部重绘/配音按指定页和模态另计，不重新执行整本流程；缓存和失败会影响实际调用。

这些计数不包含重试、图像/音频下载GET和额外局部操作，也不是费用实测。人民币费用需按提供商实际计价及账单核对；现有历史报告的`1+2N`属于当时未启用参考图的流程，本轮不回写历史实验。

## 8. 官方参考

以下是接口格式和参数查阅入口，不表示当前账号已经通过在线调用：

- [万相2.7图像生成与编辑API](https://help.aliyun.com/zh/model-studio/wan-image-generation-and-editing-api-reference)
- [Qwen-Audio-TTS HTTP接口](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-http-api)
- [Qwen-Audio-TTS音色列表](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-voice-list)
- [千问结构化输出](https://help.aliyun.com/zh/model-studio/qwen-structured-output)
