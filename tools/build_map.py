"""지도에서 지역을 고를 때 쓰는 시도 경계 그림(frontend/map.js)을 만든다.

쓰는 법
    python tools/build_map.py <행정동 경계 GeoJSON> [--mapshaper "npx --yes mapshaper"]

원자료
    vuski/admdongkor 의 ver20261001/HangJeongDong_ver20261001.geojson
    https://github.com/vuski/admdongkor
    통계청 통계지리정보서비스(SGIS)가 공공누리 제1유형으로 개방한 행정동 경계를 가공한 자료이고,
    CC BY 4.0으로 배포된다. 출처 표시는 README.md 와 frontend/about.html 에 적는다.

하는 일
    행정동을 시도로 합치고, 작은 섬을 빼고, 선을 단순하게 줄여 SVG 경로로 바꾼다.
    도형을 합치고 줄이는 일은 mapshaper(Node.js 도구)가 한다. 화면과 서버는 이 도구를 쓰지 않는다.
"""

import argparse
import json
import math
import shlex
import subprocess
import tempfile
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "frontend" / "map.js"
SOURCE_NAME = "vuski/admdongkor ver20261001"

# 한국 전체를 한 장에 그릴 때 쓰는 좌표계(EPSG:5179)와 같은 투영. 단위는 미터.
PROJECTION = "+proj=tmerc +lat_0=38 +lon_0=127.5 +k=0.9996 +x_0=1000000 +y_0=2000000 +ellps=GRS80 +units=m"
# 이보다 작은 섬은 그리지 않는다. 화면에서 점으로만 보이기 때문이다.
MIN_ISLAND_KM2 = 25
# 이 경도보다 서쪽에 있는 섬(백령도, 흑산도 등)은 그리지 않는다. 넣으면 본토가 작아진다.
WEST_LIMIT = 125.6
# 선을 줄이는 정도(미터). 화면의 1픽셀이 약 1km다.
SIMPLIFY_METERS = 500
# 그림의 가로 크기(SVG 단위). 세로는 비율에 맞춘다.
WIDTH = 600
MARGIN = 8

# 울릉도와 독도는 제자리에 그리면 본토가 작아져서 오른쪽 위 칸에 따로 그린다.
ULLEUNG_LON = 130
INSET_SCALE = 2.2  # 칸 안의 울릉도를 본토보다 크게 그리는 배율
DOKDO_RADIUS = 2.5

# 시도 코드(서버의 /api/options 가 주는 code), 지도에 쓰는 짧은 이름, 이름표를 놓을 자리(경도, 위도).
# 작은 광역시는 이름표끼리 겹치지 않게 도형 옆으로 조금 옮겨 놓았다.
REGIONS = [
    ("11", "서울", 127.036, 37.591),
    ("26", "부산", 129.07, 35.18),
    ("27", "대구", 128.58, 35.88),
    ("28", "인천", 126.415, 37.481),
    ("12", "전남광주", 126.95, 34.95),
    ("30", "대전", 127.453, 36.316),
    ("31", "울산", 129.25, 35.56),
    ("36110", "세종", 127.239, 36.671),
    ("41", "경기", 127.483, 37.219),
    ("51", "강원", 128.30, 37.75),
    ("43", "충북", 127.85, 36.85),
    ("44", "충남", 126.632, 36.483),
    ("52", "전북", 127.15, 35.72),
    ("47", "경북", 128.85, 36.45),
    ("48", "경남", 128.20, 35.38),
    ("50", "제주", 126.55, 33.38),
]
# 울릉도·독도 칸의 가운데를 놓을 자리(경도, 위도). 강원 동쪽 바다의 빈 곳이다.
INSET_AT = (129.18, 38.32)


def run_mapshaper(mapshaper: str, arguments: list[str]) -> None:
    subprocess.run([*shlex.split(mapshaper), *arguments], check=True, capture_output=True)


def load_shapes(mapshaper: str, source: Path, folder: Path) -> dict:
    """{(시도 코드, 울릉도·독도 여부): 다각형 목록}. 좌표는 투영한 미터 값이다."""
    shapes = folder / "shapes.geojson"
    run_mapshaper(mapshaper, [
        str(source),
        "-each", 'code = adm_cd2.substr(0, 2) == "36" ? "36110" : adm_cd2.substr(0, 2)',
        "-dissolve", "code",
        "-explode",
        "-each", "km2 = this.area / 1e6, lon = this.centroidX",
        "-filter", f"km2 >= {MIN_ISLAND_KM2} && lon > {WEST_LIMIT}",
        "-each", f"inset = lon > {ULLEUNG_LON} ? 1 : 0",
        "-dissolve", "code,inset",
        "-proj", PROJECTION,
        "-simplify", f"interval={SIMPLIFY_METERS}", "keep-shapes",
        "-o", str(shapes), "precision=1",
    ])
    found = {}
    for feature in json.loads(shapes.read_text(encoding="utf-8"))["features"]:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        key = (feature["properties"]["code"], bool(feature["properties"]["inset"]))
        found[key] = polygons
    return found


