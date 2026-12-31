const form = document.querySelector("#form");
const region = document.querySelector("#region");
const type = document.querySelector("#type");
const submit = document.querySelector("#submit");
const message = document.querySelector("#message");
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
  return item;
}

function fillSelect(select, choices) {
  select.replaceChildren(...choices.map(({ code, name }) => new Option(name, code)));
  select.disabled = false;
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
  submit.disabled = false;
  showMessage("");
}

async function search() {
  const condition = `${region.selectedOptions[0].text} ${type.selectedOptions[0].text}`;
  const query = new URLSearchParams({ region: region.value, type: type.value });

  submit.disabled = true;
  list.replaceChildren();
  showMessage("불러오는 중입니다.");
  const data = await getJson(`/api/recommend?${query}`);
  submit.disabled = false;

  if (data.error) {
    showMessage(data.error, search);
  } else if (data.items.length === 0) {
    showMessage(`${condition}에 맞는 장소가 없습니다. 다른 조건을 선택해 보세요.`);
  } else {
    showMessage(`${condition} ${data.items.length}곳`);
    list.replaceChildren(...data.items.map(card));
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  search();
});

loadOptions();
