const state = {
  preset: "plasma",
  palette: null,
  resolutionIndex: 2,
  fps: 30,
  duration: 8,
  speed: 1,
  seed: 42,
  music: "calme",
  text: "",
  textPosition: "bas",
  textAnimation: "fade",
  transition: "aucune",
  presetEnd: null,
  fades: false,
  format: "mp4",
  musicFile: null,
};

const $ = (id) => document.getElementById(id);
let previewTimer = null;

async function loadConfig() {
  const cfg = await fetch("/api/config").then((r) => r.json());

  const presetBox = $("presets");
  cfg.presets.forEach((p) => {
    const btn = document.createElement("button");
    btn.className = "chip" + (p.id === state.preset ? " active" : "");
    btn.textContent = p.label;
    btn.dataset.preset = p.id;
    btn.addEventListener("click", () => {
      state.preset = p.id;
      state.palette = null;
      document.querySelectorAll("#presets .chip").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      document.querySelectorAll("#palettes .chip").forEach((c) => c.classList.remove("active"));
      markDefaultPalette(p.palette);
      schedulePreview();
    });
    presetBox.appendChild(btn);
  });

  const paletteBox = $("palettes");
  cfg.palettes.forEach((p) => {
    const btn = document.createElement("button");
    btn.className = "chip";
    btn.dataset.palette = p.id;
    const swatches = document.createElement("span");
    swatches.className = "swatches";
    p.colors.forEach((c) => {
      const dot = document.createElement("i");
      dot.style.background = c;
      swatches.appendChild(dot);
    });
    btn.appendChild(document.createTextNode(p.id));
    btn.appendChild(swatches);
    btn.addEventListener("click", () => {
      state.palette = p.id;
      document.querySelectorAll("#palettes .chip").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      schedulePreview();
    });
    paletteBox.appendChild(btn);
  });

  const defaultPreset = cfg.presets.find((p) => p.id === state.preset) || cfg.presets[0];
  markDefaultPalette(defaultPreset.palette);

  const resSelect = $("resolution");
  cfg.resolutions.forEach((r, i) => {
    const opt = document.createElement("option");
    opt.value = i;
    opt.textContent = r.label;
    resSelect.appendChild(opt);
  });
  resSelect.value = state.resolutionIndex;
  resSelect.addEventListener("change", () => {
    state.resolutionIndex = parseInt(resSelect.value, 10);
    schedulePreview();
  });

  $("fps").value = state.fps;
  $("fps").addEventListener("change", () => {
    state.fps = parseInt($("fps").value, 10);
  });

  const musicSelect = $("music");
  cfg.moods.forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = m.label;
    musicSelect.appendChild(opt);
  });
  const perso = document.createElement("option");
  perso.value = "perso";
  perso.textContent = "Ma musique (fichier importé)";
  musicSelect.appendChild(perso);
  musicSelect.value = state.music;
  musicSelect.addEventListener("change", () => {
    state.music = musicSelect.value;
    $("uploadRow").classList.toggle("hidden", state.music !== "perso");
  });

  $("duration").addEventListener("input", () => {
    state.duration = parseInt($("duration").value, 10);
    $("durationValue").textContent = state.duration + " s";
  });
  $("speed").addEventListener("input", () => {
    state.speed = parseFloat($("speed").value);
    $("speedValue").textContent = state.speed.toFixed(1) + "×";
  });
  $("seed").addEventListener("input", () => {
    state.seed = parseInt($("seed").value, 10) || 0;
    schedulePreview();
  });
  $("randomSeed").addEventListener("click", () => {
    state.seed = Math.floor(Math.random() * 1000000);
    $("seed").value = state.seed;
    schedulePreview();
  });

  $("text").addEventListener("input", () => {
    state.text = $("text").value;
    schedulePreview();
  });
  $("textPosition").addEventListener("change", () => {
    state.textPosition = $("textPosition").value;
    schedulePreview();
  });
  $("textAnimation").addEventListener("change", () => {
    state.textAnimation = $("textAnimation").value;
    schedulePreview();
  });

  const endSelect = $("presetEnd");
  cfg.presets.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.label;
    endSelect.appendChild(opt);
  });
  const transitionSelect = $("transition");
  transitionSelect.addEventListener("change", () => {
    state.transition = transitionSelect.value;
    endSelect.disabled = state.transition === "aucune";
    schedulePreview();
  });
  endSelect.addEventListener("change", () => {
    state.presetEnd = endSelect.value;
    schedulePreview();
  });
  $("fades").addEventListener("change", () => {
    state.fades = $("fades").checked;
    schedulePreview();
  });

  $("format").addEventListener("change", () => {
    state.format = $("format").value;
  });

  $("musicFile").addEventListener("change", async () => {
    const file = $("musicFile").files[0];
    if (!file) return;
    $("uploadStatus").textContent = "⏳ Envoi de « " + file.name + " »…";
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/upload_music", { method: "POST", body: fd });
      const data = await res.json();
      if (data.error) {
        $("uploadStatus").textContent = "❌ " + data.error;
        return;
      }
      state.musicFile = data.id;
      state.music = "perso";
      musicSelect.value = "perso";
      $("uploadRow").classList.remove("hidden");
      $("uploadStatus").textContent = "✅ « " + data.name + " » prête (sera bouclée si plus courte que la vidéo)";
    } catch (e) {
      $("uploadStatus").textContent = "❌ Échec de l'envoi";
    }
  });

  $("generate").addEventListener("click", generate);

  schedulePreview();
  refreshVideos();
}

