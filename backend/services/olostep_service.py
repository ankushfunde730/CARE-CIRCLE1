"""
Official Olostep API integration service for The Care Circle.

Uses the official `olostep` Python SDK (`pip install olostep`):
- Web Search (`client.searches.create`)
- Web Scraping (`client.scrapes.create`)
- Source-based Answers (`client.answers.create`)

Security & trust guarantees:
- Reads `OLOSTEP_API_KEY` exclusively on the backend. Never exposes key material.
- Sanitizes outbound queries so private medical info, resident names, phones, emails,
  and OTPs are never sent to external search providers.
- Validates target URLs for scraping (public http/https only; blocks private/loopback IPs).
- Caches responses in SQLite (`research_cache`) to minimize unnecessary API credit spend.
- Prefers official hospital and government domains (.gov.in, .nic.in, .edu.in, etc.).
- Tags all external web text as untrusted input with retrieval timestamp and source URL.
- Never fabricates contact details, bed availability, ambulance availability, or booking slots.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import ipaddress
import json
import re
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus, urlparse

from sqlalchemy.orm import Session

try:
    from olostep import Olostep, RetryStrategy
    from olostep.errors import (
        Olostep_APIConnectionError,
        Olostep_BaseError,
        OlostepClientError_NoAPIKey,
        OlostepClientError_RequestValidationFailed,
        OlostepClientError_Timeout,
        OlostepServerError_AuthFailed,
        OlostepServerError_BaseError,
        OlostepServerError_BlacklistedDomain,
        OlostepServerError_CreditsExhausted,
        OlostepServerError_RequestUnprocessable,
    )

    OLOSTEP_SDK_AVAILABLE = True
except Exception:  # pragma: no cover - defensive fallback if SDK missing
    OLOSTEP_SDK_AVAILABLE = False
    Olostep = None  # type: ignore

from app.config import settings
from app.models import OlostepResearchLog, ResearchCache, User
from app.services.hospital_service import get_nearby_hospitals

OFFICIAL_DOMAIN_SUFFIXES = (
    ".gov.in",
    ".nic.in",
    ".edu.in",
    ".ac.in",
    ".gov",
    "who.int",
    "nhp.gov.in",
    "mohfw.gov.in",
    "socialjustice.gov.in",
    "elderline.dosje.gov.in",
    "aiimsnagpur.edu.in",
    "gmcnagpur.org",
    "nagpur.gov.in",
    "wockhardthospitals.com",
    "kimskingsway.com",
    "orangecityhospital.com",
)

# Phrases that must never leak into external web queries
# Emails, phones, and OTPs run FIRST so name stripping doesn't leave partial "@domain" fragments!
_SENSITIVE_TERMS = [
    r"[\w.+-]+@[\w-]+\.[\w.-]+",
    r"\+?\d[\d\-\s]{7,}\d",
    r"\botp\b\s*[:=]?\s*\d{4,6}",
    r"\b\d{6}\b",
    r"\brajesh\s*rao\b",
    r"\brajesh\b",
    r"\banjali\s*rao\b",
    r"\bamit\s*sharma\b",
    r"\bsunita\s*patil\b",
    r"\bmeera\s*deshmukh\b",
    r"\bplot\s*14\b",
    r"\bdharampeth\s+extension\b",
    r"\bmy\s+(bp|blood\s+pressure|sugar|diabetes|hypertension|medical\s+notes?|report|prescription)\b",
]

_PHONE_PATTERN = re.compile(r"(?:\+91[\s\-]?)?(?:0?\d{2,4}[\s\-]?\d{6,8}|[6-9]\d{4}[\s\-]?\d{5})")
_ADDRESS_PATTERN = re.compile(
    r"(?:Plot\s*No\.?|Address\s*:|Road|Square|Marg|Nagar|MIHAN|Colony|Pin|Maharashtra|Nagpur)[^.\n]{10,140}",
    re.IGNORECASE,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def is_olostep_configured() -> bool:
    return bool(OLOSTEP_SDK_AVAILABLE and settings.OLOSTEP_API_KEY)


def get_olostep_status() -> dict[str, Any]:
    """Safe status readout — never returns or logs API key characters."""
    return {
        "sdk_installed": OLOSTEP_SDK_AVAILABLE,
        "api_key_configured": bool(settings.OLOSTEP_API_KEY),
        "ready": is_olostep_configured(),
        "cache_ttl_hours": settings.OLOSTEP_CACHE_TTL_HOURS,
        "timeout_seconds": settings.OLOSTEP_TIMEOUT_SECONDS,
        "capabilities": ["search", "scrape", "answers", "cache"],
    }


def sanitize_public_query(raw_query: str) -> str:
    """Removes potential personal/medical identifiers before sending queries externally."""
    cleaned = raw_query.strip()
    for pattern in _SENSITIVE_TERMS:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:240]


def validate_public_url(url: str) -> tuple[bool, str]:
    """Blocks non-HTTP(S) schemes and private/loopback/link-local hosts (SSRF guard)."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Invalid URL format."
    if parsed.scheme not in ("http", "https"):
        return False, "Only public http:// or https:// URLs may be scraped."
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return False, "Private or local addresses are blocked."
    try:
        addr_info = socket.getaddrinfo(host, None)
        for info in addr_info:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False, "Target host resolves to a non-public IP address."
    except socket.gaierror:
        # Allow DNS failure to be handled cleanly by Olostep or caller without crashing
        pass
    except Exception:
        return False, "Could not verify URL safety."
    return True, url.strip()


