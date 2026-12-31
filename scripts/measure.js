// 현재 화면에서 확인할 후보를 모은다. 페이지를 바꾸지 않고, 네트워크에 접속하지 않는다.
// 브라우저 도구의 페이지 안 실행 기능에 이 식 전체를 넘겨 호출한다. 예: (이 식)()
// 결과는 결함 목록이 아니다. 후보를 캡처와 기준에 대조한 뒤 판정한다.
() => {
  const LIMIT = 20;
  const round = (n) => Math.round(n * 10) / 10;
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { x: round(r.left), y: round(r.top), w: round(r.width), h: round(r.height) };
  };
  const shown = (el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility === "visible" && !el.closest("[inert]");
  };
  const label = (el) => {
    const text = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("title") || el.getAttribute("name") || "").trim();
    return `${el.tagName.toLowerCase()} ${text.replace(/\s+/g, " ").slice(0, 40)}`.trim();
  };
  const report = (items) => ({ count: items.length, sample: items.slice(0, LIMIT) });

  const controls = [
    ...document.querySelectorAll(
      "a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=tab], [role=link], [role=checkbox], [role=switch]"
    ),
  ].filter(shown);

  // WCAG 2.5.8: 24px 미만이어도 간격이 충분하거나 문장 안의 링크이면 예외가 될 수 있다.
  const center = (r) => [r.left + r.width / 2, r.top + r.height / 2];
  const small = controls.filter((el) => {
    const r = el.getBoundingClientRect();
    return r.width < 24 || r.height < 24;
  });
  const crowded = (el) => {
    const [cx, cy] = center(el.getBoundingClientRect());
    return controls.some((other) => {
      if (other === el || el.contains(other) || other.contains(el)) return false;
      const r = other.getBoundingClientRect();
      if (small.includes(other)) {
        const [ox, oy] = center(r);
        return Math.hypot(cx - ox, cy - oy) < 24;
      }
      const dx = Math.max(r.left - cx, 0, cx - r.right);
      const dy = Math.max(r.top - cy, 0, cy - r.bottom);
      return Math.hypot(dx, dy) < 12;
    });
  };
  // <sup>처럼 글자 요소로 감싼 링크도 있으므로, 줄 안에 놓인 조상을 따라 올라가며 이웃한 글을 찾는다.
  const inSentence = (el) => {
    for (let node = el; node && getComputedStyle(node).display === "inline"; node = node.parentElement) {
      const beside = [...(node.parentElement?.childNodes ?? [])];
      if (beside.some((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 1)) return true;
    }
    return false;
  };
  const targets = small.map((el) => ({ item: label(el), ...box(el), crowded: crowded(el), inSentence: inSentence(el) }));
  const suspects = targets.filter((t) => t.crowded && !t.inSentence);

  const root = document.documentElement;
  const wide = [...document.body.querySelectorAll("*")].filter((el) => {
    // 화면 읽기 프로그램용으로 1px 안팎에 숨긴 글은 잘린 것이 아니다.
    if (!shown(el) || el.scrollWidth <= el.clientWidth + 1 || el.clientWidth <= 2 || el.clientHeight <= 2) return false;
    return ["auto", "scroll", "hidden", "clip"].includes(getComputedStyle(el).overflowX);
  });

  // 페이지를 옆으로 늘린 요소. 스스로 스크롤하거나 자르는 상자 안에 있으면 원인이 아니다.
  const contained = (el) => {
    for (let p = el.parentElement; p && p !== document.body && p !== root; p = p.parentElement) {
      if (getComputedStyle(p).overflowX !== "visible") return true;
    }
    return false;
  };
  const sticksOut = [...document.body.querySelectorAll("*")].filter(
    (el) => shown(el) && el.getBoundingClientRect().right + scrollX > root.clientWidth + 1 && !contained(el)
  );

  const ids = new Map();
  for (const el of document.querySelectorAll("[id]")) ids.set(el.id, (ids.get(el.id) || 0) + 1);
  const missing = [];
  for (const el of document.querySelectorAll("[aria-labelledby], [aria-describedby], [aria-controls]")) {
    for (const name of ["aria-labelledby", "aria-describedby", "aria-controls"]) {
      for (const id of (el.getAttribute(name) || "").split(/\s+/).filter(Boolean)) {
        if (!document.getElementById(id)) missing.push(`${label(el)}: ${name}=${id}`);
      }
    }
  }

  const active = document.activeElement;
  const style = active && getComputedStyle(active);
  return {
    viewport: { w: innerWidth, h: innerHeight, usable: root.clientWidth, ratio: devicePixelRatio },
    lang: root.lang,
    pageScrollsSideways: root.scrollWidth > root.clientWidth + 1,
    controls: controls.length,
    smallTargets: { ...report(suspects), all: small.length, crowded: targets.filter((t) => t.crowded).length, inSentence: targets.filter((t) => t.inSentence).length },
    sticksOut: report(sticksOut.map((el) => ({ item: label(el), ...box(el) }))),
    clippedOrScrolling: report(wide.map((el) => ({ item: label(el), ...box(el), content: el.scrollWidth, overflow: getComputedStyle(el).overflowX }))),
    duplicateIds: report([...ids].filter(([, n]) => n > 1).map(([id, n]) => `${id} x${n}`)),
    missingReferences: report(missing),
    // 초점은 Tab을 누를 때마다 다시 호출해 순서를 적고, 눈에 보이는지는 캡처로 판정한다.
    focus:
      active && active !== document.body
        ? { item: label(active), ...box(active), outline: `${style.outlineStyle} ${style.outlineWidth}`, shadow: style.boxShadow !== "none" }
        : null,
  };
}
