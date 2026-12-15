document.addEventListener("keydown", event => {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.target.closest("input, textarea, select, [contenteditable=true]")) return;
  event.preventDefault();
  document.querySelector(".global-search input")?.focus();
});
const searchValue = new URLSearchParams(location.search).get("q");
if (location.pathname === "/search" && searchValue) document.querySelector(".global-search input").value = searchValue;
