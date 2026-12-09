/**
 * WS-010 live engine scan.
 *
 * Paste-in-one-call body for `tab.automation.evaluateScript` in Qoder's in-app browser:
 * it reads the colours Chromium actually paints on the loopback preview and computes the
 * WCAG 2.1 ratio with its own arithmetic, so the palette model in
 * `src/workspace-contrast.ts` can be checked against a real engine instead of against
 * itself. `contrast-engine-check.mts` re-computes these pairs and compares.
 *
 *   const src = readFileSync("apps/web/scripts/contrast-engine-scan.js", "utf8");
 *   await tab.automation.evaluateScript(src);           // while the page shows the workspace
 *
 * Measuring rows: the ordinary grid cells are read as rendered. The band rows
 * (`is-selected`, `is-filter-match`, ...) are measured through a temporary row appended
 * to the live tbody and removed again in the same call, because this preview session has
 * no click surface available; a synthetic row carries the class combination but not the
 * per-row attributes, so its numbers document the rules, not a user's selection state.
 *
 * Translucency: every paper is composited down to something opaque -- ancestor paints,
 * then the skin's `--skin-bg`, then white -- and `translucentCells` counts the cells whose
 * own background was not opaque. An earlier version stopped at the first painted layer and
 * dropped the alpha, which reported a 22% cyan tint on a dark surface as if it were the
 * solid tint colour; that flattered the dark skins and hid a real selection defect.
 */
