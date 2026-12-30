"""The submission service: the public endpoints providers and visitors use, and the owner's, behind nginx's password.

    uvicorn --factory finops_submit.app:create_app --host 0.0.0.0 --port 8000

nginx passes /sarfeh/api/<path> here as /<path> (deploy/sarfeh-site/site.conf). Admin requests carry the
X-Sarfeh-Admin header nginx adds after the password check; without the right one (the state's admin-secret file) they
are refused, since other projects' containers can reach this one on the shared Docker network. Settings come from
the environment: SARFEH_STATE_DIR (the reader's state folder), SARFEH_WWW_DIR (the site's files: prices.json and
changes.json are rewritten there on approval, and experiences.json when the owner decides on a customer's
experience), SARFEH_PUBLIC_URL (https://pendarsolutions.ir/sarfeh). See docs/provider-submissions.md and
docs/customer-experiences.md.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from . import experience, notify
from .catalog import diff, to_rows
from .form import PROVIDER_ID, FormError, email_matches_website, suggest_provider_id, validate
from .sheet import MAX_BYTES, TRAFFIC_MODES, Unreadable, read, template
from .store import Store
from .textcheck import flags

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import price_feed  # noqa: E402
import read_health  # noqa: E402
import refresh_prices as rp  # noqa: E402

log = logging.getLogger("finops_submit")


@dataclass
class Settings:
    state_dir: Path
    www_dir: Path
    public_url: str = "https://pendarsolutions.ir/sarfeh"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(Path(os.environ.get("SARFEH_STATE_DIR", "/state")), Path(os.environ.get("SARFEH_WWW_DIR", "/www")),
                   os.environ.get("SARFEH_PUBLIC_URL", "https://pendarsolutions.ir/sarfeh").rstrip("/"))

    @property
    def state_path(self) -> Path:
        return self.state_dir / "prices-state.json"


class Limiter:
    """At most `n` requests per address in `window` seconds, in memory (one process; a restart forgets)."""

    def __init__(self, n: int, window: float) -> None:
        self.n, self.window = n, window
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.n:
                raise HTTPException(429, _msg("درخواست‌ها زیاد شد؛ کمی بعد دوباره امتحان کنید.",
                                              "Too many requests; please try again a little later."))
            q.append(now)


def _msg(fa: str, en: str) -> dict[str, str]:
    return {"message_fa": fa, "message_en": en}


def _client(request: Request) -> str:
    """The visitor's address: the edge proxy sets X-Forwarded-For to it (replacing what the visitor sent)."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0] or request.headers.get("cf-connecting-ip", "")
    return forwarded.strip() or (request.client.host if request.client else "?")


class Approve(BaseModel):
    provider_id: str


class Reject(BaseModel):
    note: str = ""


class ProviderReply(BaseModel):
    text: str = ""


