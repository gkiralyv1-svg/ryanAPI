document.querySelectorAll(".project-language a").forEach((link) => {
    link.addEventListener("click", (event) => {
        event.stopPropagation();
    });
});
