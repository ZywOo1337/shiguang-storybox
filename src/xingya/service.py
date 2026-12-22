from concurrent.futures import ThreadPoolExecutor
import copy
import threading
import time
from uuid import uuid4

from .config import Settings
from .demo import THEMES, demo_story
from .models import BookSettings
from .providers import GenerationError, Provider, PROMPT_VERSIONS
from .store import Store, now


def local_narration(text, data_dir):
    try:
        from .narration import local_audio
    except ImportError:
        return None
    return local_audio(text, data_dir)


def refresh_provenance(book):
    """Describe the content actually stored, independently of the app's current mode.

    The binary ``mode`` remains API-compatible; per-page sources describe mixtures.
    Legacy books acquire explicit source fields the next time they are edited.
    """
    legacy_mode = book.get("mode", "demo")
    for page in book["pages"]:
        page.setdefault("text_source", "live" if legacy_mode == "live" else "demo")
        page.setdefault("image_source", "live" if legacy_mode == "live" and page.get("image_url", "").startswith("/media/") else "reference")
        if not page.get("audio_url"):
            page["audio_source"] = "browser"
        else:
            page.setdefault("audio_source", "live" if legacy_mode == "live" and page["audio_url"].startswith("/media/") else "local-windows")
    summary = {kind: sorted({p[kind + "_source"] for p in book["pages"]}) for kind in ("text", "image", "audio")}
    book["source_summary"] = summary
    book["mode"] = "live" if any("live" in values for values in summary.values()) else "demo"
    warnings = []
    if "demo" in summary["text"]:
        if book["mode"] == "demo":
            warnings.append("演示模式：故事含本地模板内容；参考插画为预置素材，未调用实时生成接口。")
        else:
            warnings.append("本书含本地模板与真实接口生成的混合内容，请按每页来源核对。")
    if "reference" in summary["image"]:
        warnings.append("部分或全部配图为预置主题参考插画，并非按当前正文实时生成。")
    if "browser" in summary["audio"]:
        warnings.append("部分或全部页面没有音频文件，听故事将使用浏览器设备朗读。")
    if "local-windows" in summary["audio"]:
        warnings.append("标为本地语音的音频使用 Windows 离线合成，未调用云端配音模型。")
    if any(p.get("image_needs_review") for p in book["pages"]):
        warnings.append("文字已修改但原配图保留，请核对图文是否一致，必要时重新生成插图。")
    if any(p.get("character_reference_used") for p in book["pages"]):
        warnings.append("角色参考图已用于配图生成，跨页外观仍需人工核对。")
    if any("live" in values for values in summary.values()):
        warnings.append("真实模型内容只做结构校验与创作提示约束，尚未经完整内容审核或适龄质量评测；请由家长阅读确认。")
    warnings.extend(issue["message"] for issue in book.get("generation_issues", []))
    book["warnings"] = list(dict.fromkeys(warnings))
    return book


def readable_failure(error):
    return str(error) if isinstance(error, GenerationError) else "处理服务暂不可用，请检查配置或稍后重试（内部错误详情已隐藏）"


def make_demo_book(settings: BookSettings, book_id=None):
    """Public helper for bootstrap and reproducible examples; no external requests."""
    stamp = now()
    return refresh_provenance({"id": book_id or uuid4().hex, **demo_story(settings), "created_at": stamp, "updated_at": stamp,
            "mode": "demo", "status": "ready", "settings": settings.model_dump(), "moral": settings.moral,
            "metrics": {"duration_seconds": 0.0, "api_calls": 0, "cache_hits": 0}, "revision": 1,
            "generation_issues": [], "prompt_versions": {"demo": PROMPT_VERSIONS["demo"]}})


