"""
LLM client for medical standardization tasks.
Uses DeepSeek v4 Flash via OpenRouter (OpenAI-compatible API).
"""

import os
import json
import logging
import time
import hashlib
import re
from pathlib import Path

from dotenv import load_dotenv
import httpx

load_dotenv()
logger = logging.getLogger("medical_pipeline")

# Local cache file for LLM responses to avoid redundant API calls
CACHE_FILE = Path(__file__).parent.parent / "config" / ".llm_cache.json"

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash"


class LLMClient:
    """LLM client using DeepSeek v4 Flash via OpenRouter for medical standardization."""

    def __init__(self):
        self.api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GROQ_API_KEY")
        if not self.api_key or self.api_key.startswith("gsk_your"):
            raise ValueError(
                "OPENROUTER_API_KEY not set. Please set it in .env file.\n"
                "Get your key at: https://openrouter.ai/keys"
            )
        self.model = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
        self._cache = self._load_cache()

    def _load_cache(self) -> dict:
        """Load cached LLM responses."""
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}

    def _save_cache(self):
        """Persist cache to disk."""
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(CACHE_FILE, "w") as f:
                json.dump(self._cache, f, indent=2)
        except IOError as e:
            logger.warning(f"Failed to save LLM cache: {e}")

    def _clean_json(self, text: str) -> str:
        """Strip markdown fences and other fluff around JSON response."""
        if not text:
            return ""
        text = text.strip()
        # Remove ```json ... ``` wrapper
        if text.startswith("```"):
            # Find first { and last }
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1:
                return text[start : end + 1]
        return text

    def _call_llm(self, prompt: str, max_retries: int = 3) -> str:
        """Make an OpenRouter API call with retry logic."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/nevius-project",
        }

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a medical data standardization assistant. "
                        "Always respond with valid JSON only. No markdown, no explanations, "
                        "no conversational filler. Just return raw JSON."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 8192,
        }

        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=60.0) as client:
                    response = client.post(OPENROUTER_BASE_URL, headers=headers, json=payload)
                    response.raise_for_status()
                    data = response.json()
                    content = data["choices"][0]["message"]["content"]
                    return self._clean_json(content)
            except Exception as e:
                logger.warning(f"LLM API attempt {attempt + 1}/{max_retries} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                else:
                    logger.error(f"LLM API failed after {max_retries} attempts")
                    raise

    def standardize_test_names(self, test_names: list[str]) -> dict[str, str]:
        """
        Batch standardize test names.
        Returns a mapping of input_name -> canonical_name.
        Only sends names not already in cache.
        """
        results = {}
        uncached = []

        for name in test_names:
            cache_key = f"test:{name.lower().strip()}"
            if cache_key in self._cache:
                results[name] = self._cache[cache_key]
            else:
                uncached.append(name)

        if not uncached:
            return results

        # Batch in groups of 15
        for i in range(0, len(uncached), 15):
            batch = uncached[i : i + 15]
            prompt = (
                "Map these medical test names to their standard canonical names. "
                "These may contain OCR errors, abbreviations, or truncated names. "
                "Use standard Indian medical terminology.\n\n"
                f"Input names: {json.dumps(batch)}\n\n"
                'Return JSON: {{"mappings": {{"input_name": "canonical_name", ...}}}}'
            )

            try:
                response = self._call_llm(prompt)
                data = json.loads(response)
                mappings = data.get("mappings", data)

                for input_name, canonical in mappings.items():
                    results[input_name] = canonical
                    self._cache[f"test:{input_name.lower().strip()}"] = canonical

            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to standardize test names batch: {e}")

        self._save_cache()
        return results

    def map_medicines(self, medicines: list[str]) -> dict[str, str]:
        """
        Map brand names to generic (INN) names.
        Returns a mapping of brand_name -> generic_name.
        """
        results = {}
        uncached = []

        for med in medicines:
            cache_key = f"med:{med.lower().strip()}"
            if cache_key in self._cache:
                val = self._cache[cache_key]
                # Handle dict values from old cache
                if isinstance(val, dict):
                    results[med] = val.get("generic_name", med)
                else:
                    results[med] = val
            else:
                uncached.append(med)

        if not uncached:
            return results

        for i in range(0, len(uncached), 15):
            batch = uncached[i : i + 15]
            prompt = (
                "Map these Indian medicine brand names to their generic (INN) names. "
                "Include the form type (Tablet/Injection/Capsule/Syrup) if identifiable from prefixes like "
                "'Tab.', 'Inj.', 'Cap.', 'Syp.'.\n\n"
                f"Input: {json.dumps(batch)}\n\n"
                'Return JSON: {{"mappings": {{"brand_name": "generic_name", ...}}}}'
            )

            try:
                response = self._call_llm(prompt)
                data = json.loads(response)
                mappings = data.get("mappings", data)

                for brand, generic in mappings.items():
                    if isinstance(generic, dict):
                        generic = generic.get("generic_name", brand)
                    results[brand] = generic
                    self._cache[f"med:{brand.lower().strip()}"] = generic

            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to map medicines batch: {e}")

        self._save_cache()
        return results

    def classify_document(self, content_snippet: str) -> str:
        """Classify an ambiguous medical document."""
        snippet_hash = hashlib.md5(content_snippet[:200].encode("utf-8")).hexdigest()
        cache_key = f"cls:{snippet_hash}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        prompt = (
            "Classify this medical document content into exactly one of these categories:\n"
            "- lab_report\n- prescription\n- discharge_summary\n- radiology_report\n- clinical_notes\n- vitals\n\n"
            f"Content snippet:\n{content_snippet[:1000]}\n\n"
            'Return JSON: {{"classification": "category_name"}}'
        )

        try:
            response = self._call_llm(prompt)
            data = json.loads(response)
            result = data.get("classification", "unknown")
            self._cache[cache_key] = result
            self._save_cache()
            return result
        except Exception as e:
            logger.warning(f"Document classification failed: {e}")
            return "unknown"

    def align_shifted_tests(self, tests: list[dict], canonical_tests: list[dict]) -> dict[str, str]:
        """
        Given messy extracted tests and standard canonical tests,
        returns a mapping: { "raw_test_name": "correct_canonical_test_name" }
        using ranges, units, and values to correct OCR shifts/misalignments.
        """
        cache_items = []
        for t in tests:
            cache_items.append(f"{t.get('test_name')}|{t.get('range')}|{t.get('unit')}")
        items_str = "|".join(cache_items)
        items_hash = hashlib.md5(items_str.encode("utf-8")).hexdigest()
        cache_key = f"align:{items_hash}"

        if cache_key in self._cache:
            return self._cache[cache_key]

        prompt = (
            "You are a clinical data scientist. You are given a list of standard tests and a list of messy "
            "extracted test entries from a lab report.\n"
            "CRITICAL: Sometimes the names of the tests are shifted vertically, misaligned, or OCR-corrupted. "
            "Always match the test to the standard canonical name whose reference range and unit perfectly matches the raw extracted range and unit.\n\n"
            "Standard clinical tests we track:\n"
        )
        for ct in canonical_tests:
            prompt += f"- {ct['test_name']}: range {ct['min']}-{ct['max']} {ct['unit']}\n"

        prompt += "\nMessy extracted test entries from the lab report:\n"
        for i, t in enumerate(tests):
            prompt += f"{i+1}. Name: '{t.get('test_name')}', Result: '{t.get('result')}', Range: '{t.get('range')}', Unit: '{t.get('unit')}'\n"

        prompt += (
            "\nFor each messy test entry, identify the correct canonical test name from the standard list above. "
            "Use the normal range, unit, and result magnitude as the primary source of truth. "
            "If a test has no matching canonical test in the standard list, map it to the closest clean version of its raw name.\n\n"
            "Return JSON format:\n"
            '{\n  "alignments": [\n    {"test_name": "<raw_test_name>", "canonical_name": "<standard_canonical_name>"},\n    ...\n  ]\n}'
        )

        try:
            response = self._call_llm(prompt)
            data = json.loads(response)
            alignments = data.get("alignments", [])
            mapping = {}
            for item in alignments:
                raw_name = item.get("test_name")
                canonical = item.get("canonical_name")
                if raw_name and canonical:
                    mapping[raw_name.strip()] = canonical.strip()

            self._cache[cache_key] = mapping
            self._save_cache()
            return mapping
        except Exception as e:
            logger.warning(f"Failed to align shifted tests: {e}")
            return {}
