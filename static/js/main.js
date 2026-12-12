(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const burger = $(".burger");
  const nav = $("#menu-links");

  if (burger && nav) {
    burger.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      burger.setAttribute("aria-expanded", String(open));
      burger.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    });
    nav.addEventListener("click", event => {
      if (event.target instanceof Element && event.target.closest("a")) {
        nav.classList.remove("open");
        burger.setAttribute("aria-expanded", "false");
        burger.setAttribute("aria-label", "Open menu");
      }
    });
  }

  const form = $("#res-form");
  if (form) {
    const status = $("#status");
    const day = $("#day");
    const slot = $("#slot");
    const submitButton = form.querySelector('button[type="submit"]');

    const showErrors = errors => {
      form.querySelectorAll(".err").forEach(message => {
        const text = errors[message.dataset.for] || "";
        const field = form.elements.namedItem(message.dataset.for);
        message.textContent = text;
        if (field instanceof HTMLElement) {
          field.setAttribute("aria-invalid", String(Boolean(text)));
          if (text) {
            field.setAttribute("aria-describedby", message.id);
          } else {
            field.removeAttribute("aria-describedby");
          }
        }
      });
    };

    day.addEventListener("change", async () => {
      if (!day.value) {
        slot.replaceChildren(new Option("Choose a date first", ""));
        return;
      }

      slot.replaceChildren(new Option("Loading available times…", ""));
      try {
        const endpoint = `${form.dataset.slotsUrl}?day=${encodeURIComponent(day.value)}`;
        const response = await fetch(endpoint, { headers: { Accept: "application/json" } });
        const result = await response.json();
        if (!response.ok) {
          throw new Error(result.error || "Could not load times.");
        }

        const options = [new Option("Choose a time", "")];
        result.slots.forEach(item => {
          options.push(new Option(`${item.time} (${item.remaining} seats left)`, item.time));
        });
        if (!result.slots.length) {
          options[0].textContent = "No available times";
        }
        slot.replaceChildren(...options);
      } catch {
        slot.replaceChildren(new Option("Could not load times", ""));
      }
    });

    form.addEventListener("submit", async event => {
      event.preventDefault();
      submitButton.disabled = true;
      status.textContent = "Sending your reservation request…";
      status.className = "status";
      showErrors({});

      try {
        const response = await fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: {
            "X-Requested-With": "fetch",
            Accept: "application/json",
          },
        });
        const result = await response.json();
        if (result.ok) {
          status.textContent = result.message;
          status.className = "status ok";
          form.reset();
          slot.replaceChildren(new Option("Choose a date first", ""));
          return;
        }

        const errors = result.errors || {};
        showErrors(errors);
        status.textContent = errors.form || "Please correct the highlighted fields.";
        status.className = "status bad";
      } catch {
        status.textContent = "We couldn't send your request. Please try again.";
        status.className = "status bad";
      } finally {
        submitButton.disabled = false;
      }
    });
  }

  const year = $("#yr");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }
})();