function cubiContrastEngineScan() {
  var root = document.documentElement;

  function parse(value) {
    var match = /rgba?\(([^)]+)\)/.exec(value);
    if (!match) return null;
    var parts = match[1].split(",").map(function (item) { return parseFloat(item); });
    return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
  }
  function over(color, back) {
    if (color.a >= 1) return color;
    return {
      r: color.r * color.a + back.r * (1 - color.a),
      g: color.g * color.a + back.g * (1 - color.a),
      b: color.b * color.a + back.b * (1 - color.a),
      a: 1,
    };
  }
  function luminance(color) {
    var channels = [color.r, color.g, color.b].map(function (channel) {
      var value = channel / 255;
      return value <= 0.03928 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
  }
  function ratio(foreground, background) {
    var first = luminance(foreground);
    var second = luminance(background);
    return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
  }
  function hex(color) {
    return "#" + [color.r, color.g, color.b].map(function (channel) {
      return Math.round(channel).toString(16).padStart(2, "0");
    }).join("");
  }
  function paintOf(node) {
    // The paper an element actually shows: an opaque gradient stop wins over the
    // background-color under it, otherwise the colour composited over what is behind.
    var color = parse(getComputedStyle(node).backgroundColor);
    var stops = gradientStops(node).filter(function (stop) { return stop.a >= 1; });
    if (stops.length) return stops[0];
    return color && color.a > 0 ? color : null;
  }
  function opaqueBackdrop(element) {
    var stack = [];
    var node = element;
    while (node && node !== root) {
      var own = paintOf(node);
      if (own) {
        stack.push(own);
        if (own.a >= 1) break;
      }
      node = node.parentElement;
    }
    var base = node === root ? paintOf(root) : null;
    if (!base) base = parse(getComputedStyle(document.body).backgroundColor);
    if (!base || base.a < 1) {
      // Nothing opaque anywhere: fall back to the skin's own page colour, never to a
      // silent "white", and never to the raw translucent colour -- that is how a 22%
      // tint on a dark surface used to be reported as if it were solid.
      var skin = parse(getComputedStyle(root).getPropertyValue('--skin-bg'));
      base = skin && skin.a >= 1 ? skin : { r: 255, g: 255, b: 255, a: 1 };
    }
    var out = base;
    for (var index = stack.length - 1; index >= 0; index -= 1) out = over(stack[index], out);
    return out;
  }
  function gradientStops(element) {
    var image = getComputedStyle(element).backgroundImage;
    if (!image || image === "none") return [];
    var gradient = image.match(/gradient\(([\s\S]*)\)/);
    if (!gradient) return [];
    // `matchAll` is unreliable in this page context; `match` with /g gives the same list.
    return (gradient[1].match(/(#[0-9a-f]{3,8}|rgba?\([^)]*\))/gi) || []).map(parse).filter(Boolean);
  }
  function measure(element) {
    var style = getComputedStyle(element);
    var foreground = parse(style.color);
    if (!foreground) return null;
    var backdrop = opaqueBackdrop(element);
    var stops = gradientStops(element);
    var opaqueStops = stops.filter(function (stop) { return stop.a >= 1; });
    // An opaque gradient *is* the paper; the background-color under it never shows.
    var candidates = opaqueStops.length
      ? opaqueStops
      : stops.map(function (stop) { return over(stop, backdrop); }).concat([backdrop]);
    var worst = candidates
      .map(function (color) {
        var ink = foreground.a < 1 ? over(foreground, color) : foreground;
        return { bg: hex(color), color: hex(ink), ratio: Math.round(ratio(ink, color) * 100) / 100 };
      })
      .reduce(function (left, right) { return right.ratio < left.ratio ? right : left; });
    var own = parse(style.backgroundColor);
    return { color: worst.color, bg: worst.bg, engine: worst.ratio, paperAlpha: own ? own.a : 1 };
  }

  var pairs = {};
  var failing = 0;
  var cells = 0;
  var translucent = 0;
  var worstCell = null;
  [].slice.call(document.querySelectorAll("#cp-activity-grid tbody td")).forEach(function (cell) {
    var sample = measure(cell);
    if (!sample) return;
    cells += 1;
    if (sample.paperAlpha < 1) translucent += 1;
    var key = sample.color + "/" + sample.bg;
    if (!pairs[key]) pairs[key] = { color: sample.color, bg: sample.bg, engine: sample.engine, cells: 0 };
    pairs[key].cells += 1;
    if (sample.engine < 4.5) failing += 1;
    if (!worstCell || sample.engine < worstCell.engine) worstCell = sample;
  });

  var heads = [].slice.call(document.querySelectorAll("#cp-activity-grid thead th")).slice(0, 2)
    .map(measure).filter(Boolean);

  var tbody = document.querySelector("#cp-activity-grid tbody");
  var rows = {};
  if (tbody) {
    ["", "is-selected", "is-filter-match", "is-filter-match is-selected"].forEach(function (classes) {
      var row = document.createElement("tr");
      var cell = document.createElement("td");
      row.appendChild(cell);
      if (classes) row.className = classes;
      tbody.appendChild(row);
      var outline = getComputedStyle(row);
      rows[classes || "plain"] = {
        cell: measure(cell),
        outline: outline.outlineWidth + " " + outline.outlineStyle + " " + outline.outlineColor,
      };
      row.remove();
    });
  }

  var chrome = {};
  [".cp-statusbar", ".cp-toolbar", ".cp-p6 nav"].forEach(function (selector) {
    var element = document.querySelector(selector);
    if (!element) return;
    var sample = measure(element);
    if (sample) chrome[selector] = sample;
  });

  return {
    skin: root.getAttribute("data-cubi-theme"),
    colorSchemeAttribute: root.getAttribute("data-cubi-color-scheme"),
    computedColorScheme: getComputedStyle(root).colorScheme,
    themeSurfaceAttribute: root.getAttribute("data-cubi-theme-surface"),
    tablePresentation: {
      background: root.style.getPropertyValue("--cp-p6-bg-color"),
      text: root.style.getPropertyValue("--cp-p6-text-color"),
    },
    cells: cells,
    failing: failing,
    translucentCells: translucent,
    worstCell: worstCell,
    cellPairs: Object.keys(pairs).map(function (key) { return pairs[key]; })
      .sort(function (a, b) { return a.engine - b.engine; }),
    headerCells: heads,
    rowStates: rows,
    chrome: chrome,
    url: location.href,
  };
}
