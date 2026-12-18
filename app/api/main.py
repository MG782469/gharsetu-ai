"""FastAPI app: family channel (web chat + WhatsApp webhook), worker dashboard API, demo controls."""
from __future__ import annotations

import asyncio
import html
import hashlib
import threading
import json
import logging
import time
import secrets
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
import segno

from app.domain.credential import Issuer, issue as issue_credential, verify as verify_credential
from app.agents.roster import EVENT_AGENT, agent_activity
from app.agents.graph import build_graph, run_turn, valid_button
from app.ai import llm as llm_mod
from app.ai.llm import GeminiPool
from app.ai.metrics import Metrics
from app.api.ratelimit import RateLimiter
from app.channel.meta import MetaClient, verify_signature
from app.channel.whatsapp import Inbound, parse_inbound
from app.config import Settings
from app.domain import approval as appr
from app.domain.catalog import NAMES, selected_results
from app.domain.followups import message_hi
from app.domain.models import BlockerType
from app import roles as roles_mod
from app.service import FAULTS, CaseService
from app.storage.files import LocalFileStore, make_file_store
from app.storage.repo import dumps, make_repo
from app.voice.audio import AudioError, speak, to_mp3, transcribe_audio, voice_mode

log = logging.getLogger("gharsetu.api")
ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).resolve().parents[1] / "static"
RATE_LIMIT_HI = "Bahut saare message ek saath aaye. Ek minute ruk kar dobara bhejein."


def _plain(obj):
    return json.loads(dumps(obj))


