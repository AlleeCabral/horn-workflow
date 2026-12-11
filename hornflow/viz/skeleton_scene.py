"""The skeleton horn as a 3-D scene: one mesh per part (HORN-221, mockup 11).

The Viewer draws the horn the run is built from, one group per part, so each part
can take the colour mockup 11 gives it: the printed throat grey, S1 to S5 in
their own tones, and the straps tan.  A legend names the same colours, and two
toggles turn the colours and the straps off without touching the camera.

The points are the run's own: `portable.skeleton["side"]` carries every section's
outline in millimetres as `[station, half height, half width]`, and the block
carries the joints and the lap, so this module only sweeps that outline into a
closed rectangular tube and rings a strap round each joint.  Nothing here works
out a size, a station or a joint (HORN-245).

The token here is the colour the glTF file carries; `app.css` carries the same
colours as the UI tokens, and a test keeps the two together.
"""

from __future__ import annotations

from . import gltf

# Mockup 11's eight colours, as the tokens `app.css` declares and the hex the
# glTF writer takes.  The legend's keys are the section index, so the page can
# name a swatch class without a colour of its own.
TOKENS = {
    "throat": "#9AA6B2",
    "sec-1": "#4FC3E8",
    "sec-2": "#5BD18B",
    "sec-3": "#C792EA",
    "sec-4": "#F2A33A",
    "sec-5": "#E5849A",
    "straps": "#D9C7A3",
    "mouth": "#F2E3C0",
}

STRAP_WIDTH_MM = 25.0       # one ratchet strap, laid round the joint
STRAP_LIFT_MM = 12.0        # it sits on the tile's outside face, over the lap
MOUTH_LIFT_MM = 12.0

THROAT_PART = "skeleton-part-0"
SECTION_PART = "skeleton-part-%d"
JOINT_STRAP = "skeleton-strap-%d"
MOUTH_STRAP = "skeleton-mouth-strap"


def colour(key: str) -> tuple:
    """A legend key's colour as the 0..1 rgba the glTF writer takes."""
    text = TOKENS[key].lstrip("#")
    return tuple(round(int(text[i:i + 2], 16) / 255.0, 4) for i in (0, 2, 4)) + (1.0,)


def section_key(index: int) -> str:
    """A section's legend key: the printed throat is 0, the plywood is 1 to 5."""
    return "throat" if int(index) == 0 else "sec-%d" % int(index)


def section_name(index: int) -> str:
    """A section's part name in the scene, what a toggle finds it by."""
    return THROAT_PART if int(index) == 0 else SECTION_PART % int(index)


def scene_parts(block: dict) -> list:
    """One glTF part per section, then a strap round every joint, from the block.

    The horn is drawn throat first, so the camera the page already frames on the
    scene looks into the flare: the throat is the near end and every section is
    seen in front of the next.  The stations grow towards -x; a strap is the ring
    that pulls one lap closed, and the last one round the mouth only holds the
    corners (HORN-245).
    """
    side = block.get("side") or {}
    sections = side.get("sections") or []
    parts = []
    for section in sections:
        index = int(section.get("index") or 0)
        parts.append(_tube(_stations(section.get("outline") or []),
                           colour(section_key(index)), section_name(index)))
    sizes = _station_sizes(sections)
    joints = [float(joint) for joint in side.get("joints_mm") or []]
    for number, joint in enumerate(joints, start=1):
        station = _nearest(sizes, joint)
        if station is None:
            continue
        parts.append(_strap(joint, station[0], station[1], "straps",
                            JOINT_STRAP % number))
    mouth = side.get("mouth") or {}
    width, height = mouth.get("width_mm"), mouth.get("height_mm")
    mouth_mm = side.get("mouth_mm")
    if width is not None and height is not None and mouth_mm is not None:
        parts.append(_strap(float(mouth_mm), float(height) / 2.0, float(width) / 2.0,
                            "mouth", MOUTH_STRAP, lift_mm=MOUTH_LIFT_MM))
    return parts


def _stations(outline) -> list:
    """One station per distinct x: `[x_mm, half height_mm, half width_mm]`, sorted.

    The outline is the top of the section then its bottom, so the two rows of a
    station carry the same width and mirrored heights; the taller one is the
    station's half height.
    """
    by_x: dict = {}
    for point in outline:
        x = round(float(point[0]), 1)
        half_height = abs(float(point[1]))
        half_width = float(point[2]) if len(point) > 2 else half_height
        if x in by_x:
            half_height = max(half_height, by_x[x][0])
        by_x[x] = (half_height, half_width)
    return [[x, by_x[x][0], by_x[x][1]] for x in sorted(by_x)]


def _station_sizes(sections) -> dict:
    """Every station of every section, by x, so a frame can read the duct there."""
    sizes: dict = {}
    for section in sections:
        for x, half_height, half_width in _stations(section.get("outline") or []):
            sizes[x] = (half_height, half_width)
    return sizes


def _nearest(sizes: dict, x_mm: float):
    """The duct's half sizes at the station closest to ``x_mm``."""
    if not sizes:
        return None
    key = min(sizes, key=lambda x: abs(x - x_mm))
    return sizes[key]


def _strap(x_mm: float, half_height: float, half_width: float, key: str, name: str,
           lift_mm: float = STRAP_LIFT_MM) -> dict:
    """A short ring round the duct at a joint: the strap that pulls the lap closed."""
    stations = [[x_mm - STRAP_WIDTH_MM / 2.0, half_height + lift_mm, half_width + lift_mm],
                [x_mm + STRAP_WIDTH_MM / 2.0, half_height + lift_mm, half_width + lift_mm]]
    return _tube(stations, colour(key), name)


def _tube(stations, rgba, name: str) -> dict:
    """A rectangular tube through the stations, in metres, with no caps.

    The ring order and the triangle pairs are `meshbuild.cavity_mesh`'s, so the
    faces point outward with the same winding the duct uses.
    """
    from ..mesh import SurfaceMesh

    verts: list = []
    tris: list = []
    rings: list = []
    for x_mm, half_height, half_width in stations:
        base = len(verts)
        # The station mirrors onto -x: the throat (0 m) is the near end for the
        # camera the page frames on the scene's centre (HORN-221).
        x = -x_mm * 1e-3
        verts.extend([(x, -half_height * 1e-3, -half_width * 1e-3),
                      (x, -half_height * 1e-3, half_width * 1e-3),
                      (x, half_height * 1e-3, half_width * 1e-3),
                      (x, half_height * 1e-3, -half_width * 1e-3)])
        rings.append([base, base + 1, base + 2, base + 3])
    for first, second in zip(rings, rings[1:]):
        for j in range(4):
            a, b = first[j], first[(j + 1) % 4]
            c, d = second[(j + 1) % 4], second[j]
            tris.append((a, b, c, 1))
            tris.append((a, c, d, 1))
    mesh = SurfaceMesh(nodes=verts, tris=tris, physical={1: name})
    return gltf.part_mesh(mesh, color=rgba, name=name)
