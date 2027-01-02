/* Ohne Skript, wie in manchen Anmeldefenstern, bleibt der deutsche Text stehen. */
const s=navigator.language.slice(0,2),t=T[s]||T.en;
document.documentElement.lang=T[s]?s:"en";
for(const e of document.querySelectorAll("[data-t]"))e.textContent=t[e.dataset.t];
