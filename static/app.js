const dropzone = document.getElementById('dropzone');
const fileInput = document.getElementById('fileInput');
const browseBtn = document.getElementById('browseBtn');
const preview = document.getElementById('preview');
const vectorizeBtn = document.getElementById('vectorizeBtn');
const progressEl = document.getElementById('progress');
const barEl = document.getElementById('bar');
const statusMsg = document.getElementById('statusMsg');
const elapsedEl = document.getElementById('elapsed');
const resultBox = document.getElementById('resultBox');
const downloadLinks = document.getElementById('downloadLinks');

// sliders & live labels
const numberofcolors = document.getElementById('numberofcolors');
const pathomit = document.getElementById('pathomit');
const ltres = document.getElementById('ltres');
const qtres = document.getElementById('qtres');
const strokewidth = document.getElementById('strokewidth');
const blur = document.getElementById('blur');
const adaptive_threshold = document.getElementById('adaptive_threshold');
const threshold = document.getElementById('threshold');

document.getElementById('colorsVal').textContent = numberofcolors.value;
document.getElementById('pathomitVal').textContent = pathomit.value;
document.getElementById('ltresVal').textContent = ltres.value;
document.getElementById('qtresVal').textContent = qtres.value;
document.getElementById('strokeVal').textContent = strokewidth.value;
document.getElementById('blurVal').textContent = blur.value;
document.getElementById('thrVal').textContent = threshold.value;

[numberofcolors, pathomit, ltres, qtres, strokewidth, blur, threshold].forEach((el) => {
  el.addEventListener('input', () => {
    const id = el.id;
    const valSpan = {
      numberofcolors: 'colorsVal', pathomit: 'pathomitVal', ltres: 'ltresVal',
      qtres: 'qtresVal', strokewidth: 'strokeVal', blur: 'blurVal', threshold: 'thrVal'
    }[id];
    if (valSpan) document.getElementById(valSpan).textContent = el.value;
  });
});

let uploaded = null; // { image_id, path }

function setPreview(src) {
  preview.src = src;
  preview.style.display = 'block';
}

function setDragging(active) {
  dropzone.classList.toggle('drag', !!active);
}

dropzone.addEventListener('dragover', (e) => { e.preventDefault(); setDragging(true); });
dropzone.addEventListener('dragleave', (e) => { setDragging(false); });
dropzone.addEventListener('drop', async (e) => {
  e.preventDefault(); setDragging(false);
  const file = e.dataTransfer.files?.[0];
  if (file) await handleFile(file);
});

browseBtn.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (file) await handleFile(file);
});

async function handleFile(file) {
  const ok = ['image/png', 'image/jpeg'].includes(file.type);
  if (!ok) return alert('Please select a PNG or JPEG.');

  // preview
  const reader = new FileReader();
  reader.onload = () => setPreview(reader.result);
  reader.readAsDataURL(file);

  // upload to server
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/upload', { method: 'POST', body: fd });
  if (!res.ok) {
    const msg = await res.text();
    alert('Upload failed: ' + msg);
    return;
  }
  uploaded = await res.json();
  vectorizeBtn.disabled = false;
}

vectorizeBtn.addEventListener('click', async () => {
  if (!uploaded) return;
  resultBox.innerHTML = '<p class="placeholder">Vectorizing…</p>';
  downloadLinks.innerHTML = '';

  const fd = new FormData();
  fd.append('image_id', uploaded.image_id);
  fd.append('numberofcolors', numberofcolors.value);
  fd.append('pathomit', pathomit.value);
  fd.append('ltres', ltres.value);
  fd.append('qtres', qtres.value);
  fd.append('strokewidth', strokewidth.value);
  fd.append('blur', blur.value);
  fd.append('adaptive_threshold', adaptive_threshold.checked ? 'true' : 'false');
  fd.append('threshold', threshold.value);

  progressEl.hidden = false; barEl.style.width = '1%'; statusMsg.textContent = 'Starting…';
  const t0 = performance.now();

  try {
    const res = await fetch('/api/vectorize', { method: 'POST', body: fd });
    if (!res.ok) {
      const msg = await res.text();
      throw new Error(msg);
    }
    const { job_id, svg_url } = await res.json();

    await pollProgress(job_id, t0);

    resultBox.innerHTML = '';
    const obj = document.createElement('object');
    obj.type = 'image/svg+xml';
    obj.data = svg_url;
    resultBox.appendChild(obj);

    const link = document.createElement('a');
    link.href = svg_url; link.download = svg_url.split('/').pop();
    link.textContent = 'Download SVG';
    downloadLinks.appendChild(link);
  } catch (err) {
    console.error(err);
    statusMsg.textContent = 'Error';
    resultBox.innerHTML = `<p class="placeholder">Error: ${String(err)}</p>`;
  }
});

async function pollProgress(job_id, t0) {
  let percent = 1;
  while (percent < 100) {
    const res = await fetch(`/api/progress/${job_id}`);
    if (!res.ok) break;
    const data = await res.json();
    percent = Math.max(percent, data.percent || 0);
    barEl.style.width = `${percent}%`;
    statusMsg.textContent = data.message || '';
    const elapsed = (performance.now() - t0) / 1000;
    elapsedEl.textContent = `${elapsed.toFixed(2)}s`;
    if (percent >= 100) break;
    await new Promise(r => setTimeout(r, 150));
  }
}