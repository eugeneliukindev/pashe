// A "# region title" ... "# endregion" of an example is folded into a button that shows its lines.
// The lines stay in the block, so the copy button takes the whole file. The imports of pashe stay out of the fold.
document$.subscribe(() => {
  for (const code of document.querySelectorAll("pre > code")) {
    let region = null;
    let pasheImport = false;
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
      // an import of pashe stays in sight above the fold: what the example takes from pashe is read first
      if (/^(from|import) pashe\b/.test(text) || pasheImport) {
        pasheImport = text.endsWith("(") || (pasheImport && !text.endsWith(")"));
        region.before(line);
        continue;
      }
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
