"""ffmpeg helpers."""


def fit_filter(size, fit):
    """ffmpeg filter that brings a video to the panel's size."""
    w, h = size
    return {
        "pad": f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=area,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
        "crop": f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=area,crop={w}:{h}",
        "stretch": f"scale={w}:{h}:flags=area",
    }[fit] + ",setsar=1"
