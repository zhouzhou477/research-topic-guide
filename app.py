import argparse
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import uuid
import webbrowser
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, abort, jsonify, redirect, request, send_file
from pypdf import PdfReader

from analysis import analyze, normalize, profile

ROOT = Path(__file__).resolve().parent
COOKIE = "research_mvp_session"
LIMITS = {"files": 30, "bytes": 15 * 1024 * 1024, "pages": 180}
PDF_TIMEOUT = 30
READABLE = {"readable", "partial"}


def jsonstr(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def clean(value, cap):
    return normalize(value if isinstance(value, str) else "")[:cap]


def read_document(raw):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("文件不是有效的 PDF。")
    try:
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "app.py"), "--pdf-worker"],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=PDF_TIMEOUT,
            check=True,
        )
        response = json.loads(result.stdout)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"PDF 读取超时（{PDF_TIMEOUT} 秒），请尝试另存或拆分后重新导入。") from error
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise ValueError("PDF 损坏或无法读取。") from error
    if "error" in response:
        raise ValueError(response["error"])
    return response["document"]


def extract_document(raw):
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            raise ValueError("加密 PDF。请保存可读取的副本后重新导入。")
        n = len(reader.pages)
        if n > LIMITS["pages"]:
            raise ValueError(f"页数超出单份上限（{LIMITS['pages']} 页）。")
        meta = reader.metadata or {}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("PDF 损坏或无法读取。") from error
    pages = []
    for page in reader.pages:
        try:
            body = page.extract_text() or ""
            pages.append(body.strip("\x00\r\n ")[:250000])
        except Exception:
            pages.append("")
    failed = [i for i, body in enumerate(pages, 1) if not normalize(body)]
    if n == 0 or len(failed) == n:
        result = "failed"
        issue = "无法抽取正文。文件可能是纯扫描件或没有可读文字，MVP 不做 OCR。"
    elif failed:
        result = "partial"
        issue = "部分页面无法抽取文字。分析仅使用可读页。"
    else:
        result = "readable"
        issue = ""
    title = clean(meta.get("/Title"), 240)
    if title.lower() in {"untitled", "anonymous", "unknown"}:
        title = ""
    author = clean(meta.get("/Author"), 150)
    if author.lower() in {"anonymous", "unknown"}:
        author = ""
    return {"title": title, "author": author, "status": result, "page_count": n,
            "failed_pages": failed, "error": issue, "profile": profile(pages) if result in READABLE else {},
            "pages": pages if result in READABLE else []}