def project_points(mapshaper: str, points: dict, folder: Path) -> dict:
    """{이름: (경도, 위도)} 를 같은 투영의 {이름: (x, y)} 로 바꾼다."""
    before, after = folder / "points.geojson", folder / "projected.geojson"
    features = [
        {"type": "Feature", "properties": {"name": name}, "geometry": {"type": "Point", "coordinates": list(at)}}
        for name, at in points.items()
    ]
    before.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    run_mapshaper(mapshaper, [str(before), "-proj", PROJECTION, "-o", str(after), "precision=1"])
    projected = json.loads(after.read_text(encoding="utf-8"))["features"]
    return {f["properties"]["name"]: tuple(f["geometry"]["coordinates"]) for f in projected}


def ring_path(ring: list, place) -> str:
    """고리 하나를 SVG 경로로 바꾼다. 좌표는 정수로 맞추고, 둘째 점부터는 앞 점과의 차이만 적는다."""
    points = []
    for x, y in ring:
        point = place(x, y)
        if not points or point != points[-1]:
            points.append(point)
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        return ""
    steps = [f"M{points[0][0]} {points[0][1]}l"]
    steps += [f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in zip(points, points[1:])]
    return steps[0] + " ".join(steps[1:]) + "z"


def build(mapshaper: str, source: Path) -> dict:
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        shapes = load_shapes(mapshaper, source, folder)
        anchors = {code: (lon, lat) for code, _, lon, lat in REGIONS}
        anchors["inset"] = INSET_AT
        anchors = project_points(mapshaper, anchors, folder)

    mainland = [p for (code, inset), polygons in shapes.items() if not inset for p in polygons]
    xs = [x for polygon in mainland for x, _ in polygon[0]]
    ys = [y for polygon in mainland for _, y in polygon[0]]
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    scale = (WIDTH - 2 * MARGIN) / (right - left)
    height = math.ceil((top - bottom) * scale + 2 * MARGIN)

    def place(x: float, y: float) -> tuple[int, int]:
        """투영한 미터 좌표를 그림 좌표로. SVG는 아래로 갈수록 y가 커진다."""
        return round((x - left) * scale + MARGIN), round((top - y) * scale + MARGIN)

    # 울릉도·독도 칸. 울릉도를 칸 왼쪽에, 독도를 오른쪽에 점으로 그린다. 둘 사이 거리는 실제와 다르다.
    inset_x, inset_y = place(*anchors["inset"])
    ulleung = [p for (code, inset), polygons in shapes.items() if inset for p in polygons]
    ux = [x for polygon in ulleung for x, _ in polygon[0]]
    uy = [y for polygon in ulleung for _, y in polygon[0]]
    ucx, ucy = (min(ux) + max(ux)) / 2, (min(uy) + max(uy)) / 2
    island_x = inset_x - 11

    def place_inset(x: float, y: float) -> tuple[int, int]:
        return round(island_x + (x - ucx) * scale * INSET_SCALE), round(inset_y - (y - ucy) * scale * INSET_SCALE)

    r = DOKDO_RADIUS
    dokdo = f"M{inset_x + 22 - r} {inset_y + 3}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0z"
    frame = {"x": inset_x - 34, "y": inset_y - 20, "width": 68, "height": 40, "label": "울릉도·독도"}

    regions = []
    for code, label, _, _ in REGIONS:
        paths = [ring_path(ring, place) for polygon in shapes[(code, False)] for ring in polygon]
        if (code, True) in shapes:
            paths += [ring_path(ring, place_inset) for polygon in shapes[(code, True)] for ring in polygon]
            paths.append(dokdo)
            frame["code"] = code
        x, y = place(*anchors[code])
        regions.append({
            "code": code,
            "label": label,
            # 이름표 자리는 그림 크기에 대한 백분율로 적는다. 그림이 줄어도 같은 자리에 놓인다.
            "x": round(x / WIDTH * 100, 1),
            "y": round(y / height * 100, 1),
            "d": "".join(paths),
        })
    return {"width": WIDTH, "height": height, "inset": frame, "regions": regions}


def write(data: dict) -> None:
    lines = [
        "// 지도에서 지역을 고를 때 쓰는 시도 경계 그림. tools/build_map.py 가 만든 파일이라 손으로 고치지 않는다.",
        f"// 출처: 통계청 통계지리정보서비스(SGIS)가 공공누리 제1유형으로 개방한 행정동 경계를 가공한 {SOURCE_NAME}",
        "// (https://github.com/vuski/admdongkor, CC BY 4.0). 시도 단위로 합치고 작은 섬을 빼고 선을 단순하게 줄였다.",
        "// code 는 서버의 /api/options 가 주는 지역 코드, x 와 y 는 이름표 자리(그림 크기에 대한 백분율)다.",
        "const REGION_MAP = {",
        f"  width: {data['width']},",
        f"  height: {data['height']},",
        "  // 울릉도·독도를 따로 그린 칸. 칸 안의 거리와 크기는 실제와 다르다. code 는 이 칸이 속한 지역이다.",
        f"  inset: {json.dumps(data['inset'], ensure_ascii=False)},",
        "  regions: [",
    ]
    lines += [f"    {json.dumps(region, ensure_ascii=False)}," for region in data["regions"]]
    lines += ["  ],", "};", ""]
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="행정동 경계 GeoJSON 파일")
    parser.add_argument("--mapshaper", default="npx --yes mapshaper", help="mapshaper 실행 명령")
    arguments = parser.parse_args()
    data = build(arguments.mapshaper, arguments.source)
    write(data)
    size = OUTPUT.stat().st_size
    print(f"{OUTPUT.name}: 시도 {len(data['regions'])}곳, {data['width']}x{data['height']}, {size:,}바이트")


if __name__ == "__main__":
    main()
