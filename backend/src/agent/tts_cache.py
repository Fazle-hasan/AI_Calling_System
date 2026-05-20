"""Exact-text persistent TTS cache.

When the TTS service is asked to synthesize the *same exact* string with the
same voice settings, we return the previously synthesized PCM bytes instead of
hitting the provider again. The match is **byte-exact** on the cache key —
there is no normalization, no embedding, no fuzzy matching.

Cache key = sha256(provider | voice_id | sample_rate | language | speed | text)
Stored as: <cache_dir>/<sha>.pcm  (raw 16-bit signed mono PCM at sample_rate)

Eviction: LRU by file mtime, bounded by `max_entries`. Eviction runs
opportunistically on writes — no background thread, no extra deps.

Hit benefits the most for short deterministic phrases the agent repeats
(greetings, "Goodbye", "Are you still there?", "Please hold a moment"). At a
typical 50KB per phrase, a 500-entry cache caps at ~25MB.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path

from loguru import logger


_DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "tts_cache"


@dataclass(frozen=True)
class TTSCacheKey:
    provider: str
    voice_id: str
    sample_rate: int
    language: str
    speed: float
    text: str

    def digest(self) -> str:
        material = "\x1f".join(
            [
                self.provider,
                self.voice_id,
                str(self.sample_rate),
                self.language,
                f"{self.speed:.3f}",
                self.text,
            ]
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()


class TTSCache:
    """File-backed exact-key cache for synthesized PCM audio."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        max_entries: int = 500,
        min_text_chars: int = 2,
        max_text_chars: int = 400,
    ) -> None:
        self._dir = Path(cache_dir or _DEFAULT_CACHE_DIR)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._max_entries = max_entries
        self._min_text_chars = min_text_chars
        self._max_text_chars = max_text_chars

    def _path(self, key: TTSCacheKey) -> Path:
        return self._dir / f"{key.digest()}.pcm"

    def _eligible(self, text: str) -> bool:
        n = len(text.strip())
        return self._min_text_chars <= n <= self._max_text_chars

    def get(self, key: TTSCacheKey) -> bytes | None:
        if not self._eligible(key.text):
            return None
        path = self._path(key)
        if not path.exists():
            return None
        try:
            data = path.read_bytes()
            os.utime(path, (time.time(), time.time()))  # bump LRU mtime
            return data
        except OSError:
            return None

    def set(self, key: TTSCacheKey, audio: bytes) -> None:
        if not self._eligible(key.text) or not audio:
            return
        path = self._path(key)
        try:
            tmp = path.with_suffix(".pcm.tmp")
            tmp.write_bytes(audio)
            tmp.replace(path)
        except OSError as exc:
            logger.warning(f"[tts-cache] write failed: {exc}")
            return
        self._evict_if_needed()

    async def set_async(self, key: TTSCacheKey, audio: bytes) -> None:
        await asyncio.to_thread(self.set, key, audio)

    def _evict_if_needed(self) -> None:
        try:
            files = [p for p in self._dir.iterdir() if p.suffix == ".pcm"]
        except OSError:
            return
        if len(files) <= self._max_entries:
            return
        files.sort(key=lambda p: p.stat().st_mtime)
        for old in files[: len(files) - self._max_entries]:
            try:
                old.unlink()
            except OSError:
                pass


_singleton: TTSCache | None = None


def get_tts_cache() -> TTSCache:
    global _singleton
    if _singleton is None:
        _singleton = TTSCache()
    return _singleton
