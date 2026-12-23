const status = document.querySelector("#player-status");
const options = JSON.parse(document.querySelector("#player-options").textContent);

// Lỗi của Ruffle/Flash được ghi vào portal.log để biết vì sao màn hình bị đen.
let logged = 0;
function report(kind, parts) {
    if (logged++ >= 300) return;
    const text = `${kind} ${parts.map((part) => part?.stack ?? String(part)).join(" ")}`;
    navigator.sendBeacon("/client-log", text.slice(0, 2000));
}
for (const kind of ["error", "warn"]) {
    const original = console[kind].bind(console);
    console[kind] = (...parts) => {
        report(kind, parts);
        original(...parts);
    };
}
window.addEventListener("error", (event) => report("window", [event.message]));
window.addEventListener("unhandledrejection", (event) => report("promise", [event.reason]));

async function startGame() {
    const source = window.RufflePlayer?.newest();
    if (!source) {
        throw new Error("Không tải được Ruffle.");
    }
    const player = source.createPlayer();
    document.querySelector("#player").append(player);
    await player.ruffle().load({
        ...options,
        autoplay: "on",
        maxExecutionDuration: 300,
        unmuteOverlay: "hidden",
        openUrlMode: "deny",
        logLevel: "warn",
        allowScriptAccess: false,
        upgradeToHttps: false,
        fontSources: ["/fonts/arial.ttf", "/fonts/arialbd.ttf"],
        defaultFonts: {
            sans: ["Arial"],
            serif: ["Arial"],
            typewriter: ["Arial"],
        },
    });
    status.hidden = true;
}

startGame().catch((error) => {
    status.textContent = "Không mở được máy khách. Hãy tải lại trang và thử lại.";
    console.error(error);
});
