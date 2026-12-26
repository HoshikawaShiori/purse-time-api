import re

DYNAMIC_SEGMENT_RE = re.compile(r'^:([a-zA-Z_][a-zA-Z0-9_]*)$')


def normalize_slug(raw: str | None) -> str:
    if not raw:
        return '/'
    cleaned = '/' + str(raw).strip().strip('/')
    cleaned = re.sub(r'/+', '/', cleaned)
    return cleaned if cleaned else '/'


def is_dynamic_slug_pattern(pattern: str | None) -> bool:
    if not pattern:
        return False
    segs = [s for s in normalize_slug(pattern).split('/') if s]
    return any(DYNAMIC_SEGMENT_RE.match(s) for s in segs)


def match_dynamic_page_slug(
    pattern: str,
    candidate_path: str,
) -> tuple[dict[str, str], str] | None:
    norm_pattern = normalize_slug(pattern)
    norm_path = normalize_slug(candidate_path)
    if not is_dynamic_slug_pattern(norm_pattern):
        return None

    pat_segs = [s for s in norm_pattern.split('/') if s]
    path_segs = [s for s in norm_path.split('/') if s]
    if len(pat_segs) != len(path_segs):
        return None

    params: dict[str, str] = {}
    primary_val = ''
    for p_seg, c_seg in zip(pat_segs, path_segs):
        m = DYNAMIC_SEGMENT_RE.match(p_seg)
        if m:
            key = m.group(1)
            params[key] = c_seg
            if not primary_val or key == 'slug':
                primary_val = c_seg
        elif p_seg.lower() != c_seg.lower():
            return None

    return (params, primary_val) if params else None
