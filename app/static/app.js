(function () {
  "use strict";

  // ---- theme toggle: auto -> light -> dark -> auto ----
  var root = document.documentElement;
  var order = ["auto", "light", "dark"];
  var labels = { auto: "跟随系统", light: "浅色", dark: "深色" };
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var current = root.getAttribute("data-theme") || "auto";
      var next = order[(order.indexOf(current) + 1) % order.length];
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("uci-theme", next); } catch (e) {}
      btn.title = "主题：" + labels[next];
    });
    var cur = root.getAttribute("data-theme") || "auto";
    btn.title = "主题：" + labels[cur];
  });

  // ---- POST triggers without forms (local admin endpoints) ----
  document.querySelectorAll("[data-post]").forEach(function (el) {
    el.addEventListener("click", function (event) {
      event.preventDefault();
      var url = el.getAttribute("data-post");
      el.classList.add("busy");
      fetch(url, { method: "POST", redirect: "follow", headers: { "X-Requested-With": "fetch" } })
        .then(function (res) {
          if (res.redirected) { window.location.href = res.url; return null; }
          return res.text();
        })
        .then(function (text) {
          if (text !== null) window.location.reload();
        })
        .catch(function () {
          el.classList.remove("busy");
          alert("请求失败：本地服务可能未运行。");
        });
    });
  });

  // ---- copy markdown ----
  var copyBtn = document.getElementById("copy-md");
  if (copyBtn) {
    copyBtn.addEventListener("click", function () {
      var target = document.getElementById(copyBtn.getAttribute("data-target"));
      if (!target) return;
      var text = target.value;
      var done = function () {
        var old = copyBtn.textContent;
        copyBtn.textContent = "已复制";
        setTimeout(function () { copyBtn.textContent = old; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {
          target.select();
          document.execCommand("copy");
          done();
        });
      } else {
        target.select();
        document.execCommand("copy");
        done();
      }
    });
  }

  // ---- keyboard: "/" focuses search ----
  document.addEventListener("keydown", function (event) {
    if (event.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
      var input = document.querySelector(".quick-search input");
      if (input) { event.preventDefault(); input.focus(); }
    }
  });
})();