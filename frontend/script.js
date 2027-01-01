const form = document.querySelector("#form");
const region = document.querySelector("#region");
const type = document.querySelector("#type");
const tones = document.querySelector("#tones");
const submit = document.querySelector("#submit");
const message = document.querySelector("#message");
const notice = document.querySelector("#notice");
const list = document.querySelector("#list");
const mapToggle = document.querySelector("#map-toggle");
const mapPanel = document.querySelector("#map-panel");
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

// 지도에서 지역 고르기. 지도는 지역 칸을 채우는 또 하나의 방법이고, 고른 값은 지역 칸에 담긴다.
// 도형 자료(REGION_MAP)는 같은 주소의 map.js 에 있다. 외부 지도 서비스는 부르지 않는다.
const SVG = "http://www.w3.org/2000/svg";
const mapParts = new Map(); // 지역 코드 → 그 지역의 도형과 이름표

function svgNode(tag, attributes) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

// 지역 칸에 담긴 지역을 지도에 표시한다.
function markMap() {
  for (const [code, { shapes, pin }] of mapParts) {
    const chosen = code === region.value;
    shapes.forEach((shape) => shape.classList.toggle("on", chosen));
    pin.setAttribute("aria-pressed", String(chosen));
  }
}

function openMap() {
  markMap();
  mapPanel.hidden = false;
  mapToggle.setAttribute("aria-expanded", "true");
  mapPanel.scrollIntoView({ block: "nearest" });
}

function closeMap() {
  mapPanel.hidden = true;
  mapToggle.setAttribute("aria-expanded", "false");
  // 닫히면서 포인터가 떠난 것을 알 수 없으므로, 올려놓았을 때의 표시를 지운다.
  mapCanvas.querySelectorAll(".hot").forEach((node) => node.classList.remove("hot"));
}

// 지도에서 고르면 지역 칸에 넣고 지도를 닫는다. 찾기는 누르지 않는다.
function chooseOnMap(code) {
  region.value = code;
  closeMap();
  region.focus();
}

function buildMap(regions) {
  if (typeof REGION_MAP === "undefined") {
    mapToggle.hidden = true;
    return;
  }
  const shapeData = new Map(REGION_MAP.regions.map((item) => [item.code, item]));
  const listed = new Set(regions.map(({ code }) => code));
  const svg = svgNode("svg", { viewBox: `0 0 ${REGION_MAP.width} ${REGION_MAP.height}`, "aria-hidden": "true" });
  const inset = REGION_MAP.inset;

  // 도형. 서버 목록에 없는 지역은 흐리게 그리고 누를 수 없다.
  for (const { code, d } of REGION_MAP.regions) {
    const shapes = [svgNode("path", { d, class: "shape" })];
    if (code === inset.code) {
      const { x, y, width, height } = inset;
      shapes.push(svgNode("rect", { x, y, width, height, class: "shape frame" }));
    }
    if (listed.has(code)) mapParts.set(code, { shapes });
    else shapes.forEach((shape) => shape.classList.add("off"));
    svg.append(...shapes);
  }
  mapCanvas.append(svg);

  // 이름표. 지역 칸과 같은 차례로 만든다. 키보드와 화면 낭독기는 이름표로 고른다.
  for (const { code, name } of regions) {
    const parts = mapParts.get(code);
    if (!parts) continue; // 지도에 없는 지역은 지역 칸에서 고른다.
    const { label, x, y } = shapeData.get(code);
    const pin = element("button", "pin", label);
    pin.type = "button";
    pin.setAttribute("aria-label", name.includes(label) ? name : `${label}, ${name}`);
    pin.style.left = `${x}%`;
    pin.style.top = `${y}%`;
    parts.pin = pin;

    const light = (on) => [...parts.shapes, pin].forEach((node) => node.classList.toggle("hot", on));
    for (const node of [...parts.shapes, pin]) {
      node.addEventListener("click", () => chooseOnMap(code));
      // 손가락으로 누를 때는 올려놓은 표시를 하지 않는다. 손을 뗀 뒤에도 표시가 남을 수 있다.
      node.addEventListener("pointerenter", (event) => {
        if (event.pointerType !== "touch") light(true);
      });
      node.addEventListener("pointerleave", () => light(false));
    }
    pin.addEventListener("focus", () => light(true));
    pin.addEventListener("blur", () => light(false));
    mapCanvas.append(pin);
  }

  const caption = element("span", "inset-name", inset.label);
  caption.style.left = `${((inset.x + inset.width / 2) / REGION_MAP.width) * 100}%`;
  caption.style.top = `${((inset.y + inset.height) / REGION_MAP.height) * 100}%`;
  mapCanvas.append(caption);

  mapToggle.disabled = false;
}

mapToggle.addEventListener("click", () => (mapPanel.hidden ? openMap() : closeMap()));
// Esc 로 지도를 닫는다. 초점이 단추에 있을 때와 지도 안에 있을 때 모두 듣는다.
function closeOnEscape(event) {
  if (event.key !== "Escape" || mapPanel.hidden) return;
  closeMap();
  mapToggle.focus();
}
mapToggle.addEventListener("keydown", closeOnEscape);
mapPanel.addEventListener("keydown", closeOnEscape);
region.addEventListener("change", markMap);

async function loadOptions() {
  showMessage("지역 목록을 불러오는 중입니다.");
  const data = await getJson("/api/options");
  if (data.error) {
    showMessage(data.error, loadOptions);
    return;
  }
  fillSelect(region, data.regions);
  fillSelect(type, data.types);
  fillTones(data.tones);
  buildMap(data.regions);
  submit.disabled = false;
  showMessage("");
}

async function search() {
  const condition = `${region.selectedOptions[0].text} ${type.selectedOptions[0].text}`;
  const tone = form.elements.tone.value;
  const query = new URLSearchParams({ region: region.value, type: type.value, tone });

  submit.disabled = true;
  list.replaceChildren();
  notice.hidden = true;
  showMessage("불러오는 중입니다.");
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
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  search();
});

loadOptions();
