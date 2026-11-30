// A "# region title" ... "# endregion" of an example is folded into a button that shows its lines.
// The lines stay in the block, so the copy button takes the whole file.
document$.subscribe(() => {
  for (const code of document.querySelectorAll("pre > code")) {
    let region = null;
    for (const line of [...code.querySelectorAll(":scope > span[id^='__span']")]) {
      const text = line.textContent.trim();
      const title = text.match(/^# region (.+)$/)?.[1];
      if (title) {
        region = document.createElement("span");
        region.className = "pashe-region";
        line.before(region);
        region.dataset.title = title;
      }
      if (!region) continue;
      region.append(line);
      if (text === "# endregion") {
        addButton(region);
        region = null;
      }
    }
  }
});

function addButton(region) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "pashe-fold";
  button.dataset.title = `${region.dataset.title}: ${region.children.length - 2} lines`;
  button.setAttribute("aria-label", button.dataset.title);
  const set = (open) => {
    button.setAttribute("aria-expanded", String(open));
    region.classList.toggle("pashe-folded", !open);
  };
  button.addEventListener("click", () => set(button.getAttribute("aria-expanded") !== "true"));
  region.before(button);
  set(false);
}
