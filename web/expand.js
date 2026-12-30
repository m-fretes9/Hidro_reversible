"use strict";

const chartDialog = byId("chart-dialog");
const dialogContent = byId("chart-dialog-content");
let expanded;

function redrawAfterMove() {
  requestAnimationFrame(() => {
    draw();
    drawOperation();
    drawDay();
    drawMoves();
    drawPqReference();
  });
}

for (const plot of document.querySelectorAll(".plot")) {
  const parent = plot.closest(".signal") || plot.parentElement;
  const title = parent.querySelector("h3, summary")?.textContent.trim() || "Gráfico";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "secondary expand-chart";
  button.textContent = "Agrandar";
  button.setAttribute("aria-label", `Agrandar ${title}`);
  plot.before(button);
  button.addEventListener("click", () => {
    if (expanded) return;
    const anchor = document.createComment("Ubicación del gráfico");
    const isCard = parent.classList.contains("signal");
    const item = isCard ? parent : plot;
    item.before(anchor);
    expanded = { item, anchor, button };
    const context = parent.closest("#operating-view") ? ` · ${byId("operating-time").textContent}` : "";
    byId("chart-dialog-title").textContent = title + context;
    dialogContent.append(item);
    // Selectors and legends specific to an individual plot remain available
    // while their container is open behind the modal.
    const legend = parent.closest("#temporal-response")?.querySelectorAll(".chart-footer .legend") || [];
    const extras = [...legend, ...(isCard ? [] : parent.querySelectorAll("p, ul"))].map((node) => node.cloneNode(true));
    for (const extra of extras) {
      extra.removeAttribute("id");
      dialogContent.append(extra);
    }
    button.hidden = true;
    chartDialog.showModal();
    byId("chart-dialog-close").focus();
    redrawAfterMove();
  });
}
byId("chart-dialog-close").addEventListener("click", () => chartDialog.close());
chartDialog.addEventListener("close", () => {
  if (!expanded) return;
  const { item, anchor, button } = expanded;
  anchor.replaceWith(item);
  dialogContent.replaceChildren();
  button.hidden = false;
  button.focus();
  expanded = undefined;
  redrawAfterMove();
});
