/* Job page: the Apply pop-up (POST /api/jobs/{id}/apply/, multipart so files can go along)
   and Withdraw (DELETE /api/applications/{id}/). */
(function () {
  "use strict";

  var MAX_SKILLS = 10, MAX_LINKS = 5, MAX_FILES = 5, MAX_BYTES = 5 * 1024 * 1024;
  var FILE_TYPES = /\.(jpe?g|png|webp|pdf)$/i;

  function showError(root, message) {
    var box = root.querySelector("[data-apply-error]");
    if (!box) return;
    box.textContent = message;
    box.hidden = !message;
  }

  function fieldError(form, name, message) {
    var slot = form.querySelector('[data-error-for="' + name + '"]');
    if (!slot) return;
    slot.textContent = message || "";
    var wrap = slot.closest(".apply-field");
    if (wrap) wrap.classList.toggle("has-error", !!message);
  }

  function clearErrors(root, form) {
    showError(root, "");
    form.querySelectorAll("[data-error-for]").forEach(function (el) { fieldError(form, el.dataset.errorFor, ""); });
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function removeButton(label) {
    var b = el("button");
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
    return b;
  }

  function prettySize(bytes) {
    return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  // ---- Apply ----
  var apply = document.querySelector("[data-apply]");
  if (apply) {
    var dialog = apply.querySelector("[data-apply-dialog]");
    var form = apply.querySelector("[data-apply-form]");
    var openBtn = apply.querySelector("[data-apply-open]");
    var done = apply.querySelector("[data-apply-done]");

    var skills = [], links = [], files = [];

    // Skills --------------------------------------------------------------
    var skillList = form.querySelector("[data-skill-list]");
    var skillInput = form.querySelector("[data-skill-input]");
    var ideas = [].slice.call(form.querySelectorAll("[data-skill-add]"));

    function renderSkills() {
      skillList.innerHTML = "";
      skills.forEach(function (skill, i) {
        var li = el("li", "skill-chip");
        li.appendChild(el("span", "", skill));
        var rm = removeButton("Remove " + skill);
        rm.addEventListener("click", function () { skills.splice(i, 1); renderSkills(); skillInput.focus(); });
        li.appendChild(rm);
        skillList.appendChild(li);
      });
      ideas.forEach(function (b) {
        b.hidden = skills.some(function (s) { return s.toLowerCase() === b.dataset.skillAdd.toLowerCase(); });
      });
    }

    function addSkill(raw) {
      var skill = raw.replace(/\s+/g, " ").trim();
      if (!skill) return true;
      if (skills.some(function (s) { return s.toLowerCase() === skill.toLowerCase(); })) return true;
      if (skills.length >= MAX_SKILLS) { fieldError(form, "skills", "Add up to " + MAX_SKILLS + " skills."); return false; }
      skills.push(skill.slice(0, 30));
      fieldError(form, "skills", "");
      renderSkills();
      return true;
    }

    form.querySelector("[data-skills-initial]").value.split(",").forEach(addSkill);
    renderSkills();

    skillInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        if (addSkill(skillInput.value)) skillInput.value = "";
      }
    });
    skillInput.addEventListener("blur", function () { if (addSkill(skillInput.value)) skillInput.value = ""; });
    form.querySelector("[data-skillbox]").addEventListener("click", function () { skillInput.focus(); });
    ideas.forEach(function (b) { b.addEventListener("click", function () { addSkill(b.dataset.skillAdd); }); });

    // Links ---------------------------------------------------------------
    var linkList = form.querySelector("[data-link-list]");
    var linkInput = form.querySelector("[data-link-input]");

    function renderLinks() {
      linkList.innerHTML = "";
      links.forEach(function (link, i) {
        var li = el("li");
        li.appendChild(el("span", "linklist__text", link));
        var rm = removeButton("Remove link " + link);
        rm.addEventListener("click", function () { links.splice(i, 1); renderLinks(); });
        li.appendChild(rm);
        linkList.appendChild(li);
      });
    }

    function addLink() {
      var raw = linkInput.value.trim();
      if (!raw) return true;
      var url = /^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : "https://" + raw;
      var ok = false;
      try { var u = new URL(url); ok = (u.protocol === "http:" || u.protocol === "https:") && u.hostname.indexOf(".") > 0; } catch (err) {}
      if (!ok) { fieldError(form, "proof_links", "That isn\u2019t a web link. Paste the full address."); return false; }
      if (links.length >= MAX_LINKS) { fieldError(form, "proof_links", "Add up to " + MAX_LINKS + " links."); return false; }
      if (links.indexOf(url) === -1) links.push(url);
      linkInput.value = "";
      fieldError(form, "proof_links", "");
      renderLinks();
      return true;
    }

    form.querySelector("[data-link-add]").addEventListener("click", addLink);
    linkInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); addLink(); }
    });
    linkInput.addEventListener("input", function () { fieldError(form, "proof_links", ""); });
    skillInput.addEventListener("input", function () { fieldError(form, "skills", ""); });

    // Files ---------------------------------------------------------------
    var fileList = form.querySelector("[data-file-list]");
    var fileInput = form.querySelector("[data-file-input]");
    var dropzone = form.querySelector("[data-dropzone]");

    function renderFiles() {
      fileList.querySelectorAll("img").forEach(function (img) { URL.revokeObjectURL(img.src); });
      fileList.innerHTML = "";
      files.forEach(function (file, i) {
        var li = el("li");
        var thumb = el("span", "filelist__thumb");
        if (/^image\//.test(file.type)) {
          var img = el("img");
          img.alt = "";
          img.src = URL.createObjectURL(file);
          thumb.appendChild(img);
        } else {
          thumb.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3.5h9l4 4v13H6z"/><path d="M14.5 3.5v4.5H19"/></svg>';
        }
        li.appendChild(thumb);
        var info = el("span", "filelist__info");
        info.appendChild(el("span", "filelist__name", file.name));
        info.appendChild(el("span", "filelist__size", prettySize(file.size)));
        li.appendChild(info);
        var rm = removeButton("Remove " + file.name);
        rm.addEventListener("click", function () { files.splice(i, 1); renderFiles(); fieldError(form, "attachments", ""); });
        li.appendChild(rm);
        fileList.appendChild(li);
      });
    }

    function addFiles(list) {
      var problem = "";
      [].slice.call(list).forEach(function (file) {
        if (problem) return;
        if (!FILE_TYPES.test(file.name)) { problem = "\u201c" + file.name + "\u201d isn\u2019t a photo or PDF."; return; }
        if (file.size > MAX_BYTES) { problem = "\u201c" + file.name + "\u201d is over 5 MB."; return; }
        if (files.length >= MAX_FILES) { problem = "Attach up to " + MAX_FILES + " files."; return; }
        files.push(file);
      });
      fieldError(form, "attachments", problem);
      renderFiles();
    }

    fileInput.addEventListener("change", function () { addFiles(fileInput.files); fileInput.value = ""; });
    ["dragenter", "dragover"].forEach(function (name) {
      dropzone.addEventListener(name, function (e) { e.preventDefault(); dropzone.classList.add("is-dragover"); });
    });
    ["dragleave", "drop"].forEach(function (name) {
      dropzone.addEventListener(name, function () { dropzone.classList.remove("is-dragover"); });
    });
    dropzone.addEventListener("drop", function (e) {
      e.preventDefault();
      if (e.dataTransfer && e.dataTransfer.files) addFiles(e.dataTransfer.files);
    });

    // Open / close ---------------------------------------------------------
    openBtn.addEventListener("click", function () {
      dialog.showModal();
      document.body.classList.add("apply-open");
      (skills.length ? form.querySelector("#work_proof_note") : skillInput).focus();
    });
    dialog.addEventListener("close", function () {
      document.body.classList.remove("apply-open");
      openBtn.focus();
    });
    form.querySelectorAll("[data-apply-close]").forEach(function (b) {
      b.addEventListener("click", function () { dialog.close(); });
    });
    // Click on the dimmed backdrop closes it, but not a drag that ends there.
    var pressedBackdrop = false;
    dialog.addEventListener("mousedown", function (e) { pressedBackdrop = e.target === dialog; });
    dialog.addEventListener("click", function (e) { if (e.target === dialog && pressedBackdrop) dialog.close(); });

    // Send -----------------------------------------------------------------
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearErrors(apply, form);
      if (!addSkill(skillInput.value)) return;
      skillInput.value = "";
      if (linkInput.value.trim() && !addLink()) return;
      if (!skills.length) {
        fieldError(form, "skills", "Add at least one skill.");
        skillInput.focus();
        return;
      }

      var data = new FormData();
      data.append("skills", skills.join(", "));
      data.append("work_proof_note", form.elements.work_proof_note.value);
      data.append("cover_note", form.elements.cover_note.value);
      links.forEach(function (l) { data.append("proof_links", l); });
      files.forEach(function (f) { data.append("attachments", f, f.name); });

      var submit = form.querySelector('button[type="submit"]');
      submit.disabled = true;
      submit.textContent = files.length ? "Uploading…" : "Sending…";

      window.RaketAPI.postForm(apply.dataset.url, data).then(function (res) {
        if (res.ok) {
          dialog.close();
          done.textContent = "Application sent! The household will review it.";
          done.hidden = false;
          openBtn.hidden = true;
          setTimeout(function () { window.location.reload(); }, 1200);
          return;
        }
        submit.disabled = false;
        submit.textContent = "Send application";
        if (res.status === 401) {
          window.location.href = "/signin/?next=" + encodeURIComponent(window.location.pathname);
          return;
        }
        var fields = (res.error && res.error.fields) || {};
        var unmatched = [];
        Object.keys(fields).forEach(function (name) {
          var text = [].concat(fields[name]).join(" ");
          if (form.querySelector('[data-error-for="' + name + '"]')) fieldError(form, name, text);
          else unmatched.push(text);
        });
        if (!Object.keys(fields).length || unmatched.length) {
          showError(apply, unmatched.join(" ") || res.error.message);
        }
        var firstBad = form.querySelector(".has-error, [data-apply-error]:not([hidden])");
        if (firstBad && firstBad.scrollIntoView) firstBad.scrollIntoView({ block: "center" });
        // Already applied / job closed: the page is stale, so refresh it after the message.
        if (res.status === 409) setTimeout(function () { window.location.reload(); }, 1800);
      });
    });
  }

  // ---- Withdraw ----
  var box = document.querySelector("[data-apply-withdraw]");
  if (box) {
    var withdraw = box.querySelector("[data-withdraw]");
    if (withdraw) {
      withdraw.addEventListener("click", function () {
        withdraw.disabled = true;
        withdraw.textContent = "Withdrawing…";
        window.RaketAPI.del(box.dataset.url).then(function (res) {
          if (res.ok) { window.location.reload(); return; }
          withdraw.disabled = false;
          withdraw.textContent = "Withdraw application";
          showError(box, res.error.message);
        });
      });
    }
  }
})();
