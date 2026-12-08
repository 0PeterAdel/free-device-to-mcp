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

const windowsStatus = document.getElementById('windows-status');
const windowsDirect = document.getElementById('windows-direct');
const windowsArch = document.getElementById('windows-arch');
const windowsDownload = document.getElementById('windows-download');
const windowsRelease = document.getElementById('windows-release');
const releaseBase = 'https://github.com/0PeterAdel/free-device-to-mcp/releases/download/v0.3.4-preview.1/';
const rids = ['win-x64','win-x86','win-arm64'];
async function loadWindowsRelease() {
  try {
    const response = await fetch('https://api.github.com/repos/0PeterAdel/free-device-to-mcp/releases/tags/v0.3.4-preview.1', {headers:{Accept:'application/vnd.github+json'}});
    if (!response.ok) throw new Error('Release unavailable');
    const release = await response.json();
    if (release.draft || release.tag_name !== 'v0.3.4-preview.1' || !rids.every(rid => release.assets.some(a => a.name === 'FreeMCP-Setup-'+rid+'.exe' && a.state === 'uploaded' && a.browser_download_url === releaseBase+a.name && a.size > 0))) throw new Error('Incomplete release');
    function selectDownload() { windowsDownload.href = releaseBase+'FreeMCP-Setup-'+windowsArch.value+'.exe'; }
    windowsArch.addEventListener('change', selectDownload);
    selectDownload(); windowsDirect.hidden = false;
    windowsRelease.href = 'https://github.com/0PeterAdel/free-device-to-mcp/releases/tag/v0.3.4-preview.1';
    windowsStatus.textContent = 'No GitHub account required. Download the public preview installer for your computer.';
  } catch {
    windowsStatus.textContent = 'Direct installer availability could not be confirmed. Open Windows downloads below for the current release status, or use the setup guide for help.';
  }
}
loadWindowsRelease();
