const form = document.querySelector("#form");
const layout = document.querySelector(".layout");
const regionName = document.querySelector(".field-name");
const regionList = document.querySelector("#region-list");
const picked = document.querySelector("#picked");
const type = document.querySelector("#type");
const tones = document.querySelector("#tones");
const submit = document.querySelector("#submit");
const message = document.querySelector("#message");
const notice = document.querySelector("#notice");
const list = document.querySelector("#list");
const mapBox = document.querySelector("#map-box");
const mapToggle = document.querySelector("#map-toggle");
const mapCanvas = document.querySelector("#map-canvas");

const FAILED = "장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.";

// 서버가 오류 상태를 보내도 본문의 안내 문구를 쓴다. 본문이 없으면 기본 문구를 쓴다.
async function getJson(url) {
  try {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok && !data.error) return { error: FAILED };
    return data;
  } catch {
    return { error: FAILED };
  }
}

// 외부에서 온 글자는 모두 textContent로 넣는다. HTML로 해석되지 않는다.
function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

function showMessage(text, retry) {
  message.textContent = text;
  if (retry) {
    const button = element("button", "retry", "다시 시도");
    button.type = "button";
    button.addEventListener("click", retry);
    message.append(" ", button);
  }
}

function distance(meters) {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)}km` : `${meters}m`;
}

function card(place) {
  const item = element("li", "card");
  if (place.image) {
    const image = element("img", "photo");
    image.src = place.image;
    image.alt = "";
    image.loading = "lazy";
    image.addEventListener("error", () => image.remove());
    item.append(image);
  }
  item.append(element("h2", "name", place.name));
  item.append(element("p", "address", place.address || "주소 정보 없음"));
  item.append(
    place.reason
      ? element("p", "reason", place.reason)
      : element("p", "reason missing", "추천 이유를 불러오지 못했습니다."),
  );

  if (place.station) {
    const { name, distance: meters } = place.station;
    item.append(element("p", "station", `가까운 지하철역: ${name} (직선 ${distance(meters)})`));
  }

  const map = element("a", "map", "카카오맵에서 보기");
  map.href = place.map_url || `https://map.kakao.com/link/search/${encodeURIComponent(place.name)}`;
  map.target = "_blank";
  map.rel = "noopener";
  item.append(map);
  return item;
}

function fillSelect(select, choices) {
  select.replaceChildren(...choices.map(({ code, name }) => new Option(name, code)));
  select.disabled = false;
}

function fillTones(choices) {
  const labels = choices.map(({ code, name }, index) => {
    const label = element("label", "tone");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "tone";
    radio.value = code;
    radio.checked = index === 0;
    label.append(radio, name);
    return label;
  });
  tones.append(...labels);
}

// 지역 고르기. 지역 목록(단추)과 지도는 같은 선택을 보여 준다.
// 지도의 도형 자료(REGION_MAP)는 같은 주소의 map.js 에 있다. 외부 지도 서비스는 부르지 않는다.
const SVG = "http://www.w3.org/2000/svg";
const LIST_PEEK = 200; // 장소 목록이 화면에 이만큼(px)도 안 보이면 목록 쪽으로 화면을 옮긴다.
const mapData = typeof REGION_MAP === "undefined" ? null : REGION_MAP;
const shapes = new Map(); // 지역 코드 → 지도의 도형들
const regions = new Map(); // 지역 코드 → { name, radio, chip, pin }. 서버 목록에 있는 지역만 담는다.
let hot = null; // 포인터가 올라가 있는 지역

function svgNode(tag, attributes) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

// 지도를 그린다. 지역 목록을 받기 전이라 모든 도형이 누를 수 없는 모습(off)이다.
function drawMap() {
  if (!mapData) {
    mapBox.hidden = true;
    layout.classList.add("no-map");
    return;
  }
  const { width, height, inset } = mapData;
  const svg = svgNode("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  for (const { code, d } of mapData.regions) {
    const parts = [svgNode("path", { d, class: "shape off", "data-code": code })];
    if (code === inset.code) {
      const frame = { x: inset.x, y: inset.y, width: inset.width, height: inset.height };
      parts.push(svgNode("rect", { ...frame, class: "shape frame off", "data-code": code }));
    }
    shapes.set(code, parts);
    svg.append(...parts);
  }
  const caption = element("span", "inset-name", inset.label);
  caption.style.left = `${((inset.x + inset.width / 2) / width) * 100}%`;
  caption.style.top = `${((inset.y + inset.height) / height) * 100}%`;
  mapCanvas.style.setProperty("--ratio", width / height);
  mapCanvas.append(svg, caption);
}