class Service:
    def __init__(self, config: Settings):
        self.config = config
        self.store = Store(config.data_dir)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="xingya")
        self.jobs_lock = threading.Lock()
        self.active_jobs = 0
        self.closed = False

    def close(self):
        with self.jobs_lock:
            self.closed = True
        self.pool.shutdown(wait=True, cancel_futures=False)

    def _new_job(self, operation, *args):
        with self.jobs_lock:
            if self.closed:
                raise GenerationError("应用正在关闭，暂时不能接受新任务")
            if self.active_jobs >= 8:
                raise GenerationError("当前有较多任务正在处理，请稍后再试")
            self.active_jobs += 1
        identity = uuid4().hex
        existing_book_id = args[0].get("id") if args and isinstance(args[0], dict) else None
        job = {"id": identity, "status": "queued", "progress": 0, "message": "已加入创作队列", "book_id": existing_book_id, "error": None}
        try:
            self.store.put("jobs", identity, job)
            self.pool.submit(self._run, identity, operation, args)
        except Exception:
            with self.jobs_lock:
                self.active_jobs -= 1
            job.update(status="failed", message="任务未能加入队列，请稍后重试", error="任务未能加入队列，请稍后重试")
            self.store.put("jobs", identity, job)
            raise GenerationError(job["error"]) from None
        return identity

    def _progress(self, identity, progress, message):
        job = self.store.get("jobs", identity)
        job.update(status="running", progress=progress, message=message)
        self.store.put("jobs", identity, job)

    def _run(self, identity, operation, args):
        try:
            self._progress(identity, 5, "正在准备故事与角色")
            book = operation(identity, *args)
            job = self.store.get("jobs", identity)
            issue_count=len(book.get('generation_issues',[]))
            message=(f'故事已保存，有 {issue_count} 项媒体生成问题，请阅读作品中的说明并按页重试' if issue_count else '创作完成，可以开始阅读')
            job.update(status="completed", progress=100, message=message, book_id=book["id"],warning_count=issue_count)
            self.store.put("jobs", identity, job)
        except Exception as error:
            message = readable_failure(error)
            job = self.store.get("jobs", identity)
            job.update(status="failed", message=message, error=message)
            if args and isinstance(args[0], dict) and args[0].get("id"):
                book_id = args[0]["id"]
                with self.store.lock:
                    if self.store.get("books", book_id):
                        self.store.log(book_id, "failed", message)
            # Publish the terminal status after its log is committed, so a
            # completed poll can immediately fetch the matching failure record.
            self.store.put("jobs", identity, job)
        finally:
            with self.jobs_lock:
                self.active_jobs -= 1

    def create(self, settings):
        return self._new_job(self._create, settings)

    def _character_reference(self, provider, book):
        """Keep one reference per book; the caller commits it with the pages.

        Regeneration runs on a snapshot, so a newly generated reference follows
        the same revision check as the page it accompanies.
        """
        if not (self.config.image_key and self.config.character_reference_enabled
                and provider.supports_image_references):
            return None
        existing = book.get("character_reference", {})
        if existing.get("status") == "ready" and existing.get("image_url"):
            return existing["image_url"]
        image_url = provider.character_reference(book["characters"], book["settings"]["style"])
        book["character_reference"] = {"status": "ready", "image_url": image_url,
                                       "source": "live", "model": self.config.image_model}
        book.setdefault("prompt_versions", {})["character_reference"] = PROMPT_VERSIONS["character_reference"]
        return image_url

    def _create(self, job_id, settings):
        start = time.monotonic()
        identity = uuid4().hex
        if self.config.mode == "demo":
            self._progress(job_id, 25, "演示模式：根据本地模板编排故事")
            book = make_demo_book(settings, identity)
            self.store.log(identity, "demo", "根据本地故事模板替换姓名、兴趣和寓意；API 调用 0 次。")
            self._progress(job_id, 70, "正在关联主题参考插画")
            self.store.log(identity, "image", "已关联主题参考插画，每页共用同一张主题图；未实时生成分镜插图。")
            local_count = 0
            for index, page in enumerate(book["pages"], 1):
                self._progress(job_id, 72 + int(22 * index / settings.page_count), f"正在准备第 {index}/{settings.page_count} 页本地配音")
                page["audio_url"] = local_narration(page["text"], self.config.data_dir)
                if page["audio_url"]:
                    local_count += 1
                    page["audio_source"] = "local-windows"
            self.store.log(identity, "audio", f"{local_count}/{settings.page_count} 页已使用 Windows 本地语音合成；无音频页使用浏览器设备朗读。未调用云端语音接口。")
        else:
            provider = Provider(self.config, self.store)
            self._progress(job_id, 12, "正在调用文本模型创作故事")
            story = provider.story(settings)
            book = {"id": identity, **story, "created_at": now(), "updated_at": now(), "mode": "live", "status": "ready",
                    "settings": settings.model_dump(), "moral": settings.moral, "revision": 1, "generation_issues": [],
                    "prompt_versions": {"story": PROMPT_VERSIONS["story"]}}
            self.store.log(identity, "text", f"文本生成完成，已通过结构与 {settings.page_count} 页页数校验。")
            reference_image = None
            if self.config.image_key and self.config.character_reference_enabled and provider.supports_image_references:
                self._progress(job_id, 18, "正在绘制全书角色参考图")
                try:
                    reference_image = self._character_reference(provider, book)
                    self.store.log(identity, "character-reference", "已生成全书共用角色参考图，后续逐页配图将使用此图辅助保持外观。")
                except Exception as error:
                    message = f"角色参考图生成失败，逐页配图将仅使用角色文字描述：{readable_failure(error)}"
                    book["character_reference"] = {"status": "unavailable"}
                    book["generation_issues"].append({"page_id": 0, "kind": "character-reference", "message": message})
                    self.store.log(identity, "character-reference-failed", message)
            for index, page in enumerate(book["pages"], 1):
                page["id"] = index
                page["text_source"] = "live"
                self._progress(job_id, 20 + int(65 * (index - 1) / settings.page_count), f"正在制作第 {index}/{settings.page_count} 页配图与配音")
                page["image_url"] = f"/static/assets/{THEMES[settings.theme]['asset']}.png"
                page["image_source"] = "reference"
                page["audio_url"] = None
                page["audio_source"] = "browser"
                if self.config.image_key:
                    book["prompt_versions"]["image"] = PROMPT_VERSIONS["image"]
                    try:
                        reference_args = {"reference_image": reference_image} if reference_image else {}
                        page["image_url"] = provider.image(page["visual_prompt"], book["characters"], settings.style, **reference_args)
                        page["image_source"] = "live"
                        page["character_reference_used"] = bool(reference_image)
                    except Exception as error:
                        message = f"第 {index} 页配图失败，已保留故事并使用参考插画：{readable_failure(error)}"
                        book["generation_issues"].append({"page_id": index, "kind": "image", "message": message})
                        self.store.log(identity, "image-failed", message)
                if self.config.tts_key:
                    book["prompt_versions"]["audio"] = PROMPT_VERSIONS["audio"]
                    try:
                        page["audio_url"] = provider.audio(page["text"])
                        page["audio_source"] = "live"
                    except Exception as error:
                        message = f"第 {index} 页配音失败，已保留故事并使用设备朗读：{readable_failure(error)}"
                        book["generation_issues"].append({"page_id": index, "kind": "audio", "message": message})
                        self.store.log(identity, "audio-failed", message)
                self.store.log(identity, "page", f"第 {index} 页完成；配图：{'模型生成' if page['image_source'] == 'live' else '主题参考插画'}；配音：{'TTS生成' if page['audio_source'] == 'live' else '浏览器设备朗读'}。")
            book["metrics"] = {"duration_seconds": 0, "api_calls": provider.api_calls, "cache_hits": provider.cache_hits}
        book["metrics"]["duration_seconds"] = round(time.monotonic() - start, 3)
        refresh_provenance(book)
        self.store.put("books", identity, book)
        self.store.log(identity, "complete", "绘本已保存到本地数据库。")
        return book

    def regenerate(self, book, page_id, request):
        return self._new_job(self._regenerate, copy.deepcopy(book), page_id, request)

    def _regenerate(self, job_id, book, page_id, request):
        start = time.monotonic()
        page = next(page for page in book["pages"] if page["id"] == page_id)
        # Normalize legacy sources before changing one component.
        refresh_provenance(book)
        provider = Provider(self.config, self.store)
        self._progress(job_id, 30, "正在处理指定页面")
        if self.config.mode == "demo" and request.kind == "audio":
            page["audio_url"] = local_narration(page["text"], self.config.data_dir)
            if not page["audio_url"]:
                raise GenerationError("本机离线语音暂不可用，请使用浏览器设备朗读，或配置 TTS 接口后重启。")
            page["audio_source"] = "local-windows"
            note = "指定页已使用 Windows 本地语音重新合成，未调用云端接口。"
            if request.instruction:
                note += "本地语音使用系统固定音色，未应用自由文本配音建议。"
        elif self.config.mode == "demo":
            if request.kind != "text":
                raise GenerationError("演示模式仅支持模板文字改写；专属配图与云端配音需要在 .env 配置接口后重启。可先使用设备朗读。")
            # Explicit preset edits rather than pretending to understand arbitrary prompts.
            sentences = [part for part in page["text"].split("。") if part]
            if any(word in request.instruction for word in ("简短", "精简", "缩短", "少一点")):
                page["text"] = "。".join(sentences[:2]) + "。"
            elif "对话" in request.instruction:
                page["text"] = "。".join(sentences[:3]) + f"。{book['settings']['name']}轻声说：“我们一起试一试吧。”伙伴点点头：“好呀，我来帮你！”"
            else:
                page["text"] = "。".join(sentences[:3]) + f"。{book['settings']['name']}停下来，认真听了听伙伴的想法，心里慢慢有了主意。"
            page["audio_url"] = None
            page["audio_source"] = "browser"
            page["text_source"] = "demo"
            page["visual_prompt"] = "Child-safe picture book scene. Illustrate this current page: " + page["text"] + ". No text or watermark."
            page["image_needs_review"] = True
            note = "演示模式：按本地预设规则改写文字（简短 / 对话 / 默认细节）；未调用文本模型，旧配音已清除。"
        elif request.kind == "text":
            page.update(provider.rewrite(book, page, request.instruction))
            page["audio_url"] = None
            page["audio_source"] = "browser"
            page["text_source"] = "live"
            page["image_needs_review"] = True
            note = "指定页文字已重新生成并通过结构校验；旧音频已清除，配图保留供人工核对。"
        elif request.kind == "image":
            reference_image = self._character_reference(provider, book)
            reference_args = {"reference_image": reference_image} if reference_image else {}
            page["image_url"] = provider.image(page["visual_prompt"], book["characters"], book["settings"]["style"], request.instruction, **reference_args)
            page["image_source"] = "live"
            page["character_reference_used"] = bool(reference_image)
            page["image_needs_review"] = False
            if request.instruction:
                page["visual_prompt"] += " Additional direction: " + request.instruction
            note = ("指定页插图已使用全书角色参考图重新生成；其他页面保留。" if reference_image
                    else "指定页插图已重新生成；其他页面保留。")
        else:
            page["audio_url"] = provider.audio(page["text"], request.instruction)
            page["audio_source"] = "live"
            note = "指定页语音已重新生成；其他页面保留。"
            if request.instruction and not provider.supports_tts_instructions:
                note += "当前语音模型不支持自由文本配音建议，已按固定音色朗读。"
        with self.store.lock:
            current = self.store.get("books", book["id"])
            if not current:
                raise GenerationError("作品已被删除，本次结果没有保存")
            if current["revision"] != book["revision"]:
                raise GenerationError("作品在任务执行期间被修改，请刷新后重试，避免覆盖新内容")
            current["pages"] = book["pages"]
            if request.kind == "image" and book.get("character_reference", {}).get("status") == "ready":
                current["character_reference"] = book["character_reference"]
                if "character_reference" in book.get("prompt_versions", {}):
                    current.setdefault("prompt_versions", {})["character_reference"] = book["prompt_versions"]["character_reference"]
            current["revision"] += 1
            current["updated_at"] = now()
            current["metrics"]["api_calls"] += provider.api_calls
            current["metrics"]["cache_hits"] += provider.cache_hits
            current["metrics"]["duration_seconds"] += round(time.monotonic() - start, 3)
            current["generation_issues"] = [issue for issue in current.get("generation_issues", [])
                                            if (issue["page_id"], issue["kind"]) != (page_id, request.kind)
                                            and not (request.kind == "image" and page.get("character_reference_used")
                                                     and issue["kind"] == "character-reference")]
            if self.config.mode == "live":
                stage = {"text": "rewrite", "image": "image", "audio": "audio"}[request.kind]
                current.setdefault("prompt_versions", {})[stage] = PROMPT_VERSIONS[stage]
            elif request.kind == "text":
                current.setdefault("prompt_versions", {})["demo"] = PROMPT_VERSIONS["demo"]
            refresh_provenance(current)
            self.store.put("books", book["id"], current)
            self.store.log(book["id"], "regenerate", note)
        return current
