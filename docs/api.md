# 拾光故事匣API

基准地址：`http://127.0.0.1:8765`。本文件对应`src/xingya/app.py`及模型定义。交互式文档：`/docs`，OpenAPI：`/openapi.json`。写操作仅面向本地同源页面；不提供多用户账号体系。

## 通用规则

请求和响应使用JSON（下载接口除外）。ID为服务器生成字符串，`page_id`从1开始；不存在的资源返回404。异步创建与重生成返回202及`job_id`，需轮询任务接口，不表示作品已经完成。

错误主要形式：`{"detail":"可读错误"}`；Pydantic参数校验错误的`detail`为数组。422表示字段/枚举不合法；409表示生成条件不足、配置问题或导出失败；403表示非同源写操作；413表示请求超过32KB限制。任务内错误体现在任务对象的`failed`和`error`，不能只判断轮询HTTP 200。

1.2.1补充：上游服务的错误与本应用HTTP状态不同。模型API返回403时，按安全的错误码区分额度不足、免费额度用完即停、欠费、模型权限及业务空间权限；不回显原始响应。明确的不可恢复额度错误停止当前请求重试，普通临时限流仍使用有限重试。充值不代表免费额度用完即停已关闭，系统不修改账户费用设置。

## 健康与能力

`GET /api/health`

```json
{
  "status": "ok",
  "version": "以实际返回为准",
  "mode": "demo",
  "capabilities": {"text": false, "image": false, "audio": false},
  "themes": ["森林冒险", "星际旅行", "海洋探索"],
  "message": "演示模式：本地模板故事、参考插画，未调用实时生成接口",
  "storage": "local-sqlite"
}
```

能力字段表示当前配置条件，不代表外部服务已成功连通或余额充足。

1.2.0新增`integration`配置摘要：`mode`表示当前模式；`text`、`image`、`audio`各含`provider`、`model`、`configured`、`active`、`missing`。`configured`表示所需本地配置齐备；`active`还要求当前为live模式。`missing`仅列缺失的变量名称。响应不返回密钥、上游地址或工作空间标识，也不主动发送联网探测请求。接入步骤见[API配置指南](api_setup.md)。

## 创建与任务

`POST /api/books`

```json
{
  "name": "小芽",
  "age": 6,
  "interest": "观察小动物",
  "theme": "森林冒险",
  "moral": "学会合作与分享",
  "style": "温柔水彩",
  "page_count": 4
}
```

| 字段 | 约束 |
| --- | --- |
| `name` | 1—20字符，默认小芽 |
| `age` | 3—12岁，默认6 |
| `interest` | 1—100字符 |
| `theme` | 森林冒险、星际旅行、海洋探索；兼容forest、space、ocean别名 |
| `moral` | 1—120字符 |
| `style` | 1—50字符 |
| `page_count` | 仅4或6，默认6 |

不接受额外字段，首尾空白会清理。成功响应：`{"job_id":"服务器生成的任务ID"}`。

`GET /api/jobs/{job_id}`

```json
{
  "id": "任务ID",
  "status": "completed",
  "progress": 100,
  "message": "创作完成，可以开始阅读",
  "book_id": "绘本ID",
  "error": null
}
```

状态：`queued`、`running`、`completed`、`failed`。未完成时`book_id`可能为null。界面可约每1秒轮询，结束后停止。后台为2工作线程，当前任务数量达上限时拒绝新增；重启时未完成任务被标为失败，需重新发起。

## 书架与详情

- `GET /api/books` → `{"books":[完整绘本对象],"total":数量}`，按更新时间倒序。
- `GET /api/books/{book_id}` → 完整绘本对象。
- `DELETE /api/books/{book_id}` → `{"ok":true}`，不存在返回404。

绘本主要字段（以下是结构说明，示例并非真实API执行结果）：

```json
{
  "id": "绘本ID",
  "title": "故事标题",
  "subtitle": "故事副标题",
  "characters": [{"name": "小芽", "appearance": "统一角色外观描述"}],
  "pages": [
    {
      "id": 1,
      "title": "场景标题",
      "text": "当前页面正文",
      "visual_prompt": "Scene description",
      "image_url": "/static/assets/forest.png",
      "image_source": "reference",
      "audio_url": null
    }
  ],
  "mode": "demo",
  "status": "ready",
  "revision": 1,
  "settings": {"name":"小芽","age":6,"interest":"观察小动物","theme":"森林冒险","moral":"学会合作与分享","style":"温柔水彩","page_count":4},
  "moral": "学会合作与分享",
  "warnings": ["来源和未配置能力说明"],
  "metrics": {"duration_seconds": 0.0, "api_calls": 0, "cache_hits": 0},
  "created_at": "ISO时间",
  "updated_at": "ISO时间"
}
```

`audio_url=null`时可使用设备朗读，不能导出该页音频。Windows演示书默认尝试本地配音，成功后有MP3路径及`audio_source="local-windows"`；`XINGYA_LOCAL_TTS=0`或本地能力不可用时无文件。演示书可重复使用主题图；seed示例有预置逐页插图/本地语音。`api_calls`记录云端请求尝试次数，包含重试；本地语音不计云端调用，指标不是提供商账单。API时间戳为ISO格式，展示可转换为本地时间。