def _is_official_domain(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    if any(host.endswith(suffix) or suffix in host for suffix in OFFICIAL_DOMAIN_SUFFIXES):
        return True
    if "hospital" in host or "clinic" in host or "health" in host:
        return host.endswith(".org") or host.endswith(".edu.in") or host.endswith(".gov.in")
    return False


def _clean_untrusted_text(text: str, max_len: int = 800) -> str:
    """Strips control chars, HTML tags, noisy markdown links/bullets, and truncates safely."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", str(text))
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    # Convert markdown links [Label](url) -> Label (removes noisy URLs from snippets)
    cleaned = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*_`]+", " ", cleaned)
    cleaned = re.sub(r"(?:^|\s)[+\-•|]+(?=\s)", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def _make_cache_key(query_type: str, query: str, location: str = "") -> str:
    raw = f"{query_type}|{location.strip().lower()}|{query.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_cached(db: Session, cache_key: str) -> dict[str, Any] | None:
    now = _utcnow()
    row = (
        db.query(ResearchCache)
        .filter(ResearchCache.cache_key == cache_key)
        .first()
    )
    if not row:
        return None
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        return None
    try:
        data = json.loads(row.payload_json)
        data["cached"] = True
        data["retrieved_at"] = (
            row.retrieved_at.replace(tzinfo=timezone.utc).isoformat()
            if row.retrieved_at.tzinfo is None
            else row.retrieved_at.isoformat()
        )
        return data
    except Exception:
        return None


def _save_cache(
    db: Session,
    cache_key: str,
    query_type: str,
    query: str,
    location: str,
    payload: dict[str, Any],
    sources: list[str],
    credits_consumed: int = 0,
):
    now = _utcnow()
    expires = now + timedelta(hours=max(1, settings.OLOSTEP_CACHE_TTL_HOURS))
    existing = db.query(ResearchCache).filter(ResearchCache.cache_key == cache_key).first()
    serialized = json.dumps(payload, default=str)
    src_json = json.dumps(sources[:20], default=str)
    if existing:
        existing.payload_json = serialized
        existing.source_urls_json = src_json
        existing.credits_consumed = credits_consumed
        existing.retrieved_at = now
        existing.expires_at = expires
    else:
        db.add(
            ResearchCache(
                cache_key=cache_key,
                query_type=query_type,
                query=query,
                location=location,
                payload_json=serialized,
                source_urls_json=src_json,
                credits_consumed=credits_consumed,
                retrieved_at=now,
                expires_at=expires,
            )
        )
    db.flush()


def _log_research(
    db: Session,
    *,
    user: User | None,
    elderly_id: int | None,
    agent_name: str,
    research_type: str,
    query: str,
    location: str,
    status: str,
    sources: list[dict[str, Any] | str],
    summary: str,
    results: dict[str, Any],
    error_message: str = "",
):
    row = OlostepResearchLog(
        user_id=user.id if user else None,
        elderly_id=elderly_id,
        agent_name=agent_name,
        research_type=research_type,
        query=query[:400],
        location=location[:80],
        status=status,
        source_count=len(sources),
        summary=summary[:1000],
        sources_json=json.dumps(sources[:15], default=str),
        results_json=json.dumps(results, default=str)[:8000],
        error_message=error_message[:400],
        retrieved_at=_utcnow(),
    )
    db.add(row)
    db.flush()
    return row.id


def _create_client():
    retry = RetryStrategy(max_retries=1, initial_delay=0.5)
    return Olostep(api_key=settings.OLOSTEP_API_KEY, retry_strategy=retry)


def _run_sync_call(fn):
    """Safely executes sync Olostep SDK methods even if called inside an active event loop."""
    try:
        asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(fn).result(timeout=max(5, settings.OLOSTEP_TIMEOUT_SECONDS))
    except RuntimeError:
        return fn()


def _classify_olostep_error(exc: Exception) -> tuple[str, str]:
    if not OLOSTEP_SDK_AVAILABLE:
        return "sdk_unavailable", "The Olostep Python SDK is not installed on the backend."
    if isinstance(exc, OlostepClientError_NoAPIKey):
        return "not_configured", "OLOSTEP_API_KEY is not configured on the backend server."
    if isinstance(exc, OlostepServerError_AuthFailed):
        return "invalid_api_key", "Olostep rejected the API key. Check OLOSTEP_API_KEY in backend/.env."
    if isinstance(exc, OlostepServerError_CreditsExhausted):
        return "credits_exhausted", "Olostep API credits are exhausted. Please review your Olostep billing."
    if isinstance(exc, (OlostepClientError_Timeout, Olostep_APIConnectionError, TimeoutError)):
        return "timeout_or_network", "Olostep search timed out or could not reach the web service."
    if isinstance(exc, OlostepServerError_BlacklistedDomain):
        return "blocked_domain", "The requested website cannot be scraped due to domain restrictions."
    if isinstance(exc, (OlostepClientError_RequestValidationFailed, OlostepServerError_RequestUnprocessable)):
        return "invalid_request", "The web research request could not be processed."
    if isinstance(exc, (OlostepServerError_BaseError, Olostep_BaseError)):
        return "error", "Olostep encountered an upstream error. Please try again shortly."
    return "error", f"Web research temporarily unavailable ({type(exc).__name__})."


def _normalize_links(raw_links: list[Any]) -> list[dict[str, Any]]:
    items = []
    seen = set()
    for link in raw_links or []:
        if isinstance(link, dict):
            get_field = link.get
        else:
            def get_field(k: str, default: Any = None, _obj: Any = link) -> Any:
                return getattr(_obj, k, default)

        url = str(get_field("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        title = _clean_untrusted_text(get_field("title") or url, 180)
        snippet = _clean_untrusted_text(get_field("description") or get_field("snippet") or "", 400)
        markdown = _clean_untrusted_text(get_field("markdown_content") or "", 1400)
        items.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet,
                "markdown_excerpt": markdown[:600] if markdown else "",
                "is_official": _is_official_domain(url),
                "content_trust": "external_untrusted_web_source",
            }
        )
    # Prefer official hospital & government domains first
    items.sort(key=lambda x: (0 if x["is_official"] else 1))
    return items


# ---------------------------------------------------------------------------
# A. Core Web Search, B. Web Scrape, C. Source-based Answers
# ---------------------------------------------------------------------------

def search_web(
    db: Session,
    query: str,
    *,
    location: str = "",
    limit: int = 6,
    include_domains: list[str] | None = None,
    scrape_markdown: bool = False,
    force_refresh: bool = False,
    cache_type: str = "web_search",
) -> dict[str, Any]:
    safe_query = sanitize_public_query(query)
    if not safe_query:
        return {
            "status": "invalid_request",
            "source_mode": "unavailable",
            "query": "",
            "links": [],
            "retrieved_at": _utcnow().isoformat(),
            "error": "Query could not be processed after removing private details.",
        }

    cache_key = _make_cache_key(
        f"{cache_type}:md={int(scrape_markdown)}:lim={limit}",
        safe_query,
        location,
    )
    if not force_refresh:
        cached = _get_cached(db, cache_key)
        if cached:
            cached["status"] = "cached"
            return cached

    if not is_olostep_configured():
        return {
            "status": "not_configured",
            "source_mode": "olostep_not_configured",
            "query": safe_query,
            "location": location,
            "links": [],
            "credits_consumed": 0,
            "retrieved_at": _utcnow().isoformat(),
            "error": "Olostep live web search is not configured yet (set OLOSTEP_API_KEY in backend/.env).",
            "cached": False,
        }

    try:
        def _call():
            client = _create_client()
            scrape_opts = {"formats": ["markdown"], "timeout": 15} if scrape_markdown else None
            return client.searches.create(
                query=safe_query,
                limit=max(1, min(limit, 12)),
                include_domains=include_domains,
                scrape_options=scrape_opts,
            )

        res = _run_sync_call(_call)
        links = _normalize_links(getattr(res, "links", []) or [])
        credits = int(getattr(res, "credits_consumed", 0) or 0)
        retrieved_at = _utcnow().isoformat()
        payload = {
            "status": "success",
            "source_mode": "olostep_live_search",
            "search_id": getattr(res, "id", ""),
            "query": safe_query,
            "location": location,
            "links": links,
            "credits_consumed": credits,
            "retrieved_at": retrieved_at,
            "cached": False,
            "content_trust": "external_untrusted_web_source",
        }
        _save_cache(
            db,
            cache_key=cache_key,
            query_type=cache_type,
            query=safe_query,
            location=location,
            payload=payload,
            sources=[l["url"] for l in links],
            credits_consumed=credits,
        )
        return payload
    except Exception as exc:
        code, msg = _classify_olostep_error(exc)
        return {
            "status": code,
            "source_mode": "olostep_unavailable",
            "query": safe_query,
            "location": location,
            "links": [],
            "credits_consumed": 0,
            "retrieved_at": _utcnow().isoformat(),
            "error": msg,
            "cached": False,
        }


def scrape_url(
    db: Session,
    url: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    ok, validated_or_err = validate_public_url(url)
    if not ok:
        return {
            "status": "blocked_url",
            "source_mode": "blocked",
            "url": url,
            "markdown_content": "",
            "retrieved_at": _utcnow().isoformat(),
            "error": validated_or_err,
        }
    target_url = validated_or_err
    cache_key = _make_cache_key("web_scrape", target_url)
    if not force_refresh:
        cached = _get_cached(db, cache_key)
        if cached:
            cached["status"] = "cached"
            return cached

    if not is_olostep_configured():
        return {
            "status": "not_configured",
            "source_mode": "olostep_not_configured",
            "url": target_url,
            "markdown_content": "",
            "retrieved_at": _utcnow().isoformat(),
            "error": "Olostep live scraping is not configured (set OLOSTEP_API_KEY in backend/.env).",
            "cached": False,
        }

    try:
        def _call():
            client = _create_client()
            return client.scrapes.create(
                url_to_scrape=target_url,
                formats=["markdown"],
                remove_images=True,
            )

        res = _run_sync_call(_call)
        md = _clean_untrusted_text(getattr(res, "markdown_content", "") or "", max_len=2500)
        credits = int(getattr(res, "credits_consumed", 0) or 0)
        payload = {
            "status": "success",
            "source_mode": "olostep_live_scrape",
            "scrape_id": getattr(res, "id", ""),
            "url": target_url,
            "is_official": _is_official_domain(target_url),
            "markdown_content": md,
            "credits_consumed": credits,
            "retrieved_at": _utcnow().isoformat(),
            "cached": False,
            "content_trust": "external_untrusted_web_source",
        }
        _save_cache(
            db,
            cache_key=cache_key,
            query_type="web_scrape",
            query=target_url,
            location="",
            payload=payload,
            sources=[target_url],
            credits_consumed=credits,
        )
        return payload
    except Exception as exc:
        code, msg = _classify_olostep_error(exc)
        return {
            "status": code,
            "source_mode": "olostep_unavailable",
            "url": target_url,
            "markdown_content": "",
            "retrieved_at": _utcnow().isoformat(),
            "error": msg,
            "cached": False,
        }


def answer_question(
    db: Session,
    task: str,
    *,
    json_format: dict[str, Any] | None = None,
    location: str = "",
    force_refresh: bool = False,
) -> dict[str, Any]:
    safe_task = sanitize_public_query(task)
    if not safe_task:
        return {
            "status": "invalid_request",
            "source_mode": "unavailable",
            "task": "",
            "answer": "",
            "sources": [],
            "retrieved_at": _utcnow().isoformat(),
            "error": "Question could not be sent externally after privacy filtering.",
        }

    cache_key = _make_cache_key("web_answer", safe_task, location)
    if not force_refresh:
        cached = _get_cached(db, cache_key)
        if cached:
            cached["status"] = "cached"
            return cached

    if not is_olostep_configured():
        return {
            "status": "not_configured",
            "source_mode": "olostep_not_configured",
            "task": safe_task,
            "answer": "",
            "json_content": None,
            "sources": [],
            "retrieved_at": _utcnow().isoformat(),
            "error": "Olostep live source-backed answers are not configured (set OLOSTEP_API_KEY in backend/.env).",
            "cached": False,
        }

    try:
        def _call():
            client = _create_client()
            if json_format:
                return client.answers.create(task=safe_task, json_format=json_format)
            return client.answers.create(task=safe_task)

        res = _run_sync_call(_call)
        jc = getattr(res, "json_content", None)
        sources = [str(s) for s in (getattr(res, "sources", []) or []) if s]
        answer_text = ""
        parsed_jc = jc
        if isinstance(jc, str):
            stripped_jc = jc.strip()
            if stripped_jc.startswith("{"):
                try:
                    parsed_jc = json.loads(stripped_jc)
                except Exception:
                    parsed_jc = jc
        if isinstance(parsed_jc, dict):
            extracted = (
                parsed_jc.get("summary")
                or parsed_jc.get("answer")
                or parsed_jc.get("result")
            )
            if extracted is None:
                # Only serialize dict if it contains meaningful non-empty values
                non_empty = {k: v for k, v in parsed_jc.items() if v not in ("", None, [], {})}
                extracted = json.dumps(non_empty, ensure_ascii=False) if non_empty else ""
            answer_text = _clean_untrusted_text(str(extracted), max_len=1400) if extracted else ""
            jc = parsed_jc
        elif parsed_jc is not None:
            answer_text = _clean_untrusted_text(str(parsed_jc), max_len=1400)

        if not answer_text:
            return {
                "status": "empty_answer",
                "source_mode": "olostep_empty",
                "task": safe_task,
                "answer": "",
                "json_content": jc,
                "sources": [],
                "retrieved_at": _utcnow().isoformat(),
                "error": "No clear web-backed answer was found for that question.",
                "cached": False,
            }

        payload = {
            "status": "success",
            "source_mode": "olostep_live_answers",
            "answer_id": getattr(res, "id", ""),
            "task": safe_task,
            "answer": answer_text,
            "json_content": jc,
            "sources": [
                {"url": u, "is_official": _is_official_domain(u)}
                for u in sources
            ],
            "retrieved_at": _utcnow().isoformat(),
            "cached": False,
            "content_trust": "external_untrusted_web_source",
        }
        _save_cache(
            db,
            cache_key=cache_key,
            query_type="web_answer",
            query=safe_task,
            location=location,
            payload=payload,
            sources=sources,
            credits_consumed=0,
        )
        return payload
    except Exception as exc:
        code, msg = _classify_olostep_error(exc)
        return {
            "status": code,
            "source_mode": "olostep_unavailable",
            "task": safe_task,
            "answer": "",
            "json_content": None,
            "sources": [],
            "retrieved_at": _utcnow().isoformat(),
            "error": msg,
            "cached": False,
        }


# ---------------------------------------------------------------------------
# Domain Integrations for the 4 LangGraph Agents
# ---------------------------------------------------------------------------

def _extract_contact_fields(text: str) -> tuple[str | None, str | None, list[str]]:
    phones = _PHONE_PATTERN.findall(text or "")
    phone = phones[0].strip() if phones else None
    addr_match = _ADDRESS_PATTERN.search(text or "")
    address = addr_match.group(0).strip() if addr_match else None
    missing = []
    if not phone:
        missing.append("published_phone")
    if not address:
        missing.append("published_address")
    return phone, address, missing


def discover_hospitals(
    db: Session,
    *,
    user: User | None = None,
    elderly_id: int | None = None,
    city: str = "Nagpur",
    query_extra: str = "",
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Emergency Assistance Agent integration:
    Discovers hospitals, official websites, published addresses/contacts & emergency dept info.
    NEVER claims live bed availability or ambulance availability.
    Falls back cleanly to verified public Nagpur directory if Olostep is unavailable.
    """
    clean_city = sanitize_public_query(city) or "Nagpur"
    clean_extra = sanitize_public_query(query_extra)
    query = f"{clean_city} official hospital emergency department address contact number {clean_extra}".strip()
    retrieved_at = _utcnow().isoformat()
    disclaimer = (
        "Public information only. This service does NOT confirm real-time hospital bed availability "
        "or ambulance availability. Dial 108 immediately for ambulance dispatch in India."
    )

    search_res = search_web(
        db,
        query,
        location=clean_city,
        limit=6,
        scrape_markdown=True,
        force_refresh=force_refresh,
        cache_type="hospitals",
    )

    if search_res["status"] in ("success", "cached") and search_res.get("links"):
        hospitals = []
        for idx, link in enumerate(search_res["links"][:6]):
            combined = f"{link.get('snippet', '')} {link.get('markdown_excerpt', '')}"
            phone, address, missing = _extract_contact_fields(combined)
            has_emergency = bool(re.search(r"emergency|casualty|trauma|24\s*[x×/]\s*7", combined, re.I))
            if not has_emergency:
                missing.append("emergency_department_details")
            maps_query = quote_plus(f"{link['title']} {clean_city}")
            hospitals.append(
                {
                    "id": f"olostep-hosp-{idx}",
                    "name": link["title"],
                    "name_hi": link["title"],
                    "address": address or f"Not listed on snippet — verify on official site ({clean_city})",
                    "phone": phone or "",
                    "alt_phone": "",
                    "type": "Emergency Department Listed" if has_emergency else "Hospital Website (verify emergency desk)",
                    "source": f"Olostep live search ({'Official domain' if link['is_official'] else 'Public web'})",
                    "source_url": link["url"],
                    "is_official": link["is_official"],
                    "snippet": link.get("snippet", ""),
                    "missing_fields": missing,
                    "maps_url": f"https://www.google.com/maps/search/?api=1&query={maps_query}",
                    "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={maps_query}",
                    "retrieved_at": search_res["retrieved_at"],
                }
            )
        result = {
            "status": search_res["status"],
            "source_mode": "olostep_live_search",
            "agent_name": "Emergency Assistance Agent",
            "city": clean_city,
            "query": query,
            "ambulance_number": "108",
            "hospitals": hospitals,
            "sources": [{"title": h["name"], "url": h["source_url"], "is_official": h["is_official"]} for h in hospitals],
            "retrieved_at": search_res["retrieved_at"],
            "cached": bool(search_res.get("cached")),
            "disclaimer": disclaimer,
            "note": "Published public details discovered via Olostep. Always verify phone numbers on the official website and dial 108 for emergencies.",
        }
        _log_research(
            db,
            user=user,
            elderly_id=elderly_id,
            agent_name="Emergency Assistance Agent",
            research_type="hospitals",
            query=query,
            location=clean_city,
            status=search_res["status"],
            sources=result["sources"],
            summary=f"Discovered {len(hospitals)} hospital website(s) in {clean_city}.",
            results={"hospitals_count": len(hospitals), "hospitals": hospitals[:4]},
        )
        return result

    # Fallback when Olostep is unconfigured/unavailable: honest labeling!
    fallback_data = get_nearby_hospitals(city=clean_city)
    fallback_hospitals = [
        {
            **h,
            "source_url": h.get("maps_url", ""),
            "is_official": True,
            "missing_fields": ["live_web_refresh_pending"],
            "retrieved_at": retrieved_at,
        }
        for h in fallback_data["hospitals"]
    ] if clean_city.lower() == "nagpur" else []

    err_msg = search_res.get("error") or "Olostep live hospital lookup is unavailable."
    result = {
        "status": search_res["status"],
        "source_mode": "verified_directory_fallback" if fallback_hospitals else "unavailable",
        "agent_name": "Emergency Assistance Agent",
        "city": clean_city,
        "query": query,
        "ambulance_number": "108",
        "center": fallback_data["center"],
        "using_user_location": False,
        "hospitals": fallback_hospitals,
        "sources": [{"title": h["name"], "url": h["source_url"], "is_official": True} for h in fallback_hospitals],
        "retrieved_at": retrieved_at,
        "cached": False,
        "error": err_msg,
        "disclaimer": disclaimer,
        "note": (
            f"Olostep live search status: {err_msg} Showing verified built-in Nagpur public directory. "
            "Emergency calling (108) works independently of web search."
            if fallback_hospitals
            else f"Olostep live search status: {err_msg} No built-in fallback directory exists for {clean_city}. Dial 108 for emergencies."
        ),
    }
    _log_research(
        db,
        user=user,
        elderly_id=elderly_id,
        agent_name="Emergency Assistance Agent",
        research_type="hospitals",
        query=query,
        location=clean_city,
        status=search_res["status"],
        sources=result["sources"],
        summary=f"Olostep unavailable ({search_res['status']}); served {len(fallback_hospitals)} built-in directory entry(ies) for {clean_city}.",
        results={"fallback_used": bool(fallback_hospitals), "hospitals_count": len(fallback_hospitals)},
        error_message=err_msg,
    )
    return result


def discover_doctors(
    db: Session,
    *,
    user: User | None = None,
    elderly_id: int | None = None,
    specialty: str = "geriatric physician",
    city: str = "Nagpur",
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Doctor Discovery Agent integration:
    Discovers clinics/doctors by medical specialty using Olostep.
    NEVER claims a doctor is available for booking based on scraped web content.
    """
    clean_city = sanitize_public_query(city) or "Nagpur"
    clean_spec = sanitize_public_query(specialty) or "physician"
    query = f"{clean_spec} doctor clinic official website contact appointment {clean_city}"
    disclaimer = (
        "Public clinic listings only. Appointment availability is NOT confirmed from scraped websites. "
        "To check live booking slots with your registered family physician, use Doctor Appointments."
    )

    search_res = search_web(
        db,
        query,
        location=clean_city,
        limit=6,
        scrape_markdown=False,
        force_refresh=force_refresh,
        cache_type="doctors",
    )

    doctors = []
    for idx, link in enumerate(search_res.get("links", [])[:6]):
        phone, address, missing = _extract_contact_fields(link.get("snippet", ""))
        doctors.append(
            {
                "id": f"olostep-doc-{idx}",
                "title": link["title"],
                "specialty": clean_spec,
                "url": link["url"],
                "snippet": link.get("snippet", ""),
                "published_phone": phone,
                "published_address": address,
                "is_official": link["is_official"],
                "missing_fields": missing,
                "booking_availability_confirmed": False,
                "retrieved_at": search_res["retrieved_at"],
            }
        )

    sources = [{"title": d["title"], "url": d["url"], "is_official": d["is_official"]} for d in doctors]
    summary = (
        f"Discovered {len(doctors)} public clinic/doctor listing(s) for '{clean_spec}' in {clean_city}."
        if doctors
        else f"Doctor web discovery unavailable ({search_res['status']})."
    )
    _log_research(
        db,
        user=user,
        elderly_id=elderly_id,
        agent_name="Doctor Discovery Agent",
        research_type="doctors",
        query=query,
        location=clean_city,
        status=search_res["status"],
        sources=sources,
        summary=summary,
        results={"doctors": doctors[:5]},
        error_message=search_res.get("error", ""),
    )
    return {
        "status": search_res["status"],
        "source_mode": search_res.get("source_mode", "olostep_unavailable"),
        "agent_name": "Doctor Discovery Agent",
        "specialty": clean_spec,
        "city": clean_city,
        "query": query,
        "doctors": doctors,
        "sources": sources,
        "retrieved_at": search_res["retrieved_at"],
        "cached": bool(search_res.get("cached")),
        "error": search_res.get("error", ""),
        "booking_availability_confirmed": False,
        "disclaimer": disclaimer,
    }


def discover_care_services(
    db: Session,
    *,
    user: User | None = None,
    elderly_id: int | None = None,
    service_type: str = "physiotherapy centre",
    city: str = "Nagpur",
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Care Coordination Agent integration:
    Discovers elderly-care services, home-care providers, physiotherapy centres,
    and senior citizen support organisations.
    """
    clean_city = sanitize_public_query(city) or "Nagpur"
    clean_service = sanitize_public_query(service_type) or "elderly care services"
    query = f"{clean_service} senior citizen support home care {clean_city} official contact"
    disclaimer = (
        "External public directory results are informational. Please verify credentials, "
        "pricing, and availability directly with the care provider before hiring."
    )

    search_res = search_web(
        db,
        query,
        location=clean_city,
        limit=6,
        scrape_markdown=False,
        force_refresh=force_refresh,
        cache_type="care_services",
    )

    services = []
    for idx, link in enumerate(search_res.get("links", [])[:6]):
        phone, address, missing = _extract_contact_fields(link.get("snippet", ""))
        services.append(
            {
                "id": f"olostep-svc-{idx}",
                "name": link["title"],
                "service_type": clean_service,
                "url": link["url"],
                "snippet": link.get("snippet", ""),
                "published_phone": phone,
                "published_address": address,
                "is_official": link["is_official"],
                "missing_fields": missing,
                "retrieved_at": search_res["retrieved_at"],
            }
        )

    sources = [{"title": s["name"], "url": s["url"], "is_official": s["is_official"]} for s in services]
    summary = (
        f"Discovered {len(services)} {clean_service} listing(s) in {clean_city}."
        if services
        else f"Care service discovery unavailable ({search_res['status']})."
    )
    _log_research(
        db,
        user=user,
        elderly_id=elderly_id,
        agent_name="Care Coordination Agent",
        research_type="care_services",
        query=query,
        location=clean_city,
        status=search_res["status"],
        sources=sources,
        summary=summary,
        results={"services": services[:5]},
        error_message=search_res.get("error", ""),
    )
    return {
        "status": search_res["status"],
        "source_mode": search_res.get("source_mode", "olostep_unavailable"),
        "agent_name": "Care Coordination Agent",
        "service_type": clean_service,
        "city": clean_city,
        "query": query,
        "services": services,
        "sources": sources,
        "retrieved_at": search_res["retrieved_at"],
        "cached": bool(search_res.get("cached")),
        "error": search_res.get("error", ""),
        "disclaimer": disclaimer,
    }


def research_elderly_guidelines(
    db: Session,
    *,
    user: User | None = None,
    elderly_id: int | None = None,
    topic: str = "India senior citizen helpline Elderline 14567 government welfare guidelines",
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Care Intelligence Agent integration:
    Retrieves official government elderly-care guidelines, public health advisories,
    and senior citizen welfare schemes using Olostep Answers + Search.
    NEVER diagnoses or prescribes treatment based on scraped web content.
    """
    clean_topic = sanitize_public_query(topic) or "India senior citizen welfare helpline guidelines"
    disclaimer = (
        "General public information only — NOT professional medical advice, diagnosis, or prescription. "
        "Consult a qualified doctor for health decisions."
    )

    ans_res = answer_question(
        db,
        f"Provide factual public information with official government sources about: {clean_topic}. Focus on official Indian helplines or guidelines where relevant.",
        location="India",
        force_refresh=force_refresh,
    )
    search_res = None
    if ans_res["status"] not in ("success", "cached"):
        search_res = search_web(
            db,
            f"{clean_topic} site:gov.in OR official government guideline India",
            location="India",
            limit=5,
            force_refresh=force_refresh,
            cache_type="guidelines",
        )

    if ans_res["status"] in ("success", "cached"):
        sources = [
            {"title": s["url"], "url": s["url"], "is_official": s["is_official"]}
            for s in ans_res.get("sources", [])
        ]
        sources.sort(key=lambda x: (0 if x["is_official"] else 1))
        summary = ans_res.get("answer", "")
        status = ans_res["status"]
        source_mode = ans_res.get("source_mode", "olostep_live_answers")
        retrieved_at = ans_res["retrieved_at"]
        error_msg = ""
    elif search_res and search_res["status"] in ("success", "cached"):
        sources = [
            {"title": l["title"], "url": l["url"], "is_official": l["is_official"], "snippet": l.get("snippet", "")}
            for l in search_res.get("links", [])
        ]
        summary = f"Found {len(sources)} public guideline/helpline source(s) for '{clean_topic}'."
        status = search_res["status"]
        source_mode = search_res.get("source_mode", "olostep_live_search")
        retrieved_at = search_res["retrieved_at"]
        error_msg = ""
    else:
        sources = [
            {
                "title": "Elderline — National Helpline for Senior Citizens (14567, MoSJE, Govt. of India)",
                "url": "https://elderline.dosje.gov.in/",
                "is_official": True,
                "snippet": "Official Government of India free helpline for senior citizens: 14567.",
            },
            {
                "title": "Ministry of Social Justice and Empowerment — Senior Citizens Division",
                "url": "https://socialjustice.gov.in/",
                "is_official": True,
                "snippet": "Official portal for senior citizen welfare policies and schemes in India.",
            },
        ]
        error_msg = ans_res.get("error") or (search_res.get("error") if search_res else "")
        summary = (
            "Live web research via Olostep is currently unavailable. Showing verified official "
            "Government of India reference links (Elderline 14567 & MoSJE)."
        )
        status = ans_res["status"]
        source_mode = "official_reference_fallback"
        retrieved_at = _utcnow().isoformat()

    _log_research(
        db,
        user=user,
        elderly_id=elderly_id,
        agent_name="Care Intelligence Agent",
        research_type="guidelines",
        query=clean_topic,
        location="India",
        status=status,
        sources=sources,
        summary=summary[:500],
        results={"source_mode": source_mode, "sources_count": len(sources)},
        error_message=error_msg,
    )
    return {
        "status": status,
        "source_mode": source_mode,
        "agent_name": "Care Intelligence Agent",
        "topic": clean_topic,
        "answer": summary,
        "sources": sources,
        "retrieved_at": retrieved_at,
        "cached": bool(ans_res.get("cached") or (search_res and search_res.get("cached"))),
        "error": error_msg,
        "disclaimer": disclaimer,
    }
