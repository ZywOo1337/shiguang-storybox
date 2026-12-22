from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import urlsplit
import os

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .config import Settings, ROOT, _dotenv
from .models import BookSettings, PageEdit, RegenerateRequest
from .providers import GenerationError
from .service import Service, refresh_provenance
from .store import now


def create_app(config: Settings | None = None):
    settings = config or Settings.from_env()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "media").mkdir(exist_ok=True)
    (settings.root / "web").mkdir(exist_ok=True)

    @asynccontextmanager
    async def lifespan(application):
        application.state.service = Service(settings)
        try:
            yield
        finally:
            application.state.service.close()

    application = FastAPI(title="拾光故事匣 API", version=__version__, lifespan=lifespan)
    application.state.config = settings
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"])

    @application.middleware("http")
    async def local_security(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                try:
                    expected = urlsplit(str(request.base_url))
                    actual = urlsplit(origin)
                except ValueError:
                    return JSONResponse({"detail": "请求来源格式无效"}, status_code=403)
                # Browser writes must originate from the exact local app origin.
                if (actual.scheme, actual.netloc) != (expected.scheme, expected.netloc):
                    return JSONResponse({"detail": "仅允许从本地应用页面执行此操作"}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "不允许跨站请求"}, status_code=403)
            size = request.headers.get("content-length", "0")
            try:
                if int(size) < 0 or int(size) > 32_768:
                    return JSONResponse({"detail": "请求内容过大"}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "请求格式无效"}, status_code=400)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @application.exception_handler(GenerationError)
    async def generation_error(request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    def service():
        return application.state.service

    def find_book(identity):
        book = service().store.get("books", identity)
        if book is None:
            raise HTTPException(404, "绘本不存在或已删除")
        return refresh_provenance(book)

    def find_page(book, page_id):
        page = next((page for page in book["pages"] if page["id"] == page_id), None)
        if page is None:
            raise HTTPException(404, "页面不存在")
        return page

    @application.get("/api/health")
    def health():
        local_env={**_dotenv(ROOT/'.env'),**os.environ}
        local_enabled=os.name=='nt' and local_env.get('XINGYA_LOCAL_TTS','1').lower() not in {'0','false','off'}
        return {"status": "ok", "version": __version__, "mode": settings.mode,
                "capabilities": settings.capabilities, "integration": settings.integration_status,
                "local_audio_available": local_enabled,
                "local_audio_note": "当前平台支持且已启用；实际可用性以逐页配音结果为准" if local_enabled else "未启用或当前平台不支持本地配音",
                "themes": ["森林冒险", "星际旅行", "海洋探索"],
                "message": "演示模式：本地模板故事、参考插画，未调用实时生成接口" if settings.mode == "demo" else "模型模式：请按各模态状态确认配置；状态不代表已验证服务连接", "storage": "local-sqlite"}

    @application.get("/api/books")
    def books():
        items = [refresh_provenance(book) for book in service().store.list_books()]
        return {"books": items, "total": len(items)}

    @application.post("/api/books", status_code=202)
    def create(settings_input: BookSettings):
        return {"job_id": service().create(settings_input)}

    @application.get("/api/jobs/{identity}")
    def job(identity: str):
        result = service().store.get("jobs", identity)
        if result is None:
            raise HTTPException(404, "任务不存在")
        return result

    @application.get("/api/books/{identity}")
    def get_book(identity: str):
        return find_book(identity)

    @application.patch("/api/books/{identity}/pages/{page_id}")
    def edit_page(identity: str, page_id: int, edit: PageEdit):
        with service().store.lock:
            book = find_book(identity)
            page = find_page(book, page_id)
            page.update(edit.model_dump())
            page['visual_prompt'] = 'Child-safe picture book scene. Illustrate this current page: ' + edit.text + '. No text or watermark.'
            page["audio_url"] = None
            page['audio_source']='browser'
            page['text_source']='manual'
            page['image_needs_review']=True
            # Issues about audio made from the previous text no longer apply.
            book['generation_issues']=[issue for issue in book.get('generation_issues',[]) if not (issue.get('page_id')==page_id and issue.get('kind')=='audio')]
            refresh_provenance(book)
            book["revision"] += 1
            book["updated_at"] = now()
            service().store.put("books", identity, book)
            service().store.log(identity, "edit", f"手动修改第 {page_id} 页文字；旧配音已清除，配图保留供人工核对。")
        return book

    @application.post("/api/books/{identity}/pages/{page_id}/regenerate", status_code=202)
    def regenerate(identity: str, page_id: int, request: RegenerateRequest):
        book = find_book(identity)
        find_page(book, page_id)
        return {"job_id": service().regenerate(book, page_id, request)}

    @application.delete("/api/books/{identity}")
    def delete_book(identity: str):
        with service().store.lock:
            find_book(identity)
            service().store.delete_book(identity)
        return {"ok": True}

    @application.get("/api/books/{identity}/logs")
    def logs(identity: str):
        find_book(identity)
        return {"logs": service().store.logs(identity)}

    @application.get("/api/books/{identity}/export")
    def export(identity: str, format: Literal["json", "pdf", "video", "audio"] = Query("json")):
        book = find_book(identity)
        try:
            from .exports import export_book
            path = export_book(book, format, settings.data_dir)
            return FileResponse(path, filename=path.name)
        except (ValueError, RuntimeError) as error:
            raise HTTPException(409, str(error)) from None
        except OSError:
            raise HTTPException(409, '导出文件无法读取或写入，请检查本地媒体与目录权限后重试。') from None

    @application.get("/", include_in_schema=False)
    def index():
        path = settings.root / "web" / "index.html"
        if not path.exists():
            raise HTTPException(503, "应用界面尚未准备好")
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    application.mount("/media", StaticFiles(directory=settings.data_dir / "media"), name="media")
    application.mount("/static", StaticFiles(directory=settings.root / "web"), name="static")
    return application


app = create_app()
