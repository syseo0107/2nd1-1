const form = document.querySelector("#form");
const region = document.querySelector("#region");
const type = document.querySelector("#type");
const tones = document.querySelector("#tones");
const submit = document.querySelector("#submit");
const message = document.querySelector("#message");
const notice = document.querySelector("#notice");
const list = document.querySelector("#list");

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