def create_app(settings: Settings | None = None, *, llm=None, repo=None, clock=datetime.now, http=None,
               upload_root: str = "uploads", start_scheduler: bool = True) -> FastAPI:
    s = settings or Settings.from_env()
    repo = repo or make_repo(s)
    files = make_file_store(s) if s.SUPABASE_URL else LocalFileStore(upload_root, s.PHONE_SALT)
    metrics = Metrics()
    llm = llm or GeminiPool(s.gemini_keys, s.GEMINI_MODEL, s.GEMINI_EMBED_MODEL, metrics=metrics)
    llm_mod.METRICS_SINK = metrics
    svc = CaseService(repo, files, clock, salt=s.PHONE_SALT)
    meta = None
    if s.WHATSAPP_MODE == "live" and all((s.WHATSAPP_TOKEN, s.WHATSAPP_PHONE_NUMBER_ID, s.WHATSAPP_APP_SECRET)):
        try:
            meta = MetaClient(s.WHATSAPP_TOKEN, s.WHATSAPP_PHONE_NUMBER_ID, http=http, version=s.WHATSAPP_GRAPH_VERSION)
        except ValueError:
            log.error("Invalid WhatsApp Graph version. WhatsApp disabled.")
    created_at = time.monotonic()
    mic_limit = RateLimiter(12)
    readout_limit = RateLimiter(18)
    limiter = RateLimiter(s.RATE_LIMIT_PER_MIN)
    # Keep a separate, bounded allowance for short guided answers.
    guided = RateLimiter(min(24, max(1, s.RATE_LIMIT_PER_MIN)))
    answered: dict[str, dict] = {}           # "sid:msg_id" -> response, so a resend after a dropped reply gets it again
    def push(case_id: str, reply: dict) -> None:
        case = repo.get_case(case_id)
        if case and case.channel == "web":
            repo.enqueue_reply(case_id, reply)

    wa_numbers: dict[str, str] = {}          # case_id -> WhatsApp number, memory only (never stored)

    def tts(case_id: str, text: str) -> str | None:
        wav = speak(text, s)
        if not wav:
            return None
        mp3 = to_mp3(wav)
        path = files.put(case_id, f"reply-{uuid.uuid4().hex[:8]}.{'mp3' if mp3 else 'wav'}", mp3 or wav,
                         "audio/mpeg" if mp3 else "audio/wav")
        url = files.signed_url(path, 3600)
        return (s.PUBLIC_BASE_URL.rstrip("/") + url) if url.startswith("/") and s.PUBLIC_BASE_URL else url

    def transcribe(data: bytes, mime: str) -> str:
        return transcribe_audio(data, mime, s, llm=llm)

    def voice_reader(data, mime, profile, denoise, english):
        if profile == "auto":
            profile = "codemix" if english else None
        if profile in ("codemix", "hindi") and voice_mode(s) != "gnani" and not s.gemini_keys:
            raise AudioError("mock")
        from app.domain.places import mentions_location
        heard = transcribe_audio(data, mime, s, llm=llm, profile=profile, denoise=denoise)
        if profile == "codemix" and voice_mode(s) == "gnani" and mentions_location(heard):
            # Keep whole alternatives. Never splice numbers or substitute an inferred location.
            try:
                other = transcribe_audio(data, mime, s, llm=llm, profile="hindi", denoise=denoise, timeout=4)
                if other and other.strip().casefold() != heard.strip().casefold():
                    return (heard, other)
            except AudioError:
                pass  # The first transcript remains usable.
        return heard

    graph = build_graph(svc, llm, transcribe, tts, demo_samples=s.DEMO_PUBLIC,
                        review_scans=isinstance(llm, GeminiPool), voice_reader=voice_reader)

    def deliver_followups(pairs) -> list[dict]:
        out = []
        for case, f in pairs:
            reply = followup_reply(f)
            push(case.id, reply)
            if meta and case.id in wa_numbers:
                meta.send(wa_numbers[case.id], reply)
            out.append({"case_id": case.id, "kind": f.kind, "text": reply["text"]})
        return out

    @asynccontextmanager
    async def lifespan(app):
        task = index_task = None
        if start_scheduler:
            try:
                if s.DEMO_PUBLIC:
                    # Per-browser demo cases are created on first inbox/dashboard access.
                    from app.ai.rag import prepare_public

                    ready = asyncio.Event()
                    async def refresh_vectors():
                        try:
                            finish = await asyncio.to_thread(prepare_public, repo, llm)
                            ready.set()
                            log.info("Updated %s rule vectors", await asyncio.to_thread(finish))
                        except Exception:
                            log.exception("Public rule refresh failed; check the rule index")
                        finally:
                            ready.set()
                    index_task = asyncio.create_task(refresh_vectors())
                    # Give local keyword sources a head start without blocking a slow database.
                    try:
                        await asyncio.wait_for(ready.wait(), timeout=0.75)
                    except asyncio.TimeoutError:
                        log.info("Rule index still warming in background")
                else:
                    from app.demo_seed import bootstrap
                    log.info("bootstrap %s", await asyncio.to_thread(bootstrap, svc, llm))
            except Exception:
                log.exception("bootstrap failed; continuing without demo seed")
            async def loop():
                while True:
                    await asyncio.sleep(60)
                    try:
                        deliver_followups(svc.due_followups())
                    except Exception:
                        log.exception("follow-up loop failed")
            task = asyncio.create_task(loop())
        yield
        for job in (task, index_task):
            if job:
                job.cancel()

    app = FastAPI(title="GharSetu AI", lifespan=lifespan)
    app.state.service = svc
    seed_lock = threading.Lock()

    @app.middleware("http")
    async def demo_workspace(request: Request, call_next):
        # Each browser shares its demo across tabs and all seven phones.
        # No personal data or case IDs in the cookie. Non-demo integrations keep their existing scope.
        if not s.DEMO_PUBLIC:
            return await call_next(request)
        path = request.url.path
        cookie = request.cookies.get("gs_demo")
        new = not cookie and path in {"/", "/chat", "/dashboard"}
        if new:
            cookie = secrets.token_urlsafe(24)
        if not cookie:
            return await call_next(request)
        space = hashlib.sha256((s.PHONE_SALT + ":" + cookie).encode()).hexdigest()
        token = svc.space.set(space)
        try:
            if path in {"/api/cases", "/api/role/inbox", "/api/impact"}:
                def ensure_demo():
                    from app.demo_seed import seed
                    with seed_lock:
                        if not repo.get_case_by_phone(space + ":seed-ramesh"):
                            seed(svc)
                await asyncio.to_thread(ensure_demo)
            response = await call_next(request)
            if new:
                response.set_cookie("gs_demo", cookie, max_age=30 * 86400, httponly=True,
                                    secure=request.url.scheme == "https", samesite="lax")
            return response
        finally:
            svc.space.reset(token)


    def scoped_sender(sid: str):
        return f"{svc.space.get()}:{sid}" if svc.space.get() else sid

    def worker(request: Request):
        if s.DEMO_PUBLIC or not s.WORKER_TOKEN:
            return
        if request.headers.get("X-Worker-Token") != s.WORKER_TOKEN:
            raise HTTPException(401, "worker token required")

    def case_or_404(case_id: str):
        c = repo.get_case(case_id)
        if not c or c.demo_space != svc.space.get():
            raise HTTPException(404, "case not found")
        return c

    # ---------- family channel: web chat ----------
    @app.head("/api/health", include_in_schema=False)
    @app.get("/api/health")
    async def health(response: Response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-App-Uptime-Seconds"] = str(int(time.monotonic() - created_at))
        return {"ok": True, "storage": s.storage_backend, "llm_keys": len(s.gemini_keys), "model": s.GEMINI_MODEL,
                "voice": voice_mode(s), "whatsapp": s.WHATSAPP_MODE,
                "whatsapp_config": ("off" if s.WHATSAPP_MODE != "live" else
                                    "configured" if meta and s.WHATSAPP_VERIFY_TOKEN else "incomplete")}

    def mic_options(form):
        profile = str(form.get("voice_profile", "auto"))
        if profile not in ("auto", "hindi", "codemix", "gemini"):
            raise HTTPException(400, "Unknown speech option")
        if profile in ("hindi", "codemix") and voice_mode(s) != "gnani":
            raise HTTPException(422, "Gnani is unavailable")
        if profile == "gemini" and not s.gemini_keys:
            raise HTTPException(422, "Gemini is unavailable")
        return profile, form.get("denoise") == "1"

    @app.post("/api/voice/check")
    async def check_voice(request: Request):
        # This short test does not create a case, store a recording or run the agent.
        if not mic_limit.allow(request.client.host if request.client else "shared"):
            raise HTTPException(429, "Please wait a minute before another check")
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > 650000:
            raise HTTPException(413, "Record a shorter test clip")
        form = await request.form(max_files=1, max_fields=4)
        if form.get("consent") != "1":
            raise HTTPException(400, "Please consent to transcription first")
        profile, denoise = mic_options(form)
        clip = form.get("file")
        if not hasattr(clip, "read") or profile == "auto":
            raise HTTPException(400, "Choose a provider and record a test clip")
        wav = await clip.read()
        from app.voice.audio import _wav_info
        fmt = _wav_info(wav)
        if not fmt or fmt[:3] != (1, 2, 16000) or len(fmt[3]) > 16 * 32000:
            raise HTTPException(400, "Expected a short mono 16 kHz recording")
        try:
            heard = await asyncio.to_thread(voice_reader, wav, "audio/wav", profile, denoise, False)
        except AudioError as e:
            raise HTTPException(422, {"silent": "No speech detected. Move closer and try again.",
                                      "filter": "Turn off noise reduction and retry.",
                                      "too_short": "Speak for a little longer."}.get(e.reason, "Speech service unavailable. Try again.")) from e
        result = {"profile": profile}
        if isinstance(heard, tuple):
            heard, result["hindi_alternative"] = heard
            from app.voice.review import location_hint, village_readings
            result["location_hint"] = location_hint(heard, result["hindi_alternative"])
            result["villages"] = village_readings(heard, result["hindi_alternative"])
        return JSONResponse(dict(result, heard=heard), headers={"Cache-Control": "no-store"})

    @app.post("/api/channel/inbound")
    async def inbound(request: Request):
        sid = request.headers.get("X-Session-Id", "").strip()
        if not sid or len(sid) > 100:
            raise HTTPException(400, "X-Session-Id header required")
        def throttle(short_answer=False):
            key = f"web:{sid}"
            wait = guided.retry_after(key) if short_answer else limiter.retry_after(key)
            if wait:
                return JSONResponse({"replies": [{"type": "text", "kind": "rate_limited", "text": RATE_LIMIT_HI}]},
                                    429, headers={"Retry-After": str(wait), "Cache-Control": "no-store"})
            return None

        ctype = request.headers.get("content-type", "")
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_UPLOAD + 64 * 1024:
            raise HTTPException(413, "file too large")
        if ctype.startswith("multipart/"):
            limited = throttle()
            if limited is not None:
                return limited
            try:
                form = await request.form()
            except Exception:
                raise HTTPException(400, "bad form data")
            up = form.get("file")
            if up is None or isinstance(up, str):
                raise HTTPException(400, "file required")
            data = await up.read()
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413, "file too large")
            kind = str(form.get("kind") or ("audio" if (up and (up.content_type or "").startswith("audio")) else "image"))
            ib = Inbound(str(form.get("msg_id") or uuid.uuid4().hex), sid, clock(), kind, None, data,
                         up.content_type if up is not None else None, None, channel="web")
            ib.preview_voice = kind == "audio" and form.get("preview") == "1"
            if ib.preview_voice:
                ib.voice_profile, ib.denoise = mic_options(form)
        else:
            body = await json_object(request)
            button, text = body.get("button_id"), body.get("text") or ""
            if (button is not None and not isinstance(button, str)) or not isinstance(text, str):
                raise HTTPException(400, "text and button_id must be strings")
            short_answer = bool(button and not text and len(button) < 160 and
                                button.startswith(("fact:", "confirm:", "consent:")) and valid_button(button))
            limited = throttle(short_answer)
            if limited is not None:
                return limited
            text = text[:1000]
            if not button and not text.strip():
                raise HTTPException(400, "text or button_id required")
            ib = Inbound(str(body.get("msg_id") or uuid.uuid4().hex), sid, clock(), "button" if button else "text",
                         text or None, None, None, button, channel="web")
            ib.reviewed_voice = not button and body.get("reviewed_voice") is True
        if svc.space.get():
            ib.from_id = scoped_sender(sid)
        key = f"{ib.from_id}:{ib.msg_id}"
        if key in answered:
            return dict(answered[key], duplicate=True)
        t0 = time.perf_counter()
        out = await asyncio.to_thread(run_turn, graph, ib)
        metrics.record("turn", True, (time.perf_counter() - t0) * 1000)
        resp = {"replies": out.replies, "case_id": out.case_id, "trace": out.events, "duplicate": out.duplicate}
        if any(r.get("kind") == "erased" for r in out.replies):
            for previous in [k for k in answered if k.startswith(ib.from_id + ":")]:
                answered.pop(previous, None)
        elif not out.duplicate:
            answered[key] = resp
            while len(answered) > 500:
                answered.pop(next(iter(answered)))
        return resp

    @app.post("/api/channel/readout")
    async def readout(request: Request):
        # Only replay the server's own answer for this case. Never accept speech text from the client.
        sid = request.headers.get("X-Session-Id", "").strip()
        body = await json_object(request)
        mid, part = body.get("msg_id"), body.get("part", 0)
        if not sid or len(sid) > 100 or not isinstance(mid, str) or not 0 < len(mid) <= 100 or type(part) is not int or part < 0:
            raise HTTPException(400, "Invalid reply reference")
        sender = scoped_sender(sid)
        saved = answered.get(f"{sender}:{mid}")
        if not saved or not saved.get("case_id"):
            raise HTTPException(404, "Reply unavailable")
        case = await asyncio.to_thread(repo.get_case_by_phone, svc.case_key("web", sender))
        if not case or case.id != saved["case_id"] or not case.consent_at:
            raise HTTPException(404, "Reply unavailable")
        rows = saved["replies"]
        if any(r["kind"] in {"voice_preview", "consent", "erased", "scan_review"} for r in rows):
            raise HTTPException(404, "Use local speech for this message")
        from app.voice.readout import speech_parts
        parts = speech_parts(next((r["readout"] for r in rows if r.get("readout")), ""))
        if part >= len(parts):
            raise HTTPException(404, "Reply unavailable")
        wait = readout_limit.retry_after(case.id)
        if wait:
            raise HTTPException(429, "Retry later", headers={"Retry-After": str(wait)})
        try:
            wav = await asyncio.to_thread(speak, parts[part], s)
        except Exception:
            wav = None
        if not wav:
            raise HTTPException(503, "Speech unavailable")
        return Response(wav, media_type="audio/wav",
                        headers={"Cache-Control": "private, no-store", "X-Speech-Parts": str(len(parts))})

    @app.get("/api/channel/poll")
    def poll(request: Request):
        sid = request.headers.get("X-Session-Id", "").strip()
        c = repo.get_case_by_phone(svc.case_key("web", scoped_sender(sid))) if sid else None
        if not c:
            return {"replies": []}
        after = request.query_params.get("after")
        if after is not None and (not after.isascii() or not after.isdigit() or len(after) > 16):
            raise HTTPException(400, "invalid reply cursor")
        return {"replies": repo.read_replies(c.id, int(after) if after is not None else None)}

    @app.get("/api/media")
    def media(path: str, exp: int, sig: str):
        if not isinstance(files, LocalFileStore) or not files.verify(path, exp, sig):
            raise HTTPException(403, "link expired")
        try:
            data = files.get(path)
        except PermissionError:
            raise HTTPException(403, "not allowed")
        except (FileNotFoundError, IsADirectoryError):
            raise HTTPException(404, "not found")
        mime = {"mp3": "audio/mpeg", "wav": "audio/wav", "png": "image/png", "webp": "image/webp"}.get(path.rsplit(".", 1)[-1], "image/jpeg")
        return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=300"})

    # ---------- family channel: Meta WhatsApp ----------
    @app.get("/webhook/whatsapp")
    def wa_verify(request: Request):
        q = request.query_params
        if s.WHATSAPP_MODE != "live":
            raise HTTPException(404)
        if q.get("hub.mode") == "subscribe" and s.WHATSAPP_VERIFY_TOKEN and q.get("hub.verify_token") == s.WHATSAPP_VERIFY_TOKEN:
            return PlainTextResponse(q.get("hub.challenge", ""))
        raise HTTPException(403)

    def handle_whatsapp(payload: dict):
        for ib in parse_inbound(payload):
            try:
                if ib.media_id:
                    ib.media, ib.mime = meta.download_media(ib.media_id)
                t0 = time.perf_counter()
                out = run_turn(graph, ib)
                metrics.record("turn", True, (time.perf_counter() - t0) * 1000)
                if out.case_id:
                    wa_numbers[out.case_id] = ib.from_id
                for reply in out.replies:
                    if meta.send(ib.from_id, reply) is False:
                        break
            except Exception:
                log.exception("whatsapp turn failed")

    @app.post("/webhook/whatsapp")
    async def wa_inbound(request: Request, background: BackgroundTasks):
        if s.WHATSAPP_MODE != "live":
            raise HTTPException(404)
        if meta is None:
            raise HTTPException(503, "WhatsApp configuration incomplete")
        raw = await request.body()
        if not verify_signature(s.WHATSAPP_APP_SECRET, raw, request.headers.get("X-Hub-Signature-256")):
            raise HTTPException(403)
        payload = json.loads(raw or b"{}")
        senders = {m.from_id for m in parse_inbound(payload)}
        for sender in senders:
            delay = limiter.retry_after(f"wa:{sender}")
            if delay:
                return JSONResponse({"ok": False, "rate_limited": True}, 429,
                                    headers={"Retry-After": str(delay)})
        background.add_task(handle_whatsapp, payload)
        return {"ok": True}

    # ---------- worker dashboard ----------
    @app.get("/api/cases", dependencies=[Depends(worker)])
    def cases():
        out = []
        for c in svc.visible_cases():
            p = svc.passport(c.id)
            out.append({"id": c.id, "channel": c.channel, "version": c.version, "name": c.facts.applicant_name,
                        "district": c.facts.district, "readiness_pct": p.readiness_pct, "next_step_hi": p.next_step_hi,
                        "blockers": len(p.open_blockers), "consent": c.consent_at is not None})
        return {"cases": out}

    @app.get("/api/cases/{case_id}", dependencies=[Depends(worker)])
    def case_detail(case_id: str):
        c = case_or_404(case_id)
        docs = []
        for d in c.documents:
            item = _plain(asdict(d))
            public = (d.path or "").startswith("/samples/")  # synthetic specimens are already public
            stored = bool(d.path) and not d.path.startswith("simulated:")  # a record a role phone issued has no image
            item["url"] = d.path if public else (files.signed_url(d.path, 600) if stored else None)
            docs.append(item)
        data = _plain(asdict(c))
        data.pop("phone_hash", None)
        data.pop("demo_space", None)
        data["documents"] = docs
        cost = svc.cost(c)
        cash = svc.cash(c)
        return {"case": data, "passport": _plain(asdict(svc.passport(case_id))),
                "events": _plain([dict(asdict(e), agent=EVENT_AGENT.get(e.type, "supervisor")) for e in repo.events(case_id, 100)]),
                "approvals": _plain([asdict(a) for a in repo.approvals(case_id)]),
                "scheme_name": NAMES.get(c.scheme_choice),
                "screening": _plain([asdict(r) for r in selected_results(c, svc.screening(case_id))]),
                "cost": _plain(asdict(cost)) if cost else None, "cash": _plain(asdict(cash)) if cash else None,
                "money": svc.funding_state(c), "can_apply": svc._apply_ready(c),
                "funding_options": svc.funding_options(case_id), "followups": _plain([asdict(f) for f in repo.followups(case_id)]),
                "agents": agent_activity(repo.events(case_id, 1000)), "consent": svc.consent_ledger(case_id)}

    @app.post("/api/cases/{case_id}/assisted", dependencies=[Depends(worker)])
    async def assisted(case_id: str, request: Request):
        c = case_or_404(case_id)
        body = await json_object(request)
        if not body.get("consent"):
            raise HTTPException(400, "family consent must be confirmed")
        if c.consent_at is None:
            svc.record_consent(case_id, "worker")
        svc.log(case_id, "ASSISTED_MODE", {"by": "worker", "family_present": True})
        return {"ok": True}

    @app.post("/api/cases/{case_id}/approve", dependencies=[Depends(worker)])
    async def approve(case_id: str, request: Request):
        current = case_or_404(case_id)
        body = await json_object(request)
        if body.get("version", current.version) != current.version:
            raise HTTPException(409, "Case updated. Review it with the family again.")
        try:
            a = svc.approve(case_id, body.get("action", ""), "worker", bool(body.get("assisted_consent")))
        except (appr.ConsentMissing, appr.AlreadyExecuted, ValueError) as exc:
            raise HTTPException(409, f"approval refused: {type(exc).__name__}")
        return {"ok": True, "approval": _plain(asdict(a))}

    @app.post("/api/cases/{case_id}/execute", dependencies=[Depends(worker)])
    async def execute(case_id: str, request: Request):
        case_or_404(case_id)
        body = await json_object(request)
        try:
            r = svc.execute(case_id, body.get("action", ""))
        except (appr.ApprovalRequired, appr.StaleApproval, appr.AlreadyExecuted, appr.ConsentMissing, ValueError) as exc:
            raise HTTPException(409, f"not executed: {type(exc).__name__}")
        return {"ok": True, "receipt": _plain(asdict(r))}

    @app.get("/api/cases/{case_id}/audit/verify", dependencies=[Depends(worker)])
    def audit_verify(case_id: str):
        case_or_404(case_id)
        return svc.verify_audit(case_id)

    @app.post("/api/cases/{case_id}/photo/{phash}/accept", dependencies=[Depends(worker)])
    def accept_photo(case_id: str, phash: str):
        case_or_404(case_id)
        try:
            svc.accept_photo(case_id, phash, by="worker")
        except KeyError:
            raise HTTPException(404, "no flagged photo with that hash")
        return {"ok": True}

    @app.post("/api/cases/{case_id}/resolve/{kind}", dependencies=[Depends(worker)])
    def resolve(case_id: str, kind: str):
        case_or_404(case_id)
        try:
            bt = BlockerType(kind)
        except ValueError:
            raise HTTPException(400, "unknown blocker")
        if bt in (BlockerType.DOCUMENT_MISMATCH, BlockerType.OWNER_NOT_APPLICANT):
            raise HTTPException(409, "Naam ki rukawat naye / sahi kagaz ki photo se hi hategi.")
        ch = svc.resolve_blocker(case_id, bt)
        return {"ok": True, "diff_hi": ch.diff_hi, "closed": ch.closed}

    # ---------- demo controls ----------
    @app.post("/api/faults/{case_id}/{kind}", dependencies=[Depends(worker)])
    def fault(case_id: str, kind: str):
        case_or_404(case_id)
        if kind not in FAULTS:
            raise HTTPException(400, f"fault must be one of {sorted(FAULTS)}")
        ch = svc.inject_fault(case_id, kind)
        return {"ok": True, "created": ch.created, "paused": ch.paused, "diff_hi": ch.diff_hi}

    @app.post("/api/time/{case_id}/skip", dependencies=[Depends(worker)])
    def time_skip(case_id: str, days: int = 30):
        case_or_404(case_id)
        if not 0 <= days <= 365:
            raise HTTPException(400, "days must be 0..365")
        c = repo.get_case(case_id)
        fired = svc.time_skip(case_id, days)
        return {"ok": True, "fired": deliver_followups([(c, f) for f in fired])}

    @app.post("/api/demo/reset/{case_id}", dependencies=[Depends(worker)])
    def reset(case_id: str):
        case_or_404(case_id)
        svc.reset_demo(case_id)
        return {"ok": True}

    @app.get("/api/impact", dependencies=[Depends(worker)])
    def impact():
        return svc.impact()

    # ---------- signed passport (Verifiable Credential + QR) ----------
    issuer = Issuer.from_secret(s.PHONE_SALT, s.PASSPORT_SIGNING_KEY)

    @app.get("/api/ops", dependencies=[Depends(worker)])
    def ops():
        """AI and turn latency, retries, backup-model use, outages. No message content."""
        return metrics.summary()

    @app.get("/api/credential/issuer")
    def credential_issuer():
        return {"did": issuer.did, "alg": "EdDSA (Ed25519)", "format": "W3C VC 2.0 as compact JWS (vc+jwt)"}

    def sign_passport(case_id: str, base_url: str) -> dict:
        c = case_or_404(case_id)
        jws = issue_credential(issuer, c.id, c.version, _plain(asdict(svc.passport(case_id))), svc.clock())
        base = (s.PUBLIC_BASE_URL or base_url).rstrip("/")
        code = secrets.token_urlsafe(8)  # 64 random bits: the QR stays small enough for any phone camera
        repo.save_credential(code, c.id, jws)
        short = f"{base}/v/{code}"
        svc.log(case_id, "PASSPORT_SIGNED", {"version": c.version, "did": issuer.did, "code": code})
        return {"case_version": c.version, "jws": jws, "verify_url": f"{base}/verify#{jws}", "short_url": short, "did": issuer.did,
                "qr_svg": segno.make(short, error="m").svg_inline(scale=4, dark="#3b0d1a")}

    @app.post("/api/channel/passport")
    def family_passport(request: Request):
        sid = request.headers.get("X-Session-Id", "").strip()
        if not sid or len(sid) > 100:
            raise HTTPException(404, "No family session")
        delay = limiter.retry_after("passport:" + sid)
        if delay:
            raise HTTPException(429, "Try again later", headers={"Retry-After": str(delay)})
        c = repo.get_case_by_phone(svc.case_key("web", scoped_sender(sid)))
        if not c or c.consent_at is None:
            raise HTTPException(404, "Start your case and confirm consent first")
        signed = sign_passport(c.id, str(request.base_url))
        return JSONResponse({k: signed[k] for k in ("short_url", "qr_svg", "case_version")},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/cases/{case_id}/credential", dependencies=[Depends(worker)])
    def credential(case_id: str, request: Request):
        return sign_passport(case_id, str(request.base_url))

    # ---------- role phones: each person sees only their part (server-side allow-lists) ----------
    role_auth = roles_mod.RoleAuth(s.PHONE_SALT)

    def notify_family(case, reply: dict) -> None:
        push(case.id, reply)
        if meta and case.id in wa_numbers:
            meta.send(wa_numbers[case.id], reply)

    def role_from(request: Request) -> str:
        try:
            return role_auth.role_of(request.headers.get("X-Role-Token"))
        except roles_mod.AuthError as exc:
            raise HTTPException(401, str(exc))

    @app.get("/api/roles")
    def roles_list():
        return {"roles": roles_mod.roles_public()}

    @app.post("/api/role/login")
    async def role_login(request: Request):
        body = await json_object(request)
        try:
            code = role_auth.request_code(str(body.get("role", "")), svc.space.get())
        except roles_mod.AuthError as exc:
            raise HTTPException(400, str(exc))
        return {"sent": True, "demo_code": code}  # demo: the code is shown on screen instead of an SMS

    @app.post("/api/role/verify")
    async def role_verify(request: Request):
        body = await json_object(request)
        try:
            return {"token": role_auth.verify_code(str(body.get("role", "")), str(body.get("code", "")), svc.space.get())}
        except roles_mod.AuthError as exc:
            raise HTTPException(401, str(exc))

    @app.get("/api/role/inbox")
    def role_inbox(request: Request):
        return roles_mod.inbox(svc, role_from(request), request.query_params.get("lang"))

    @app.post("/api/role/cases/{case_id}/act")
    async def role_act(case_id: str, request: Request):
        role = role_from(request)
        case_or_404(case_id)
        body = await json_object(request)
        try:
            return roles_mod.act(svc, role, case_id, str(body.get("action", "")), notify_family,
                                 lambda cid: sign_passport(cid, str(request.base_url)))
        except roles_mod.Forbidden:
            raise HTTPException(403, "this phone cannot do that")
        except ValueError:
            raise HTTPException(409, "Case changed. Refresh the request and check the new plan.")
        except KeyError:
            raise HTTPException(404, "case not found")

    @app.post("/api/role/cases/{case_id}/photo")
    async def role_photo(case_id: str, request: Request):
        case_or_404(case_id)
        if role_from(request) != "mason":
            raise HTTPException(403, "only the mason's phone sends stage photos")
        try:
            form = await request.form()
        except Exception:
            raise HTTPException(400, "bad form data")
        up = form.get("file")
        data = await up.read() if up is not None and hasattr(up, "read") else b""
        if not data or len(data) > MAX_UPLOAD:
            raise HTTPException(400, "photo missing or too large")
        try:
            return await asyncio.to_thread(roles_mod.mason_photo, svc, llm, case_id, data,
                                           getattr(up, "content_type", None) or "image/jpeg", notify_family, s.DEMO_PUBLIC)
        except KeyError:
            raise HTTPException(404, "case not found")

    reset_limit = RateLimiter(1)

    @app.post("/api/demo/reset-all", dependencies=[Depends(worker)])
    def reset_all(request: Request):
        """Bring the two demo families back to their starting point, and erase the caller's own chat case.
        Other visitors' chats are left alone, so two people can try the demo at the same time. Once a minute."""
        if not reset_limit.allow(svc.space.get()):
            raise HTTPException(429, "Abhi reset hua hai. Ek minute baad dobara karein.")
        sid = request.headers.get("X-Session-Id", "").strip()
        mine = repo.get_case_by_phone(svc.case_key("web", scoped_sender(sid))) if sid else None
        gone = [c for c in svc.visible_cases() if c.channel == "demo" or (mine and c.id == mine.id)]
        for c in gone:
            svc.erase_case(c.id, by="demo_reset")
        if sid:
            for k in [k for k in answered if k.startswith(scoped_sender(sid) + ":")]:
                answered.pop(k, None)
        from app.demo_seed import seed
        ids = seed(svc)
        return {"ok": True, "erased": len(gone), "seeded": ids}

    @app.get("/api/credential/{code}")
    def credential_lookup(code: str):
        jws = repo.get_credential(code)
        if not jws:
            raise HTTPException(404, "no passport with that code")
        return {"jws": jws}

    @app.get("/v/{code}")
    def short_verify_page(code: str):
        return page("verify.html")

    @app.post("/api/credential/verify")
    async def credential_verify(request: Request):
        body = await json_object(request)
        r = verify_credential(issuer, str(body.get("jws", "")), svc.clock())
        if r["valid"]:
            now = repo.get_case(r["case_id"])
            r["current"] = bool(now and now.version == r["case_version"])
        return r

    @app.get("/verify")
    def verify_page():
        return page("verify.html")

    @app.get("/pack/{case_id}", response_class=HTMLResponse, dependencies=[Depends(worker)])
    def pack(case_id: str):
        case_or_404(case_id)
        return render_pack_html(svc.pack(case_id))

    # ---------- screens ----------
    def page(name: str):
        f = STATIC / name
        # no-cache: the browser revalidates (ETag), so a redeploy shows at once instead of a stale page
        return FileResponse(f, headers={"Cache-Control": "no-cache", "X-GharSetu-Page": name}) if f.exists() else \
            HTMLResponse(f"<p>{name} not built yet</p>", 404)

    @app.head("/")
    @app.get("/")
    def index():
        return page("index.html")

    @app.get("/mic-check")
    def mic_check():
        return page("mic-check.html")

    @app.get("/chat")
    def chat():
        return page("chat.html")

    @app.get("/sw.js")
    def service_worker():
        """Offline shell for the chat; served from the root so it may cover /chat."""
        f = STATIC / "sw.js"
        if not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/dashboard")
    def dashboard():
        return page("dashboard.html")

    if STATIC.exists():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")
    if (ROOT / "demo_assets").exists():  # synthetic specimen documents judges can download and upload
        app.mount("/samples", StaticFiles(directory=ROOT / "demo_assets"), name="samples")
    return app


MAX_UPLOAD = 8 * 1024 * 1024


async def json_object(request) -> dict:
    """The request body as a JSON object, or HTTP 400."""
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "body must be JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, "body must be a JSON object")
    return body


def followup_reply(f) -> dict:
    reply = {"type": "text", "kind": "followup", "text": "🔔 " + message_hi(f)}
    if f.kind == "instalment_check" and f.payload.get("stage"):
        st = f.payload["stage"]
        reply.update(type="buttons", buttons=[{"id": f"progress:instalment:{st}:yes", "title": "Haan, aa gayi"},
                                              {"id": f"progress:instalment:{st}:no", "title": "Nahi aayi"}])
    return reply


PACK_LABELS = {
    "loan_state": "SHG loan ki sthiti", "money_ready": "Paise ka intezaam",
    "irrigated_acres": "Sinchit zameen (acre)", "unirrigated_acres": "Asinchit zameen (acre)", "village": "Gaon",
    "khata_no": "Khata no.", "plot_no": "Plot no.", "scheme": "Yojana", "status": "Sthiti", "matches": "Sambhavit yojana",
    "assistance_inr": "Sahayata", "note": "Note", "total_inr": "Kul kharcha", "stages": "Stage-wise kharcha",
    "label": "Prakar", "max_shortfall_inr": "Sabse badi kami", "stage": "Sabse badi kami ka stage",
    "first_shortfall_stage": "Paise pehli baar kis stage par khatam", "loan_inr": "Chuna gaya SHG loan",
    "final_balance_inr": "Aakhir mein bacha",
}
PACK_STATUS = {"POTENTIAL_MATCH": "sambhavit match", "UNVERIFIED": "jaankari adhoori", "LIKELY_EXCLUDED": "shayad bahar"}
DOC_LABELS = {"aadhaar": "Aadhaar", "land_record": "Zameen ka kagaz", "bank_passbook": "Bank passbook"}


def _pack_value(k, v) -> str:
    from app.domain.amounts import format_inr
    if v is None or v == "" or v == []:
        return "— (abhi nahi)"
    if k.endswith("_inr") and isinstance(v, int):
        return format_inr(v) if v or k != "loan_inr" else "Nahi"
    if k == "stages" and isinstance(v, list):
        return " · ".join(f"{i}: {format_inr(x)}" for i, x in enumerate(v, 1))
    if k == "status":
        return PACK_STATUS.get(v, v)
    if k == "matches":
        for code, hi in PACK_STATUS.items():
            v = v.replace(code, hi)
    return str(v)


def render_pack_html(p) -> str:
    e = html.escape

    def table(d: dict, empty: str) -> str:
        if not d:
            return f"<p class='empty'>{e(empty)}</p>"
        rows = "".join(f"<tr><th>{e(PACK_LABELS.get(k, k))}</th><td>{e(_pack_value(k, v))}</td></tr>" for k, v in d.items())
        return f"<table>{rows}</table>"
    docs = "".join(f"<li>{e(DOC_LABELS.get(d['doc_type'], d['doc_type']))}: mila ✓ · "
                   f"{'naam milaan hua ✅' if d.get('verified') else 'naam milaan baaki ⏳'}"
                   + (f" (account ••••{e(d['account_last4'])})" if d.get("account_last4") else "") + "</li>"
                   for d in p.documents) or "<li>Abhi koi document nahi</li>"
    consent = p.consent_at.strftime("%d-%m-%Y, %I:%M %p") if p.consent_at else "Abhi nahi"
    repay = "".join(f"<li>{e(x)}</li>" for x in p.repayment_sources) or \
        "<li class='empty'>Family ne abhi nahi bataya. JanAI Café family se poochh kar likhe — GharSetu apne se nahi bharta.</li>"
    return f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GharSetu Readiness Pack {e(p.case_id)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 14px;color:#1f2937}}h1{{font-size:22px}}
table{{border-collapse:collapse;width:100%;margin:8px 0 16px}}th,td{{border:1px solid #d1d5db;padding:6px 8px;text-align:left;font-size:14px}}
th{{background:#f3f4f6;width:38%}}.label{{background:#fef3c7;border:1px solid #f59e0b;padding:8px;border-radius:6px}}
.empty{{color:#6b7280;font-style:italic}}@media print{{button{{display:none}}}}</style></head><body>
<h1>Housing Readiness Pack — case {e(p.case_id)} (v{p.version})</h1>
<p class="label"><b>Readiness summary — not a loan approval.</b> {e(p.label)}</p>
<h2>Zameen</h2>{table(p.land, "Abhi zameen ki jaankari nahi")}<h2>Yojana</h2>{table(p.scheme, "Abhi yojana jaanch nahi hui")}
<h2>Kharcha (indicative)</h2>{table(p.cost, "Abhi ghar ka prakar nahi chuna — kharcha baaki")}
<h2>Paise ka plan (assumption)</h2>{table(p.cash, "Paise ka plan ghar aur yojana chunne ke baad banega")}<h2>Documents</h2><ul>{docs}</ul>
<h2>Kist chukane ke saadhan (sirf family ke bataye)</h2><ul>{repay}</ul>
<p>Sahmati: {e(consent)}</p>
<button onclick="print()">Print</button></body></html>"""
