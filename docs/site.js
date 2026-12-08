'use strict';
const button = document.getElementById('copy-command');
const command = document.getElementById('linux-command');
const status = document.getElementById('copy-status');
if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(command.textContent);
      status.textContent = 'Command copied. Paste it into your terminal as your normal user.';
    } catch {
      status.textContent = 'Copy was blocked by your browser. Select and copy the command manually.';
    }
  });
}

const promo = document.getElementById('hero-promo');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
function updatePromo() {
  if (reducedMotion.matches) { promo.pause(); promo.parentElement.classList.remove('playing'); return; }
  promo.muted = true;
  const attempt = promo.play();
  if (attempt) attempt.catch(() => promo.parentElement.classList.remove('playing'));
}
promo.addEventListener('playing', () => { if (!reducedMotion.matches) promo.parentElement.classList.add('playing'); });
promo.addEventListener('error', () => promo.parentElement.classList.remove('playing'));
reducedMotion.addEventListener('change', updatePromo);
updatePromo();

// Published, versioned release assets. The x64 link also works without JavaScript.
const windowsArch = document.getElementById('windows-arch');
const windowsDownload = document.getElementById('windows-download');
const releaseBase = 'https://github.com/0PeterAdel/free-device-to-mcp/releases/download/v0.3.4-preview.1/';
const rids = ['win-x64','win-x86','win-arm64'];
function selectWindowsDownload() {
  const rid = rids.includes(windowsArch.value) ? windowsArch.value : 'win-x64';
  windowsDownload.href = releaseBase+'FreeMCP-Setup-'+rid+'.exe';
}
windowsArch.addEventListener('change', selectWindowsDownload);
selectWindowsDownload();
