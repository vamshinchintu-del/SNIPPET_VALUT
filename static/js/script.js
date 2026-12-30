(function () {
  "use strict";

  function showToast(message) {
    var region = document.getElementById("toast-region");
    if (!region) return;
    var toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    region.appendChild(toast);
    window.setTimeout(function () {
      toast.remove();
    }, 2800);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var field = document.createElement("textarea");
      field.value = text;
      field.setAttribute("readonly", "");
      field.style.position = "fixed";
      field.style.opacity = "0";
      document.body.appendChild(field);
      field.select();
      try {
        if (document.execCommand("copy")) resolve();
        else reject(new Error("Clipboard copy was rejected."));
      } catch (error) {
        reject(error);
      } finally {
        field.remove();
      }
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (!button) return;
    var source = document.getElementById("snippet-code-" + button.dataset.copy);
    if (!source) {
      showToast("Couldn't find the snippet code to copy.");
      return;
    }
    copyText(source.value)
      .then(function () {
        showToast("Copied to clipboard!");
        var oldText = button.textContent;
        button.textContent = "Copied!";
        window.setTimeout(function () {
          button.textContent = oldText;
        }, 1500);
      })
      .catch(function () {
        source.focus();
        source.select();
        showToast("Clipboard access failed. The code is selected so you can copy it.");
      });
  });

  document.addEventListener("submit", function (event) {
    var message = event.target.dataset.confirm;
    if (message && !window.confirm(message)) event.preventDefault();
  });

  document.addEventListener("click", function (event) {
    var closeButton = event.target.closest(".flash-close");
    if (closeButton) closeButton.closest(".flash").remove();
  });

  if (window.hljs) window.hljs.highlightAll();
})();
