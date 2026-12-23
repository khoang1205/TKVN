const rows = [...document.querySelectorAll(".gm-item")].map((row) => ({
    element: row,
    name: row.querySelector("input[readonly]"),
    quantity: row.querySelector("input[type=number]"),
    remove: row.querySelector("button"),
}));
const coins = [...document.querySelectorAll(".gm-coins input")];
const openButton = document.querySelector("#gm-open-catalog");
const empty = document.querySelector("#gm-empty-items");
const slotCount = document.querySelector("#gm-slot-count");
const dialog = document.querySelector("#gm-catalog");
const search = document.querySelector("#gm-catalog-search");
const status = document.querySelector("#gm-catalog-status");
const list = document.querySelector("#gm-catalog-list");
const navigation = document.querySelector("#gm-catalog-nav");
const previous = document.querySelector("#gm-catalog-prev");
const next = document.querySelector("#gm-catalog-next");
const pageNumber = document.querySelector("#gm-catalog-page");
const perPage = 12;
const collator = new Intl.Collator("vi", { numeric: true });
const format = new Intl.NumberFormat("vi");
let catalog = null;
let matches = [];
let page = 0;

const normalize = (value) => value.toLocaleLowerCase("vi")
    .normalize("NFD").replace(/\p{Diacritic}/gu, "").replaceAll("đ", "d");

function updateSlots() {
    const selected = rows.filter((row) => row.name.value || row.quantity.value);
    const used = selected.length + coins.filter((coin) => Number(coin.value) > 0).length;
    for (const row of rows) {
        row.element.hidden = !selected.includes(row);
        row.remove.setAttribute("aria-label", row.name.value ? "Bỏ " + row.name.value : "Bỏ vật phẩm");
    }
    empty.hidden = selected.length > 0;
    slotCount.textContent = used + "/" + rows.length + " ô đã dùng";
    openButton.disabled = used >= rows.length;
}

function choose(item) {
    const row = rows.find((entry) => entry.element.hidden);
    if (!row || openButton.disabled) {
        return;
    }
    row.name.value = item.label;
    row.quantity.value = "1";
    row.quantity.max = String(item.stack);
    updateSlots();
    dialog.close();
    row.quantity.focus();
}

function resultRow(item) {
    const row = document.createElement("li");
    const details = document.createElement("div");
    const name = document.createElement("strong");
    const stack = document.createElement("span");
    const button = document.createElement("button");

    name.textContent = item.label;
    stack.textContent = "Tối đa " + format.format(item.stack) + " mỗi ô";
    details.append(name, stack);
    button.textContent = "Chọn";
    button.type = "button";
    button.className = "secondary";
    button.setAttribute("aria-label", "Chọn " + item.label);
    button.addEventListener("click", () => choose(item));
    row.append(details, button);
    return row;
}

function renderCatalog() {
    const totalPages = Math.ceil(matches.length / perPage);
    status.textContent = matches.length ? format.format(matches.length) + " vật phẩm" : "Không tìm thấy vật phẩm.";
    list.replaceChildren(...matches.slice(page * perPage, (page + 1) * perPage).map(resultRow));
    list.scrollTop = 0;
    navigation.hidden = totalPages <= 1;
    pageNumber.textContent = "Trang " + (page + 1) + "/" + totalPages;
    previous.disabled = page === 0;
    next.disabled = page + 1 >= totalPages;
}

function filterCatalog() {
    if (catalog === null) {
        return;
    }
    const words = normalize(search.value.trim()).split(/\s+/);
    matches = catalog.filter((item) => words.every((word) => item.searchName.includes(word)));
    page = 0;
    renderCatalog();
}

async function openCatalog() {
    dialog.showModal();
    search.value = "";
    search.focus();
    if (catalog === null) {
        status.textContent = "Đang tải danh mục vật phẩm…";
        list.replaceChildren();
        navigation.hidden = true;
        try {
            const response = await fetch("/admin/items");
            if (!response.ok) {
                throw new Error("catalog");
            }
            const items = await response.json();
            catalog = items.map((item) => ({ ...item, searchName: normalize(item.label) }))
                .sort((a, b) => collator.compare(a.label, b.label));
        } catch {
            status.textContent = "Không tải được danh mục. Hãy đóng rồi mở lại sổ.";
            return;
        }
    }
    filterCatalog();
}

openButton.addEventListener("click", openCatalog);
document.querySelector("#gm-close-catalog").addEventListener("click", () => dialog.close());
search.addEventListener("input", filterCatalog);
previous.addEventListener("click", () => {
    page -= 1;
    renderCatalog();
});
next.addEventListener("click", () => {
    page += 1;
    renderCatalog();
});
for (const coin of coins) {
    coin.addEventListener("input", updateSlots);
}
for (const row of rows) {
    row.remove.addEventListener("click", () => {
        row.name.value = "";
        row.quantity.value = "";
        row.quantity.removeAttribute("max");
        updateSlots();
        openButton.focus();
    });
}
updateSlots();