def create_app(data_dir, token=None):
    if token is None:
        token = secrets.token_urlsafe(24)
    app = Flask(__name__, static_folder=str(ROOT / "static"))
    app.config["MAX_CONTENT_LENGTH"] = LIMITS["files"] * LIMITS["bytes"] + 1024 * 1024
    app.config["MAX_FORM_PARTS"] = 100
    data_dir = Path(data_dir).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = threading.RLock()
    pdf_slot = threading.Lock()
    initial = {"ids": [], "topic": "", "conditions": {"data_access": "unknown", "weeks": None, "methods": ""}}

    @contextmanager
    def database():
        with lock:
            db = sqlite3.connect(data_dir / "project.sqlite3")
            try:
                db.execute("PRAGMA secure_delete = ON")
                with db:
                    yield db
            finally:
                db.close()

    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, digest TEXT NOT NULL, metadata TEXT NOT NULL,
                pages TEXT NOT NULL, pdf BLOB
            );
            CREATE TABLE IF NOT EXISTS versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT NOT NULL UNIQUE,
                result TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        db.execute("UPDATE versions SET result=json_set(result, '$.status', 'failed', '$.error', '上次分析因程序退出而中断，可重试。') "
                   "WHERE json_extract(result, '$.status')='running'")

    def error(text, status=400):
        return jsonify(error=text), status

    def authenticated():
        supplied = request.headers.get("X-MVP-Token") or request.cookies.get(COOKIE, "")
        try:
            return bool(supplied and secrets.compare_digest(supplied, token))
        except TypeError:
            return False

    @app.before_request
    def private_routes():
        if request.host.split(":", 1)[0].lower() not in {"127.0.0.1", "localhost"}:
            return error("仅支持本机访问。", 403)
        if request.headers.get("Origin") and request.headers["Origin"] != request.host_url.rstrip("/"):
            return error("请求来源不属于当前本机页面。", 403)
        if request.path.startswith("/api/") and not authenticated():
            return error("请从本机启动入口打开工作区。", 401)
        return None

    @app.after_request
    def protections(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(413)
    def request_too_large(_):
        return error("本次批量请求超过上限，请拆成更小批次。已导入材料仍保留。", 413)

    @app.get("/")
    def index():
        boot = request.args.get("key", "")
        try:
            accepted = bool(boot and secrets.compare_digest(boot, token))
        except TypeError:
            accepted = False
        if accepted:
            response = redirect("/")
            response.set_cookie(COOKIE, token, httponly=True, samesite="Strict")
            return response
        if not authenticated():
            return (
                "<!doctype html><meta charset=utf-8><title>工作区访问</title>"
                "<h1>工作区需要本机会话</h1><p>请使用启动窗口中显示的完整链接访问。</p>", 401
            )
        return send_file(ROOT / "static" / "index.html")

    def list_documents(db):
        return [json.loads(row[0]) for row in db.execute("SELECT metadata FROM documents ORDER BY rowid")]

    def get_draft(db):
        row = db.execute("SELECT value FROM settings WHERE key='draft'").fetchone()
        return json.loads(row[0]) if row else initial

    def write_draft(db, draft):
        db.execute("INSERT OR REPLACE INTO settings VALUES ('draft', ?)", (jsonstr(draft),))

    def versions_for_state(db):
        keys = ("id", "version", "status", "ids", "topic", "created_at", "error", "conditions")
        rows = [json.loads(row[0]) for row in db.execute("SELECT result FROM versions ORDER BY id DESC")]
        return [{key: x.get(key) for key in keys} for x in rows]

    @app.get("/api/state")
    def state():
        with database() as db:
            return jsonify(documents=list_documents(db), versions=versions_for_state(db), draft=get_draft(db),
                           limits=LIMITS, privacy="文献与分析保存在本机未加密的数据库中。共享电脑请使用样例，试用结束可删除当前项目。")

    @app.post("/api/documents")
    def upload():
        files = request.files.getlist("files")
        if not files:
            return error("请选择至少一份 PDF。")
        imported = []
        for i, item in enumerate(files):
            filename = clean(item.filename, 240) or "未命名文件"
            filename = re.split(r"[/\\]", filename)[-1]
            row = {"id": uuid.uuid4().hex, "filename": filename, "title": filename,
                   "author": "", "status": "failed", "page_count": 0, "failed_pages": [],
                   "duplicate_of": None, "error": "", "profile": {}}
            raw, digest, pages = None, "", []
            if i >= LIMITS["files"]:
                row["error"] = "单批文件数量超限。请另起一批导入。"
            else:
                content = item.stream.read(LIMITS["bytes"] + 1)
                if len(content) > LIMITS["bytes"]:
                    row["error"] = f"超出单份大小上限（{LIMITS['bytes'] // (1024*1024)} MiB）。"
                else:
                    digest = hashlib.sha256(content).hexdigest()
                    try:
                        with pdf_slot:
                            result = read_document(content)
                        pages = result.pop("pages")
                        if not result["title"]:
                            result["title"] = filename
                        row.update(result)
                        if row["status"] in READABLE:
                            raw = content
                    except ValueError as ex:
                        row["error"] = str(ex)
            with database() as db:
                if raw is not None:
                    existing = db.execute(
                        "SELECT id, metadata FROM documents WHERE digest=? AND pdf IS NOT NULL", (digest,)
                    ).fetchone()
                    if existing:
                        original = json.loads(existing[1])
                        row.update(status="duplicate", duplicate_of=original["id"], title=original["title"],
                                   author=original["author"], error="内容完全相同，分析只计为一篇独立文献。",
                                   profile={})
                        raw, pages = None, []
                db.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?)",
                           (row["id"], digest, jsonstr(row), jsonstr(pages), raw))
            imported.append(row)
        return jsonify(documents=imported), 201

    def validate_request(db, body, allow_empty):
        if not isinstance(body, dict):
            raise ValueError("表单格式不受支持。")
        ids = body.get("ids", [])
        if not isinstance(ids, list) or not all(isinstance(id, str) for id in ids):
            raise ValueError("文献清单格式不正确。")
        docs = {d["id"]: d for d in list_documents(db)}
        canonical = set()
        for doc_id in ids:
            doc = docs.get(doc_id)
            if doc and doc["status"] == "duplicate":
                doc = docs.get(doc["duplicate_of"])
            if not doc or doc["status"] not in READABLE:
                raise ValueError("纳入清单包含未读取或已删除的文献，请重新确认范围。")
            canonical.add(doc["id"])
        ordered_ids = [doc["id"] for doc in docs.values() if doc["id"] in canonical]
        if not ordered_ids and not allow_empty:
            raise ValueError("请先确认至少一篇可读的文献。")
        conditions = body.get("conditions", {})
        if not isinstance(conditions, dict):
            raise ValueError("研究条件格式不正确。")
        access = conditions.get("data_access", "unknown")
        if access not in ("unknown", "yes", "no"):
            raise ValueError("资料可得性选项不正确。")
        weeks = conditions.get("weeks")
        if weeks not in ("", None):
            try:
                if isinstance(weeks, bool):
                    raise ValueError
                numeric = float(weeks)
                if not numeric.is_integer() or not 1 <= numeric <= 520:
                    raise ValueError
                weeks = int(numeric)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("可投入时间应为 1 至 520 的整数周数。") from None
        else:
            weeks = None
        return {"ids": ordered_ids, "topic": clean(body.get("topic"), 180), "conditions": {
            "data_access": access, "weeks": weeks, "methods": clean(conditions.get("methods"), 180),
        }}

    @app.patch("/api/draft")
    def update_draft():
        try:
            with database() as db:
                value = validate_request(db, request.get_json(silent=True), True)
                write_draft(db, value)
        except ValueError as ex:
            return error(str(ex))
        return jsonify(draft=value)

    @app.post("/api/analyze")
    def run_analysis():
        try:
            with database() as db:
                snapshot = validate_request(db, request.get_json(silent=True), False)
                fingerprint = hashlib.sha256(jsonstr(snapshot).encode()).hexdigest()
                existing = db.execute("SELECT id, result FROM versions WHERE fingerprint=?", (fingerprint,)).fetchone()
                write_draft(db, snapshot)
                if existing:
                    previous = json.loads(existing[1])
                    if previous["status"] != "failed":
                        return jsonify(previous), (202 if previous["status"] == "running" else 200)
                    vid = existing[0]
                else:
                    vid = db.execute("INSERT INTO versions(fingerprint,result) VALUES (?, '{}')",
                                     (fingerprint,)).lastrowid
                snapshot_docs = [dict(json.loads(meta), pages=json.loads(pages)) for meta, pages in (
                    db.execute("SELECT metadata,pages FROM documents WHERE id=?", (doc,)).fetchone()
                    for doc in snapshot["ids"]
                )]
                current = {"id": vid, "version": f"V{vid}", "status": "running", **snapshot,
                           "created_at": datetime.now(timezone.utc).isoformat(),
                           "documents": [{k: d[k] for k in ("id", "title", "filename", "author", "status", "failed_pages")}
                                         for d in snapshot_docs], "decision": None}
                db.execute("UPDATE versions SET result=? WHERE id=?", (jsonstr(current), vid))
        except ValueError as ex:
            return error(str(ex))
        try:
            current.update(analyze(snapshot_docs, snapshot["topic"], snapshot["conditions"]), status="completed")
        except Exception:
            app.logger.exception("本机分析失败，版本 %s", vid)
            current.update(status="failed", error="分析未完成。范围和文献仍已保存，请重试。")
        with database() as db:
            changed = db.execute("UPDATE versions SET result=? WHERE id=?", (jsonstr(current), vid)).rowcount
        if not changed:
            return error("此分析引用的文献已删除，结果已撤销。", 404)
        return jsonify(current), (200 if current["status"] == "completed" else 500)

    def get_version(db, vid):
        row = db.execute("SELECT result FROM versions WHERE id=?", (vid,)).fetchone()
        return json.loads(row[0]) if row else None

    @app.get("/api/versions/<int:vid>")
    def version(vid):
        with database() as db:
            value = get_version(db, vid)
        return jsonify(value) if value else error("版本不存在或已撤销。", 404)

    @app.post("/api/versions/<int:vid>/decision")
    def record_decision(vid):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("请选择候选题或记录暂缓。")
        with database() as db:
            value = get_version(db, vid)
            if not value:
                return error("版本不存在或已撤销。", 404)
            if value["status"] != "completed":
                return error("只有完成的版本可以记录决定。", 409)
            choice = data.get("choice")
            if choice != "pause" and choice not in [c["id"] for c in value["candidates"]]:
                return error("所选候选题不属于当前版本。")
            value["decision"] = {"choice": choice, "reason": clean(data.get("reason"), 600)}
            db.execute("UPDATE versions SET result=? WHERE id=?", (jsonstr(value), vid))
            return jsonify(value)

    @app.get("/api/versions/<int:vid>/export")
    def export(vid):
        with database() as db:
            value = get_version(db, vid)
            if not value:
                return error("版本不存在或已撤销。", 404)
            if value["status"] != "completed":
                return error("分析尚未完成。", 409)
            if value["candidates"] and not value["decision"]:
                return error("请先选择一个选题或明确记录暂缓。", 409)
            return send_file(io.BytesIO(markdown_report(value).encode("utf-8")),
                             as_attachment=True, download_name=f"选题简报-{value['version']}.md",
                             mimetype="text/markdown")

    @app.get("/api/documents/<doc_id>/pdf")
    def pdf(doc_id):
        with database() as db:
            row = db.execute("SELECT metadata,pdf FROM documents WHERE id=?", (doc_id,)).fetchone()
            if not row or row[1] is None:
                return error("原文已删除或不可读取。", 404)
            response = send_file(io.BytesIO(row[1]), mimetype="application/pdf",
                                 download_name=json.loads(row[0])["filename"], conditional=False)
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
            return response

    @app.get("/api/documents/<doc_id>/impact")
    def impact(doc_id):
        with database() as db:
            exists = db.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone()
            if not exists:
                return error("文献不存在。", 404)
            return jsonify(versions=[v["version"] for v in versions_for_state(db) if doc_id in v["ids"]])

    @app.delete("/api/documents/<doc_id>")
    def delete_document(doc_id):
        with database() as db:
            docs = list_documents(db)
            if not any(d["id"] == doc_id for d in docs):
                return error("文献不存在。", 404)
            remove = [doc_id, *(d["id"] for d in docs if d["duplicate_of"] == doc_id)]
            affected = [v for v in versions_for_state(db) if doc_id in v["ids"]]
            db.executemany("DELETE FROM versions WHERE id=?", [(v["id"],) for v in affected])
            db.executemany("DELETE FROM documents WHERE id=?", [(did,) for did in remove])
            draft = get_draft(db)
            write_draft(db, {**draft, "ids": [x for x in draft["ids"] if x not in remove]})
            return jsonify(revoked=[x["id"] for x in affected], removed=remove)

    @app.delete("/api/project")
    def delete_project():
        with database() as db:
            db.execute("DELETE FROM versions")
            db.execute("DELETE FROM documents")
            db.execute("DELETE FROM settings")
            return jsonify(deleted=True)

    return app


