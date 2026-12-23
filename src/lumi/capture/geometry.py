"""Where the content (client) area of a window lies inside its captured frame."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ClientCrop:
    left: int
    top: int
    width: int
    height: int


def client_crop(
    frame_size: tuple[int, int],
    frame_origin: tuple[int, int],
    client_origin: tuple[int, int],
    client_size: tuple[int, int],
) -> ClientCrop:
    """Crop of the captured frame that holds the client area.

    A window frame from Windows Graphics Capture includes the title bar and borders. The
    frame starts at ``frame_origin`` (screen pixels) and the client area at ``client_origin``,
    so the client area starts at their difference inside the frame. If the numbers do not
    describe a usable area, the whole frame is used.
    """
    frame_w, frame_h = frame_size
    whole = ClientCrop(0, 0, frame_w, frame_h)
    client_w, client_h = client_size
    if client_w < 1 or client_h < 1:
        return whole
    left = client_origin[0] - frame_origin[0]
    top = client_origin[1] - frame_origin[1]
    if left >= frame_w or top >= frame_h:
        return whole
    left, top = max(left, 0), max(top, 0)
    width = min(client_w, frame_w - left)
    height = min(client_h, frame_h - top)
    if width < 1 or height < 1:
        return whole
    return ClientCrop(left, top, width, height)
