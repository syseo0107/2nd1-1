const root = document.documentElement;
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
const again = document.querySelector("#again");
const mapBox = document.querySelector("#map-box");
const mapToggle = document.querySelector("#map-toggle");
const mapCanvas = document.querySelector("#map-canvas");

const TITLE = document.title;
const FAILED = "장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.";
const CHANGED = "조건을 바꿨습니다. 찾기를 누르면 이 조건으로 다시 찾습니다.";
const CARD_PLACES = 6; // 기다리는 동안 보여 줄 카드 자리의 수. 서버가 한 번에 주는 장소 수의 상한과 같다.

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

// busy 는 기다리는 중이라는 표시(도는 고리)를 글 앞에 붙인다.
function showMessage(text, { retry, busy = false } = {}) {
  message.textContent = text;
  message.classList.toggle("busy", busy);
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
  // 링크 여섯 개의 글이 같으므로, 읽어 주는 이름에는 어느 장소인지와 새 창으로 열린다는 것을 넣는다.
  map.setAttribute("aria-label", `카카오맵에서 보기, ${place.name} (새 창)`);
  item.append(map);
  return item;
}

// 기다리는 동안 장소 카드가 놓일 자리를 보여 준다. 실제 카드와 같은 칸을 써서 높이가 거의 같다.
function waitingCard() {
  const item = element("li", "card waiting");
  item.setAttribute("aria-hidden", "true");
  const line = (className, ...widths) => {
    const node = element("p", className);
    widths.forEach((width, index) => {
      if (index) node.append(document.createElement("br"));
      const bar = element("span", "bar");
      bar.style.width = width;
      node.append(bar);
    });
    return node;
  };
  item.append(
    element("div", "photo"),
    line("name", "45%"),
    line("address", "80%"),
    line("reason", "100%", "100%", "60%"), // 좁은 화면에서는 두 줄만 보인다(style.css).
    line("map", "7em"),
  );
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
  tones.querySelectorAll(".tone").forEach((node) => node.remove()); // 자리를 잡아 두던 값을 지운다.
  tones.append(...labels);
  tones.disabled = false;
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
  regionList.replaceChildren(); // 자리를 잡아 두던 표시를 지운다.
  choices.forEach(({ code, name }, index) => {
    const { label = name, x, y } = drawn.get(code) ?? {};

    // 읽어 주는 이름은 보이는 글자(줄인 이름)와 같게 둔다. 온전한 이름은 풍선 도움말과 "지역" 옆에 나온다.
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "region";
    radio.value = code;
    radio.checked = index === 0;
    radio.title = name;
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
      pin.title = name;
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
// 좁은 화면에서는 찾기 단추가 화면 아래에 붙어 있어 옮길 일이 없다(style.css).
function showSubmit() {
  const { top, bottom } = submit.getBoundingClientRect();
  if (top < 0) regionName.scrollIntoView({ block: "start" });
  else if (bottom > window.innerHeight) submit.scrollIntoView({ block: "nearest" });
}

// 찾은 조건을 주소에 담는다. 주소를 보내거나, 새로 고치거나, 뒤로 가도 같은 결과를 다시 볼 수 있다.
const kept = new Map(); // 주소의 조건 → 서버가 준 결과. 뒤로 가기와 앞으로 가기에서는 다시 부르지 않는다.
let ready = false; // 지역 목록을 받아 고를 수 있게 됐는가
let shown = null; // 지금 보이는 결과를 찾은 조건. 보이는 결과가 없으면 null.
let turn = 0; // 찾기를 시작할 때마다 하나씩 는다. 늦게 온 앞선 답을 버리는 데 쓴다.
let idle = ""; // 찾기 전에 보일 안내. 서버가 지역 목록을 새로 받지 못했다고 알리면 그 글이 들어간다.

function conditions() {
  return { region: chosenRegion(), type: type.value, tone: tones.querySelector("input:checked")?.value };
}

// 주소에 담긴 조건을 고르는 칸에 옮긴다. 지역과 장소 종류가 목록에 있을 때만 옮기고 true 를 돌려준다.
function applyAddress() {
  const wanted = new URLSearchParams(location.search);
  const region = regions.get(wanted.get("region"));
  const kind = [...type.options].find((option) => option.value === wanted.get("type"));
  if (!region || !kind) return false;
  region.radio.checked = true;
  kind.selected = true;
  const tone = [...tones.querySelectorAll("input")].find((radio) => radio.value === wanted.get("tone"));
  if (tone) tone.checked = true;
  markRegion();
  return true;
}

// 결과를 본 뒤 조건을 바꾸면, 보이는 결과가 옛 조건의 것임을 알린다. 조건을 되돌리면 안내를 지운다.
function markChanged() {
  message.querySelector(".changed")?.remove();
  if (!shown) return;
  const now = conditions();
  // 앞의 안내와 이어서 읽히지 않게 사이를 띄운다. 화면에서는 줄이 바뀌어 보인다.
  if (Object.keys(shown).some((key) => shown[key] !== now[key])) message.append(element("span", "changed", ` ${CHANGED}`));
}

// AI가 썼다는 안내를 보이거나 숨긴다. 기다리는 동안 잡아 둔 자리 표시도 함께 푼다.
function showNotice(on) {
  notice.classList.remove("holding");
  notice.hidden = !on;
}

// 결과를 지우고 처음 모습으로 돌린다. 고른 조건은 그대로 둔다.
function clearResult() {
  turn += 1;
  shown = null;
  submit.disabled = !ready;
  list.removeAttribute("aria-busy");
  list.replaceChildren();
  showNotice(false);
  again.hidden = true;
  showMessage(idle);
  document.title = TITLE;
  root.classList.remove("opening");
}

// 기다리는 모습. 찾기를 잠그고, 안내와 함께 AI 안내와 장소 카드가 놓일 자리를 보여 준다.
// 자리를 미리 잡아 두면 결과가 왔을 때 화면이 밀리지 않는다.
function showWaiting() {
  submit.disabled = true;
  again.hidden = true;
  notice.hidden = false;
  notice.classList.add("holding");
  list.setAttribute("aria-busy", "true");
  list.replaceChildren(...Array.from({ length: CARD_PLACES }, waitingCard));
  showMessage("불러오는 중입니다. 보통 5초쯤 걸립니다.", { busy: true });
  // 안내와 카드 자리가 화면 아래로 밀려 있으면 안내가 화면 맨 위에 오게 옮긴다. 화면 밖에만 있으면 보이게 한다.
  const below = list.getBoundingClientRect().top > window.innerHeight - LIST_PEEK;
  message.scrollIntoView({ block: below ? "start" : "nearest" });
}

regionList.addEventListener("change", markRegion);
form.addEventListener("change", markChanged);

// 지도에서 누르면 목록의 같은 지역이 골라진다. 찾기는 누르지 않는다.
mapCanvas.addEventListener("click", (event) => {
  const region = regions.get(event.target.closest("[data-code]")?.dataset.code);
  if (!region) return;
  region.radio.checked = true;
  markRegion();
  markChanged();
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

// 목록 끝에서 조건으로 돌아간다. 이어서 키보드로 고를 수 있게 고른 지역에 초점을 둔다.
again.querySelector("button").addEventListener("click", () => {
  regionName.scrollIntoView({ block: "start" });
  regionList.querySelector("input:checked")?.focus({ preventScroll: true });
});

// 주소에 찾을 조건이 담겨 있어 보이는가. 지역 목록을 받기 전이라 지도에 그려진 지역인지와 종류의 모양만 본다.
function looksLikeSearch() {
  const wanted = new URLSearchParams(location.search);
  const drawn = mapData?.regions.some((item) => item.code === wanted.get("region")) ?? false;
  return drawn && /^\d+$/.test(wanted.get("type") ?? "");
}

async function loadOptions() {
  // 조건이 담긴 주소로 들어왔으면 지역 목록을 받기 전부터 기다리는 모습을 보여 준다.
  const early = looksLikeSearch();
  if (early) showWaiting();
  else showMessage("지역 목록을 불러오는 중입니다.", { busy: true });

  const data = await getJson("/api/options");
  if (data.error) {
    clearResult();
    showMessage(data.error, { retry: loadOptions });
    message.scrollIntoView({ block: "nearest" }); // 낮은 화면에서는 안내가 조건 아래로 밀려 있으므로 보이게 옮긴다.
    return;
  }
  fillRegions(data.regions);
  fillSelect(type, data.types);
  fillTones(data.tones);
  ready = true;
  idle = data.notice ?? "";
  // 주소의 조건이 목록에 있으면 그 조건으로 바로 찾는다. 없으면 처음 모습으로 둔다.
  if (applyAddress()) {
    search({ record: false });
    return;
  }
  clearResult();
  if (early) window.scrollTo({ top: 0 }); // 기다리는 모습을 보여 주며 내려온 화면을 되돌린다.
}

// record: 찾은 조건을 방문 기록에 새로 남길지. reuse: 받아 둔 결과가 있으면 다시 부르지 않고 쓸지.
async function search({ record = true, reuse = false } = {}) {
  const wanted = conditions();
  const condition = `${regions.get(wanted.region).name} ${type.selectedOptions[0].text}`;
  const query = new URLSearchParams(wanted).toString();
  if (record && location.search !== `?${query}`) history.pushState(null, "", `?${query}`);

  const mine = (turn += 1);
  shown = null;
  document.title = TITLE;
  let data = reuse ? kept.get(query) : null;
  if (!data) {
    // 주소의 조건으로 열어 이미 기다리는 모습이면 다시 그리지 않는다.
    if (list.getAttribute("aria-busy") !== "true") showWaiting();
    data = await getJson(`/api/recommend?${query}`);
    if (mine !== turn) return; // 기다리는 사이에 다른 조건으로 다시 찾았다.
  }

  submit.disabled = false;
  list.removeAttribute("aria-busy");
  root.classList.remove("opening"); // 결과 자리가 잡혔으니 감춰 둔 출처 줄을 다시 보인다.
  if (data.error) {
    list.replaceChildren();
    showNotice(false);
    again.hidden = true;
    showMessage(data.error, { retry: () => search({ record: false }) });
    return;
  }

  // 추천 이유까지 모두 받은 결과만 받아 둔다. 일부가 빠진 결과는 다음에 다시 부른다.
  if (!data.notice) kept.set(query, data);
  shown = wanted;
  document.title = `${condition} | ${TITLE}`;
  if (data.items.length === 0) {
    list.replaceChildren();
    showNotice(false);
    again.hidden = true;
    showMessage(`${condition}에 맞는 장소가 없습니다. 다른 조건을 선택해 보세요.`);
    markChanged();
    return;
  }
  const warning = data.notice ? `. ${data.notice}` : "";
  showMessage(`${condition} ${data.items.length}곳${warning}`);
  // 추천 이유가 하나라도 있을 때만 AI가 썼다는 안내를 보여 준다.
  showNotice(data.items.some((place) => place.reason));
  list.replaceChildren(...data.items.map(card));
  again.hidden = false;
  markChanged(); // 기다리는 사이에 조건을 바꿨으면 바로 알린다.
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  search();
});

// 뒤로 가기와 앞으로 가기. 주소에 조건이 있으면 그 결과를 다시 보여 주고, 없으면 처음 모습으로 돌린다.
window.addEventListener("popstate", () => {
  if (!ready) return;
  if (applyAddress()) search({ record: false, reuse: true });
  else clearResult();
});

drawMap();
loadOptions();
