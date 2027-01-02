// Copy buttons: data-copy names the element whose text is copied.
const textOf = el => (el.children.length ? [...el.children].map(c => c.textContent).join("\n") : el.textContent);

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.cssText = "position:fixed;opacity:0";
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  }
}

document.addEventListener("click", async e => {
  const button = e.target.closest("[data-copy]");
  if (!button) return;
  const source = document.getElementById(button.dataset.copy), status = document.getElementById("status");
  if (!(await copyText(textOf(source)))) {
    getSelection().selectAllChildren(source);
    return;
  }
  button.focus();
  const icon = button.classList.contains("icon");
  button.label ??= button.textContent;
  status.textContent = "Copied";
  if (icon) button.classList.add("ok");
  else button.textContent = "Copied";
  clearTimeout(button.timer);
  button.timer = setTimeout(() => {
    if (icon) button.classList.remove("ok");
    else button.textContent = button.label;
    status.textContent = "";
  }, 1800);
});