function markDefaultPalette(paletteId) {
  const chip = document.querySelector(`#palettes .chip[data-palette="${paletteId}"]`);
  if (chip) chip.classList.add("active");
  state.palette = paletteId;
}

const RESOLUTIONS = [
  [640, 360],
  [854, 480],
  [1280, 720],
  [1920, 1080],
  [720, 1280],
  [1080, 1920],
];

function currentParams() {
  const [width, height] = RESOLUTIONS[state.resolutionIndex];
  return {
    preset: state.preset,
    palette: state.palette,
    width,
    height,
    duration: state.duration,
    fps: state.fps,
    speed: state.speed,
    seed: state.seed,
    music: state.music,
    music_file: state.musicFile,
    format: state.format,
    text: state.text,
    text_position: state.textPosition,
    text_animation: state.textAnimation,
    preset_end: state.transition === "fondu" ? state.presetEnd : null,
    fades: state.fades,
    crossfade: 2,
  };
}

function schedulePreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updatePreview, 350);
}

async function updatePreview() {
  $("previewLoading").classList.remove("hidden");
  try {
    const blob = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentParams()),
    }).then((r) => r.blob());
    $("preview").src = URL.createObjectURL(blob);
  } finally {
    $("previewLoading").classList.add("hidden");
  }
}

async function generate() {
  const btn = $("generate");
  btn.disabled = true;
  $("status").textContent = "⏳ Préparation…";
  try {
    const data = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentParams()),
    }).then((r) => r.json());

    if (data.error) {
      $("status").textContent = "❌ " + data.error;
      btn.disabled = false;
      return;
    }
    await pollJob(data.job, btn);
  } catch (e) {
    $("status").textContent = "❌ Erreur pendant la génération";
    btn.disabled = false;
  }
}

function pollJob(jobId, btn) {
  return new Promise((resolve) => {
    const timer = setInterval(async () => {
      let job;
      try {
        job = await fetch("/api/progress/" + jobId).then((r) => r.json());
      } catch (e) {
        return;
      }
      if (job.status === "running") {
        const pct = job.total ? Math.round((job.done / job.total) * 100) : 0;
        $("status").textContent = `🖼️ image ${job.done} / ${job.total} (${pct} %)`;
        $("progressBar").classList.remove("hidden");
        $("progressFill").style.width = pct + "%";
        return;
      }
      clearInterval(timer);
      $("progressBar").classList.add("hidden");
      $("progressFill").style.width = "0%";
      btn.disabled = false;
      if (job.status === "error") {
        $("status").textContent = "❌ " + (job.error || "Erreur pendant la génération");
        resolve();
        return;
      }
      $("status").textContent = `🎬 Vidéo générée en ${job.seconds} s`;
      $("resultPanel").classList.remove("hidden");
      if (job.url.endsWith(".gif")) {
        $("resultVideo").classList.add("hidden");
        let gifImg = document.getElementById("resultGif");
        if (!gifImg) {
          gifImg = document.createElement("img");
          gifImg.id = "resultGif";
          gifImg.style.width = "100%";
          gifImg.style.borderRadius = "10px";
          $("resultVideo").parentNode.insertBefore(gifImg, $("resultVideo"));
        }
        gifImg.src = job.url;
        gifImg.classList.remove("hidden");
      } else {
        const gifImg = document.getElementById("resultGif");
        if (gifImg) gifImg.classList.add("hidden");
        $("resultVideo").classList.remove("hidden");
        $("resultVideo").src = job.url;
      }
      $("downloadLink").href = job.download;
      $("resultInfo").textContent = job.url.endsWith(".gif")
        ? "GIF animé — sans son, idéal messageries et avatars"
        : "MP4 H.264 + audio AAC — lisible partout";
      $("resultPanel").scrollIntoView({ behavior: "smooth" });
      refreshVideos();
      resolve();
    }, 400);
  });
}

async function refreshVideos() {
  const videos = await fetch("/api/videos").then((r) => r.json());
  $("emptyList").style.display = videos.length ? "none" : "block";
  const list = $("videoList");
  list.innerHTML = "";
  videos.forEach((v) => {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.href = v.url;
    link.target = "_blank";
    link.textContent = "▶ " + v.id + ".mp4";
    const meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = `${(v.size / 1e6).toFixed(1)} Mo — ${v.created}`;
    li.appendChild(link);
    li.appendChild(meta);
    list.appendChild(li);
  });
}

loadConfig();
