// Playing now: move the clock and the timed lyrics between server refreshes.
(() => {
  const started = new WeakMap();
  const clock = (s) => {
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const ss = String(Math.floor(s % 60)).padStart(2, "0");
    return h ? h + ":" + String(m).padStart(2, "0") + ":" + ss : m + ":" + ss;
  };
  const tick = () => {
    for (const item of document.querySelectorAll(".ml-now-item[data-position]")) {
      if (!started.has(item)) started.set(item, performance.now());
      const total = Number(item.dataset.total);
      const passed = (performance.now() - started.get(item)) / 1000;
      let at = Number(item.dataset.position) + Number(item.dataset.rate) * passed;
      if (total) at = Math.min(at, total);
      const label = item.querySelector(".mm-clock");
      if (label && at) label.textContent = total ? clock(at) + " / " + clock(total) : clock(at);
      const fill = item.querySelector(".ml-now-bar > div");
      if (fill && total) fill.style.width = Math.min(100, (100 * at) / total).toFixed(2) + "%";
      const box = item.querySelector(".ml-now-lyrics");
      if (!box) continue;
      box.lines ||= JSON.parse(box.dataset.lyrics);
      let now = -1;
      while (now + 1 < box.lines.length && box.lines[now + 1][0] <= at) now += 1;
      [now - 1, now, now + 1].forEach((line, row) => {
        const text = box.lines[line]?.[1] || String.fromCharCode(160);
        if (box.children[row].textContent !== text) box.children[row].textContent = text;
      });
    }
  };
  setInterval(tick, 200);
  document.addEventListener("htmx:afterSettle", tick);
  tick();
})();