def markdown_report(value):
    def safe(text):
        return re.sub(r"([\\`*{}\[\]<>_#|])", r"\\\1", normalize(text))

    candidates = value["candidates"]
    lookup = {c["id"]: c for c in candidates}
    system = lookup.get(value["recommendation"])
    choice = value["decision"] or {"choice": "pause", "reason": ""}
    picked = lookup.get(choice["choice"])
    lines = ["# 选题简报", "", f"分析版本：{value['version']}",
             f"主题：{safe(value['topic'] or '未指定')}", "", "## 纳入文献", ""]
    for doc in value["documents"]:
        suffix = f"（未提取页：{'、'.join(map(str,doc['failed_pages']))}）" if doc["failed_pages"] else ""
        lines.append(f"- {safe(doc['title'])} · {safe(doc['author'] or '作者未提取')}{suffix}")
    lines += ["", "## 推荐与决定", "", f"- 系统建议：{safe(system['title']) if system else '暂缓选题'}",
              f"- 推荐条件：{safe(value['recommendation_reason'])}",
              f"- 本人决定：{safe(picked['title']) if picked else '暂缓选题'}",
              f"- 理由：{safe(choice['reason'] or (picked or {}).get('value', value['recommendation_reason']))}",
              f"- 下一步：{safe((picked or {}).get('next_step', value['follow_up']))}", "", "## 备选比较", ""]
    for item in candidates:
        lines += [f"### {safe(item['title'])}", "",
                  *[f"- {label}：{safe(item[key])}" for key, label in [
                      ("question", "研究问题"), ("scope", "范围"), ("value", "价值"), ("data", "资料"),
                      ("method", "方法"), ("time", "时间"), ("feasibility", "可行性"), ("novelty_check", "创新性待核")]], ""]
    if not candidates:
        lines += ["本次无候选通过证据门槛，需先完成补查。", ""]
    lines += ["## 缺口和原文证据", ""]
    for gap in value["gaps"]:
        lines += [f"### {gap['id']} · {safe(gap['title'])}", "",
                  f"- 判断来源：{safe(gap['source'])}；{safe(gap['status'])}",
                  f"- 核查维度：{safe(gap['dimension'])}"]
        for e in gap["evidence"]:
            lines.append(f"- {safe(e['role'])}：{safe(e['title'])}，PDF 第 {e['page']} 页。原句：{safe(e['quote'])}")
        lines += [f"- 补查：{safe(gap['next_step'])}", ""]
    lines += ["## 适用范围", "", safe(value["method_note"]), ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="在本机运行研究选题向导。")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ResearchTopicMVP")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    token = secrets.token_urlsafe(24)
    address = f"http://127.0.0.1:{args.port}/?{urlencode({'key': token})}"
    app = create_app(args.data_dir, token)
    from werkzeug.serving import WSGIRequestHandler, make_server

    class PrivateRequests(WSGIRequestHandler):
        def log_request(self, *_):
            pass

    server = make_server("127.0.0.1", args.port, app, threaded=True, request_handler=PrivateRequests)
    print(f"本机启动链接（请勿转发）：{address}", flush=True)
    print(f"本机资料目录：{args.data_dir.resolve()}", flush=True)
    if not args.no_browser:
        threading.Timer(0.35, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--pdf-worker"]:
        try:
            response = {"document": extract_document(sys.stdin.buffer.read())}
        except ValueError as error:
            response = {"error": str(error)}
        sys.stdout.buffer.write(jsonstr(response).encode("utf-8"))
    else:
        main()