## 编辑与重生成

`PATCH /api/books/{book_id}/pages/{page_id}`

```json
{"title":"新的页面标题","text":"新的页面正文"}
```

标题1—80字符，正文1—2000字符。返回最新完整书。编辑增加`revision`，清空旧音频与来源标记，设置`text_source=manual`、`image_needs_review=true`，并依据当前正文更新`visual_prompt`。原配图保留供人工核对；更新提示词不等于已更新图片。

`POST /api/books/{book_id}/pages/{page_id}/regenerate`

```json
{"kind":"text","instruction":"让这一页更简短，保留角色与关键情节"}
```

`kind`为`text`、`image`或`audio`；`instruction`最多500字符。返回202与`job_id`，然后轮询。演示模式提供预设文字改写规则（简短/对话/默认细节），不声称理解任意指令；`audio`会尝试Windows本地配音，失败时任务给出可读原因；`image`需要真实图像能力配置。真实文本重写会更新正文和画面提示，并清空旧音频；图像保留供检查。

任务保存时检查修订号。若运行期间有其他编辑或作品被删除，任务失败并提示刷新，避免覆盖较新的内容。

## 日志

`GET /api/books/{book_id}/logs`

```json
{"logs":[{"timestamp":"ISO时间","step":"edit","message":"处理说明"}]}
```

日志记录处理步骤和可读状态，不记录密钥或上游敏感错误体。它是产品运行日志，与课程要求的AI开发协作日志不同。

## 导出

`GET /api/books/{book_id}/export?format=pdf`

`format`仅接受`json`、`pdf`、`audio`、`video`，默认json。成功响应为附件；文件名含书ID、revision、导出器版本及内容摘要，后缀分别`.json`、`.pdf`、`.mp3`、`.mp4`。JSON中的媒体是路径引用，不包含全部二进制文件。写完后原子替换缓存，不发布半成品。

音频与视频需要每页实际音频资产，否则409。视频为960×720、15fps，逐页插图、烧录整页文字及配音；无背景音乐，不声明为生成式动画。过长正文不能清晰排版、缺中文字体或媒体处理失败时返回409。导出可能耗时，当前接口同步返回文件。

## 静态资源

- `/static/`：前端资源及预置媒体。
- `/media/`：运行时生成的本地媒体。
- `/`：应用入口。

这不是面向公网的文件管理接口，不允许传入任意本机路径供导出读取。

## 复审新增来源与降级字段

- `page.text_source`：demo/manual/live；`image_source`：reference/live，兼容旧示例preset-ai-illustration；`audio_source`：browser/local-windows/live。
- `source_summary`汇总全书各模态实际来源，`mode`按当前是否含live内容归类；它不是当前服务器配置的同义词。
- `prompt_versions`记录实际参与的Prompt阶段版本，`generation_issues`含失败页ID、模态、可读原因；`warnings`用于前端说明。
- 真实文本成功但某页媒体失败时保留故事，失败页明确采用参考图或设备朗读。任务completed表示已交付可阅读作品，不意味着全部媒体已实时生成；`warning_count`与message同时说明问题。
- `/api/health.capabilities`仅表示云端接口已配置，不是联网验证结果；`local_audio_available`表示本地平台支持且开关启用，实际成功看页面音轨。

## 1.2.0角色参考图与模型适配

文本支持OpenAI兼容协议及百炼工作空间的兼容协议；百炼图像、配音分别使用原生多模态生成与语音合成协议。三项可分别选择提供商和密钥，配置在服务端读取，浏览器不接收或填写密钥。

开启`IMAGE_CHARACTER_REFERENCE=1`且图像提供商、模型支持时，创建作品先生成一次角色参考图，再将同一参考图随逐页画面提示发送。作品新增可选字段：

```json
{
  "character_reference": {
    "status": "ready",
    "image_url": "/media/服务器生成的图片名.png",
    "source": "live",
    "model": "wan2.7-image-pro"
  }
}
```

`page.character_reference_used`表示该页生成是否实际传入参考图。参考图只辅助外观一致性，不代表结果已通过人工质量评估。图像重生成优先复用已保存的全书参考图；旧作品第一次使用该功能时补建参考图，与页面一起经修订号检查后提交。正文或配音重生成不会更换参考图。

首次角色参考图生成失败时，作品保留正文，逐页配图继续使用角色文字描述，`character_reference.status=unavailable`，并记录`page_id=0`、`kind=character-reference`的全书级问题。后续单页配图成功补建参考图后移除此项问题；其余未重绘页面仍保留自身的`character_reference_used=false`。页面配图失败仍按既有规则保留主题参考插画。重生成任务失败或发生版本冲突时，原作品与参考图记录均不被覆盖。

无缓存、无重试且三模态全部启用时，普通模式为`1+2N`次生成请求；开启角色参考后为`1+1+2N`次，即4页10次、6页14次。不含媒体下载GET、局部重生成与重试。`api_calls`统计生成POST尝试次数，`cache_hits`单列命中次数，均不是计费金额。临时媒体地址下载并校验成功后缓存内容字节，缓存命中不依赖原地址仍有效。
