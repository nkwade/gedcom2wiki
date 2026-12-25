// The map on the places page, and the small one on the page of a place.
"use strict";

(() => {
  const { element, pageUrl } = window.gedcom2wiki;
  const container = document.getElementById("map");
  if (!container) return;
  const svg = d3.select(container).select("svg");
  const popup = container.querySelector(".popup");
  const only = container.dataset.place;

  const MAX_LISTED = 40;
  const MAX_ZOOM = 400;
  const PLACE_ZOOM = 14; // on the page of one place
  const ANTARCTICA = "010";

  const { clientWidth: width, clientHeight: height } = container;
  const land = topojson.feature(window.WORLD, window.WORLD.objects.countries);
  land.features = land.features.filter((country) => country.id !== ANTARCTICA);
  const projection = d3.geoMercator().fitSize([width, height], land);

  const places = window.FAMILY_TREE.places
    .filter(([, page, position]) => position && (!only || page === only))
    .map(([name, page, [lat, lon, approximate], counts]) => {
      const [x, y] = projection([lon, lat]);
      return { name, page, x, y, approximate: Boolean(approximate), counts };
    });

  const world = svg.append("g");
  world.selectAll("path").data(land.features).join("path")
    .attr("class", "land").attr("d", d3.geoPath(projection));
  const pins = svg.append("g");

  let hidden = new Set(); // the filters that are off
  let transform = d3.zoomIdentity;

  const radius = (pin) => (pin.places.length > 1 ? 9 + Math.min(6, 2 * Math.log10(pin.places.length) + 1) : 7);

  // A drop with its point on the place
  function drop(pin) {
    const r = radius(pin);
    return `M0,0 C${-0.3 * r},${-0.9 * r} ${-r},${-1.1 * r} ${-r},${-2 * r}` +
      ` A${r},${r} 0 1 1 ${r},${-2 * r} C${r},${-1.1 * r} ${0.3 * r},${-0.9 * r} 0,0Z`;
  }

  // Join places that would overlap; the busiest one decides where the pin goes
  function cluster() {
    const DISTANCE = 26;
    const cells = new Map();
    const result = [];
    const visible = places
      .map((place) => ({ ...place, events: d3.sum(place.counts, (n, kind) => (hidden.has(kind) ? 0 : n)) }))
      .filter((place) => place.events)
      .sort((a, b) => b.events - a.events);
    for (const place of visible) {
      const [x, y] = transform.apply([place.x, place.y]);
      const column = Math.floor(x / DISTANCE), row = Math.floor(y / DISTANCE);
      let near = null;
      for (let i = -1; i <= 1 && !near; i++) {
        for (let j = -1; j <= 1 && !near; j++) {
          near = (cells.get(`${column + i} ${row + j}`) ?? [])
            .find((pin) => Math.hypot(pin.x - x, pin.y - y) < DISTANCE);
        }
      }
      if (near) {
        near.places.push(place);
        continue;
      }
      const pin = { x, y, places: [place], key: place.page };
      const cell = `${column} ${row}`;
      cells.set(cell, [...(cells.get(cell) ?? []), pin]);
      result.push(pin);
    }
    return result.filter(({ x, y }) => x > -20 && y > -5 && x < width + 20 && y < height + 40);
  }

  function describe(pin) {
    const [first, ...rest] = pin.places;
    return rest.length ? `${first.name} and ${rest.length} more places` : first.name;
  }

  function draw() {
    world.attr("transform", transform);
    pins.selectAll("g").data(cluster(), (pin) => pin.key).join((enter) => {
      const pin = enter.append("g").attr("class", "pin");
      pin.append("path");
      pin.append("text");
      if (!only) {
        pin.attr("tabindex", 0).attr("role", "button")
          .on("click", (event, data) => open(data))
          .on("keydown", (event, data) => {
            if (event.key !== "Enter" && event.key !== " ") return;
            event.preventDefault();
            open(data);
          });
      }
      pin.append("title");
      return pin;
    })
      .classed("approximate", (pin) => pin.places.every((place) => place.approximate))
      .attr("transform", (pin) => `translate(${pin.x},${pin.y})`)
      .attr("aria-label", describe)
      .call((pin) => {
        pin.select("path").attr("d", drop);
        pin.select("title").text(describe);
        pin.select("text").attr("y", (d) => -2 * radius(d)).text((d) => (d.places.length > 1 ? d.places.length : ""));
      });
  }

  function open(pin) {
    const close = element("button", { type: "button", className: "close" }, "×");
    close.setAttribute("aria-label", "Close");
    close.addEventListener("click", () => { popup.hidden = true; });
    const items = pin.places.slice(0, MAX_LISTED).map((place) => element("li", {},
      element("a", { href: pageUrl("places", place.page) }, place.name), " ",
      element("span", { className: "count" }, String(place.events)),
      ...(place.approximate ? [" ", element("span", { className: "hint" }, "approximate")] : [])));
    if (pin.places.length > MAX_LISTED) {
      items.push(element("li", { className: "hint" }, `and ${pin.places.length - MAX_LISTED} more; zoom in to see them`));
    }
    popup.replaceChildren(close, element("ul", {}, ...items));
    popup.hidden = false;
    popup.scrollTop = 0;
    close.focus({ preventScroll: true });
  }

  let waiting = false;
  const zoom = d3.zoom()
    .scaleExtent([1, MAX_ZOOM])
    .translateExtent([[0, 0], [width, height]])
    // Scrolling past the map must scroll the page: zoom by pinching, with Ctrl or
    // Command, or with the buttons
    .filter((event) => {
      if (event.type === "wheel") return event.ctrlKey || event.metaKey;
      if (event.type === "touchstart") return event.touches.length > 1;
      return !event.button;
    })
    .on("zoom", (event) => {
      transform = event.transform;
      if (waiting) return;
      waiting = true;
      requestAnimationFrame(() => {
        waiting = false;
        draw();
      });
    });

  // Zoom to all places, or to all but the few that are far from the rest
  function fit(margin) {
    if (!places.length) return d3.zoomIdentity;
    const range = (axis) => {
      const values = places.flatMap((p) => Array(Math.max(1, d3.sum(p.counts))).fill(p[axis])).sort(d3.ascending);
      return [d3.quantile(values, margin), d3.quantile(values, 1 - margin)];
    };
    const [left, right] = range("x"), [top, bottom] = range("y");
    const scale = Math.min(only ? PLACE_ZOOM : 60, 0.85 * Math.min(
      width / Math.max(right - left, 1e-3), height / Math.max(bottom - top, 1e-3)));
    return d3.zoomIdentity
      .translate(width / 2, height / 2)
      .scale(Math.max(1, scale))
      .translate(-(left + right) / 2, -(top + bottom) / 2);
  }

  svg.call(zoom).call(zoom.transform, fit(0.03));
  container.querySelector(".controls").addEventListener("click", (event) => {
    const action = event.target.closest("[data-zoom]")?.dataset.zoom;
    if (action === "fit") svg.transition().duration(400).call(zoom.transform, fit(0));
    else if (action) svg.transition().duration(200).call(zoom.scaleBy, action === "in" ? 2 : 0.5);
  });
  document.querySelector(".map-tools")?.addEventListener("change", () => {
    hidden = new Set([...document.querySelectorAll(".map-tools input:not(:checked)")].map((box) => Number(box.value)));
    popup.hidden = true;
    draw();
  });
  draw();
})();
