LEVEL_NAMES = (
    "تازه وارد",
    "اشرار",
    "شر اعظم",
    "تابو شکن",
    "عاصی",
    "رادیکال",
    "فامیل",
    "ساواکی",
)

MAX_POINTS_VALUE = 1000
MAX_MESSAGES_VALUE = 50_000
POINTS_WEIGHT = 50
MESSAGES_WEIGHT = 50
LEVEL_THRESHOLDS = (0, 125, 250, 375, 500, 625, 750, 1000)


def parse_level_settings(level_names: str | None = None, level_thresholds: str | None = None):
    names = [name.strip() for name in (level_names or "").split(",") if name.strip()]
    thresholds = [int(value.strip()) for value in (level_thresholds or "").split(",") if value.strip().isdigit()]

    if not names:
        names = list(LEVEL_NAMES)
    if not thresholds:
        thresholds = list(LEVEL_THRESHOLDS)

    if len(thresholds) != len(names):
        thresholds = list(LEVEL_THRESHOLDS[:len(names)])

    return names, thresholds


def calculate_level(
    message_count: int,
    points: int,
    level_names: str | None = None,
    level_thresholds: str | None = None,
    max_score: int = 1000,
    points_cap: int = 1000,
    messages_cap: int = 50000,
    points_weight: int = 50,
) -> tuple[str, int, int, int, int]:
    """Return level name, combined score, level index, progress percent, next threshold."""
    names, thresholds = parse_level_settings(level_names, level_thresholds)

    max_score = max(int(max_score or 1000), 1)
    points_cap = max(int(points_cap or 1000), 1)
    messages_cap = max(int(messages_cap or 50000), 1)
    points_weight = max(1, min(int(points_weight or 50), 99))
    messages_weight = 100 - points_weight

    message_count = max(int(message_count or 0), 0)
    points = max(int(points or 0), 0)

    points_ratio = min(points / points_cap, 1)
    messages_ratio = min(message_count / messages_cap, 1)

    points_score = points_ratio * max_score * points_weight / 100
    messages_score = messages_ratio * max_score * messages_weight / 100
    combined_score = round(points_score + messages_score)

    level_index = 0
    for index, threshold in enumerate(thresholds):
        if combined_score >= threshold:
            level_index = index

    level_name = names[min(level_index, len(names) - 1)]

    if level_index >= len(thresholds) - 1:
        progress_percent = 100
        next_threshold = thresholds[-1]
    else:
        current_threshold = thresholds[level_index]
        next_threshold = thresholds[level_index + 1]
        progress_range = max(next_threshold - current_threshold, 1)
        progress_percent = round(max(0, min(100, (combined_score - current_threshold) * 100 / progress_range)))

    return level_name, combined_score, level_index, progress_percent, next_threshold
