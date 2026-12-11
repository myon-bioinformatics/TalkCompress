"""Section-level information retention X-ray for TalkCompress (stdlib only).

Compares character/token density across aligned sections before and after
compression/summarization to expose over-pruned ("shadowed") sections.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List


def compression_xray(
    before_sections: Iterable[str],
    after_sections: Iterable[str],
    *,
    min_retention: float = 0.25,
) -> Dict[str, Any]:
    """Measure per-section retention ratios and flag shadowed sections (< ``min_retention``)."""
    if isinstance(before_sections, (str, bytes)) or not hasattr(before_sections, "__iter__"):
        raise ValueError("before_sections must be an iterable of strings")
    if isinstance(after_sections, (str, bytes)) or not hasattr(after_sections, "__iter__"):
        raise ValueError("after_sections must be an iterable of strings")
    if type(min_retention) not in (int, float) or not math.isfinite(float(min_retention)) or not 0.0 < float(min_retention) <= 1.0:
        raise ValueError("min_retention must be in (0, 1]")

    before = list(before_sections)
    after = list(after_sections)
    if not before or len(before) != len(after):
        raise ValueError("before_sections and after_sections must be non-empty and equal length")
    if any(not isinstance(s, str) for s in before + after):
        raise ValueError("every section must be a string")

    thresh = float(min_retention)
    retention_wave: List[float] = []
    shadowed_sections: List[int] = []

    for idx, (b_txt, a_txt) in enumerate(zip(before, after)):
        b_len = len(b_txt.strip())
        a_len = len(a_txt.strip())
        if b_len == 0:
            ratio = 1.0 if a_len == 0 else 0.0
        else:
            ratio = a_len / b_len
        retention_wave.append(round(ratio, 9))
        if b_len > 0 and ratio < thresh:
            shadowed_sections.append(idx)

    return {
        "anomaly_detected": bool(shadowed_sections),
        "retention_wave": retention_wave,
        "shadowed_sections": shadowed_sections,
        "min_retention": thresh,
    }
