export function escapeHtml(value) {
  let output = "";
  for (const char of String(value ?? "")) {
    const code = char.charCodeAt(0);
    if (code === 38) output += "&amp;";
    else if (code === 60) output += "&lt;";
    else if (code === 62) output += "&gt;";
    else if (code === 34) output += "&quot;";
    else if (code === 39) output += "&#39;";
    else output += char;
  }
  return output;
}

export function renderInlineMarkdown(text) {
  const tokens = [];
  // 使用 \x00 包裹的 UUID 风格占位符，避免与用户输入冲突
  let counter = 0;
  function stash(html) {
    const key = "\x00KBTK" + (counter++) + "\x00";
    tokens.push(html);
    return key;
  }
  function restore(rendered) {
    return rendered.replace(/\x00KBTK(\d+)\x00/g, (_, index) => tokens[Number(index)] || "");
  }
  const withCode = String(text || "").replace(/`([^`]+)`/g, (_, code) => stash("<code>" + escapeHtml(code) + "</code>"));
  const withMath = withCode.replace(/\$([^$\n]+)\$/g, (_, expr) => stash("<span class=\"math-inline\" data-math=\"" + escapeHtml(expr.trim()) + "\">" + escapeHtml(expr.trim()) + "</span>"));
  return restore(escapeHtml(withMath).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"));
}

export function renderMarkdown(markdown) {
  const text = String(markdown || "").replace(/\r\n/g, "\n").trim();
  if (!text) return "<p>暂无内容。</p>";
  const html = [];
  const lines = text.split("\n");
  const listStack = [];
  let paraLines = [];
  function flushPara() {
    if (!paraLines.length) return;
    html.push("<p>" + renderInlineMarkdown(paraLines.join(" ")) + "</p>");
    paraLines = [];
  }
  function flushAll() {
    while (listStack.length) {
      const level = listStack.pop();
      if (level.liOpen) html.push("</li>");
      html.push("</" + level.type + ">");
    }
  }
  function closeListsTo(indent) {
    while (listStack.length && listStack[listStack.length - 1].indent > indent) {
      const level = listStack.pop();
      if (level.liOpen) html.push("</li>");
      html.push("</" + level.type + ">");
    }
  }
  function ensureList(type, indent) {
    closeListsTo(indent);
    let current = listStack[listStack.length - 1];
    if (current && indent === current.indent && current.type !== type) {
      const level = listStack.pop();
      if (level.liOpen) html.push("</li>");
      html.push("</" + level.type + ">");
      current = listStack[listStack.length - 1];
    }
    if (!current || indent > current.indent) {
      html.push("<" + type + ">");
      listStack.push({ type, indent, liOpen: false });
      return;
    }
    if (indent === current.indent && current.liOpen) {
      html.push("</li>");
      current.liOpen = false;
    }
  }

  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    const indent = (line.match(/^\s*/) || [""])[0].length;
    const trimmed = line.trim();
    if (!trimmed) { flushPara(); flushAll(); index++; continue; }

    if (trimmed.startsWith("$$")) {
      flushPara(); flushAll();
      let expr = "";
      if (trimmed === "$$") {
        const mathLines = []; index++;
        while (index < lines.length && lines[index].trim() !== "$$") { mathLines.push(lines[index]); index++; }
        expr = mathLines.join("\n");
      } else if (trimmed.endsWith("$$") && trimmed.length > 4) {
        expr = trimmed.slice(2, -2);
      } else {
        const mathLines = [trimmed.slice(2)]; index++;
        while (index < lines.length) { const ml = lines[index]; if (ml.trim().endsWith("$$")) { mathLines.push(ml.trim().slice(0, -2)); break; } mathLines.push(ml); index++; }
        expr = mathLines.join("\n");
      }
      html.push("<div class=\"math-block\" data-math=\"" + escapeHtml(expr.trim()) + "\">" + escapeHtml(expr.trim()) + "</div>");
      index++; continue;
    }

    const heading = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      flushPara(); flushAll();
      const level = Math.min(3, heading[1].length);
      html.push("<h" + level + ">" + renderInlineMarkdown(heading[2]) + "</h" + level + ">");
      index++; continue;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.*)$/);
    if (ulMatch) { flushPara(); ensureList("ul", indent); html.push("<li>" + renderInlineMarkdown(ulMatch[1])); listStack[listStack.length - 1].liOpen = true; index++; continue; }

    const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    if (olMatch) { flushPara(); ensureList("ol", indent); html.push("<li>" + renderInlineMarkdown(olMatch[1])); listStack[listStack.length - 1].liOpen = true; index++; continue; }

    flushAll();
    paraLines.push(trimmed);
    index++;
  }
  flushPara(); flushAll();
  return html.join("");
}

export function enhanceMathRendering(root) {
  if (!root || typeof root.querySelectorAll !== "function") return;
  const tryRender = (node, displayMode) => {
    const source = node.getAttribute("data-math") || node.textContent || "";
    if (window.katex?.render) {
      try { window.katex.render(source, node, { displayMode, throwOnError: false, strict: "ignore" }); return; } catch (_) {}
    }
    node.textContent = source;
  };
  root.querySelectorAll(".math-inline").forEach(node => tryRender(node, false));
  root.querySelectorAll(".math-block").forEach(node => tryRender(node, true));
}

export function setMarkdownContent(container, markdown) {
  container.innerHTML = renderMarkdown(markdown);
  enhanceMathRendering(container);
}
