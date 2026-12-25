// "On this day" on the home page: today's events, or the next day that has any.
"use strict";

(() => {
  const { element, pageUrl } = window.gedcom2wiki;
  const section = document.getElementById("on-this-day");
  const MAX_EVENTS = 12;
  const DAYS_AHEAD = 60;

  const day = new Date();
  const key = () =>
    `${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
  let ahead = 0;
  while (!window.FAMILY_DAYS[key()] && ahead < DAYS_AHEAD) {
    day.setDate(day.getDate() + 1);
    ahead++;
  }
  const events = window.FAMILY_DAYS[key()];
  if (!events) return;

  const date = `${day.getDate()} ${day.toLocaleString("en", { month: "long" })}`;
  section.querySelector("h2").textContent = ahead ? `Coming up on ${date}` : `On this day, ${date}`;
  section.querySelector("ul").append(...events.slice(0, MAX_EVENTS).map(([year, label, people]) => {
    const links = people.flatMap(([id, name], i) =>
      [i ? " and " : " ", element("a", { href: pageUrl("persons", id) }, name)]);
    return element("li", {}, element("span", { className: "year" }, String(year)), label, ...links);
  }));
  section.hidden = false;
})();