// 서버가 준 지역 목록으로 단추를 만들고, 지도에서 그 지역을 누를 수 있게 한다.
// 지도에 없는 지역은 목록에만 생기고, 서버 목록에 없는 지역은 지도에서 누를 수 없는 채로 남는다.
function fillRegions(choices) {
  const drawn = new Map(mapData ? mapData.regions.map((item) => [item.code, item]) : []);
  choices.forEach(({ code, name }, index) => {
    const { label = name, x, y } = drawn.get(code) ?? {};
    const spoken = name.includes(label) ? name : `${label}, ${name}`;

    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "region";
    radio.value = code;
    radio.checked = index === 0;
    radio.setAttribute("aria-label", spoken);
    const chip = element("label", "chip");
    chip.dataset.code = code;
    chip.append(radio, element("span", "", label));
    regionList.append(chip);

    let pin = null;
    if (drawn.has(code)) {
      shapes.get(code).forEach((shape) => shape.classList.remove("off"));
      pin = element("button", "pin", label);
      pin.type = "button";
      pin.tabIndex = -1; // 키보드로는 지역 목록에서 고른다.
      pin.dataset.code = code;
      pin.setAttribute("aria-label", spoken);
      pin.style.left = `${x}%`;
      pin.style.top = `${y}%`;
      mapCanvas.append(pin);
    }
    regions.set(code, { name, radio, chip, pin });
  });
  markRegion();
}

function chosenRegion() {
  return regionList.querySelector("input:checked")?.value;
}

// 고른 지역을 지도와 "지역" 옆 이름에 나타낸다. 목록의 단추는 브라우저가 표시한다.
function markRegion() {
  const code = chosenRegion();
  for (const [key, parts] of shapes) parts.forEach((shape) => shape.classList.toggle("on", key === code));
  for (const [key, { pin }] of regions) pin?.setAttribute("aria-pressed", String(key === code));
  picked.textContent = regions.get(code)?.name ?? "";
}

// 포인터를 올린 지역을 지도와 목록 양쪽에 표시한다.
function light(code) {
  if (code === hot) return;
  for (const [key, on] of [[hot, false], [code, true]]) {
    if (!regions.has(key)) continue;
    const { chip, pin } = regions.get(key);
    [chip, pin, ...(shapes.get(key) ?? [])].forEach((node) => node?.classList.toggle("hot", on));
  }
  hot = code;
}

// 찾기 단추가 화면 밖에 있으면 보이게 옮긴다. 화면 위로 지나가 있으면 "지역"부터 보이게 한다.
function showSubmit() {
  const { top, bottom } = submit.getBoundingClientRect();
  if (top < 0) regionName.scrollIntoView({ block: "start" });
  else if (bottom > window.innerHeight) submit.scrollIntoView({ block: "nearest" });
}

regionList.addEventListener("change", markRegion);

// 지도에서 누르면 목록의 같은 지역이 골라진다. 찾기는 누르지 않는다.
mapCanvas.addEventListener("click", (event) => {
  const region = regions.get(event.target.closest("[data-code]")?.dataset.code);
  if (!region) return;
  region.radio.checked = true;
  markRegion();
  showSubmit();
});

for (const box of [mapCanvas, regionList]) {
  box.addEventListener("pointerover", (event) => {
    // 손가락으로 누를 때는 표시하지 않는다. 손을 뗀 뒤에도 표시가 남을 수 있다.
    if (event.pointerType !== "touch") light(event.target.closest("[data-code]")?.dataset.code ?? null);
  });
  box.addEventListener("pointerleave", () => light(null));
}

// 좁은 화면에서는 지도를 접어 두고 이 단추로 편다. 넓은 화면에서는 단추 없이 지도가 늘 보인다(style.css).
mapToggle.addEventListener("click", () => {
  const open = mapBox.classList.toggle("open");
  mapToggle.setAttribute("aria-expanded", String(open));
  if (open) mapCanvas.scrollIntoView({ block: "nearest" });
});

async function loadOptions() {
  showMessage("지역 목록을 불러오는 중입니다.");
  const data = await getJson("/api/options");
  if (data.error) {
    showMessage(data.error, loadOptions);
    return;
  }
  fillRegions(data.regions);
  fillSelect(type, data.types);
  fillTones(data.tones);
  submit.disabled = false;
  showMessage("");
}

async function search() {
  const region = chosenRegion();
  const condition = `${regions.get(region).name} ${type.selectedOptions[0].text}`;
  const tone = form.elements.tone.value;
  const query = new URLSearchParams({ region, type: type.value, tone });

  submit.disabled = true;
  list.replaceChildren();
  notice.hidden = true;
  showMessage("불러오는 중입니다.");
  message.scrollIntoView({ block: "nearest" }); // 안내가 화면 밖에 있으면 보이게 한다.
  const data = await getJson(`/api/recommend?${query}`);
  submit.disabled = false;

  if (data.error) {
    showMessage(data.error, search);
  } else if (data.items.length === 0) {
    showMessage(`${condition}에 맞는 장소가 없습니다. 다른 조건을 선택해 보세요.`);
  } else {
    const warning = data.notice ? `. ${data.notice}` : "";
    showMessage(`${condition} ${data.items.length}곳${warning}`);
    // 추천 이유가 하나라도 있을 때만 AI가 썼다는 안내를 보여 준다.
    notice.hidden = !data.items.some((place) => place.reason);
    list.replaceChildren(...data.items.map(card));
    // 목록이 화면 아래로 밀려 있으면 안내가 화면 맨 위에 오게 옮긴다.
    if (list.getBoundingClientRect().top > window.innerHeight - LIST_PEEK) message.scrollIntoView({ block: "start" });
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  search();
});

drawMap();
loadOptions();