#: what the owner's Telegram message calls each flag (finops_submit.textcheck)
FLAG_FA = {"word": "واژه‌ی فهرست", "accusation": "اتهام", "link": "لینک", "contact": "راه تماس"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.state_dir)
    experiences = experience.Experiences(settings.state_dir)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings, app.state.store, app.state.experiences = settings, store, experiences
    previews, sends, verifies = Limiter(60, 3600), Limiter(6, 3600), Limiter(30, 3600)
    # a customer writes a few experiences at most; a provider may have several to answer
    notes, answers = Limiter(5, 3600), Limiter(20, 3600)
    if settings.www_dir.is_dir() and not (settings.www_dir / "experiences.json").exists():
        experiences.write_public(settings.www_dir)  # the price page reads it from its first day
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(settings.public_url))
    approving = threading.Lock()
    template_bytes: list[bytes] = []

    async def upload(file: UploadFile) -> bytes:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, _msg("فایل بزرگ‌تر از ۶۰ کیلوبایت است.", "The file is larger than 60 KB."))
        return data

    def admin(request: Request) -> None:
        secret_file = settings.state_dir / "admin-secret"
        secret = secret_file.read_text(encoding="utf-8").strip() if secret_file.exists() else ""
        given = request.headers.get("x-sarfeh-admin", "")
        if not secret or not hmac.compare_digest(given.encode(), secret.encode()):
            raise HTTPException(403, _msg("دسترسی ندارید.", "Not allowed."))
        sent_from = request.headers.get("origin")
        if request.method in ("POST", "PUT") and sent_from and sent_from != origin:
            raise HTTPException(403, _msg("از این صفحه پذیرفته نیست.", "Not accepted from this page."))

    # ------------------------------------------------------------------------------------------- public

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/template.xlsx")
    def get_template() -> Response:
        if not template_bytes:
            template_bytes.append(template())
        return Response(template_bytes[0], media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="sarfeh-prices-template.xlsx"'})

    @app.post("/preview")
    async def preview(request: Request, file: UploadFile = File(...), traffic_mode: str = Form("unlimited")) -> Any:
        previews.check(_client(request))
        if traffic_mode not in TRAFFIC_MODES:
            traffic_mode = "unlimited"
        data = await upload(file)
        try:
            return read(data, file.filename or "", traffic_mode).as_dict()
        except Unreadable as exc:
            raise HTTPException(400, _msg(exc.message_fa, exc.message_en)) from exc

    @app.post("/submissions", status_code=201)
    async def submit(request: Request, file: UploadFile = File(...), data: str = Form(...)) -> Any:
        sends.check(_client(request))
        try:
            form = validate(json.loads(data))
        except (ValueError, TypeError) as exc:
            errors = exc.errors if isinstance(exc, FormError) else [
                {"field": "", **_msg("داده فرم خوانا نیست.", "The form data isn't readable.")}]
            return JSONResponse({"detail": {"errors": errors}}, status_code=422)
        content = await upload(file)
        try:
            sheet = read(content, file.filename or "", form["terms"]["traffic_mode"])
        except Unreadable as exc:
            raise HTTPException(400, _msg(exc.message_fa, exc.message_en)) from exc
        if sheet.errors:
            return JSONResponse({"detail": {"errors": [e.as_dict() for e in sheet.errors]}}, status_code=422)
        verify = notify.email_configured(settings.state_dir)
        sub, token = store.create(form, sheet.plans, [w.as_dict() for w in sheet.warnings], file.filename or "file",
                                  content, suggest_provider_id(form["company"]), verify=verify)
        email_sent = False
        if token:
            link = f"{settings.public_url}/api/verify?token={token}"
            subject, body = notify.verify_email(form["contact"]["name"], form["company"]["name_fa"], link)
            email_sent = notify.send_email(settings.state_dir, form["contact"]["email"], subject, body)
            if not email_sent:  # the mail server failed: don't leave it waiting for a link that never came
                store.unverify_to_pending(sub["id"])
        if not email_sent:
            _tell_owner(settings, form, len(sheet.plans), confirmed=False)
        return {"id": sub["id"], "status": "unverified" if email_sent else "pending", "email_sent": email_sent}

    @app.get("/verify")
    def verify_link(request: Request, token: str = "") -> RedirectResponse:
        verifies.check(_client(request))
        sub = store.verify(token) if token else None
        if sub:
            _tell_owner(settings, sub["form"], len(sub["plans"]), confirmed=True)
        return RedirectResponse(f"{settings.public_url}/submit/?verified={1 if sub else 0}", status_code=303)

    @app.post("/experiences", status_code=201)
    async def write_experience(request: Request) -> Any:
        """A customer's experience of a provider (finops_submit.experience): kept for the owner, never shown unread."""
        sent_from = request.headers.get("origin")
        if sent_from and sent_from != origin:
            raise HTTPException(403, _msg("از این صفحه پذیرفته نیست.", "Not accepted from this page."))
        address = _client(request)
        notes.check(address)
        try:
            raw = json.loads(await request.body())
        except ValueError:
            raw = None
        if isinstance(raw, dict) and raw.get("website"):
            # a field no person sees, filled in: a robot. It gets the same answer as a person, and nothing is kept.
            return {"status": "pending"}
        snap = rp.snapshot_from(rp._load_state(settings.state_path), datetime.now(UTC))
        try:
            form = experience.validate(raw, set(snap.policy["providers"]) & set(snap.providers))
        except FormError as exc:
            return JSONResponse({"detail": {"errors": exc.errors}}, status_code=422)
        who = experiences.address_hash(address)
        if experiences.already(who, form["provider_id"]):
            raise HTTPException(409, _msg("از این نشانی به‌تازگی تجربه‌ای برای این ارائه‌دهنده ثبت شده است.",
                                          "An experience of this provider was sent from this address recently."))
        exp = experiences.create(form, who)
        provider = snap.providers[form["provider_id"]]
        found = "، ".join(FLAG_FA[f] for f in exp["flags"]) or "چیزی پیدا نشد"
        notify.notify_owner(
            settings.state_dir,
            f"تجربه‌ی تازه در صرفه، منتظر خواندن شما\nدرباره‌ی: {provider.name_fa or provider.name_en}\n"
            f"از: {form['name']}\nفیلتر: {found}\n\n«{form['text']}»",
            ("خواندن و تصمیم", f"{settings.public_url}/admin/?experience={exp['id']}"))
        return {"status": "pending"}

    @app.post("/experiences/{eid}/reply", status_code=201)
    async def answer_experience(eid: str, request: Request) -> Any:
        """A provider's answer to a published experience: it waits for the owner too."""
        sent_from = request.headers.get("origin")
        if sent_from and sent_from != origin:
            raise HTTPException(403, _msg("از این صفحه پذیرفته نیست.", "Not accepted from this page."))
        answers.check(_client(request))
        try:
            raw = json.loads(await request.body())
        except ValueError:
            raw = None
        if isinstance(raw, dict) and raw.get("website"):
            return {"status": "pending"}
        exp = experiences.get(eid)
        if exp is None or exp["status"] != "approved":
            raise HTTPException(404, _msg("این تجربه پیدا نشد.", "No such experience."))
        try:
            answer = experience.validate_reply(raw)
        except FormError as exc:
            return JSONResponse({"detail": {"errors": exc.errors}}, status_code=422)
        snap = rp.snapshot_from(rp._load_state(settings.state_path), datetime.now(UTC))
        provider = snap.providers.get(exp["provider_id"])
        answer["email_at_website"] = experience.email_at(answer["email"], getattr(provider, "website", None))
        answer["flags"] = flags(answer["name"], answer["text"], state_dir=settings.state_dir)
        answer["sent_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        experiences.reply_waiting(eid, answer)
        named = (provider.name_fa or provider.name_en) if provider else exp["provider_id"]
        at_site = "ایمیل از دامنه‌ی خود ارائه‌دهنده است" if answer["email_at_website"] else "ایمیل از دامنه‌ی ارائه‌دهنده نیست"
        notify.notify_owner(
            settings.state_dir,
            f"پاسخ ارائه‌دهنده به یک تجربه در صرفه، منتظر خواندن شما\n"
            f"درباره‌ی: {named}\n"
            f"از: {answer['name']} ({answer['email']})\n{at_site}\n\n«{answer['text']}»",
            ("خواندن و تصمیم", f"{settings.public_url}/admin/?experience={eid}"))
        return {"status": "pending"}

    # -------------------------------------------------------------------------------------------- admin

    @app.get("/admin/experiences", dependencies=[Depends(admin)])
    def list_experiences() -> Any:
        return {"experiences": experiences.all()}

    @app.post("/admin/experiences/{eid}/{decision}", dependencies=[Depends(admin)])
    def decide_experience(eid: str, decision: str) -> Any:
        status = {"approve": "approved", "reject": "rejected", "remove": "removed"}.get(decision)
        if status is None or experiences.get(eid) is None:
            raise HTTPException(404, _msg("این تجربه پیدا نشد.", "No such experience."))
        if not experiences.decide(eid, status):
            raise HTTPException(409, _msg("وضعیت این تجربه عوض شده؛ صفحه را تازه کنید.",
                                          "This experience has changed; reload the page."))
        experiences.write_public(settings.www_dir)
        return {"status": status}

    @app.post("/admin/experiences/{eid}/reply/{decision}", dependencies=[Depends(admin)])
    def decide_reply(eid: str, decision: str) -> Any:
        """Publish the provider's answer that waits under an experience, or drop it."""
        if decision not in ("publish", "discard"):
            raise HTTPException(404, _msg("این تجربه پیدا نشد.", "No such experience."))
        done = experiences.publish_reply(eid) if decision == "publish" else experiences.reply_waiting(eid, None)
        if not done:
            raise HTTPException(409, _msg("پاسخی منتظر نیست؛ صفحه را تازه کنید.", "No answer is waiting; reload the page."))
        experiences.write_public(settings.www_dir)
        return {"reply": (experiences.get(eid) or {}).get("reply")}

    @app.put("/admin/experiences/{eid}/reply", dependencies=[Depends(admin)])
    def reply_to_experience(eid: str, body: ProviderReply) -> Any:
        """The provider's answer, put under the experience by the owner, who knows it came from the provider."""
        text = " ".join(body.text.split())
        if len(text) > experience.REPLY_MAX:
            raise HTTPException(400, _msg("پاسخ از ۶۰۰ حرف بیشتر است.", "The answer is longer than 600 characters."))
        if not experiences.reply(eid, text or None):
            raise HTTPException(409, _msg("فقط زیر تجربه‌ی منتشرشده می‌شود پاسخ گذاشت.",
                                          "An answer can only go under a published experience."))
        experiences.write_public(settings.www_dir)
        return {"reply": text or None}

    @app.get("/admin/status", dependencies=[Depends(admin)])
    def status() -> Any:
        state = rp._load_state(settings.state_path)
        snap = rp.snapshot_from(state, datetime.now(UTC))
        health = read_health.summary(read_health.load(read_health.path_for(settings.state_path)))
        return {"email_configured": notify.email_configured(settings.state_dir),
                "owner_alerts_configured": (settings.state_dir / "admin-notify.json").exists(),
                "providers": [{"id": pid, "name_fa": p.name_fa or p.name_en, "name_en": p.name_en,
                               "read_automatically": pid in rp.ADAPTERS}
                              for pid, p in sorted(snap.providers.items()) if pid in snap.policy["providers"]],
                # each provider read from its own page: when its prices on the page were read, and its failing run
                "reads": [{"id": pid, "read_on": (state["providers"].get(pid) or {}).get("read_on"),
                           "from_file": (state["providers"].get(pid) or {}).get("from_file"),
                           **{k: health.get(pid, {}).get(k) for k in ("last_ok", "run", "count", "since",
                                                                      "last_error")}}
                          for pid in rp.ADAPTERS]}

    @app.get("/admin/submissions", dependencies=[Depends(admin)])
    def list_submissions() -> Any:
        snap = rp.snapshot_from(rp._load_state(settings.state_path), datetime.now(UTC))
        return {"submissions": [_summary(s, snap) for s in store.all()]}

    @app.get("/admin/submissions/{sid}", dependencies=[Depends(admin)])
    def detail(sid: str, provider_id: str | None = None) -> Any:
        sub = store.get(sid)
        if sub is None:
            raise HTTPException(404, _msg("این درخواست پیدا نشد.", "No such request."))
        snap = rp.snapshot_from(rp._load_state(settings.state_path), datetime.now(UTC))
        pid = provider_id if provider_id and PROVIDER_ID.match(provider_id) else sub["provider_id"]
        current = snap.provider_items(pid) if pid in snap.policy["providers"] else []
        return {**_summary(sub, snap), "provider_id": pid, "terms": sub["form"]["terms"], "note": sub["form"]["note"],
                "admin_note": sub["admin_note"], "plans": sub["plans"], "warnings": sub["warnings"],
                "file_name": sub["file_name"], "result": sub["result"],
                "email_matches_website": email_matches_website(sub["form"]),
                "diff": diff(sub["plans"], current, pid, pid in snap.providers)}

    @app.post("/admin/submissions/{sid}/approve", dependencies=[Depends(admin)])
    def approve(sid: str, body: Approve) -> Any:
        pid = body.provider_id.strip().lower()
        if not PROVIDER_ID.match(pid):
            raise HTTPException(400, _msg("شناسه ارائه‌دهنده فقط حروف کوچک انگلیسی و رقم، با حرف شروع شود.",
                                          "The provider id must be lowercase letters and digits, starting with a letter."))
        with approving:
            sub = store.get(sid)
            if sub is None:
                raise HTTPException(404, _msg("این درخواست پیدا نشد.", "No such request."))
            if sub["status"] in ("approved", "rejected"):
                raise HTTPException(409, _msg("درباره این درخواست قبلاً تصمیم گرفته شده.", "This request was already decided."))
            result = _apply(settings, sub, pid)
            store.decide(sid, "approved", provider_id=pid, result=result)
        contact, company = sub["form"]["contact"], sub["form"]["company"]
        subject, text = notify.approved_email(contact["name"], company["name_fa"], f"{settings.public_url}/prices/")
        notify.send_email(settings.state_dir, contact["email"], subject, text)
        return {"status": "approved", **result}

    @app.post("/admin/submissions/{sid}/reject", dependencies=[Depends(admin)])
    def reject(sid: str, body: Reject) -> Any:
        sub = store.get(sid)
        if sub is None:
            raise HTTPException(404, _msg("این درخواست پیدا نشد.", "No such request."))
        note = " ".join(body.note.split())[:2000]
        if not store.decide(sid, "rejected", admin_note=note or None):
            raise HTTPException(409, _msg("درباره این درخواست قبلاً تصمیم گرفته شده.", "This request was already decided."))
        contact, company = sub["form"]["contact"], sub["form"]["company"]
        subject, text = notify.rejected_email(contact["name"], company["name_fa"], note or "-",
                                              f"{settings.public_url}/submit/")
        return {"status": "rejected", "email_sent": notify.send_email(settings.state_dir, contact["email"], subject, text)}

    return app


def _summary(sub: dict[str, Any], snap: Any) -> dict[str, Any]:
    return {"id": sub["id"], "status": sub["status"], "created_at": sub["created_at"],
            "verified_at": sub["verified_at"], "decided_at": sub["decided_at"], "company": sub["form"]["company"],
            "contact": sub["form"]["contact"], "plans_count": len(sub["plans"]), "provider_id": sub["provider_id"],
            "provider_exists": sub["provider_id"] in snap.providers}


def _tell_owner(settings: Settings, form: dict[str, Any], plans: int, *, confirmed: bool) -> None:
    c = form["company"]
    state = "ایمیلش تأیید شد" if confirmed else "ایمیلش تأیید نشده"
    notify.notify_owner(settings.state_dir, f"درخواست تازه ثبت قیمت در صرفه: {c['name_fa']} ({c['website']})، "
                                            f"{plans} پلن، {state}.\n{settings.public_url}/admin/")


def _apply(settings: Settings, sub: dict[str, Any], pid: str) -> dict[str, Any]:
    """Put an approved submission on the price page: into the reader's state, the page's files and the price service."""
    submitted = datetime.fromisoformat(sub["created_at"])
    try:
        rows = to_rows(sub["form"], sub["plans"], pid, submitted, sub["id"])
    except (ValueError, ArithmeticError, KeyError) as exc:
        log.exception("submission %s can't be turned into rows", sub["id"])
        raise HTTPException(400, _msg("این درخواست را نمی‌شود به ردیف قیمت تبدیل کرد.",
                                      f"This request can't be turned into price rows ({type(exc).__name__}).")) from exc
    now = datetime.now(UTC)
    feed_path = settings.state_path.with_name("price-changes.json")
    with rp.state_lock(settings.state_path):
        state = rp._load_state(settings.state_path)
        feed = price_feed.load(feed_path)
        event = rp.apply_submission(state, pid, rows["items"], at=now, read_on=submitted,
                                    source_url=rows["source_url"], provider=rows["provider"], policy=rows["policy"],
                                    billing_rules=rows["billing_rules"])
        rp.save_state(state, settings.state_path)
        joined = rp.joined(feed, state, now)
        price_feed.add(feed, joined + ([event] if event else []))
        price_feed.save(feed_path, feed)
        rp.write_outputs(state, feed, settings.www_dir / "prices.json", now)
    published = []
    if settings.state_path.with_name("publish.json").exists():
        # the mirrors can take a while (the edge proxy gives a request 30 seconds), and every scheduled read sends the
        # catalog again, so the page doesn't wait for them
        threading.Thread(target=_publish, args=(settings, state, now), daemon=True).start()
        published = ["price service: sending in the background; every scheduled read sends it again"]
    shown = event or next((e for e in joined if e["provider_id"] == pid), None)
    counts = {k: len(shown[k]) for k in ("new", "changed", "removed")} if shown else None
    return {"provider_id": pid, "plans": len(rows["items"]), "event": counts, "published": published}


def _publish(settings: Settings, state: dict[str, Any], now: datetime) -> None:
    try:
        for line in rp.publish_if_set_up(state, settings.state_path, now):
            log.info("published to %s", line)
    except Exception:  # noqa: BLE001 - a background send must never take the service down
        log.exception("publishing the catalog failed; the next scheduled read sends it again")
