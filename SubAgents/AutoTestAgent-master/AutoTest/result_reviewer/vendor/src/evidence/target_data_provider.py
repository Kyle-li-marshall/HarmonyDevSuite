from __future__ import annotations
import html as _htmllib
import json
import os
import re
import ssl
import urllib.parse
import urllib.request
from typing import Protocol


DOUYIN_URL_TEMPLATE = "https://www.douyin.com/jingxuan?modal_id={aweme_id}"
_DISABLED_ENV = "HMOS_TARGET_ASSET_PROFILE_DISABLED"
_TIMEOUT_ENV = "HMOS_TARGET_ASSET_PROFILE_TIMEOUT"
_PROFILE_CA_BUNDLE_ENV = "HMOS_TARGET_ASSET_PROFILE_CA_BUNDLE"
_PROFILE_SSL_VERIFY_ENV = "HMOS_TARGET_ASSET_PROFILE_SSL_VERIFY"
_LLM_CA_BUNDLE_ENV = "HMOS_LLM_CA_BUNDLE"
_VERIFY_OFF_VALUES = frozenset({"0", "false", "False", "no", "off"})
_DEFAULT_TIMEOUT = 8.0
_MAX_PROFILES = 5
_USER_AGENT = "Mozilla/5.0 (compatible; autotest-result-reviewer/1.0)"

_SLIDES_AWEME_TYPES = frozenset({68, 150})
_RENDER_DATA_RE = re.compile(
    r'<script[^>]*id="RENDER_DATA"[^>]*>(.*?)</script>', re.DOTALL
)
_KEYWORD_SPLIT_RE = re.compile(
    r"[\s,，。.!！?？#＃、/\\|:：;；()（）\[\]【】\"'“”]+"
)
_AWEME_ID_RE = re.compile(r"(?<!\d)\d{16,25}(?!\d)")


class TargetDataProvider(Protocol):
    provider_name: str

    def can_handle(
        self,
        target_truth: dict,
        task_text: str,
        agent_tool_calls: list[dict],
    ) -> bool: ...

    def extract_target_ids(
        self,
        task_text: str,
        agent_tool_calls: list[dict],
    ) -> list[str]: ...

    def fetch_profiles(self, target_ids: list[str]) -> list[dict]: ...


class DouyinAwemeProvider:
    provider_name = "douyin_aweme"
    URL_TEMPLATE = DOUYIN_URL_TEMPLATE
    AWEME_ID_RE = _AWEME_ID_RE

    def can_handle(
        self,
        target_truth: dict,
        task_text: str,
        agent_tool_calls: list[dict],
    ) -> bool:
        if self.AWEME_ID_RE.search(task_text or ""):
            return True
        for tc in agent_tool_calls or []:
            args = tc.get("arguments") or {}
            try:
                args_blob = json.dumps(args, ensure_ascii=False)
            except (TypeError, ValueError):
                args_blob = str(args)
            if self.AWEME_ID_RE.search(args_blob):
                return True
            result = tc.get("result")
            if isinstance(result, str) and self.AWEME_ID_RE.search(result):
                return True
        return False

    def extract_target_ids(
        self,
        task_text: str,
        agent_tool_calls: list[dict],
    ) -> list[str]:
        ids: list[str] = []
        seen: set[str] = set()
        for m in self.AWEME_ID_RE.findall(task_text or ""):
            if m not in seen:
                seen.add(m)
                ids.append(m)
        for tc in agent_tool_calls or []:
            args = tc.get("arguments") or {}
            try:
                args_blob = json.dumps(args, ensure_ascii=False)
            except (TypeError, ValueError):
                args_blob = str(args)
            for m in self.AWEME_ID_RE.findall(args_blob):
                if m not in seen:
                    seen.add(m)
                    ids.append(m)
            result = tc.get("result")
            if isinstance(result, str):
                for m in self.AWEME_ID_RE.findall(result):
                    if m not in seen:
                        seen.add(m)
                        ids.append(m)
        return ids

    def fetch_profiles(self, target_ids: list[str]) -> list[dict]:
        return [self._fetch_one(tid) for tid in (target_ids or [])[:_MAX_PROFILES]]

    def _fetch_one(self, aweme_id: str) -> dict:
        url = self.URL_TEMPLATE.format(aweme_id=aweme_id)
        if _is_disabled():
            return _empty_target_profile(
                aweme_id, "disabled",
                provider_name=self.provider_name,
                profile_source_url=url,
            )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            open_kwargs: dict = {"timeout": _timeout()}
            ctx = _resolve_profile_ssl_context()
            if ctx is not None:
                open_kwargs["context"] = ctx
            with urllib.request.urlopen(req, **open_kwargs) as resp:
                html_text = resp.read().decode("utf-8", "ignore")
        except Exception as e:
            return _empty_target_profile(
                aweme_id, "failed",
                provider_name=self.provider_name,
                profile_source_url=url,
                error=str(e),
            )
        profile = _parse_douyin_render_data(html_text, aweme_id, self.provider_name)
        profile["profile_source_url"] = url
        return profile


def get_default_providers() -> list[TargetDataProvider]:
    return [DouyinAwemeProvider()]


