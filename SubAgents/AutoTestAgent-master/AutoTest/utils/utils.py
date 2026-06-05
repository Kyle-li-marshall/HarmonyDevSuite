def normalize_coord(coord: float) -> float:
    if 0 <= coord <= 1:
        return coord
    return coord / 1000


def format_token_display(total: int) -> str:
    """格式化 Token 数量显示：>=1000 显示为 X.XK，否则显示原数字"""
    return f"{total / 1000:.1f}K" if total >= 1000 else str(total)
