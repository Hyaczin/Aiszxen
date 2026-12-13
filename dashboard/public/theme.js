// Runs before the first paint, so the stored theme never flashes. Dark is the default.
try {
  if (localStorage.getItem("aiszxen-theme") === "light") document.documentElement.dataset.theme = "light";
} catch (e) { /* storage is blocked: stay dark */ }