def _is_disabled() -> bool:
    return os.environ.get(_DISABLED_ENV, "").strip() in ("1", "true", "True", "yes")


def _timeout() -> float:
    raw = os.environ.get(_TIMEOUT_ENV)
    if not raw:
        return _DEFAULT_TIMEOUT
    try:
        return float(raw)
    except (TypeError, ValueError):
        return _DEFAULT_TIMEOUT


def _resolve_profile_ssl_context() -> ssl.SSLContext | None:
    bundle = (
        os.environ.get(_PROFILE_CA_BUNDLE_ENV)
        or os.environ.get(_LLM_CA_BUNDLE_ENV)
    )
    if bundle:
        return ssl.create_default_context(cafile=bundle)
    verify = os.environ.get(_PROFILE_SSL_VERIFY_ENV)
    if verify is not None and verify.strip() in _VERIFY_OFF_VALUES:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return None


def _empty_target_profile(
    aweme_id: str,
    status: str,
    *,
    provider_name: str = "douyin_aweme",
    profile_source_url: str = "",
    error: str | None = None,
) -> dict:
    return {
        "target_id": aweme_id,
        "provider_name": provider_name,
        "profile_source_url": profile_source_url,
        "fetch_status": status,
        "target_image_urls": [],
        "target_text_keywords": [],
        "target_metadata": {
            "aweme_id": aweme_id,
            "group_id": "",
            "is_slides": False,
            "aweme_type": None,
            "desc": "",
            "author_nickname": "",
            "hashtags": [],
        },
        "error": error,
    }


def _parse_douyin_render_data(
    html_text: str,
    aweme_id: str,
    provider_name: str = "douyin_aweme",
) -> dict:
    profile = _empty_target_profile(
        aweme_id, "parse_failed", provider_name=provider_name
    )
    try:
        raw = _extract_render_data(html_text)
        if raw is None:
            return profile
        data = json.loads(raw)
        detail = _find_video_detail(data)
        if detail is None:
            return profile
        _fill_profile_from_detail(profile, detail, aweme_id)
        profile["fetch_status"] = "ok"
        profile["target_text_keywords"] = _extract_profile_keywords(profile)
        return profile
    except Exception as e:
        profile["error"] = str(e)
        return profile


def _extract_render_data(html_text: str) -> str | None:
    m = _RENDER_DATA_RE.search(html_text or "")
    if not m:
        return None
    raw = m.group(1).strip()
    if not raw:
        return None
    raw = _htmllib.unescape(raw)
    if "%7B" in raw or "%7b" in raw or "%22" in raw:
        raw = urllib.parse.unquote(raw)
        raw = _htmllib.unescape(raw)
    return raw


def _find_video_detail(obj) -> dict | None:
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            vd = cur.get("videoDetail")
            if isinstance(vd, dict):
                return vd
            if "desc" in cur and ("authorInfo" in cur or "author" in cur):
                return cur
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def _fill_profile_from_detail(
    profile: dict, detail: dict, aweme_id: str
) -> None:
    author = detail.get("authorInfo") or detail.get("author") or {}
    nickname = author.get("nickname", "") if isinstance(author, dict) else ""

    image_urls: list[str] = []
    images = detail.get("images")
    if isinstance(images, list):
        for im in images:
            if not isinstance(im, dict):
                continue
            urls = im.get("urlList") or im.get("url_list")
            if isinstance(urls, list) and urls:
                image_urls.append(urls[0])
            elif isinstance(im.get("url"), str):
                image_urls.append(im["url"])

    hashtags: list[str] = []
    for te in detail.get("textExtra") or detail.get("text_extra") or []:
        if isinstance(te, dict):
            h = te.get("hashtagName") or te.get("hashtag_name")
            if h:
                hashtags.append(h)

    aweme_type = detail.get("awemeType", detail.get("aweme_type"))
    is_slides = bool(image_urls) or aweme_type in _SLIDES_AWEME_TYPES

    profile["target_id"] = str(
        detail.get("awemeId") or detail.get("aweme_id") or aweme_id
    )
    profile["target_image_urls"] = image_urls
    profile["target_metadata"] = {
        "aweme_id": str(
            detail.get("awemeId") or detail.get("aweme_id") or aweme_id
        ),
        "group_id": str(detail.get("groupId") or detail.get("group_id") or ""),
        "is_slides": is_slides,
        "aweme_type": aweme_type,
        "desc": detail.get("desc", "") or "",
        "author_nickname": nickname or "",
        "hashtags": hashtags,
    }


def _extract_profile_keywords(profile: dict) -> list[str]:
    kws: list[str] = []
    metadata = profile.get("target_metadata") or {}
    for h in metadata.get("hashtags") or []:
        if isinstance(h, str):
            kws.append(h.lstrip("#＃"))
    nickname = metadata.get("author_nickname")
    if nickname:
        kws.append(nickname)
    desc = metadata.get("desc") or ""
    for tok in _KEYWORD_SPLIT_RE.split(desc):
        tok = tok.strip()
        if len(tok) >= 2:
            kws.append(tok)
    seen: set[str] = set()
    out: list[str] = []
    for k in kws:
        k = (k or "").strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out
